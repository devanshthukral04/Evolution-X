import csv
from datetime import datetime, timezone
from io import StringIO
import json
from multiprocessing import get_context
from pathlib import Path
import re
import shutil
import subprocess
from threading import RLock
from time import sleep
from uuid import uuid4

from ..evolution.genome import Genome
from ..schemas.research import ChampionImport, ExperimentSettings, LabSettings
from ..training.checkpoints import load_genome, write_json
from ..training.research_worker import HOLDOUT, entry
from ..training.statistics import describe


class Conflict(ValueError):
    pass


def read_json(path: Path) -> dict:
    for attempt in range(8):
        try:
            with path.open(encoding="utf-8") as file:
                return json.load(file)
        except PermissionError:
            if attempt == 7:
                raise
            sleep(0.015 * (attempt + 1))


class Research:
    def __init__(self, root: Path, reference: Path):
        self.root, self.reference = root, reference
        self.ctx = get_context("spawn")
        self.lock = RLock()
        self.processes = {}

    def folder(self, kind: str, key: str) -> Path:
        if kind not in ("lab", "experiments", "champions") or not re.fullmatch(r"[a-f0-9]{12}", key):
            raise KeyError("Unknown research identifier")
        return self.root / kind / key

    def _reap(self):
        for key, (process, _, _) in tuple(self.processes.items()):
            if not process.is_alive():
                process.join()
                process.close()
                del self.processes[key]

    def _spawn(self, kind: str, key: str, models=None):
        paused, stopped = self.ctx.Event(), self.ctx.Event()
        process = self.ctx.Process(target=entry, args=(kind, str(self.folder(kind, key)), paused, stopped, models))
        process.start()
        self.processes[kind, key] = (process, paused, stopped)

    def start(self, kind: str, settings: LabSettings | ExperimentSettings) -> dict:
        with self.lock:
            self._reap()
            for (active_kind, active_id), (process, _, _) in self.processes.items():
                if read_json(self.folder(active_kind, active_id) / "state.json")["status"] == "completed":
                    process.join(0.4)
            self._reap()
            if self.processes:
                raise Conflict("A research job is active. Stop it or wait for completion.")
            models = {}
            if isinstance(settings, ExperimentSettings):
                models = {arm.champion: self.genome(arm.champion).to_dict() for arm in settings.arms if arm.champion}
                for arm in settings.arms:
                    if arm.champion and models[arm.champion]["version"] == 2 and arm.arena.layout == "legacy":
                        raise ValueError("Version-2 champions require a biome arena")
            key = uuid4().hex[:12]
            state = {
                "id": key, "kind": kind, "name": settings.name,
                "created": datetime.now(timezone.utc).isoformat(), "status": "starting",
                "revision": 0, "elapsed": 0, "completed": 0, "total": 0, "generation": 0,
                "phase": "initializing", "settings": settings.model_dump(),
            }
            path = self.folder(kind, key) / "state.json"
            write_json(path, state)
            try:
                self._spawn(kind, key, models)
            except OSError as error:
                write_json(path, {**state, "status": "failed", "error": str(error)})
                raise Conflict("Could not start the evaluation process") from error
            return state

    def state(self, kind: str, key: str) -> dict:
        with self.lock:
            self._reap()
            state = read_json(self.folder(kind, key) / "state.json")
            process = self.processes.get((kind, key))
            if state["status"] in ("starting", "running", "interrupted"):
                if process is None:
                    state["status"] = "interrupted"
                elif process[2].is_set():
                    state["status"] = "stopping"
                elif process[1].is_set():
                    state["status"] = "paused"
            state["can_restart"] = kind == "lab" and (self.folder(kind, key) / "checkpoint.json").is_file()
            return state

    def listing(self, kind: str) -> list[dict]:
        rows = []
        for file in (self.root / kind).glob("*/state.json"):
            try:
                state = self.state(kind, file.parent.name)
            except (FileNotFoundError, KeyError):
                continue
            rows.append({key: state[key] for key in ("id", "name", "status", "created", "generation", "elapsed")})
        return sorted(rows, key=lambda row: row["created"], reverse=True)

    def control(self, kind: str, key: str, operation: str) -> dict:
        with self.lock:
            state = self.state(kind, key)
            process = self.processes.get((kind, key))
            if process is not None and state["status"] in ("starting", "running", "paused"):
                if operation == "pause":
                    process[1].set()
                elif operation == "resume":
                    process[1].clear()
                elif operation == "stop":
                    process[2].set()
                    process[1].clear()
                return self.state(kind, key)
            if operation == "resume" and state["status"] in ("interrupted", "stopped", "failed") and state["can_restart"]:
                if process is not None:
                    process[0].join(0.4)
                    self._reap()
                if self.processes:
                    raise Conflict("Another research job is active.")
                updated = {**state, "status": "starting", "error": None, "phase": "restoring",
                           "revision": state["revision"] + 1}
                write_json(self.folder(kind, key) / "state.json", updated)
                self._spawn(kind, key)
                return updated
            raise Conflict("This command is unavailable for the current job state.")

    def close(self):
        with self.lock:
            for _, pause, stop in self.processes.values():
                stop.set()
                pause.clear()
            for process, _, _ in self.processes.values():
                process.join(7)
                if process.is_alive():
                    # Only the trainer process tree started by this service is targeted.
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   capture_output=True, check=False)
                    if process.is_alive():
                        process.terminate()
                    process.join()
                process.close()
            self.processes.clear()

    def genome(self, key: str) -> Genome:
        if key == "milestone-2":
            return load_genome(self.reference)
        folder = self.folder("champions", key)
        path = folder / "genome.json"
        return load_genome(path if path.is_file() else self.folder("lab", key) / "champion.json")

    def import_genome(self, request: ChampionImport) -> dict:
        genome = Genome.from_dict(request.genome)
        key = uuid4().hex[:12]
        folder = self.folder("champions", key)
        item = {"id": key, "name": request.name, "version": genome.version, "source": "import", "fitness": None}
        write_json(folder / "genome.json", genome.to_dict())
        write_json(folder / "metadata.json", item)
        return item

    def delete(self, kind: str, key: str) -> dict:
        with self.lock:
            self._reap()
            if (kind, key) in self.processes:
                raise Conflict("Stop this research job before deleting it")
            folder = self.folder(kind, key)
            if not folder.is_dir():
                raise KeyError(key)
            trash = folder.with_name(f".deleted-{uuid4().hex}")
            folder.rename(trash)
            shutil.rmtree(trash)
            return {"deleted": key}

    def record_export(self, kind: str, key: str, format_: str) -> None:
        with self.lock:
            folder = self.folder(kind, key)
            if not folder.is_dir():
                return
            metadata = folder / "exports.json"
            formats = read_json(metadata) if metadata.is_file() else {}
            count = formats.get(format_, {}).get("count", 0)
            formats[format_] = {"count": count + 1, "last_exported": datetime.now(timezone.utc).isoformat()}
            write_json(metadata, formats)

    def champions(self) -> list[dict]:
        result = []
        if self.reference.is_file():
            result.append({"id": "milestone-2", "name": "Milestone 2 champion", "version": 1,
                           "source": "archive", "fitness": None})
        result.extend(read_json(file) for file in sorted((self.root / "champions").glob("*/metadata.json")))
        for row in self.listing("lab"):
            state = self.state("lab", row["id"])
            if state.get("best") and (self.folder("lab", row["id"]) / "champion.json").is_file():
                result.append({"id": row["id"], "name": row["name"], "version": state["best"]["genome"]["version"],
                               "source": "training", "fitness": state["best"]["fitness"]})
        return result

    def evaluations(self, key: str) -> list[dict]:
        self.genome(key)
        entries = []
        if key != "milestone-2":
            target = self.folder("lab", key) / "results.json"
            if target.is_file():
                result = read_json(target)
                entries.append({"name": "Training run held-out test", "id": key, "kind": "lab",
                                "metrics": result["summary"][-1]["metrics"]})
        elif (self.reference.parent / "results.json").is_file():
            source = read_json(self.reference.parent / "results.json")["evaluation"]["evolved"]
            entries.append({"name": "Milestone 2 held-out test", "id": key, "kind": "archive",
                            "metrics": {"fitness": {"mean": source["mean_fitness"], "n": len(source["episodes"])}}})
        for state in self.listing("experiments"):
            file = self.folder("experiments", state["id"]) / "results.json"
            if not file.is_file():
                continue
            result = read_json(file)
            for arm, stats in zip(result["settings"]["arms"], result["summary"]):
                if arm["champion"] == key:
                    entries.append({"id": state["id"], "kind": "experiments", "name": f"{state['name']} · {arm['label']}",
                                    "metrics": stats["metrics"]})
        return entries

    def evaluate_champion(self, key: str) -> dict:
        genome = self.genome(key)
        arena = {"layout": "legacy", "predators": 0} if genome.version == 1 else {}
        return self.start("experiments", ExperimentSettings.model_validate({
            "name": f"Held-out assessment · {key}", "ticks": 320, "seeds": list(HOLDOUT),
            "arms": [{"label": label, "policy": kind, "arena": arena,
                      **({"champion": key} if kind == "evolved" else {})}
                     for label, kind in (("Random", "random"), ("Rule-based", "rule"), ("Champion", "evolved"))],
        }))

    def result(self, kind: str, key: str) -> dict:
        result = read_json(self.folder(kind, key) / "results.json")
        for values, arm in zip(result["summary"], result["arms"]):
            if "adaptation" not in values["metrics"]:
                values["metrics"]["adaptation"] = describe([row["components"]["adaptation"] for row in arm["rows"]])
        return result

    def export_csv(self, kind: str, key: str) -> str:
        data = self.result(kind, key)
        output = StringIO()
        columns = ["arm", "seed", "ticks", "age_ticks", "survived", "fitness", "food", "acquired", "energy_spent",
                   "efficiency", "population", "species", "offspring", "kills", "attack_attempts", "attack_hits", "emissions"]
        components = list(data["settings"]["fitness"])
        writer = csv.DictWriter(output, fieldnames=[*columns, *(f"component_{name}" for name in components)])
        writer.writeheader()
        for arm in data["arms"]:
            label = arm["label"]
            if label.lstrip().startswith(("=", "+", "-", "@")):
                label = "'" + label
            for row in arm["rows"]:
                writer.writerow({
                    "arm": label, **{key: row[key] for key in columns[1:]},
                    **{f"component_{name}": row["components"][name] for name in components},
                })
        return output.getvalue()

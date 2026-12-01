import json
from multiprocessing import get_context
from multiprocessing import TimeoutError as WorkerTimeout
from pathlib import Path
from statistics import mean, median
from time import monotonic
import traceback

import neat

from ..evolution.genome import Genome
from ..schemas.research import Arena, ExperimentSettings, LabSettings, Weights
from . import run_checkpoint
from .checkpoints import save_genome, write_json
from .statistics import summarize
from .trainer import load_config
from .trials import fitness_seeds, trial


HOLDOUT = (2010127, 2010241, 2010323, 2010367, 2010521, 2010623)
_control = None


class Cancelled(Exception):
    pass


def await_controls(paused, stop) -> None:
    while paused.is_set() and not stop.wait(0.08):
        pass
    if stop.is_set():
        raise Cancelled()


def init_evaluator(paused, stopped) -> None:
    global _control
    _control = (paused, stopped)


def evaluate(task: tuple) -> list[dict]:
    seeds, ticks, arena, fitness, kind, genome, trace = task
    return [trial(seed, ticks, arena, fitness, kind, genome, trace=trace,
                  checkpoint=lambda: await_controls(*_control)) for seed in seeds]


def ordered_results(pool, tasks, pulse, controls):
    iterator = pool.imap(evaluate, tasks, chunksize=1)
    count = 0
    while count < len(tasks):
        await_controls(*controls)
        try:
            rows = iterator.next(timeout=0.2)
        except WorkerTimeout:
            pulse(count, len(tasks))
            continue
        count += 1
        pulse(count, len(tasks))
        yield rows


def configure(settings: LabSettings):
    config = load_config(settings.population, settings.genome_version == 2)
    genome = config.genome_config
    genome.weight_mutate_rate = settings.weight_mutation
    genome.weight_replace_rate *= settings.weight_mutation / 0.7
    genome.node_add_prob = settings.node_mutation
    genome.conn_add_prob = settings.connection_mutation
    genome.trait_mutation_rate = settings.trait_mutation
    genome.crossover_rate = settings.crossover
    config.species_set_config.compatibility_threshold = settings.compatibility
    config.reproduction_config.elitism = settings.elite
    config.reproduction_config.min_species_size = 1
    return config


class Progress:
    def __init__(self, directory: Path, existing: dict):
        self.dir = directory
        self.state = existing
        self.started = monotonic()
        self.prior = existing.get("elapsed", 0)
        self.saved = 0.0

    def publish(self, *, force: bool = True, **values):
        self.state.update(values)
        now = monotonic()
        if force or now - self.saved >= 0.24:
            self.saved = now
            self.state["elapsed"] = self.prior + now - self.started
            self.state["revision"] = self.state.get("revision", 0) + 1
            write_json(self.dir / "state.json", self.state)


def run_lab(settings: LabSettings, progress: Progress, pool, controls):
    root = progress.dir
    config = configure(settings)
    checkpoint = root / "checkpoint.json"
    if checkpoint.exists():
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        population = run_checkpoint.decode(config, saved["population"])
        progress.state.update(saved["progress"])
    else:
        population = neat.Population(config, seed=settings.seed)
    history = progress.state.setdefault("history", [])
    seeds = fitness_seeds(settings.seed, settings.training_seeds)

    def save(generation: int):
        document = {
            "population": run_checkpoint.encode(population),
            "progress": {key: progress.state.get(key) for key in (
                "history", "best", "initial", "last_improvement", "episodes", "termination",
            ) if key in progress.state},
        }
        write_json(checkpoint, document)
        if generation and generation % settings.checkpoint_interval == 0:
            write_json(root / "checkpoints" / f"generation-{generation:03}.json", document)

    if not checkpoint.exists():
        save(0)

    def run_generation(candidates, _config):
        generation = population.generation + 1
        # Portable descriptions are sent to workers in stable NEAT population order.
        inputs = [(seeds, settings.ticks, settings.arena, settings.fitness, "evolved", candidate.portable(), False)
                  for _, candidate in candidates]
        started = monotonic()
        previous = progress.state.get("episodes", 0)
        progress.publish(status="running", phase="training", generation=generation, completed=0, total=len(inputs))

        def pulse(done, total):
            progress.publish(force=False, completed=done, total=total,
                             throughput=done * len(seeds) / max(0.001, monotonic() - started))

        individual = []
        for (key, candidate), result in zip(candidates, ordered_results(pool, inputs, pulse, controls)):
            candidate.fitness = mean(episode["fitness"] for episode in result)
            individual.append({
                "id": key, "fitness": candidate.fitness,
                "components": {component: mean(episode["components"][component] for episode in result)
                               for component in settings.fitness.model_dump()},
                "episodes": result,
            })
        best = max((candidate for _, candidate in candidates), key=lambda candidate: candidate.fitness)
        fitness = [item["fitness"] for item in individual]
        episodes = [episode for item in individual for episode in item["episodes"]]
        row = {
            "generation": generation, "best": best.fitness, "mean": mean(fitness),
            "median": median(fitness), "distribution": fitness, "population": len(fitness),
            "species": len(population.species.species),
            "nodes": mean(len(candidate.nodes) for _, candidate in candidates),
            "connections": mean(sum(gene.enabled for gene in candidate.connections.values()) for _, candidate in candidates),
            **{metric: mean(episode[metric] for episode in episodes)
               for metric in ("survived", "food", "offspring", "kills", "emissions")},
        }
        prior = progress.state.get("best")
        is_improving = not prior or best.fitness > prior["fitness"]
        if generation == 1 or is_improving:
            genome = best.portable()
            traced = next(ordered_results(
                pool, [([seeds[0]], settings.ticks, settings.arena, settings.fitness, "evolved", genome, True)],
                lambda *_: None, controls,
            ))[0]
            entry = {"id": best.key, "generation": generation, "fitness": best.fitness,
                     "genome": genome.to_dict(), "activations": traced["activations"],
                     "components": next(item["components"] for item in individual if item["id"] == best.key)}
            if generation == 1:
                progress.state["initial"] = entry
                save_genome(root / "initial-champion.json", genome)
            if is_improving:
                progress.state["best"] = entry
                progress.state["last_improvement"] = generation
                save_genome(root / "champion.json", genome)
        write_json(root / "generations" / f"{generation:03}.json", {"metrics": row, "individuals": individual})
        history.append(row)
        progress.state["episodes"] = previous + len(episodes)

    while population.generation < settings.generations and not progress.state.get("termination"):
        await_controls(*controls)
        config.reproduction_config.elitism = min(
            settings.elite, settings.population // max(1, len(population.species.species))
        )
        population.run(run_generation, n=1)
        if settings.target is not None and progress.state["best"]["fitness"] >= settings.target:
            progress.state["termination"] = "fitness target"
        elif settings.patience and population.generation - progress.state["last_improvement"] >= settings.patience:
            progress.state["termination"] = "fitness plateau"
        elif population.generation == settings.generations:
            progress.state["termination"] = "generation limit"
        save(population.generation)
        progress.publish(generation=population.generation, completed=len(population.population))

    best = Genome.from_dict(progress.state["best"]["genome"])
    training_seconds = progress.state.get("training_seconds") or progress.prior + monotonic() - progress.started
    progress.publish(phase="held-out", completed=0, total=3 * len(HOLDOUT), training_seconds=training_seconds)
    arms = [{"label": label, "rows": []} for label in ("Random", "Rule-based", "Champion")]
    tasks = [([seed], settings.ticks, settings.arena, settings.fitness, kind, model, False)
             for kind, model in (("random", None), ("rule", None), ("evolved", best))
             for seed in HOLDOUT]
    for index, rows in enumerate(ordered_results(pool, tasks, lambda done, total: progress.publish(
            force=False, completed=done, total=total), controls)):
        arms[index // len(HOLDOUT)]["rows"].extend(rows)
    result = {
        "schema": 1, "settings": settings.model_dump(), "history": history, "best": progress.state["best"],
        "training_seeds": seeds, "heldout_seeds": list(HOLDOUT),
        "arms": arms, "summary": summarize(arms), "elapsed": progress.prior + monotonic() - progress.started,
        "termination": progress.state["termination"], "training_seconds": training_seconds,
    }
    write_json(root / "results.json", result)
    progress.publish(status="completed", phase="complete", completed=len(tasks), summary=result["summary"],
                     heldout_seeds=list(HOLDOUT), training_seeds=seeds)


def run_experiment(settings: ExperimentSettings, models: dict, progress: Progress, pool, controls):
    arms = [{"label": arm.label, "rows": []} for arm in settings.arms]
    tasks = [
        ([seed], settings.ticks, arm.arena, settings.fitness, arm.policy,
         Genome.from_dict(models[arm.champion]) if arm.champion else None, False)
        for arm in settings.arms for seed in settings.seeds
    ]
    progress.publish(status="running", phase="evaluation", completed=0, total=len(tasks))
    for index, rows in enumerate(ordered_results(pool, tasks, lambda done, total:
            progress.publish(force=False, completed=done, total=total), controls)):
        arms[index // len(settings.seeds)]["rows"].extend(rows)
    result = {
        "schema": 1, "settings": settings.model_dump(), "arms": arms, "summary": summarize(arms),
        "elapsed": progress.prior + monotonic() - progress.started,
    }
    write_json(progress.dir / "results.json", result)
    progress.publish(status="completed", phase="complete", completed=len(tasks), summary=result["summary"])


def entry(kind: str, path: str, paused, stopped, models: dict | None = None):
    directory = Path(path)
    progress = Progress(directory, json.loads((directory / "state.json").read_text(encoding="utf-8")))
    controls = (paused, stopped)
    try:
        settings = (LabSettings if kind == "lab" else ExperimentSettings).model_validate(progress.state["settings"])
        with get_context("spawn").Pool(settings.workers, initializer=init_evaluator, initargs=controls) as pool:
            if kind == "lab":
                run_lab(settings, progress, pool, controls)
            else:
                run_experiment(settings, models or {}, progress, pool, controls)
    except Cancelled:
        progress.publish(status="stopped", phase="stopped", completed=0)
    except Exception as error:
        (directory / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        progress.publish(status="failed", phase="failed", error=str(error) or type(error).__name__)

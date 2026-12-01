"""Seeded CPU study of advanced agents and their communication ablation."""

import argparse
from pathlib import Path
from statistics import mean
from time import sleep

from backend.app.schemas.research import Arena, Arm, ExperimentSettings, LabSettings, Weights
from backend.app.services.living import CHAMPION
from backend.app.services.research import Research
from backend.app.training.checkpoints import write_json
from backend.app.training.research_worker import HOLDOUT
from backend.app.training.statistics import describe


SEEDS = (42, 137, 251)
EXTENDED_HOLDOUT = (2026031, 2026103, 2026211, 2026277, 2026379, 2026469, 2026571, 2026663)


def wait(service, kind, key):
    while True:
        state = service.state(kind, key)
        if state["status"] == "completed":
            return service.result(kind, key)
        if state["status"] in ("failed", "interrupted", "stopped"):
            raise RuntimeError(f"{key} {state['status']}: {state.get('error')}")
        sleep(0.25)


def run_once(service, kind, settings, resume=False):
    if resume:
        for job in service.listing(kind):
            if job["name"] != settings.name:
                continue
            state = service.state(kind, job["id"])
            if type(settings).model_validate(state["settings"]) != settings:
                continue
            if state["status"] == "completed":
                return job["id"], service.result(kind, job["id"])
            if state["status"] in ("stopped", "interrupted", "failed") and state["can_restart"]:
                service.control(kind, job["id"], "resume")
                return job["id"], wait(service, kind, job["id"])
    job = service.start(kind, settings)
    return job["id"], wait(service, kind, job["id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("experiments/results/research"))
    parser.add_argument("--output", type=Path, default=Path("experiments/results/milestone-5-study.json"))
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--reuse-completed", action="store_true")
    parser.add_argument("--extended", action="store_true", help="Use the Milestone 6 study budget")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report path")
    service = Research(args.root.resolve(), CHAMPION)
    holdout = EXTENDED_HOLDOUT if args.extended else HOLDOUT
    arena = Arena(population=7, predators=0.2, resources=1.15, focal="predator",
                  protocol="matched_focal" if args.extended else "legacy_colony")
    milestone = "M6" if args.extended else "M5"
    weights = Weights(predation=8)
    records = []
    try:
        for seed in SEEDS:
            settings = LabSettings(
                name=f"{milestone} advanced hunter study · seed {seed}", seed=seed,
                population=24 if args.extended else 14, generations=14 if args.extended else 8,
                ticks=420 if args.extended else 220, training_seeds=3 if args.extended else 2,
                workers=args.workers, fitness=weights, arena=arena, checkpoint_interval=4,
            )
            training_id, result = run_once(service, "lab", settings, args.reuse_completed)
            # Common clone cohorts and held-out seeds in every arm. Arm effects
            # include both the removal of the signal and its energy charge.
            arms = [
                Arm(label="Random", policy="random", arena=arena),
                Arm(label="Rule-based", policy="rule", arena=arena),
                Arm(label="Champion · communication on", policy="evolved", champion=training_id, arena=arena),
                Arm(label="Champion · communication off", policy="evolved", champion=training_id,
                    arena=arena.model_copy(update={"communication": False})),
            ]
            config = ExperimentSettings(name=f"{milestone} communication ablation · seed {seed}", seeds=list(holdout),
                                        ticks=settings.ticks, workers=args.workers, fitness=weights, arms=arms)
            experiment_id, comparison = run_once(service, "experiments", config, args.reuse_completed)
            records.append({
                "training_seed": seed, "training_id": training_id, "experiment_id": experiment_id,
                "training_seeds": result["training_seeds"], "training_elapsed": result["elapsed"],
                "pure_training_seconds": result.get("training_seconds"),
                "settings": result["settings"], "history": result["history"],
                "heldout_seeds": list(holdout), "comparison": comparison["summary"],
                "rows": comparison["arms"],
            })
            print(f"Seed {seed}: {result['history'][0]['best']:.3f} to {result['history'][-1]['best']:.3f}"
                  f" in {result['elapsed']:.2f}s, run {training_id}, experiment {experiment_id}", flush=True)
        means_by_seed = []
        for index, seed in enumerate(holdout):
            deltas = [record["rows"][2]["rows"][index]["fitness"] - record["rows"][3]["rows"][index]["fitness"]
                      for record in records]
            means_by_seed.append({"seed": seed, "mean_fitness_delta": mean(deltas)})
        report = {
            "runs": records, "ablation_paired_heldout_seed_means": means_by_seed,
            "ablation_delta": describe([item["mean_fitness_delta"] for item in means_by_seed]),
            "uncertainty_note": "Paired seed bootstrap conditional on these three trained champions.",
        }
        write_json(args.output, report)
        print(f"Ablation delta: {report['ablation_delta']} - {args.output}", flush=True)
    finally:
        service.close()


if __name__ == "__main__":
    main()

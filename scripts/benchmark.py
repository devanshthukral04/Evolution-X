import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter

from backend.app.config import WorldConfig
from backend.app.evolution.genome import Traits
from backend.app.simulation.physics import Circle
from backend.app.simulation.world import World
from backend.app.training.checkpoints import load_genome, write_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark matched headless baseline and neural worlds.")
    parser.add_argument("--genome", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    champion = replace(load_genome(args.genome), traits=Traits())
    obstacles = (Circle(160, 105, 18), Circle(337, 211, 28))
    ticks = 300
    rows = []
    for population in (100, 300):
        config = WorldConfig(initial_creatures=population, start_energy=34, reproduction=False)
        timings = {"random": [], "neural": []}
        for repeat in range(3):
            # Alternate order to avoid consistently timing one policy on a colder engine.
            policies = ("random", "neural") if repeat % 2 == 0 else ("neural", "random")
            for policy in policies:
                world = World(
                    config, obstacles=obstacles,
                    founder_genome=champion if policy == "neural" else None,
                )
                start = perf_counter()
                world.step(ticks)
                timings[policy].append(perf_counter() - start)
                if world.metrics()["population"] != population:
                    raise RuntimeError("a benchmark world did not retain its starting population")
        for policy, seconds in timings.items():
            rows.append({
                "population": population,
                "policy": policy,
                "seconds": seconds,
                "median_ticks_per_second": ticks / median(seconds),
            })
    report = {
        "seed": 42,
        "ticks_per_repeat": ticks,
        "genome_file": str(args.genome),
        "neural_traits": "neutral",
        "neural_nodes": len(champion.nodes),
        "neural_enabled_connections": sum(gene.enabled for gene in champion.connections),
        "results": rows,
    }
    if args.output is not None:
        write_json(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

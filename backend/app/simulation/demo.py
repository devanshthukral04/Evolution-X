import argparse
import hashlib
import json
from pathlib import Path

from ..config import WorldConfig
from ..training.checkpoints import load_genome
from .physics import Circle
from .world import World


def main() -> None:
    defaults = WorldConfig()
    parser = argparse.ArgumentParser(description="Run the EvolutionX random-action baseline.")
    parser.add_argument("--seed", type=int, default=defaults.seed)
    parser.add_argument("--ticks", type=int, default=600)
    parser.add_argument("--report-every", type=int, default=120)
    parser.add_argument("--creatures", type=int, default=defaults.initial_creatures)
    parser.add_argument("--food", type=int, default=defaults.initial_food)
    parser.add_argument("--policy", choices=("random", "neural"), default="random")
    parser.add_argument("--genome", type=Path, help="Start with copies of a trained genome.")
    parser.add_argument("--ecosystem", action="store_true", help="Enable biome and social mechanics.")
    parser.add_argument("--predators", type=float, default=0, help="Starting predator fraction, from 0 to 0.5.")
    args = parser.parse_args()
    if args.ticks < 0 or args.report_every < 1:
        parser.error("--ticks must be nonnegative and --report-every must be positive")
    try:
        config = WorldConfig(seed=args.seed, initial_creatures=args.creatures, initial_food=args.food)
        genome = load_genome(args.genome) if args.genome is not None else None
        ecosystem = args.ecosystem or (genome is not None and genome.version == 2)
        neural = args.policy == "neural" or genome is not None or ecosystem
        world = World(
            config, obstacles=(Circle(160, 105, 18), Circle(337, 211, 28)),
            neural=neural, founder_genome=genome,
            ecosystem=ecosystem, predator_fraction=args.predators,
        )
    except (ValueError, OSError) as error:
        parser.error(str(error))

    while True:
        state = json.dumps(world.snapshot(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        record = {
            "seed": config.seed,
            "policy": "neural network" if neural else "random-action baseline",
            **world.metrics(),
            "state_sha256": hashlib.sha256(state.encode("utf-8")).hexdigest(),
        }
        print(json.dumps(record, allow_nan=False), flush=True)
        remaining = args.ticks - world.tick
        if remaining == 0:
            return
        world.step(min(args.report_every, remaining))


if __name__ == "__main__":
    main()

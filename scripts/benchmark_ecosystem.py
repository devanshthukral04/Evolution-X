"""Time the advanced simulation without browser or snapshot serialization."""

import argparse
from pathlib import Path
from statistics import median
from time import perf_counter

from backend.app.schemas.living import WorldRequest
from backend.app.services.library import Library
from backend.app.services.living import LivingWorld
from backend.app.training.checkpoints import write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runtime = LivingWorld(Library(None))
    rows = []
    ticks = 300
    try:
        for population in (100, 300):
            samples = []
            for _ in range(3):
                runtime.initialize(WorldRequest(population=population, predators=0, food=360,
                                                metabolism=0.22, playing=False))
                start = perf_counter()
                runtime.world.step(ticks)
                samples.append(ticks / (perf_counter() - start))
                if runtime.world.metrics()["population"] != population:
                    raise RuntimeError("A benchmark organism died before the measurement ended")
            row = {"population": population, "ticks": ticks, "samples": samples, "median_ticks_per_second": median(samples)}
            rows.append(row)
            print(row, flush=True)
    finally:
        runtime.worker.shutdown()
        runtime.library.close()
    write_json(args.output, {"scope": "advanced Python world with neural inference", "rows": rows})


if __name__ == "__main__":
    main()

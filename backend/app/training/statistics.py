from random import Random
from statistics import mean, median, stdev


METRICS = ("fitness", "survived", "food", "efficiency", "population", "species", "adaptation",
           "offspring", "kills", "attack_attempts", "attack_hits", "emissions")


def describe(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "median": None, "sd": None, "ci95": None}
    n = len(values)
    interval = None
    if n > 1:
        rng = Random(97151)
        samples = sorted(mean(rng.choices(values, k=n)) for _ in range(1000))
        interval = [samples[25], samples[974]]
    return {"n": n, "mean": mean(values), "median": median(values),
            "sd": stdev(values) if n > 1 else None, "ci95": interval}


def summarize(arms: list[dict]) -> list[dict]:
    reference = {row["seed"]: row["fitness"] for row in arms[0]["rows"]}
    return [
        {
            "label": arm["label"],
            "metrics": {
                metric: describe([value for row in arm["rows"]
                                  if (value := row.get(metric, row["components"].get(metric))) is not None])
                for metric in METRICS
            },
            "paired_fitness_delta": describe([
                row["fitness"] - reference[row["seed"]] for row in arm["rows"] if row["seed"] in reference
            ]),
        }
        for arm in arms
    ]

"""Replay controlled alternatives from identical durable simulation state."""

from .snapshot import dump, restore


def compare(source, setup):
    reference = dump(source)
    alternative = restore(reference)
    region = setup.region
    if alternative.ecosystem.single_biome not in (None, region) and (
        setup.temperature is not None or setup.nutrients is not None
    ):
        raise ValueError("Select the only biome in this single-biome world")
    biome = next((item for item in alternative.ecosystem.snapshot()["regions"] if item["id"] == region), None)
    if biome and (setup.temperature is not None or setup.nutrients is not None):
        alternative.ecosystem.tune(region,
            biome["base_temperature"] if setup.temperature is None else setup.temperature,
            biome["base_nutrients"] if setup.nutrients is None else setup.nutrients)
    if setup.mutation is not None:
        alternative.set_mutation_rate(setup.mutation)
    if setup.predator_fraction is not None:
        population = sorted(alternative._creatures.values(), key=lambda c: (not c.predator, c.id))
        target = round(len(population) * setup.predator_fraction)
        for index, creature in enumerate(population):
            predator = index < target
            if creature.predator != predator:
                if creature.species:
                    alternative.species.leave(creature.species, alternative.tick)
                creature.predator = predator
                creature.origin = "comparison intervention"
                if creature.genome:
                    creature.species = alternative.species.join(creature.genome, predator, alternative.tick)

    def recording(world):
        frames, prior = [], 0
        for tick in (*range(0, setup.ticks, 10), setup.ticks):
            if tick > prior:
                world.step(tick - prior)
            prior = tick
            data = world.render_state()
            frames.append({
                "metrics": data["metrics"], "creatures": data["creatures"], "food": data["food"],
                "regions": data["ecosystem"]["regions"], "species": len(data["species"]["active"]),
            })
        return frames

    return {
        "seed": source.config.seed, "initial_tick": source.tick, "settings": setup.model_dump(),
        "width": source.config.width, "height": source.config.height,
        "reference": recording(source), "alternative": recording(alternative),
    }

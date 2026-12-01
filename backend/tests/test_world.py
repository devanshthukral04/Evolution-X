from dataclasses import replace
from math import hypot, pi

import pytest

from backend.app.config import WorldConfig
from backend.app.simulation.creature import Action, Observation
from backend.app.simulation.physics import Circle
from backend.app.simulation.world import World
from backend.app.training.baselines import RandomActionBaseline


EMPTY = WorldConfig(initial_creatures=0, initial_food=0, food_per_second=0)
IDLE = Action(0, 0, False)


def test_seeded_snapshot_replay_and_step_batching():
    config = WorldConfig(seed=17, initial_creatures=12, initial_food=70)
    obstacles = (Circle(160, 105, 18),)
    first = World(config, obstacles=obstacles)
    second = World(config, obstacles=obstacles)
    other_seed = World(replace(config, seed=18), obstacles=obstacles)
    initial = first.snapshot()["creatures"]
    assert initial != other_seed.snapshot()["creatures"]
    first.step(240)
    for _ in range(240):
        second.step()
    assert first.snapshot() == second.snapshot()
    assert first.snapshot()["creatures"] != initial


def test_random_baseline_is_seeded_and_independent_of_observations():
    first = RandomActionBaseline(37)
    second = RandomActionBaseline(37)
    dark = Observation(0, 0, 0, 0, 0, 0, 1)
    bright = Observation(1, 1, 1, 1, 1, 1, 0)
    actions = [first(1, dark) for _ in range(16)]
    assert actions == [second(7, bright) for _ in range(16)]
    assert len(set(actions)) > 1


def test_movement_rotation_drag_and_fixed_dt():
    config = replace(EMPTY, tick_hz=2, acceleration=12, drag=2, turn_speed=pi)
    actions = iter([Action(1, 1, False), IDLE])
    world = World(config, policy=lambda _, __: next(actions))
    world.spawn_creature(10, 10)
    world.step()
    state = world.snapshot()["creatures"][0]
    assert (state["x"], state["y"], state["heading"], state["speed"]) == pytest.approx(
        (10, 11.5, pi / 2, 3)
    )
    world.step()
    state = world.snapshot()["creatures"][0]
    assert (state["x"], state["y"], state["speed"]) == pytest.approx((10, 12.25, 1.5))
    assert world.metrics()["simulation_seconds"] == 1


@pytest.mark.parametrize("collider", ["obstacle", "creature"])
def test_swept_movement_stops_before_crossing_a_solid_collider(collider):
    config = replace(EMPTY, tick_hz=1, acceleration=100, max_speed=100, drag=0)
    circles = (Circle(30, 20, 2),) if collider == "obstacle" else ()
    world = World(
        config, obstacles=circles, policy=lambda creature_id, _: Action(1, 0, False)
        if creature_id == 1 else IDLE,
    )
    world.spawn_creature(10, 20)
    if collider == "creature":
        world.spawn_creature(30, 20)
    world.step(2)
    state = world.snapshot()["creatures"][0]
    assert state["x"] <= 26
    assert state["x"] == pytest.approx(26)
    assert state["y"] == 20
    assert state["speed"] == 0


def test_wall_blocks_penetration_but_creature_can_turn_away():
    config = replace(EMPTY, tick_hz=1, acceleration=100, max_speed=100, drag=0)
    actions = iter([Action(1, 0, False), Action(1, 1, False)])
    world = World(config, policy=lambda _, __: next(actions))
    world.spawn_creature(config.width - config.body_radius, 20)
    world.step()
    assert world.snapshot()["creatures"][0]["x"] == config.width - config.body_radius
    world.step()
    assert world.snapshot()["creatures"][0]["x"] == config.width - config.body_radius - 100


def test_food_sensor_uses_heading_and_distance_and_bounds_internal_state():
    observations = []

    def policy(_: int, observation: Observation) -> Action:
        observations.append(observation)
        return IDLE

    config = replace(EMPTY, sensor_range=10, start_energy=15, energy_capacity=30)
    world = World(config, policy=policy)
    world.spawn_creature(40, 40, heading=pi / 2)
    for position in ((40, 42), (40, 47), (38, 40), (44, 40), (40, 34), (51, 40)):
        world.spawn_food(*position)
    world.step()
    sample = observations[0]
    assert (sample.food_forward, sample.food_left, sample.food_right, sample.food_rear) == (
        pytest.approx((0.8, 0.8, 0.6, 0.4))
    )
    assert (sample.energy, sample.health, sample.hunger) == (0.5, 1, 0.5)


def test_food_contention_and_energy_ledger():
    config = replace(
        EMPTY, tick_hz=1, metabolism=2, thrust_cost=2, max_speed=0,
        energy_capacity=12, start_energy=10, food_energy=9,
    )
    observations = []

    def policy(creature_id: int, observation: Observation) -> Action:
        observations.append(observation.food_forward)
        return Action(0.5 if creature_id == 1 else 0, 0, True)

    world = World(config, policy=policy)
    world.spawn_creature(20, 20)
    world.spawn_creature(24, 20, heading=pi)
    world.spawn_food(22, 20)
    world.step()
    metrics = world.metrics()
    assert metrics["food_consumed"] == 1
    assert metrics["food"] == 0
    assert observations[0] == observations[1] > 0
    creatures = world.snapshot()["creatures"]
    meals = [item["food_eaten"] for item in creatures]
    assert sorted(meals) == [0, 1]
    assert [item["energy"] for item in creatures] == [7 + 2 * meals[0], 8 + 2 * meals[1]]
    assert metrics["energy"] == {
        "introduced": 20, "gained": 2, "spent": 5, "discarded_from_food": 7,
        "removed_on_death": 0, "living": 17,
    }


def test_food_requires_feed_and_uses_lowest_id_at_equal_distance():
    actions = iter([IDLE, Action(0, 0, True)])
    world = World(EMPTY, policy=lambda _, __: next(actions))
    world.spawn_creature(20, 20)
    first = world.spawn_food(18, 20)
    second = world.spawn_food(22, 20)
    world.step()
    assert [item["id"] for item in world.snapshot()["food"]] == [first, second]
    world.step()
    assert [item["id"] for item in world.snapshot()["food"]] == [second]


def test_food_regenerates_on_schedule_with_cap():
    world = World(replace(EMPTY, tick_hz=3, food_per_second=2, food_limit=3))
    world.step()
    assert world.metrics()["food"] == 0
    world.step()
    assert world.metrics()["food"] == 1
    world.step()
    assert world.metrics()["food"] == 2
    world.step(100)
    assert world.metrics()["food"] == 3
    with pytest.raises(ValueError, match="food limit"):
        world.spawn_food(20, 20)


def test_initial_placement_avoids_obstacles_and_creature_overlap():
    obstacle = Circle(80, 80, 36)
    config = WorldConfig(width=160, height=160, initial_creatures=40)
    world = World(config, obstacles=(obstacle,))
    snapshot = world.snapshot()
    assert len(snapshot["creatures"]) == 40
    assert len(snapshot["food"]) == 200
    for item in snapshot["food"]:
        assert hypot(item["x"] - obstacle.x, item["y"] - obstacle.y) >= (
            obstacle.radius + config.food_radius
        )
    for index, creature in enumerate(snapshot["creatures"]):
        assert hypot(creature["x"] - obstacle.x, creature["y"] - obstacle.y) >= (
            obstacle.radius + config.body_radius
        )
        for other in snapshot["creatures"][index + 1:]:
            assert hypot(other["x"] - creature["x"], other["y"] - creature["y"]) >= (
                2 * config.body_radius
            )


def test_starvation_damage_tracks_unmet_demand_and_extinction_stays_empty():
    config = replace(EMPTY, tick_hz=2, start_energy=0.25, starvation_damage=1)
    world = World(config, policy=lambda _, __: IDLE)
    world.spawn_creature(20, 20)
    world.step()
    state = world.snapshot()["creatures"][0]
    assert (state["energy"], state["health"], state["age_ticks"]) == (0, 0.75, 1)
    world.step(2)
    assert world.metrics()["deaths"] == {"starvation": 1, "old_age": 0}
    assert world.metrics()["energy"]["spent"] == 0.25
    world.step(100)
    assert world.metrics()["population"] == 0
    assert world.metrics()["mean_energy"] is None


def test_old_age_accounts_for_remaining_energy_and_does_not_reuse_ids():
    config = replace(EMPTY, tick_hz=1, max_age_ticks=2, population_limit=1)
    world = World(config, policy=lambda _, __: IDLE)
    first = world.spawn_creature(20, 20)
    with pytest.raises(ValueError, match="population limit"):
        world.spawn_creature(40, 20)
    world.step(2)
    assert world.metrics()["deaths"] == {"starvation": 0, "old_age": 1}
    energy = world.metrics()["energy"]
    assert energy["introduced"] == energy["spent"] + energy["removed_on_death"]
    assert world.spawn_creature(20, 20) > first


@pytest.mark.parametrize(
    "settings",
    [
        {"tick_hz": 0}, {"initial_creatures": 301}, {"initial_food": True},
        {"start_energy": 46}, {"width": float("nan")}, {"height": 3},
    ],
)
def test_invalid_configuration_is_rejected(settings):
    with pytest.raises(ValueError):
        replace(EMPTY, **settings)


def test_invalid_actions_and_spawns_are_rejected():
    world = World(EMPTY, obstacles=(Circle(20, 20, 4),))
    with pytest.raises(ValueError, match="thrust"):
        Action(float("nan"), 0, True)
    with pytest.raises(ValueError, match="feed"):
        Action(0, 0, 1)
    with pytest.raises(ValueError, match="nonnegative"):
        world.step(-1)
    with pytest.raises(ValueError, match="boundary"):
        world.spawn_creature(0, 0)
    with pytest.raises(ValueError, match="overlap"):
        world.spawn_food(20, 21)

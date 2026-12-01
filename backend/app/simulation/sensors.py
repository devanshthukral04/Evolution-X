from math import cos, hypot, sin

from .creature import Creature, Observation
from .resources import FoodField


def observe(creature: Creature, foods: FoodField) -> Observation:
    forward = left = right = rear = 0.0
    heading_x, heading_y = cos(creature.heading), sin(creature.heading)
    sensor_range = creature.body.sensor_range
    for food in foods.nearby(creature.x, creature.y, sensor_range):
        dx, dy = food.x - creature.x, food.y - creature.y
        signal = max(0.0, 1 - hypot(dx, dy) / sensor_range)
        longitudinal = dx * heading_x + dy * heading_y
        lateral = -dx * heading_y + dy * heading_x
        if abs(longitudinal) >= abs(lateral):
            if longitudinal >= 0:
                forward = max(forward, signal)
            else:
                rear = max(rear, signal)
        elif lateral > 0:
            left = max(left, signal)
        else:
            right = max(right, signal)
    energy = min(1.0, creature.energy / creature.body.capacity)
    return Observation(forward, left, right, rear, energy, creature.health, 1 - energy)

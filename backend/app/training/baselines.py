from random import Random

from ..simulation.creature import Action, Observation


class RandomActionBaseline:
    """Draw independent actions without using sensory inputs."""

    def __init__(self, seed: int) -> None:
        self._rng = Random(seed)

    def __call__(self, creature_id: int, observation: Observation) -> Action:
        return Action(self._rng.random(), self._rng.uniform(-1, 1), bool(self._rng.getrandbits(1)))


class RuleBasedForager:
    """Explicit heuristic baseline that steers toward the strongest food cue."""

    def __call__(self, creature_id: int, observation: Observation) -> Action:
        cues = (observation.food_forward, observation.food_left, observation.food_right,
                observation.food_rear)
        direction = max(range(len(cues)), key=cues.__getitem__)
        if cues[direction] == 0:
            return Action(0.7, 0.25, True)
        turn = (0.0, 1.0, -1.0, 1.0)[direction]
        return Action(0.85 if direction == 0 else 0.25, turn, True)

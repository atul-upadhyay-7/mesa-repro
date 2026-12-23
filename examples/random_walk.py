"""A small model with its own scenario, to show the tool on ordinary code."""

from mesa import Agent, Model
from mesa.experimental.data_collection import DataRecorder, RecordingPolicy
from mesa.experimental.scenarios import Scenario


class WalkScenario(Scenario):
    """Parameters for the random walk."""

    walkers: int = 20
    steps_per_turn: int = 3


class Walker(Agent):
    """A walker on a line."""

    def __init__(self, model):
        super().__init__(model)
        self.x = 0

    def step(self):
        self.x += int(self.model.rng.integers(-1, 2))


class WalkModel(Model):
    """Walkers drift, and the model records how far they are from zero."""

    def __init__(self, scenario: WalkScenario = WalkScenario):
        super().__init__(scenario=scenario)
        Walker.create_agents(self, scenario.walkers)
        self.spread = 0
        self.data_registry.track_model(self, "spread", fields=["spread"])
        self.recorder = DataRecorder(self, {"spread": RecordingPolicy(interval=1)})

    def step(self):
        for _ in range(self.scenario.steps_per_turn):
            self.agents.do("step")
        self.spread = sum(abs(agent.x) for agent in self.agents)

"""Factory that wires every agent to one message bus."""
from __future__ import annotations

from typing import List

from agents.base_agent import BaseAgent
from agents.coordinator_agent import CoordinatorAgent
from agents.enemy_agent import EnemyPlacementAgent
from agents.generator_agent import EnvironmentGeneratorAgent
from agents.optimizer_agent import OptimizerAgent
from agents.puzzle_agent import PuzzleAgent
from agents.tester_agent import TesterAgent
from communication.message_bus import MessageBus


class AgentSystem:
    """The complete multi-agent system (bus + six agents)."""

    def __init__(self) -> None:
        self.bus = MessageBus()
        self.generator = EnvironmentGeneratorAgent(self.bus)
        self.enemy = EnemyPlacementAgent(self.bus)
        self.puzzle = PuzzleAgent(self.bus)
        self.tester = TesterAgent(self.bus)
        self.optimizer = OptimizerAgent(self.bus)
        self.coordinator = CoordinatorAgent(self.bus)

    @property
    def agents(self) -> List[BaseAgent]:
        return [self.coordinator, self.generator, self.enemy, self.puzzle, self.tester, self.optimizer]

    def reset(self) -> None:
        """Clear message log and per-agent state before a new run."""
        self.bus.clear_log()
        for a in self.agents:
            a.reset()

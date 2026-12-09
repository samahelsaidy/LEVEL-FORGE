"""Environment Generator Agent: procedural terrain (rooms, corridors, caves, obstacles)."""
from __future__ import annotations

import random

from agents.base_agent import AgentStatus, BaseAgent
from agents.names import GENERATOR
from communication.message import Message, MessageType
from communication.message_bus import MessageBus
from game.level import LevelSettings
from generation.map_generator import MapGenerator


class EnvironmentGeneratorAgent(BaseAgent):
    """Creates the initial map and guarantees a structurally valid layout (connected, start/exit far apart)."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(GENERATOR, "Generates the initial map layout (rooms, corridors, obstacles) with "
                                    "procedural content generation.", bus)
        self.on(MessageType.GENERATE_REQUEST, self._on_generate)

    def _on_generate(self, msg: Message) -> Message:
        settings: LevelSettings = msg.payload["settings"]
        rng = random.Random(msg.payload.get("seed", settings.seed))
        self.set_state(AgentStatus.WORKING, f"Generating {settings.width}x{settings.height} terrain")
        level = MapGenerator(rng).generate(settings)
        self.decide(f"Style '{level.meta['style']}', {level.n_floor()} floor cells, "
                    f"{level.meta['attempts']} attempt(s)")
        self.set_state(AgentStatus.DONE, "Terrain generated")
        return self.reply(msg, MessageType.LEVEL_READY, {"level": level, "style": level.meta["style"],
                                                         "floor_cells": level.n_floor()})

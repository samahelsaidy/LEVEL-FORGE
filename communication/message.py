"""Structured messages exchanged between agents."""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

_ids = itertools.count(1)


class MessageType(str, Enum):
    """All message kinds of the protocol (request/reply pairs plus notifications)."""

    GENERATE_REQUEST = "GENERATE_REQUEST"
    LEVEL_READY = "LEVEL_READY"
    PLACE_ENEMIES = "PLACE_ENEMIES"
    ENEMIES_PLACED = "ENEMIES_PLACED"
    PLACE_PUZZLES = "PLACE_PUZZLES"
    PUZZLES_PLACED = "PUZZLES_PLACED"
    TEST_REQUEST = "TEST_REQUEST"
    TEST_REPORT = "TEST_REPORT"
    EVALUATE_POPULATION = "EVALUATE_POPULATION"
    POPULATION_EVALUATED = "POPULATION_EVALUATED"
    OPTIMIZE_REQUEST = "OPTIMIZE_REQUEST"
    OPTIMIZED_LEVEL = "OPTIMIZED_LEVEL"
    REQUEST_CHANGE = "REQUEST_CHANGE"       # optimizer -> specialist: "fix these issues"
    CHANGE_DONE = "CHANGE_DONE"
    PROGRESS = "PROGRESS"                   # notification: GA generation finished
    DECISION = "DECISION"                   # notification: coordinator verdict
    ERROR = "ERROR"


@dataclass
class Message:
    """A typed message with a dict payload (payloads may carry Level objects)."""

    sender: str
    receiver: str
    type: MessageType
    payload: Dict[str, Any] = field(default_factory=dict)
    reply_to: Optional[int] = None
    id: int = field(default_factory=lambda: next(_ids))
    timestamp: float = field(default_factory=time.time)

    def summary(self) -> str:
        """Short human-readable description for logs (never dumps whole levels)."""
        parts = []
        for k, v in self.payload.items():
            if hasattr(v, "fingerprint"):
                parts.append(f"{k}=<Level {v.width}x{v.height}>")
            elif isinstance(v, (int, float, str, bool)) or v is None:
                parts.append(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}")
            elif isinstance(v, (list, tuple, set, dict)):
                parts.append(f"{k}=[{len(v)}]")
            else:
                parts.append(f"{k}=<{type(v).__name__}>")
        return f"#{self.id} {self.sender} -> {self.receiver}: {self.type.value}({', '.join(parts[:6])})"

"""Basic tile / entity vocabulary shared by every module of LEVEL FORGE."""
from __future__ import annotations

from enum import Enum, IntEnum
from typing import Tuple

#: A grid position expressed as ``(row, column)``.
Pos = Tuple[int, int]

#: The four movement directions (row delta, column delta).
DIRS: Tuple[Pos, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class Terrain(IntEnum):
    """Terrain stored in the level's numpy grid."""

    FLOOR = 0
    WALL = 1


class EnemyType(str, Enum):
    """Enemy behaviours supported by the game engine."""

    PATROL = "patrol"   # walks back and forth along a straight corridor segment
    CHASER = "chaser"   # hunts the player when inside its vision radius (slower than the player)
    GUARD = "guard"     # stationary, hurts a player that steps next to it


def manhattan(a: Pos, b: Pos) -> int:
    """Return the Manhattan distance between two positions."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

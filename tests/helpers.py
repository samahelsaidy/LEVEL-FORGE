"""Test helpers: build levels from ASCII art."""
from __future__ import annotations

from typing import List

import numpy as np

from game.level import EnemySpec, Level, LevelSettings
from game.tiles import EnemyType


def level_from_ascii(rows: List[str], difficulty: str = "medium") -> Level:
    """Legend: # wall, . floor, S start, X exit, ^ trap, a/b key 0/1, A/B door 0/1,
    o orb, $ coin, P patrol, C chaser, G guard."""
    h, w = len(rows), len(rows[0])
    grid = np.zeros((h, w), dtype=np.int8)
    start = exit_pos = None
    extras = []
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch == "#":
                grid[r, c] = 1
            elif ch == "S":
                start = (r, c)
            elif ch == "X":
                exit_pos = (r, c)
            elif ch != ".":
                extras.append((r, c, ch))
    settings = LevelSettings(width=max(11, w), height=max(11, h), difficulty=difficulty)
    lv = Level(grid, start, exit_pos, settings)
    for r, c, ch in extras:
        if ch == "^": lv.traps.add((r, c))
        elif ch in "ab": lv.keys[(r, c)] = "ab".index(ch)
        elif ch in "AB": lv.doors[(r, c)] = "AB".index(ch)
        elif ch == "o": lv.orbs.add((r, c))
        elif ch == "$": lv.coins.add((r, c))
        elif ch in "PCG":
            kind = {"P": EnemyType.PATROL, "C": EnemyType.CHASER, "G": EnemyType.GUARD}[ch]
            patrol = []
            if kind == EnemyType.PATROL:
                c2 = c
                while c2 < w and rows[r][c2] in ".P":
                    patrol.append((r, c2)); c2 += 1
            lv.enemies.append(EnemySpec((r, c), kind, patrol))
    return lv


OPEN_ROOM = [
    "###############",
    "#S............#",
    "#.............#",
    "#.............#",
    "#.............#",
    "#............X#",
    "###############",
]

# A wall with a gap forces a detour; useful for comparing BFS/A*/Dijkstra.
DETOUR = [
    "###########",
    "#S...#....#",
    "#....#....#",
    "#....#....#",
    "#.........#",
    "#....#...X#",
    "###########",
]

# Exit is sealed by door A; key a is outside -> solvable.
LOCKED_OK = [
    "############",
    "#S.a....A.X#",
    "############",
]

# Key for door A is behind door A -> unsolvable.
LOCKED_BAD = [
    "###########",
    "#S..A.a..X#",
    "###########",
]

# Wall completely separates start and exit.
SEALED = [
    "###########",
    "#S..#....X#",
    "###########",
]

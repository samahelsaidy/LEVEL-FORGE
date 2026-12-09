"""Helpers that turn a :class:`~game.level.Level` into a :class:`GridGraph`."""
from __future__ import annotations

from typing import Dict, Iterable, Optional, Set

from algorithms.graph import GridGraph
from game.level import Level
from game.tiles import Pos, Terrain


def level_graph(level: Level, keys: Optional[Iterable[int]] = None, open_all_doors: bool = False,
                block_traps: bool = False, blocked: Optional[Set[Pos]] = None,
                weights: Optional[Dict[Pos, float]] = None) -> GridGraph:
    """Build the walkable graph of a level.

    Args:
        keys: key ids the player holds (matching doors are passable).
        open_all_doors: treat every door as open.
        block_traps: treat trap cells as walls.
        blocked: extra cells to treat as walls (e.g. enemy threat zones).
        weights: extra cost for entering a cell (added to the base cost of 1).
    """
    held = set(keys or ())
    walk = (level.grid == Terrain.FLOOR).tolist()
    for (r, c), kid in level.doors.items():
        walk[r][c] = bool(open_all_doors or kid in held) and level.grid[r, c] == Terrain.FLOOR
    if block_traps:
        for r, c in level.traps:
            walk[r][c] = False
    if blocked:
        for r, c in blocked:
            if 0 <= r < level.height and 0 <= c < level.width:
                walk[r][c] = False
    cost = None
    if weights:
        cost = [[1.0] * level.width for _ in range(level.height)]
        for (r, c), wgt in weights.items():
            if 0 <= r < level.height and 0 <= c < level.width:
                cost[r][c] = 1.0 + wgt
    return GridGraph(level.width, level.height, walk, cost)

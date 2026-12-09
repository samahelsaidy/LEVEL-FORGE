"""Terrain utilities: carve corridors with Dijkstra and keep a level connected."""
from __future__ import annotations

from typing import Iterable, List, Set

import numpy as np

from algorithms.bfs import bfs_reachable
from algorithms.dijkstra import dijkstra
from algorithms.graph import GridGraph
from algorithms.level_graph import level_graph
from game.level import Level
from game.tiles import Pos, Terrain


def carve_path(grid: np.ndarray, a: Pos, b: Pos, wall_cost: float = 4.0) -> List[Pos]:
    """Carve the cheapest corridor between ``a`` and ``b`` (walls cost more than floor).

    The outer border is never carved. Returns the carved path.
    """
    h, w = grid.shape
    walk = [[1 <= r < h - 1 and 1 <= c < w - 1 for c in range(w)] for r in range(h)]
    for p in (a, b):
        walk[p[0]][p[1]] = True
    cost = [[wall_cost if grid[r, c] == Terrain.WALL else 1.0 for c in range(w)] for r in range(h)]
    res = dijkstra(GridGraph(w, h, walk, cost), a, b)
    for r, c in res.path:
        grid[r, c] = Terrain.FLOOR
    return res.path


def ensure_connected(level: Level, targets: Iterable[Pos]) -> int:
    """Carve corridors until every target is reachable from the start (all doors open).

    Returns the number of corridors carved. Used by the genetic operators after crossover.
    """
    carved = 0
    for t in targets:
        reach = bfs_reachable(level_graph(level, open_all_doors=True), level.start)
        if t in reach.dist:
            continue
        # carve from the reachable cell closest to the target
        src = min(reach.dist, key=lambda p: abs(p[0] - t[0]) + abs(p[1] - t[1]))
        carve_path(level.grid, src, t)
        carved += 1
    return carved


def keep_largest_region(grid: np.ndarray) -> None:
    """Fill every floor region except the largest with walls."""
    from algorithms.dfs import connected_components
    h, w = grid.shape
    walk = (grid == Terrain.FLOOR).tolist()
    g = GridGraph(w, h, walk)
    cells = [(r, c) for r in range(h) for c in range(w) if walk[r][c]]
    comps = connected_components(g, cells)
    for comp in comps[1:]:
        for r, c in comp:
            grid[r, c] = Terrain.WALL

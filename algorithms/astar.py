"""A* search with the Manhattan-distance heuristic.

Complexity: O(E log V) worst case (binary heap) but explores far fewer nodes than
Dijkstra/BFS when the heuristic is informative. The heuristic is admissible and consistent
because every step costs >= 1, hence the returned path is optimal.
"""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, Optional

from algorithms.graph import GridGraph, SearchResult, reconstruct_path
from game.tiles import Pos, manhattan


def astar(graph: GridGraph, start: Pos, goal: Pos) -> SearchResult:
    """Find the minimum-cost path from ``start`` to ``goal``."""
    t0 = time.perf_counter()
    if not graph.passable(start) or not graph.passable(goal):
        return SearchResult("A*", False, elapsed_ms=(time.perf_counter() - t0) * 1000)
    counter = itertools.count()
    open_heap = [(manhattan(start, goal), next(counter), start)]
    g: Dict[Pos, float] = {start: 0.0}
    parent: Dict[Pos, Optional[Pos]] = {start: None}
    closed = set()
    explored = 0
    while open_heap:
        _, _, cur = heapq.heappop(open_heap)
        if cur in closed:
            continue
        closed.add(cur)
        explored += 1
        if cur == goal:
            path = reconstruct_path(parent, goal)
            return SearchResult("A*", True, path, g[goal], explored, (time.perf_counter() - t0) * 1000)
        for nxt in graph.neighbors(cur):
            if nxt in closed:
                continue
            ng = g[cur] + graph.step_cost(nxt)
            if ng < g.get(nxt, float("inf")):
                g[nxt] = ng
                parent[nxt] = cur
                heapq.heappush(open_heap, (ng + manhattan(nxt, goal), next(counter), nxt))
    return SearchResult("A*", False, nodes_explored=explored, elapsed_ms=(time.perf_counter() - t0) * 1000)

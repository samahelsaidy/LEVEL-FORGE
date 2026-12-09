"""Dijkstra's algorithm: weighted shortest paths and alternative-route evaluation.

Complexity: O((V + E) log V) with a binary heap. Used to price routes with danger weights
(traps, enemy zones) and to compare alternative routes between start and exit.
"""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, List, Optional, Tuple

from algorithms.graph import GridGraph, SearchResult, reconstruct_path
from game.tiles import Pos


def dijkstra(graph: GridGraph, start: Pos, goal: Pos) -> SearchResult:
    """Minimum-cost path from ``start`` to ``goal``."""
    t0 = time.perf_counter()
    if not graph.passable(start) or not graph.passable(goal):
        return SearchResult("Dijkstra", False, elapsed_ms=(time.perf_counter() - t0) * 1000)
    counter = itertools.count()
    heap = [(0.0, next(counter), start)]
    dist: Dict[Pos, float] = {start: 0.0}
    parent: Dict[Pos, Optional[Pos]] = {start: None}
    done = set()
    explored = 0
    while heap:
        d, _, cur = heapq.heappop(heap)
        if cur in done:
            continue
        done.add(cur)
        explored += 1
        if cur == goal:
            path = reconstruct_path(parent, goal)
            return SearchResult("Dijkstra", True, path, d, explored, (time.perf_counter() - t0) * 1000)
        for nxt in graph.neighbors(cur):
            if nxt in done:
                continue
            nd = d + graph.step_cost(nxt)
            if nd < dist.get(nxt, float("inf")):
                dist[nxt] = nd
                parent[nxt] = cur
                heapq.heappush(heap, (nd, next(counter), nxt))
    return SearchResult("Dijkstra", False, nodes_explored=explored, elapsed_ms=(time.perf_counter() - t0) * 1000)


def dijkstra_all(graph: GridGraph, start: Pos) -> Tuple[Dict[Pos, float], Dict[Pos, Optional[Pos]]]:
    """Single-source shortest distances to every reachable cell."""
    counter = itertools.count()
    heap = [(0.0, next(counter), start)]
    dist: Dict[Pos, float] = {start: 0.0}
    parent: Dict[Pos, Optional[Pos]] = {start: None}
    done = set()
    while heap:
        d, _, cur = heapq.heappop(heap)
        if cur in done:
            continue
        done.add(cur)
        for nxt in graph.neighbors(cur):
            nd = d + graph.step_cost(nxt)
            if nd < dist.get(nxt, float("inf")):
                dist[nxt] = nd
                parent[nxt] = cur
                heapq.heappush(heap, (nd, next(counter), nxt))
    return dist, parent


def alternative_routes(graph: GridGraph, start: Pos, goal: Pos, k: int = 3,
                       penalty: float = 8.0) -> List[SearchResult]:
    """Find up to ``k`` *different* routes with the penalty method.

    After each Dijkstra run the cells of the found route get an extra cost so the next run
    prefers different cells. Every returned route is re-priced on the original graph, and
    routes identical to an earlier one are discarded.
    """
    routes: List[SearchResult] = []
    seen = set()
    extra: Dict[Pos, float] = {}
    base_cost = graph.cost
    h, w = graph.height, graph.width
    for _ in range(k * 2):
        cost = [[(base_cost[r][c] if base_cost else 1.0) + extra.get((r, c), 0.0) for c in range(w)]
                for r in range(h)]
        tmp = GridGraph(w, h, graph.walkable, cost)
        res = dijkstra(tmp, start, goal)
        if not res.found:
            break
        key = tuple(res.path)
        for p in res.path[1:-1]:
            extra[p] = extra.get(p, 0.0) + penalty
        if key in seen:
            continue
        seen.add(key)
        res.cost = graph.path_cost(res.path)
        res.algorithm = "Dijkstra-alt"
        routes.append(res)
        if len(routes) >= k:
            break
    return routes

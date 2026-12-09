"""Breadth-First Search: reachability, connectivity validation and unweighted shortest paths.

Complexity: time O(V + E), space O(V). On a grid V = W*H and E <= 4V.
BFS is optimal for unit-cost edges but ignores cell weights.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Dict, Optional

from algorithms.graph import GridGraph, SearchResult, reconstruct_path
from game.tiles import DIRS, Pos


@dataclass
class BFSResult:
    """Distances and parents of every cell reachable from the source."""

    dist: Dict[Pos, int]
    parent: Dict[Pos, Optional[Pos]]
    nodes_explored: int

    def reached(self, pos: Pos) -> bool:
        return pos in self.dist


def bfs_reachable(graph: GridGraph, start: Pos, max_depth: Optional[int] = None) -> BFSResult:
    """Flood-fill from ``start``; returns the BFS tree (used to validate level connectivity)."""
    if not graph.passable(start):
        return BFSResult({}, {}, 0)
    h, w, walk = graph.height, graph.width, graph.walkable
    dist: Dict[Pos, int] = {start: 0}
    parent: Dict[Pos, Optional[Pos]] = {start: None}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        d = dist[cur]
        if max_depth is not None and d >= max_depth:
            continue
        r, c = cur
        for dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and walk[nr][nc]:
                nxt = (nr, nc)
                if nxt not in dist:
                    dist[nxt] = d + 1
                    parent[nxt] = cur
                    queue.append(nxt)
    return BFSResult(dist, parent, len(dist))


def bfs_shortest_path(graph: GridGraph, start: Pos, goal: Pos) -> SearchResult:
    """Shortest path in number of moves (stops as soon as the goal is dequeued)."""
    t0 = time.perf_counter()
    if not graph.passable(start) or not graph.passable(goal):
        return SearchResult("BFS", False, nodes_explored=0, elapsed_ms=(time.perf_counter() - t0) * 1000)
    h, w, walk = graph.height, graph.width, graph.walkable
    parent: Dict[Pos, Optional[Pos]] = {start: None}
    queue = deque([start])
    explored = 0
    while queue:
        cur = queue.popleft()
        explored += 1
        if cur == goal:
            path = reconstruct_path(parent, goal)
            return SearchResult("BFS", True, path, graph.path_cost(path), explored,
                                (time.perf_counter() - t0) * 1000)
        r, c = cur
        for dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and walk[nr][nc] and (nr, nc) not in parent:
                parent[(nr, nc)] = cur
                queue.append((nr, nc))
    return SearchResult("BFS", False, nodes_explored=explored, elapsed_ms=(time.perf_counter() - t0) * 1000)


def is_reachable(graph: GridGraph, start: Pos, goal: Pos) -> bool:
    """True when ``goal`` can be reached from ``start``."""
    return graph.passable(goal) and bfs_reachable(graph, start).reached(goal)

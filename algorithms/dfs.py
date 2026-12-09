"""Depth-First Search: map-structure exploration and bounded path enumeration.

* ``dfs_explore``            O(V + E) - visiting order (used to inspect map structure).
* ``connected_components``   O(V + E) - finds disconnected regions (PCG repair, validation).
* ``count_simple_paths``     exponential in the worst case, therefore bounded by a maximum
                             path length, a maximum path count and a node budget. The BFS
                             distance-to-goal map prunes branches that cannot finish in time.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable, List, Set

from algorithms.graph import GridGraph
from game.tiles import DIRS, Pos


def dfs_explore(graph: GridGraph, start: Pos) -> List[Pos]:
    """Iterative DFS; returns cells in visiting order."""
    if not graph.passable(start):
        return []
    order: List[Pos] = []
    seen: Set[Pos] = {start}
    stack: List[Pos] = [start]
    while stack:
        cur = stack.pop()
        order.append(cur)
        for nxt in graph.neighbors(cur):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return order


def connected_components(graph: GridGraph, cells: Iterable[Pos]) -> List[List[Pos]]:
    """Group ``cells`` into connected components using DFS (largest first)."""
    remaining = set(cells)
    comps: List[List[Pos]] = []
    while remaining:
        seed = next(iter(remaining))
        comp = dfs_explore(graph, seed)
        remaining.difference_update(comp)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps


def find_dead_ends(graph: GridGraph, cells: Iterable[Pos]) -> List[Pos]:
    """Cells with exactly one walkable neighbour (corridor ends / alcoves)."""
    return [p for p in cells if sum(1 for _ in graph.neighbors(p)) == 1]


@dataclass
class PathCount:
    count: int
    truncated: bool
    nodes_visited: int


def count_simple_paths(graph: GridGraph, start: Pos, goal: Pos, max_length: int,
                       max_paths: int = 200, node_budget: int = 60000) -> PathCount:
    """Count simple (non self-intersecting) start->goal paths no longer than ``max_length``.

    Uses DFS with pruning by the exact BFS distance to the goal. The result is a lower bound
    when ``truncated`` is True (budget or path cap hit).
    """
    if not (graph.passable(start) and graph.passable(goal)):
        return PathCount(0, False, 0)
    # BFS distance to goal for pruning
    dist = {goal: 0}
    queue = deque([goal])
    while queue:
        cur = queue.popleft()
        for nxt in graph.neighbors(cur):
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    if start not in dist:
        return PathCount(0, False, 0)

    count = 0
    visited_nodes = 0
    truncated = False
    on_path: Set[Pos] = {start}
    stack = [(start, iter(list(graph.neighbors(start))), 0)]
    while stack:
        cur, it, depth = stack[-1]
        advanced = False
        for nxt in it:
            visited_nodes += 1
            if visited_nodes > node_budget:
                truncated = True
                stack.clear()
                break
            if nxt in on_path or nxt not in dist:
                continue
            if depth + 1 + dist[nxt] > max_length:
                continue
            if nxt == goal:
                count += 1
                if count >= max_paths:
                    truncated = True
                    stack.clear()
                    break
                continue
            on_path.add(nxt)
            stack.append((nxt, iter(list(graph.neighbors(nxt))), depth + 1))
            advanced = True
            break
        if not stack:
            break
        if not advanced:
            stack.pop()
            on_path.discard(cur)
    return PathCount(count, truncated, visited_nodes)

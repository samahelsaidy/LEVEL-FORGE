"""Placement helpers shared by the specialist agents and the genetic operators."""
from __future__ import annotations

import random
from collections import deque
from typing import Dict, Iterable, List, Optional, Sequence, Set

from algorithms.bfs import bfs_reachable, bfs_shortest_path
from algorithms.graph import GridGraph
from algorithms.level_graph import level_graph
from game.level import Level
from game.tiles import DIRS, Pos, manhattan


def free_cells(level: Level, extra_exclude: Optional[Set[Pos]] = None) -> List[Pos]:
    """Floor cells that hold no entity."""
    occ = level.occupied() | (extra_exclude or set())
    return [p for p in level.floor_cells() if p not in occ]


def multi_source_distance(graph: GridGraph, sources: Iterable[Pos]) -> Dict[Pos, int]:
    """BFS distance from the nearest of several source cells."""
    dist: Dict[Pos, int] = {}
    queue = deque()
    for s in sources:
        if graph.passable(s):
            dist[s] = 0
            queue.append(s)
    while queue:
        cur = queue.popleft()
        for nxt in graph.neighbors(cur):
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    return dist


def build_patrol_lane(level: Level, pos: Pos, rng: random.Random, min_len: int = 3,
                      max_len: int = 6) -> List[Pos]:
    """A straight lane of floor cells containing ``pos`` (empty list if no lane >= ``min_len``)."""
    banned = set(level.doors) | level.traps | {level.start, level.exit}
    axes = [(0, 1), (1, 0)]
    rng.shuffle(axes)
    for dr, dc in axes:
        back: List[Pos] = []
        p = (pos[0] - dr, pos[1] - dc)
        while level.is_floor(p) and p not in banned and len(back) < max_len:
            back.append(p)
            p = (p[0] - dr, p[1] - dc)
        fwd: List[Pos] = []
        p = (pos[0] + dr, pos[1] + dc)
        while level.is_floor(p) and p not in banned and len(fwd) < max_len:
            fwd.append(p)
            p = (p[0] + dr, p[1] + dc)
        lane_all = list(reversed(back)) + [pos] + fwd
        if len(lane_all) < min_len:
            continue
        idx = len(back)
        length = rng.randint(min_len, min(max_len, len(lane_all)))
        lo = max(0, idx - rng.randint(0, length - 1))
        lo = min(lo, len(lane_all) - length)
        lane = lane_all[lo:lo + length]
        if pos in lane:
            return lane
    return []


def corridor_cells(level: Level) -> List[Pos]:
    """Straight corridor cells (exactly two opposite floor neighbours) - good door spots."""
    out = []
    for p in level.floor_cells():
        n = level.neighbors4(p)
        if len(n) == 2 and (n[0][0] == n[1][0] or n[0][1] == n[1][1]):
            out.append(p)
    return out


def chokepoints(level: Level, route: Sequence[Pos]) -> List[Pos]:
    """Route cells whose removal disconnects start from exit (all doors ignored)."""
    cuts = []
    for p in route[1:-1]:
        g = level_graph(level, open_all_doors=True, blocked={p})
        if not bfs_shortest_path(g, level.start, level.exit).found:
            cuts.append(p)
    return cuts


def pick_weighted(rng: random.Random, items: Sequence[Pos], scores: Sequence[float], top: int = 5) -> Optional[Pos]:
    """Pick one of the ``top`` best-scoring items, randomly weighted by score."""
    if not items:
        return None
    ranked = sorted(zip(scores, range(len(items))), reverse=True)[:top]
    weights = [max(s, 0.01) for s, _ in ranked]
    idx = rng.choices([i for _, i in ranked], weights=weights, k=1)[0]
    return items[idx]


def reach_from_start(level: Level, keys: Iterable[int] = (), blocked: Optional[Set[Pos]] = None) -> Dict[Pos, int]:
    return bfs_reachable(level_graph(level, keys=keys, blocked=blocked), level.start).dist

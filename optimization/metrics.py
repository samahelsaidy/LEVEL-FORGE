"""Level metrics: difficulty, completion time, diversity and distribution.

All numbers come from running the real algorithms (BFS, A*, solver) on the level - nothing is
hard-coded. ``analyze_level`` is shared by the Tester Agent and the GA fitness function.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Set

from algorithms.bfs import bfs_shortest_path
from algorithms.graph import GridGraph
from algorithms.level_graph import level_graph
from algorithms.solver import enemy_threat_cells
from algorithms.validation import LevelValidator, ValidationResult
from game.level import Level
from game.tiles import EnemyType, Pos, manhattan

ENEMY_WEIGHT: Dict[EnemyType, float] = {EnemyType.PATROL: 0.6, EnemyType.CHASER: 1.0, EnemyType.GUARD: 0.7}


@dataclass
class LevelAnalysis:
    """Everything the optimizer needs to judge a level."""

    validation: ValidationResult
    route: List[Pos] = field(default_factory=list)
    route_length: int = 0
    exposure: float = 0.0            # share of the route inside enemy threat zones
    trap_exposure: int = 0           # traps adjacent to / on the route
    disjoint_routes: int = 0         # vertex-disjoint start->exit routes (lower bound, <= 3)
    difficulty: float = 0.0          # 0..1
    time_ratio: float = 0.0          # route length / Manhattan distance start->exit
    time_score: float = 0.0          # 0..1 closeness to the ideal band
    diversity: float = 0.0           # 0..1
    distribution: float = 0.0        # 0..1
    progress: float = 0.0            # for invalid levels: how close to valid (0..1)

    @property
    def valid(self) -> bool:
        return self.validation.valid


def count_disjoint_routes(level: Level, limit: int = 3) -> int:
    """Greedy count of vertex-disjoint start->exit routes (all doors open)."""
    g = level_graph(level, open_all_doors=True)
    walk = [row[:] for row in g.walkable]
    graph = GridGraph(g.width, g.height, walk)
    found = 0
    for _ in range(limit):
        res = bfs_shortest_path(graph, level.start, level.exit)
        if not res.found:
            break
        found += 1
        if len(res.path) <= 2:
            break
        for r, c in res.path[1:-1]:
            walk[r][c] = False
    return found


def _nn_spread(points: List[Pos], floor_cells: int) -> float:
    """Mean nearest-neighbour distance relative to an even spread (1.0 == evenly spread)."""
    if len(points) < 2:
        return 1.0
    ideal = math.sqrt(floor_cells / len(points)) * 0.9
    nn = [min(manhattan(p, q) for q in points if q != p) for p in points]
    return min(1.0, (sum(nn) / len(nn)) / max(ideal, 1.0))


def analyze_level(level: Level, validator: LevelValidator | None = None) -> LevelAnalysis:
    """Validate the level and compute all quality metrics."""
    v = (validator or LevelValidator()).validate(level)
    a = LevelAnalysis(validation=v)
    if not v.valid:
        total = 1 + len(level.orbs) + len(level.keys) + len(level.doors)
        a.progress = max(0.0, 1.0 - len(v.errors) / (total + 2))
        return a

    route = v.solve.route  # type: ignore[union-attr]
    a.route = route
    a.route_length = len(route) - 1
    route_set: Set[Pos] = set(route)
    threat = enemy_threat_cells(level)
    a.exposure = sum(1 for p in route if p in threat) / max(1, len(route))
    a.trap_exposure = sum(1 for t in level.traps
                          if t in route_set or any(manhattan(t, p) <= 1 for p in route_set))
    a.disjoint_routes = count_disjoint_routes(level)

    floor = max(1, level.n_floor())
    dens = sum(ENEMY_WEIGHT[e.kind] for e in level.enemies) / (floor / 100.0)
    enemy_term = 0.5 * min(1.0, dens / 3.0) + 0.5 * min(1.0, a.exposure / 0.4)
    trap_term = min(1.0, a.trap_exposure / 4.0)
    length_term = min(1.0, a.route_length / (2.2 * (level.width + level.height)))
    puzzle_term = min(1.0, 0.25 * len(level.doors) + 0.15 * v.solve.dependency_depth  # type: ignore[union-attr]
                      + 0.10 * len(level.orbs))
    a.difficulty = 0.35 * enemy_term + 0.15 * trap_term + 0.25 * length_term + 0.25 * puzzle_term

    direct = max(1, manhattan(level.start, level.exit))
    a.time_ratio = a.route_length / direct
    lo, hi = 1.6, 3.4
    if a.time_ratio < lo:
        a.time_score = a.time_ratio / lo
    elif a.time_ratio > hi:
        a.time_score = max(0.0, 1.0 - (a.time_ratio - hi) / hi)
    else:
        a.time_score = 1.0

    s = level.settings
    parts: List[float] = []
    if level.enemies:
        parts.append(len({e.kind for e in level.enemies}) / min(3, len(level.enemies)))
    if s.resolved_traps > 0:
        parts.append(1.0 if level.traps else 0.0)
    if s.n_puzzles > 0:
        parts.append(1.0 if level.doors else 0.0)
    parts.append(min(1.0, a.disjoint_routes / 2.0))
    a.diversity = sum(parts) / len(parts)

    items = list(level.orbs) + list(level.keys)
    a.distribution = 0.5 * _nn_spread([e.pos for e in level.enemies], floor) \
        + 0.5 * _nn_spread(items, floor)
    return a

"""Puzzle solver and route planner.

Keys are *not consumed* (a key id opens every door with that id), so unlocking is monotone and
solvability can be decided exactly with a fixed-point flood fill:

    keys = {}
    repeat: BFS from start with doors whose key is in ``keys`` open;
            add every key lying in the reached region; until no new key is found.

Complexity: O((K + 1) * (V + E)) for K distinct keys. The same module builds a *plan* (the
route a sensible player would take: nearest objective first, fetching keys only when blocked)
and prices it with A*.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from algorithms.astar import astar
from algorithms.bfs import bfs_reachable
from algorithms.graph import reconstruct_path
from algorithms.level_graph import level_graph
from game.level import Level
from game.tiles import EnemyType, Pos, manhattan


@dataclass
class SolveResult:
    """Result of :func:`solve_level`."""

    solvable: bool
    exit_reachable: bool
    keys_obtained: Set[int] = field(default_factory=set)
    reachable: Set[Pos] = field(default_factory=set)
    unreachable_orbs: List[Pos] = field(default_factory=list)
    unreachable_keys: List[Pos] = field(default_factory=list)
    unopenable_doors: List[Pos] = field(default_factory=list)
    dependency_depth: int = 0
    route: List[Pos] = field(default_factory=list)
    waypoints: List[Pos] = field(default_factory=list)

    @property
    def route_length(self) -> int:
        return max(0, len(self.route) - 1)


def enemy_threat_cells(level: Level) -> Set[Pos]:
    """Cells where an enemy can hurt the player (patrol lane +1, chaser radius 3, guard radius 1)."""
    threat: Set[Pos] = set()
    for e in level.enemies:
        if e.kind == EnemyType.PATROL:
            cells = e.patrol or [e.pos]
            for p in cells:
                threat.add(p)
                threat.update(level.neighbors4(p))
        else:
            radius = 3 if e.kind == EnemyType.CHASER else 1
            for dr in range(-radius, radius + 1):
                for dc in range(-radius, radius + 1):
                    q = (e.pos[0] + dr, e.pos[1] + dc)
                    if abs(dr) + abs(dc) <= radius and level.is_floor(q):
                        threat.add(q)
    return threat


def enemy_block_cells(level: Level, e) -> Set[Pos]:
    """Cells that are *impassable* because of enemy ``e`` (empty set when the enemy can be dodged).

    * GUARD  - the radius-1 diamond around it (touching it hurts).
    * PATROL - its lane, but only when the lane runs through a 1-wide corridor (>= 2 corridor cells, no room to slip past).
    * CHASER - never blocks (it can be outrun).
    """
    if e.kind == EnemyType.GUARD:
        return {(e.pos[0] + dr, e.pos[1] + dc) for dr, dc in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))
                if level.is_floor((e.pos[0] + dr, e.pos[1] + dc))}
    if e.kind == EnemyType.PATROL and e.patrol:
        if sum(1 for p in e.patrol if len(level.neighbors4(p)) <= 2) >= 2:
            return set(e.patrol)
    return set()


def blocking_zone(level: Level) -> Set[Pos]:
    """Union of :func:`enemy_block_cells` over all enemies."""
    zone: Set[Pos] = set()
    for e in level.enemies:
        zone |= enemy_block_cells(level, e)
    return zone


def solve_level(level: Level, plan: bool = True) -> SolveResult:
    """Decide whether a level can be completed and (optionally) plan a route."""
    if not level.is_floor(level.start):
        return SolveResult(False, False)
    keys: Set[int] = set()
    depth = 0
    reach = bfs_reachable(level_graph(level, keys), level.start)
    while True:
        new = {kid for p, kid in level.keys.items() if p in reach.dist} - keys
        if not new:
            break
        keys |= new
        depth += 1
        reach = bfs_reachable(level_graph(level, keys), level.start)
    region = set(reach.dist)
    unreachable_orbs = sorted(p for p in level.orbs if p not in region)
    unreachable_keys = sorted(p for p in level.keys if p not in region)
    unopenable = sorted(p for p, kid in level.doors.items() if kid not in keys)
    exit_ok = level.exit in region
    res = SolveResult(solvable=exit_ok and not unreachable_orbs, exit_reachable=exit_ok,
                      keys_obtained=keys, reachable=region, unreachable_orbs=unreachable_orbs,
                      unreachable_keys=unreachable_keys, unopenable_doors=unopenable,
                      dependency_depth=depth)
    if plan and res.solvable:
        res.route, res.waypoints = plan_route(level)
    return res


def plan_route(level: Level) -> "tuple[List[Pos], List[Pos]]":
    """Greedy-but-complete plan: nearest reachable objective, keys only when blocked, then exit.

    Returns ``(route, waypoints)``; both empty when the level cannot be completed.
    """
    pos = level.start
    keys: Set[int] = set()
    orbs = set(level.orbs)
    route: List[Pos] = [pos]
    waypoints: List[Pos] = []

    def walk(seg: List[Pos]) -> None:
        nonlocal pos
        for p in seg[1:]:
            route.append(p)
            if p in level.keys:
                keys.add(level.keys[p])
            orbs.discard(p)
        pos = seg[-1]

    for _ in range(4 * (len(level.orbs) + len(level.keys)) + 6):
        res = bfs_reachable(level_graph(level, keys), pos)
        if not orbs and level.exit in res.dist:
            final = astar(level_graph(level, keys), pos, level.exit)
            if not final.found:
                return [], []
            walk(final.path)
            waypoints.append(level.exit)
            return route, waypoints
        cand = [o for o in orbs if o in res.dist]
        if not cand:
            cand = [p for p, kid in level.keys.items() if kid not in keys and p in res.dist]
        if not cand:
            return [], []
        target = min(cand, key=lambda p: res.dist[p])
        walk(reconstruct_path(res.parent, target))
        waypoints.append(target)
    return [], []

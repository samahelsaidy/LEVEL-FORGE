"""Genetic operators on :class:`Level` genomes: mutation, crossover and repair.

Genome = terrain grid + entity positions (enemies, traps, coins, keys/doors, orbs). Start and exit are
fixed for the whole run (they define the problem). Every operator returns a *new* level.
"""
from __future__ import annotations

import random
from typing import List, Optional, Set

from algorithms.bfs import bfs_reachable
from algorithms.level_graph import level_graph
from algorithms.solver import enemy_threat_cells, solve_level
from algorithms.validation import SAFE_DISTANCE
from game.level import EnemySpec, Level
from game.tiles import EnemyType, Pos, Terrain, manhattan
from generation.carving import ensure_connected
from generation.placement import build_patrol_lane, corridor_cells, free_cells


def _safe_dist(kind: EnemyType) -> int:
    return SAFE_DISTANCE[kind] + 1 + (3 if kind == EnemyType.CHASER else 0)


def _nearest_free(level: Level, pos: Pos, taken: Set[Pos]) -> Optional[Pos]:
    """Closest unoccupied floor cell to ``pos`` (Manhattan ring search)."""
    for radius in range(0, max(level.width, level.height)):
        ring = [(pos[0] + dr, pos[1] + dc) for dr in range(-radius, radius + 1)
                for dc in range(-radius, radius + 1) if abs(dr) + abs(dc) == radius]
        ring = [p for p in ring if level.is_floor(p) and p not in taken]
        if ring:
            return ring[0]
    return None


class LevelOperators:
    """Mutation / crossover / repair with a private RNG (reproducible)."""

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng or random.Random()

    # ------------------------------------------------------------------ mutation
    def mutate(self, level: Level, rate: float) -> Level:
        """Return a mutated copy; each gene mutates with probability ``rate`` (at least one gene does)."""
        rng = self.rng
        c = level.copy()
        changed = 0

        for e in list(c.enemies):
            if rng.random() < rate:
                changed += self._mutate_enemy(c, e)
        for t in list(c.traps):
            if rng.random() < rate:
                changed += self._move_trap(c, t)
        for p in list(c.coins):
            if rng.random() < rate:
                free = free_cells(c)
                if free:
                    c.coins.discard(p)
                    c.coins.add(rng.choice(free))
                    changed += 1
        for p, kid in list(c.keys.items()):
            if rng.random() < rate:
                changed += self._move_key(c, p, kid)
        for d, kid in list(c.doors.items()):
            if rng.random() < rate:
                changed += self._move_door(c, d, kid)
        for o in list(c.orbs):
            if rng.random() < rate:
                changed += self._move_orb(c, o)
        if rng.random() < rate * 0.8:
            changed += self._toggle_terrain(c)
        if changed == 0:   # guarantee progress
            self._forced(c)
        return c

    def _forced(self, c: Level) -> None:
        rng = self.rng
        pools = []
        if c.enemies: pools.append(lambda: self._mutate_enemy(c, rng.choice(c.enemies)))
        if c.traps: pools.append(lambda: self._move_trap(c, rng.choice(sorted(c.traps))))
        pools.append(lambda: self._toggle_terrain(c))
        rng.choice(pools)()

    def _mutate_enemy(self, c: Level, e: EnemySpec) -> int:
        rng = self.rng
        action = rng.random()
        if action < 0.6:                         # move
            kind = e.kind
            cells = [p for p in free_cells(c) if manhattan(p, c.start) >= _safe_dist(kind)
                     and manhattan(p, c.exit) > 1]
            if not cells:
                return 0
            pos = rng.choice(cells)
            lane = build_patrol_lane(c, pos, rng) if kind == EnemyType.PATROL else []
            if kind == EnemyType.PATROL and not lane:
                return 0
            e.pos, e.patrol = pos, lane
            return 1
        if action < 0.85:                        # change type
            kind = rng.choice([k for k in EnemyType if k != e.kind])
            lane = build_patrol_lane(c, e.pos, rng) if kind == EnemyType.PATROL else []
            if kind == EnemyType.PATROL and not lane:
                return 0
            if manhattan(e.pos, c.start) < _safe_dist(kind):
                return 0
            e.kind, e.patrol = kind, lane
            return 1
        if e.kind == EnemyType.PATROL:           # new lane orientation / length
            lane = build_patrol_lane(c, e.pos, rng)
            if lane:
                e.patrol = lane
                return 1
        return 0

    def _move_trap(self, c: Level, t: Pos) -> int:
        cells = [p for p in free_cells(c) if manhattan(p, c.start) >= 4 and manhattan(p, c.exit) > 1]
        if not cells:
            return 0
        c.traps.discard(t)
        c.traps.add(self.rng.choice(cells))
        return 1

    def _move_key(self, c: Level, p: Pos, kid: int) -> int:
        region = bfs_reachable(level_graph(c, keys=[k for k in set(c.keys.values()) if k < kid]), c.start).dist
        cells = [q for q in free_cells(c) if q in region]
        if not cells:
            return 0
        del c.keys[p]
        c.keys[self.rng.choice(cells)] = kid
        return 1

    def _move_door(self, c: Level, d: Pos, kid: int) -> int:
        lanes = {q for e in c.enemies for q in e.patrol}
        cells = [q for q in corridor_cells(c) if q not in c.occupied() and q not in lanes
                 and manhattan(q, c.start) >= 3 and manhattan(q, c.exit) >= 2]
        if not cells:
            return 0
        del c.doors[d]
        c.doors[self.rng.choice(cells)] = kid
        return 1

    def _move_orb(self, c: Level, o: Pos) -> int:
        reach = bfs_reachable(level_graph(c, open_all_doors=True), c.start).dist
        threat = enemy_threat_cells(c)
        cells = [q for q in free_cells(c) if q in reach and q not in threat and manhattan(q, c.start) >= 5]
        if not cells:
            return 0
        c.orbs.discard(o)
        c.orbs.add(self.rng.choice(cells))
        return 1

    def _toggle_terrain(self, c: Level) -> int:
        """Add a wall pillar or open a wall; revert if the level becomes disconnected."""
        rng = self.rng
        h, w = c.height, c.width
        for _ in range(12):
            r, col = rng.randint(1, h - 2), rng.randint(1, w - 2)
            p = (r, col)
            if c.grid[r, col] == Terrain.WALL:
                if len(c.neighbors4(p)) >= 2:
                    c.grid[r, col] = Terrain.FLOOR
                    return 1
            elif p not in c.occupied() and not any(p in e.patrol for e in c.enemies):
                c.grid[r, col] = Terrain.WALL
                targets = {c.exit} | c.orbs | set(c.keys) | set(c.doors)
                reach = bfs_reachable(level_graph(c, open_all_doors=True), c.start).dist
                if all(t in reach for t in targets):
                    return 1
                c.grid[r, col] = Terrain.FLOOR
        return 0

    # ------------------------------------------------------------------ crossover
    def crossover(self, a: Level, b: Level) -> Level:
        """Mix two parents: swap a terrain rectangle, then pick enemies/puzzle pairs/items from either."""
        rng = self.rng
        child = a.copy()
        if rng.random() < 0.6 and a.grid.shape == b.grid.shape and min(a.grid.shape) >= 8:
            h, w = a.grid.shape
            r0, c0 = rng.randint(1, h // 2), rng.randint(1, w // 2)
            r1, c1 = rng.randint(r0 + 2, h - 2), rng.randint(c0 + 2, w - 2)
            child.grid[r0:r1, c0:c1] = b.grid[r0:r1, c0:c1]
            for p in (a.start, a.exit):
                child.grid[p[0], p[1]] = Terrain.FLOOR
        n = min(len(a.enemies), len(b.enemies))
        child.enemies = [(a.enemies[i] if rng.random() < 0.5 else b.enemies[i]).copy() for i in range(n)] \
            + [e.copy() for e in a.enemies[n:]]
        for name in ("traps", "coins", "orbs"):
            pa, pb = getattr(a, name), getattr(b, name)
            pool = list(pa | pb)
            rng.shuffle(pool)
            setattr(child, name, set(pool[:len(pa)]))
        ids = sorted(set(a.keys.values()))
        keys, doors = {}, {}
        inv_a_k = {v: k for k, v in a.keys.items()}
        inv_a_d = {v: k for k, v in a.doors.items()}
        inv_b_k = {v: k for k, v in b.keys.items()}
        inv_b_d = {v: k for k, v in b.doors.items()}
        for kid in ids:
            use_b = rng.random() < 0.5 and kid in inv_b_k and kid in inv_b_d
            src_k, src_d = (inv_b_k, inv_b_d) if use_b else (inv_a_k, inv_a_d)
            if kid in src_k:
                keys[src_k[kid]] = kid
            if kid in src_d:
                doors[src_d[kid]] = kid
        child.keys, child.doors = keys, doors
        return self.repair(child)

    # ------------------------------------------------------------------ repair
    def repair(self, c: Level) -> Level:
        """Make a child structurally sane: entities on floor and unique, lanes valid, level connected, puzzles
        solvable. (Fairness and quality are left to the fitness function.)"""
        rng = self.rng
        taken: Set[Pos] = {c.start, c.exit}

        def place(pos: Pos) -> Optional[Pos]:
            if not c.is_floor(pos) or pos in taken:
                pos2 = _nearest_free(c, pos, taken)
                if pos2 is None:
                    return None
                pos = pos2
            taken.add(pos)
            return pos

        # priority order: doors, keys, orbs, enemies, traps, coins
        c.doors = {p: k for pos, k in c.doors.items() if (p := place(pos)) is not None}
        c.keys = {p: k for pos, k in c.keys.items() if (p := place(pos)) is not None}
        c.orbs = {p for pos in c.orbs if (p := place(pos)) is not None}
        new_enemies: List[EnemySpec] = []
        for e in c.enemies:
            p = place(e.pos)
            if p is None:
                continue
            e.pos = p
            banned = set(c.doors) | c.traps | {c.start, c.exit}
            if e.kind == EnemyType.PATROL and (p not in e.patrol or any(not c.is_floor(q) or q in banned
                                                                         for q in e.patrol)):
                lane = build_patrol_lane(c, p, rng)
                if lane:
                    e.patrol = lane
                else:
                    e.kind, e.patrol = EnemyType.GUARD, []
            new_enemies.append(e)
        c.enemies = new_enemies
        c.traps = {p for pos in c.traps if (p := place(pos)) is not None}
        c.coins = {p for pos in c.coins if (p := place(pos)) is not None}
        # lanes must not contain doors/traps
        for e in c.enemies:
            if e.kind == EnemyType.PATROL and any(q in c.doors or q in c.traps for q in e.patrol):
                lane = build_patrol_lane(c, e.pos, rng)
                e.patrol = lane if lane else e.patrol
        ensure_connected(c, [c.exit, *sorted(c.orbs), *sorted(c.keys), *sorted(c.doors)])
        self._fix_puzzles(c)
        return c

    def _fix_puzzles(self, c: Level) -> None:
        """Move keys/orbs that ended up behind unopenable doors into the region the player can reach."""
        rng = self.rng
        for _ in range(len(c.keys) + 2):
            s = solve_level(c, plan=False)
            stuck_keys = [p for p in c.keys if p not in s.reachable]
            stuck_orbs = [p for p in c.orbs if p not in s.reachable]
            if not stuck_keys and not stuck_orbs:
                return
            free = [p for p in free_cells(c) if p in s.reachable and manhattan(p, c.start) >= 2]
            if not free:
                return
            for p in stuck_keys:
                kid = c.keys.pop(p)
                new = rng.choice(free)
                free.remove(new)
                c.keys[new] = kid
            for p in stuck_orbs:
                c.orbs.discard(p)
                if free:
                    new = rng.choice(free)
                    free.remove(new)
                    c.orbs.add(new)

"""Enemy Placement Agent: enemies (and traps) placed fairly and in meaningful positions."""
from __future__ import annotations

import random
from typing import Dict, List

from agents.base_agent import AgentStatus, BaseAgent
from agents.names import ENEMY
from algorithms.bfs import bfs_reachable, bfs_shortest_path
from algorithms.level_graph import level_graph
from algorithms.bfs import bfs_reachable as _bfs
from algorithms.solver import enemy_block_cells
from algorithms.validation import SAFE_DISTANCE
from communication.message import Message, MessageType
from communication.message_bus import MessageBus
from game.level import EnemySpec, Level
from game.tiles import EnemyType, Pos, manhattan
from generation.placement import (build_patrol_lane, chokepoints, free_cells, multi_source_distance,
                                  pick_weighted)

#: Probability mix of enemy types per difficulty (patrol, chaser, guard).
TYPE_MIX: Dict[str, Dict[EnemyType, float]] = {
    "easy": {EnemyType.PATROL: 0.6, EnemyType.GUARD: 0.3, EnemyType.CHASER: 0.1},
    "medium": {EnemyType.PATROL: 0.4, EnemyType.GUARD: 0.3, EnemyType.CHASER: 0.3},
    "hard": {EnemyType.PATROL: 0.25, EnemyType.GUARD: 0.3, EnemyType.CHASER: 0.45},
}


class EnemyPlacementAgent(BaseAgent):
    """Places enemies and traps. Fairness rules: enemies keep a safe path distance from the start
    (see :data:`algorithms.validation.SAFE_DISTANCE`), never sit on special tiles and are spread out."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(ENEMY,
                         "Places enemies and traps by difficulty, level layout and player distance, "
                         "avoiding unfair placements.", bus)
        self.on(MessageType.PLACE_ENEMIES, self._on_place)
        self.on(MessageType.REQUEST_CHANGE, self._on_change)

    # ------------------------------------------------------------------ handlers
    def _on_place(self, msg: Message) -> Message:
        level: Level = msg.payload["level"].copy()
        rng = random.Random(msg.payload.get("seed", 0))
        self.set_state(AgentStatus.WORKING, f"Placing {level.settings.n_enemies} enemies and traps")
        placed = self.place_enemies(level, rng, level.settings.n_enemies)
        traps = self.place_traps(level, rng, level.settings.resolved_traps)
        kinds: Dict[str, int] = {}
        for e in level.enemies:
            kinds[e.kind.value] = kinds.get(e.kind.value, 0) + 1
        self.decide(f"Placed {placed} enemies {kinds} and {traps} traps (difficulty={level.settings.difficulty})")
        self.set_state(AgentStatus.DONE, "Enemies placed")
        return self.reply(msg, MessageType.ENEMIES_PLACED,
                          {"level": level, "enemies": placed, "traps": traps, "kinds": kinds})

    def _on_change(self, msg: Message) -> Message:
        level: Level = msg.payload["level"].copy()
        rng = random.Random(msg.payload.get("seed", 0))
        self.set_state(AgentStatus.WORKING, "Repairing enemy placement on optimizer request")
        fixed = self.fix_enemies(level, rng)
        self.decide(f"Re-placed {fixed} unfair enemies at the Optimizer's request")
        self.set_state(AgentStatus.DONE, "Enemy repair finished")
        return self.reply(msg, MessageType.CHANGE_DONE, {"level": level, "changed": fixed})

    # ------------------------------------------------------------------ logic
    def pick_kinds(self, n: int, difficulty: str, rng: random.Random) -> List[EnemyType]:
        """Sample n enemy types from the difficulty mix, guaranteeing variety when n >= 3."""
        mix = TYPE_MIX[difficulty]
        kinds: List[EnemyType] = []
        if n >= 3:
            kinds = list(EnemyType)
            rng.shuffle(kinds)
        while len(kinds) < n:
            kinds.append(rng.choices(list(mix), weights=list(mix.values()), k=1)[0])
        return kinds[:n]

    def place_enemies(self, level: Level, rng: random.Random, count: int) -> int:
        """Add up to ``count`` enemies to ``level``; returns how many were placed."""
        open_graph = level_graph(level, open_all_doors=True)
        dist = bfs_reachable(open_graph, level.start).dist
        route = bfs_shortest_path(open_graph, level.start, level.exit).path
        route_dist = multi_source_distance(open_graph, route)
        exit_dist = bfs_reachable(open_graph, level.exit).dist
        hard = {"easy": 0.0, "medium": 0.5, "hard": 1.0}[level.settings.difficulty]
        placed = 0
        for kind in self.pick_kinds(count, level.settings.difficulty, rng):
            safe = SAFE_DISTANCE[kind] + 1
            existing = [e.pos for e in level.enemies]
            cands, scores, lanes = [], [], {}
            special = level.occupied()
            for p in free_cells(level):
                if dist.get(p, 0) < safe + (3 if kind == EnemyType.CHASER else 0):
                    continue
                if any(manhattan(p, s) <= 1 for s in (level.start, level.exit)):
                    continue
                lane: List[Pos] = []
                if kind == EnemyType.PATROL:
                    lane = build_patrol_lane(level, p, rng)
                    if not lane or any(dist.get(q, 0) < safe for q in lane) or any(q in special and q != p
                                                                                    for q in lane):
                        continue
                spread = min((manhattan(p, q) for q in existing), default=12)
                score = min(spread, 12) / 12.0
                rd = route_dist.get(p, 9)
                if kind == EnemyType.PATROL:
                    score += 0.5 * (1.0 if rd <= 2 else 0.2) * (0.5 + hard) + 0.1 * len(lane)
                elif kind == EnemyType.CHASER:
                    open_n = sum(1 for _ in open_graph.neighbors(p))
                    score += 0.15 * open_n + (0.4 if rd <= 4 else 0.0)
                else:  # guard: watches the approach to the exit
                    ed = exit_dist.get(p, 99)
                    score += (0.8 if 3 <= ed <= 8 else 0.1) + (0.3 if rd <= 2 else 0.0)
                cands.append(p)
                scores.append(score + rng.random() * 0.15)
                lanes[p] = lane
            for _try in range(12):
                pos = pick_weighted(rng, cands, scores)
                if pos is None:
                    break
                spec = EnemySpec(pos, kind, lanes[pos] if kind == EnemyType.PATROL else [])
                if not self._blocks_path(level, spec):
                    level.enemies.append(spec)
                    placed += 1
                    break
                i = cands.index(pos)
                cands.pop(i); scores.pop(i)
        return placed

    @staticmethod
    def _blocks_path(level: Level, spec: EnemySpec) -> bool:
        """True if the enemy would make the exit or an objective impossible to reach safely."""
        zone = enemy_block_cells(level, spec) - {level.start}
        if not zone:
            return False
        cut = _bfs(level_graph(level, open_all_doors=True, blocked=zone), level.start).dist
        targets = {level.exit} | set(level.orbs) | set(level.keys)
        return any(t not in cut for t in targets)

    def place_traps(self, level: Level, rng: random.Random, count: int) -> int:
        """Place traps on cells that can be avoided (not chokepoints), farther than 3 steps from start."""
        open_graph = level_graph(level, open_all_doors=True)
        dist = bfs_reachable(open_graph, level.start).dist
        route = bfs_shortest_path(open_graph, level.start, level.exit).path
        route_dist = multi_source_distance(open_graph, route)
        cuts = set(chokepoints(level, route))
        hard = {"easy": 0.0, "medium": 0.5, "hard": 1.0}[level.settings.difficulty]
        placed = 0
        for _ in range(count):
            cands, scores = [], []
            for p in free_cells(level):
                if dist.get(p, 0) < 4 or p in cuts or manhattan(p, level.exit) <= 1:
                    continue
                if any(p in e.patrol for e in level.enemies):
                    continue
                near = route_dist.get(p, 9) <= 1
                spread = min((manhattan(p, t) for t in level.traps), default=10)
                scores.append(0.4 * min(spread, 10) / 10 + (0.6 * hard if near else 0.6 * (1 - hard))
                              + rng.random() * 0.2)
                cands.append(p)
            pos = pick_weighted(rng, cands, scores)
            if pos is None:
                break
            level.traps.add(pos)
            placed += 1
        return placed

    def fix_enemies(self, level: Level, rng: random.Random) -> int:
        """Remove unfair enemies (too close to the start / on special tiles) and re-place them."""
        from algorithms.validation import LevelValidator
        res = LevelValidator().validate(level, plan_route=False)
        bad_pos = {i.pos for i in res.issues if i.code in ("ENEMY_NEAR_START", "ENEMY_BAD_TILE",
                                                           "PATROL_THROUGH_DOOR", "ENTITY_OVERLAP",
                                                           "ENTITY_IN_WALL") and i.pos}
        keep = [e for e in level.enemies if e.pos not in bad_pos]
        removed = len(level.enemies) - len(keep)
        level.enemies = keep
        if removed:
            self.place_enemies(level, rng, removed)
        return removed

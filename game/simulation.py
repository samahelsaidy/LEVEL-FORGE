"""A bot that plays the real game engine - the Tester Agent's simulated player.

The bot re-uses the search algorithms: it chooses the nearest required target (orb -> key when
blocked -> exit) and follows a Dijkstra route priced with *danger weights* (traps, enemy zones). It
replans when enemies get close, and waits a few turns when stepping forward would be unsafe.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from algorithms.bfs import bfs_reachable
from algorithms.dijkstra import dijkstra
from algorithms.level_graph import level_graph
from game.engine import GameEngine, GameStatus
from game.level import Level
from game.tiles import EnemyType, Pos, manhattan


@dataclass
class SimulationResult:
    won: bool
    ticks: int
    lives_lost: int
    coins: int


class BotPlayer:
    """Autonomous player used for playtesting."""

    def __init__(self, engine: GameEngine) -> None:
        self.engine = engine
        self._path: List[Pos] = []
        self._waits = 0

    def _danger(self) -> Dict[Pos, float]:
        e = self.engine
        w: Dict[Pos, float] = {t: 8.0 for t in e.level.traps}
        for en in e.enemies:
            reach = 4 if en.kind == EnemyType.CHASER else 1
            cells = en.spec.patrol if (en.kind == EnemyType.PATROL and en.spec.patrol) else [en.pos]
            for c in cells:
                for dr in range(-reach, reach + 1):
                    for dc in range(-reach, reach + 1):
                        if abs(dr) + abs(dc) <= reach:
                            q = (c[0] + dr, c[1] + dc)
                            w[q] = w.get(q, 0.0) + (10.0 if (dr, dc) == (0, 0) else 4.0)
        return w

    def _target(self, held: Set[int]) -> Optional[Pos]:
        e = self.engine
        reach = bfs_reachable(level_graph(e.level, keys=held), e.player).dist
        orbs = [o for o in e.orbs if o in reach]
        if orbs:
            return min(orbs, key=lambda p: reach[p])
        if not e.orbs and e.level.exit in reach:
            return e.level.exit
        keys = [p for p, k in e.keys_on_map.items() if p in reach]
        return min(keys, key=lambda p: reach[p]) if keys else None

    def _unsafe(self, cell: Pos) -> bool:
        for en in self.engine.enemies:
            if en.kind == EnemyType.CHASER:
                continue   # chasers cannot be waited out - keep moving
            nxt = en.pos
            if en.kind == EnemyType.PATROL and len(en.spec.patrol) > 1:
                n = en.idx + en.direction
                n = n if 0 <= n < len(en.spec.patrol) else en.idx - en.direction
                nxt = en.spec.patrol[n]
            if manhattan(cell, nxt) <= 1 or manhattan(cell, en.pos) <= 1:
                return True
        return False

    def next_move(self) -> Optional[Pos]:
        """Return the next cell to step on (``None`` -> wait)."""
        e = self.engine
        if self._path and (self._path[0] != e.player or len(self._path) < 2):
            self._path = []
        target = self._target(set(e.keys))
        if target is None:
            return None
        chaser_near = any(en.kind == EnemyType.CHASER and manhattan(en.pos, e.player) <= 8 for en in e.enemies)
        if not self._path or self._path[-1] != target or chaser_near:
            self._path = self._plan(target)
        if len(self._path) < 2:
            return None
        step = self._path[1]
        if self._unsafe(step) and step not in e.level.traps and self._waits < 3:
            replanned = self._plan(target)
            if len(replanned) >= 2 and not self._unsafe(replanned[1]):
                self._path = replanned
                step = replanned[1]
            else:
                self._waits += 1
                return None
        self._waits = 0
        return step

    def suggest_route(self) -> List[Pos]:
        """Route from the player's current cell to the next sensible target (nearest objective, key if a door
        blocks, otherwise the exit). Read-only: it never moves the player or changes the game state."""
        target = self._target(set(self.engine.keys))
        if target is None:
            return []
        return self._plan(target)

    def _plan(self, target: Pos) -> List[Pos]:
        e = self.engine
        graph = level_graph(e.level, keys=set(e.keys), weights=self._danger())
        res = dijkstra(graph, e.player, target)
        return res.path if res.found else []

    def act(self) -> None:
        e = self.engine
        step = self.next_move()
        if step is None:
            e.wait()
            return
        e.move(step[0] - e.player[0], step[1] - e.player[1])
        if self._path and e.player == step:
            self._path = self._path[1:]
        else:
            self._path = []


def simulate_playthrough(level: Level, seed: int = 0, max_ticks: int = 600) -> SimulationResult:
    """Let the bot play ``level`` until it wins, loses or runs out of ticks."""
    engine = GameEngine(level, seed=seed)
    bot = BotPlayer(engine)
    while engine.status == GameStatus.PLAYING and engine.turn < max_ticks:
        bot.act()
    return SimulationResult(engine.status == GameStatus.WON, engine.turn, engine.hits, engine.coins_collected)

"""Turn-based game engine: the player moves one cell, then every enemy acts.

Rules
-----
* Walls block. A locked door opens (permanently) when the player holds its key; keys are not consumed.
* Orbs are required objectives: the exit only completes the level when every orb is collected.
* Coins are optional score. Traps cost one life each time they are entered (the player stays on the tile).
* Enemies: PATROL walks its lane every turn; CHASER hunts within its vision radius but moves every second
  turn; GUARD never moves and hurts a player standing next to it.
* An enemy hit costs one life and sends the player back to the start with a short invulnerability.
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple

from game.level import EnemySpec, Level
from game.tiles import DIRS, EnemyType, Pos, manhattan

CHASER_VISION = 6
INVULNERABLE_TURNS = 2


class GameStatus(str, Enum):
    PLAYING = "playing"
    WON = "won"
    LOST = "lost"


@dataclass
class EnemyState:
    """Runtime state of one enemy."""

    spec: EnemySpec
    pos: Pos
    prev: Pos
    idx: int = 0
    direction: int = 1
    phase: int = 0

    @property
    def kind(self) -> EnemyType:
        return self.spec.kind


class GameEngine:
    """Runs a playable session of a :class:`Level`."""

    def __init__(self, level: Level, seed: int = 0, lives: Optional[int] = None) -> None:
        self.level = level
        self.seed = seed
        self.max_lives = lives if lives is not None else level.settings.lives
        self.rng = random.Random(seed)
        self.reset()

    # ------------------------------------------------------------------ lifecycle
    def reset(self) -> None:
        lv = self.level
        self.rng = random.Random(self.seed)
        self.player: Pos = lv.start
        self.lives = self.max_lives
        self.keys: Set[int] = set()
        self.open_doors: Set[Pos] = set()
        self.coins: Set[Pos] = set(lv.coins)
        self.orbs: Set[Pos] = set(lv.orbs)
        self.keys_on_map: Dict[Pos, int] = dict(lv.keys)
        self.coins_collected = 0
        self.orbs_collected = 0
        self.turn = 0
        self.invulnerable = 0
        self.hits = 0
        self.last_hit: Optional[Tuple[str, Pos]] = None
        self.status = GameStatus.PLAYING
        self.events: List[str] = ["Reach the exit - collect every objective orb first."]
        self.enemies: List[EnemyState] = []
        for spec in lv.enemies:
            idx = spec.patrol.index(spec.pos) if (spec.patrol and spec.pos in spec.patrol) else 0
            self.enemies.append(EnemyState(spec, spec.pos, spec.pos, idx))

    # ------------------------------------------------------------------ queries
    @property
    def objectives_remaining(self) -> int:
        return len(self.orbs)

    @property
    def score(self) -> int:
        return self.coins_collected * 10 + self.orbs_collected * 50 + (200 if self.status == GameStatus.WON else 0)

    def passable(self, pos: Pos) -> bool:
        """Can the *player* enter ``pos`` right now? (doors need a key)"""
        if not self.level.is_floor(pos):
            return False
        door = self.level.doors.get(pos)
        return door is None or pos in self.open_doors or door in self.keys

    def _enemy_can_enter(self, pos: Pos) -> bool:
        if not self.level.is_floor(pos):
            return False
        return pos not in self.level.doors or pos in self.open_doors

    # ------------------------------------------------------------------ actions
    def move(self, dr: int, dc: int) -> List[str]:
        """Try to move the player; returns the events produced this turn."""
        if self.status != GameStatus.PLAYING:
            return []
        self.events = []
        target = (self.player[0] + dr, self.player[1] + dc)
        if not self.level.is_floor(target):
            self.events.append("Blocked by a wall.")
            return self.events          # bumping into a wall does not cost a turn
        door = self.level.doors.get(target)
        if door is not None and target not in self.open_doors:
            if door in self.keys:
                self.open_doors.add(target)
                self.events.append("Door unlocked!")
            else:
                self.events.append("Locked door - find the matching key.")
                return self.events
        self.player_prev = self.player
        self.player = target
        self._on_enter(target)
        self._end_turn()
        return self.events

    def wait(self) -> List[str]:
        """Skip a turn (enemies still move)."""
        if self.status != GameStatus.PLAYING:
            return []
        self.events = []
        self.player_prev = self.player
        self._end_turn()
        return self.events

    # ------------------------------------------------------------------ internals
    def _on_enter(self, pos: Pos) -> None:
        if pos in self.keys_on_map:
            kid = self.keys_on_map.pop(pos)
            self.keys.add(kid)
            self.events.append(f"Picked up key #{kid + 1}.")
        if pos in self.coins:
            self.coins.discard(pos)
            self.coins_collected += 1
            self.events.append("Coin collected.")
        if pos in self.orbs:
            self.orbs.discard(pos)
            self.orbs_collected += 1
            self.events.append(f"Objective collected ({self.objectives_remaining} left).")
        if pos in self.level.traps and self.invulnerable == 0:
            self.events.append("Trap! -1 life.")
            self._lose_life(respawn=False)
        if pos == self.level.exit and self.status == GameStatus.PLAYING:
            if self.orbs:
                self.events.append(f"The exit is locked - {len(self.orbs)} objective(s) remaining.")
            else:
                self.status = GameStatus.WON
                self.events.append("You escaped - level complete!")

    def _end_turn(self) -> None:
        if self.status != GameStatus.PLAYING:
            return
        self.turn += 1
        for e in self.enemies:
            e.prev = e.pos
            self._move_enemy(e)
        self._check_contacts()
        if self.invulnerable > 0:
            self.invulnerable -= 1

    def _lose_life(self, respawn: bool) -> None:
        self.lives -= 1
        self.hits += 1
        self.invulnerable = INVULNERABLE_TURNS
        if self.lives <= 0:
            self.status = GameStatus.LOST
            self.events.append("No lives left - game over.")
        elif respawn:
            self.player = self.level.start
            self.events.append(f"Caught! Back to the start ({self.lives} lives left).")

    def _check_contacts(self) -> None:
        if self.status != GameStatus.PLAYING or self.invulnerable > 0:
            return
        for e in self.enemies:
            hit = e.pos == self.player
            if not hit and e.kind == EnemyType.GUARD:
                hit = manhattan(e.pos, self.player) <= 1
            if not hit and e.prev == self.player and e.pos == getattr(self, "player_prev", None):
                hit = True  # swapped places
            if hit:
                self.last_hit = (e.kind.value, e.pos)
                self._lose_life(respawn=True)
                return

    def _move_enemy(self, e: EnemyState) -> None:
        if e.kind == EnemyType.GUARD:
            return
        if e.kind == EnemyType.PATROL:
            lane = e.spec.patrol
            if len(lane) < 2:
                return
            nxt = e.idx + e.direction
            if not 0 <= nxt < len(lane):
                e.direction *= -1
                nxt = e.idx + e.direction
            e.idx = nxt
            e.pos = lane[nxt]
            return
        # CHASER: acts every second turn
        e.phase ^= 1
        if e.phase:
            return
        step = self._step_towards(e.pos, self.player, CHASER_VISION)
        if step is not None:
            e.pos = step
            return
        home = e.spec.pos
        if manhattan(e.pos, home) > 4:
            step = self._step_towards(e.pos, home, 12)
            if step is not None:
                e.pos = step
                return
        options = [(e.pos[0] + dr, e.pos[1] + dc) for dr, dc in DIRS]
        options = [p for p in options if self._enemy_can_enter(p) and p not in self.level.traps]
        if options and self.rng.random() < 0.5:
            e.pos = self.rng.choice(options)

    def _step_towards(self, src: Pos, dst: Pos, max_depth: int) -> Optional[Pos]:
        """First step of a BFS shortest path from ``src`` to ``dst`` (None if farther than ``max_depth``)."""
        if src == dst:
            return None
        parent: Dict[Pos, Optional[Pos]] = {src: None}
        queue = deque([(src, 0)])
        while queue:
            cur, d = queue.popleft()
            if d >= max_depth:
                continue
            for dr, dc in DIRS:
                nxt = (cur[0] + dr, cur[1] + dc)
                if nxt in parent or not self._enemy_can_enter(nxt):
                    continue
                parent[nxt] = cur
                if nxt == dst:
                    node = nxt
                    while parent[node] != src:
                        node = parent[node]  # type: ignore[assignment]
                    return node
                queue.append((nxt, d + 1))
        return None

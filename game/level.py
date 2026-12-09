"""The :class:`Level` data structure - the single source of truth for a generated level."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Set

import numpy as np

from game.tiles import EnemyType, Pos, Terrain

#: Difficulty presets: target difficulty score (0-1), player lives, default entity density.
DIFFICULTY_PRESETS: Dict[str, Dict[str, float]] = {
    "easy": {"target": 0.30, "lives": 5, "enemy_density": 0.7, "trap_density": 0.6},
    "medium": {"target": 0.50, "lives": 3, "enemy_density": 1.0, "trap_density": 1.0},
    "hard": {"target": 0.70, "lives": 2, "enemy_density": 1.4, "trap_density": 1.5},
}

#: Named map-size presets (width == height).
MAP_SIZES: Dict[str, int] = {"small": 15, "medium": 21, "large": 31}


@dataclass
class LevelSettings:
    """User-facing generation settings (what the GUI's controls edit)."""

    width: int = 21
    height: int = 21
    difficulty: str = "medium"
    n_enemies: int = 4
    n_puzzles: int = 2        # number of key/door pairs
    n_objectives: int = 2     # required collectible orbs that unlock the exit
    n_traps: int = -1         # -1 -> derived from area and difficulty
    n_coins: int = -1         # -1 -> derived from area
    seed: int = 0
    style: str = "auto"       # "rooms", "caves" or "auto"

    def __post_init__(self) -> None:
        if self.difficulty not in DIFFICULTY_PRESETS:
            raise ValueError(f"Unknown difficulty '{self.difficulty}'")
        if self.width < 11 or self.height < 11:
            raise ValueError("Maps must be at least 11x11")
        if self.width > 61 or self.height > 61:
            raise ValueError("Maps larger than 61x61 are not supported")

    @property
    def target_difficulty(self) -> float:
        return DIFFICULTY_PRESETS[self.difficulty]["target"]

    @property
    def lives(self) -> int:
        return int(DIFFICULTY_PRESETS[self.difficulty]["lives"])

    @property
    def resolved_traps(self) -> int:
        if self.n_traps >= 0:
            return self.n_traps
        area = self.width * self.height
        return max(1, round(area / 110 * DIFFICULTY_PRESETS[self.difficulty]["trap_density"]))

    @property
    def resolved_coins(self) -> int:
        if self.n_coins >= 0:
            return self.n_coins
        return max(3, round(self.width * self.height / 60))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LevelSettings":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    @classmethod
    def for_size(cls, size: str = "medium", difficulty: str = "medium", seed: int = 0) -> "LevelSettings":
        """Build sensible default settings for a named map size and difficulty."""
        n = MAP_SIZES[size]
        scale = (n * n) / (21 * 21)
        density = DIFFICULTY_PRESETS[difficulty]["enemy_density"]
        return cls(width=n, height=n, difficulty=difficulty,
                   n_enemies=max(2, round(4 * scale * density)),
                   n_puzzles=1 if n <= 15 else (2 if n <= 21 else 3),
                   n_objectives=2 if n <= 21 else 3, seed=seed)


@dataclass
class EnemySpec:
    """Static description of an enemy placed in a level."""

    pos: Pos
    kind: EnemyType
    patrol: List[Pos] = field(default_factory=list)  # for PATROL: straight list of cells incl. ``pos``

    def copy(self) -> "EnemySpec":
        return EnemySpec(self.pos, self.kind, list(self.patrol))

    def to_dict(self) -> Dict[str, Any]:
        return {"pos": list(self.pos), "kind": self.kind.value, "patrol": [list(p) for p in self.patrol]}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "EnemySpec":
        return cls(tuple(d["pos"]), EnemyType(d["kind"]), [tuple(p) for p in d.get("patrol", [])])


class Level:
    """A 2D grid level with terrain plus entity collections.

    Terrain is a numpy ``int8`` array (see :class:`Terrain`). Entities live in separate
    collections so evolutionary operators can move them independently of the terrain.
    Positions are ``(row, col)``.
    """

    def __init__(self, grid: np.ndarray, start: Pos, exit_pos: Pos,
                 settings: Optional[LevelSettings] = None) -> None:
        if grid.ndim != 2:
            raise ValueError("grid must be 2-dimensional")
        self.grid: np.ndarray = grid.astype(np.int8, copy=True)
        self.start: Pos = tuple(start)  # type: ignore[assignment]
        self.exit: Pos = tuple(exit_pos)  # type: ignore[assignment]
        self.settings: LevelSettings = settings or LevelSettings(width=max(11, grid.shape[1]),
                                                                  height=max(11, grid.shape[0]))
        self.traps: Set[Pos] = set()
        self.keys: Dict[Pos, int] = {}     # position -> key id
        self.doors: Dict[Pos, int] = {}    # position -> id of the key that opens it
        self.coins: Set[Pos] = set()       # optional collectibles (score)
        self.orbs: Set[Pos] = set()        # required objectives (unlock the exit)
        self.enemies: List[EnemySpec] = []
        self.meta: Dict[str, Any] = {}

    # ------------------------------------------------------------------ geometry
    @property
    def height(self) -> int:
        return int(self.grid.shape[0])

    @property
    def width(self) -> int:
        return int(self.grid.shape[1])

    def in_bounds(self, pos: Pos) -> bool:
        return 0 <= pos[0] < self.height and 0 <= pos[1] < self.width

    def is_wall(self, pos: Pos) -> bool:
        return not self.in_bounds(pos) or self.grid[pos[0], pos[1]] == Terrain.WALL

    def is_floor(self, pos: Pos) -> bool:
        return self.in_bounds(pos) and self.grid[pos[0], pos[1]] == Terrain.FLOOR

    def floor_cells(self) -> List[Pos]:
        rows, cols = np.nonzero(self.grid == Terrain.FLOOR)
        return [(int(r), int(c)) for r, c in zip(rows, cols)]

    def neighbors4(self, pos: Pos) -> List[Pos]:
        """Floor neighbours in the four cardinal directions."""
        out = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            q = (pos[0] + dr, pos[1] + dc)
            if self.is_floor(q):
                out.append(q)
        return out

    # ------------------------------------------------------------------ entities
    def occupied(self) -> Set[Pos]:
        """All cells holding something (start, exit, traps, keys, doors, items, enemy spawns)."""
        occ: Set[Pos] = {self.start, self.exit}
        occ |= self.traps | self.coins | self.orbs | set(self.keys) | set(self.doors)
        occ |= {e.pos for e in self.enemies}
        return occ

    def n_floor(self) -> int:
        return int((self.grid == Terrain.FLOOR).sum())

    # ------------------------------------------------------------------ copying / hashing
    def copy(self) -> "Level":
        lv = Level(self.grid, self.start, self.exit, self.settings)
        lv.traps = set(self.traps)
        lv.keys = dict(self.keys)
        lv.doors = dict(self.doors)
        lv.coins = set(self.coins)
        lv.orbs = set(self.orbs)
        lv.enemies = [e.copy() for e in self.enemies]
        lv.meta = dict(self.meta)
        return lv

    def fingerprint(self) -> str:
        """Stable hash of terrain + entities (used as a fitness-cache key)."""
        h = hashlib.blake2b(digest_size=12)
        h.update(self.grid.tobytes())
        h.update(repr((self.start, self.exit, sorted(self.traps), sorted(self.keys.items()),
                       sorted(self.doors.items()), sorted(self.coins), sorted(self.orbs),
                       sorted((e.pos, e.kind.value, tuple(e.patrol)) for e in self.enemies))).encode())
        return h.hexdigest()

    # ------------------------------------------------------------------ serialisation
    def to_dict(self) -> Dict[str, Any]:
        return {
            "format": "levelforge-1",
            "width": self.width, "height": self.height,
            "grid": ["".join("#" if v == Terrain.WALL else "." for v in row) for row in self.grid],
            "start": list(self.start), "exit": list(self.exit),
            "traps": sorted(list(p) for p in self.traps),
            "keys": [{"pos": list(p), "id": i} for p, i in sorted(self.keys.items())],
            "doors": [{"pos": list(p), "id": i} for p, i in sorted(self.doors.items())],
            "coins": sorted(list(p) for p in self.coins),
            "orbs": sorted(list(p) for p in self.orbs),
            "enemies": [e.to_dict() for e in self.enemies],
            "settings": self.settings.to_dict(),
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Level":
        rows = d["grid"]
        if not rows or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError("grid rows must be non-empty and equally long")
        grid = np.array([[Terrain.WALL if ch == "#" else Terrain.FLOOR for ch in r] for r in rows], dtype=np.int8)
        settings = LevelSettings.from_dict(d.get("settings", {})) if d.get("settings") else None
        lv = cls(grid, tuple(d["start"]), tuple(d["exit"]), settings)
        lv.traps = {tuple(p) for p in d.get("traps", [])}
        lv.keys = {tuple(k["pos"]): int(k["id"]) for k in d.get("keys", [])}
        lv.doors = {tuple(k["pos"]): int(k["id"]) for k in d.get("doors", [])}
        lv.coins = {tuple(p) for p in d.get("coins", [])}
        lv.orbs = {tuple(p) for p in d.get("orbs", [])}
        lv.enemies = [EnemySpec.from_dict(e) for e in d.get("enemies", [])]
        lv.meta = dict(d.get("meta", {}))
        return lv

    # ------------------------------------------------------------------ debugging
    def ascii(self) -> str:
        """Render the level as text (handy for tests and the README)."""
        rows = [["#" if self.grid[r, c] == Terrain.WALL else "." for c in range(self.width)]
                for r in range(self.height)]
        for p in self.traps: rows[p[0]][p[1]] = "^"
        for p in self.coins: rows[p[0]][p[1]] = "$"
        for p in self.orbs: rows[p[0]][p[1]] = "o"
        for p, i in self.keys.items(): rows[p[0]][p[1]] = "k"
        for p, i in self.doors.items(): rows[p[0]][p[1]] = "D"
        for e in self.enemies: rows[e.pos[0]][e.pos[1]] = {"patrol": "P", "chaser": "C", "guard": "G"}[e.kind.value]
        rows[self.exit[0]][self.exit[1]] = "X"
        rows[self.start[0]][self.start[1]] = "S"
        return "\n".join("".join(r) for r in rows)

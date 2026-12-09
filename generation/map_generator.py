"""Procedural Content Generation of level terrain.

Two generators are available:

* **rooms** - random non-overlapping rooms joined by L-shaped corridors, extra loop corridors
  (so several routes exist) and pillar obstacles inside large rooms.
* **caves** - cellular automaton (random fill + smoothing), then the largest cavern is kept.

Both finish with the same post-processing: the largest region is kept, start and exit are chosen
with a double BFS sweep (far apart), and the result is rejected/regenerated if the route between
them is too short. Complexity: O(W*H) per generation attempt (plus O(W*H) BFS sweeps).
"""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.bfs import bfs_reachable
from algorithms.graph import GridGraph
from game.level import Level, LevelSettings
from game.tiles import Pos, Terrain
from generation.carving import keep_largest_region


class MapGenerationError(RuntimeError):
    """Raised when no acceptable map could be produced."""


class MapGenerator:
    """Creates the empty terrain (walls, rooms, corridors) of a level."""

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng or random.Random()

    # ------------------------------------------------------------------ public API
    def generate(self, settings: LevelSettings, max_attempts: int = 40) -> Level:
        """Generate a terrain-only level with start and exit chosen."""
        for attempt in range(max_attempts):
            style = settings.style
            if style == "auto":
                style = "rooms" if self.rng.random() < 0.65 else "caves"
            grid = self._rooms(settings) if style == "rooms" else self._caves(settings)
            keep_largest_region(grid)
            floor = int((grid == Terrain.FLOOR).sum())
            if floor < settings.width * settings.height * 0.28:
                continue
            picked = self._pick_start_exit(grid)
            if picked is None:
                continue
            start, exit_pos, dist = picked
            if dist < (settings.width + settings.height) * 0.6:
                continue
            level = Level(grid, start, exit_pos, settings)
            level.meta.update({"style": style, "attempts": attempt + 1, "seed": settings.seed})
            return level
        raise MapGenerationError("Could not generate an acceptable map; try other settings")

    # ------------------------------------------------------------------ rooms & corridors
    def _rooms(self, s: LevelSettings) -> np.ndarray:
        rng, h, w = self.rng, s.height, s.width
        grid = np.ones((h, w), dtype=np.int8)
        rooms: List[Tuple[int, int, int, int]] = []  # r0, c0, r1, c1 inclusive
        target = max(4, (h * w) // 55)
        for _ in range(target * 12):
            if len(rooms) >= target:
                break
            rh, rw = rng.randint(3, max(3, min(7, h // 3))), rng.randint(3, max(3, min(7, w // 3)))
            r0, c0 = rng.randint(1, h - rh - 1), rng.randint(1, w - rw - 1)
            r1, c1 = r0 + rh - 1, c0 + rw - 1
            overlap = False
            for (a, b, c, d) in rooms:
                if not (r1 + 1 < a or r0 - 1 > c or c1 + 1 < b or c0 - 1 > d):
                    overlap = True
                    break
            if overlap:
                continue
            rooms.append((r0, c0, r1, c1))
            grid[r0:r1 + 1, c0:c1 + 1] = Terrain.FLOOR
        if len(rooms) < 2:
            return grid
        centers = [((a + c) // 2, (b + d) // 2) for a, b, c, d in rooms]
        # connect rooms in a nearest-neighbour chain
        order = [0]
        left = set(range(1, len(rooms)))
        while left:
            cur = centers[order[-1]]
            nxt = min(left, key=lambda i: abs(centers[i][0] - cur[0]) + abs(centers[i][1] - cur[1]))
            order.append(nxt)
            left.remove(nxt)
        for i in range(len(order) - 1):
            self._corridor(grid, centers[order[i]], centers[order[i + 1]])
        # extra loops -> multiple paths
        for _ in range(max(1, len(rooms) // 2)):
            a, b = rng.sample(range(len(rooms)), 2)
            self._corridor(grid, centers[a], centers[b])
        # pillars inside big rooms (obstacles)
        for (a, b, c, d) in rooms:
            if c - a >= 4 and d - b >= 4:
                for _ in range(rng.randint(1, 3)):
                    pr, pc = rng.randint(a + 1, c - 1), rng.randint(b + 1, d - 1)
                    grid[pr, pc] = Terrain.WALL
        return grid

    def _corridor(self, grid: np.ndarray, a: Pos, b: Pos) -> None:
        """Carve an L-shaped corridor (random bend) between two cells."""
        rng = self.rng
        (r0, c0), (r1, c1) = a, b
        if rng.random() < 0.5:
            self._hline(grid, r0, c0, c1)
            self._vline(grid, c1, r0, r1)
        else:
            self._vline(grid, c0, r0, r1)
            self._hline(grid, r1, c0, c1)

    @staticmethod
    def _hline(grid: np.ndarray, r: int, c0: int, c1: int) -> None:
        for c in range(min(c0, c1), max(c0, c1) + 1):
            grid[r, c] = Terrain.FLOOR

    @staticmethod
    def _vline(grid: np.ndarray, c: int, r0: int, r1: int) -> None:
        for r in range(min(r0, r1), max(r0, r1) + 1):
            grid[r, c] = Terrain.FLOOR

    # ------------------------------------------------------------------ cellular caves
    def _caves(self, s: LevelSettings) -> np.ndarray:
        rng, h, w = self.rng, s.height, s.width
        grid = np.array([[Terrain.WALL if rng.random() < 0.43 else Terrain.FLOOR for _ in range(w)]
                         for _ in range(h)], dtype=np.int8)
        for _ in range(4):
            new = grid.copy()
            for r in range(1, h - 1):
                for c in range(1, w - 1):
                    walls = int((grid[r - 1:r + 2, c - 1:c + 2] == Terrain.WALL).sum())
                    new[r, c] = Terrain.WALL if walls >= 5 else Terrain.FLOOR
            grid = new
        grid[0, :] = grid[-1, :] = Terrain.WALL
        grid[:, 0] = grid[:, -1] = Terrain.WALL
        return grid

    # ------------------------------------------------------------------ start / exit
    def _pick_start_exit(self, grid: np.ndarray) -> Optional[Tuple[Pos, Pos, int]]:
        h, w = grid.shape
        g = GridGraph(w, h, (grid == Terrain.FLOOR).tolist())
        floor = [(int(r), int(c)) for r, c in zip(*np.nonzero(grid == Terrain.FLOOR))]
        if len(floor) < 20:
            return None
        seed_cell = self.rng.choice(floor)
        first = bfs_reachable(g, seed_cell)
        a = max(first.dist, key=lambda p: (first.dist[p], self.rng.random()))
        second = bfs_reachable(g, a)
        far = max(second.dist.values())
        candidates = [p for p, d in second.dist.items() if d >= far - 2]
        b = self.rng.choice(candidates)
        return a, b, second.dist[b]

"""Level factories used by the experiments."""
from __future__ import annotations

import random
from typing import Optional

from agents.system import AgentSystem
from game.level import EnemySpec, Level, LevelSettings
from game.tiles import EnemyType
from generation.map_generator import MapGenerator
from generation.placement import build_patrol_lane


def agent_level(settings: LevelSettings, seed: int, system: Optional[AgentSystem] = None) -> Level:
    """The level the agents produce *before* optimisation (generator + enemy agent + puzzle agent)."""
    system = system or AgentSystem()
    lv = MapGenerator(random.Random(seed)).generate(settings)
    rng = random.Random(seed + 1)
    system.enemy.place_enemies(lv, rng, settings.n_enemies)
    system.enemy.place_traps(lv, rng, settings.resolved_traps)
    system.puzzle.place_puzzles(lv, random.Random(seed + 2), settings.n_puzzles, settings.n_objectives,
                                settings.resolved_coins)
    return lv


def random_level(settings: LevelSettings, seed: int) -> Level:
    """Baseline *random* generation: same terrain, but every entity is dropped on a random floor cell with
    no fairness, solvability or reachability reasoning."""
    rng = random.Random(seed)
    lv = MapGenerator(rng).generate(settings)
    rng = random.Random(seed + 99)
    cells = [p for p in lv.floor_cells() if p not in (lv.start, lv.exit)]
    rng.shuffle(cells)

    def take() -> tuple:
        return cells.pop()

    for _ in range(settings.n_enemies):
        kind = rng.choice(list(EnemyType))
        pos = take()
        lane = build_patrol_lane(lv, pos, rng) if kind == EnemyType.PATROL else []
        if kind == EnemyType.PATROL and not lane:
            kind = EnemyType.GUARD
        lv.enemies.append(EnemySpec(pos, kind, lane))
    for _ in range(settings.resolved_traps):
        lv.traps.add(take())
    for kid in range(settings.n_puzzles):
        lv.doors[take()] = kid
        lv.keys[take()] = kid
    for _ in range(settings.n_objectives):
        lv.orbs.add(take())
    for _ in range(settings.resolved_coins):
        lv.coins.add(take())
    return lv

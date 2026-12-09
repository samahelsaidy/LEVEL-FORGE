"""Tests for the game engine, bot player, persistence and the PCG."""
import json
import os
import random

import pytest

from game.engine import GameEngine, GameStatus
from game.level import Level, LevelSettings
from game.persistence import LevelFormatError, list_saved_levels, load_level, save_level
from game.simulation import simulate_playthrough
from game.tiles import EnemyType
from generation.map_generator import MapGenerator
from tests.helpers import LOCKED_OK, OPEN_ROOM, level_from_ascii
from tests.test_agents import build_level


def test_player_moves_and_walls_block():
    lv = level_from_ascii(OPEN_ROOM)
    e = GameEngine(lv)
    e.move(-1, 0)
    assert e.player == lv.start and e.turn == 0          # wall bump costs no turn
    e.move(0, 1)
    assert e.player == (1, 2) and e.turn == 1


def test_win_requires_objectives():
    rows = ["###########", "#S.o....X.#", "###########"]
    lv = level_from_ascii(rows)
    e = GameEngine(lv)
    for _ in range(7):
        e.move(0, 1)
    assert e.status == GameStatus.PLAYING and e.objectives_remaining == 0 or e.player == lv.exit
    # collect orb first (it is on the way) then exit
    e.reset()
    for _ in range(7):
        e.move(0, 1)
    assert e.status == GameStatus.WON


def test_exit_locked_until_orbs_collected():
    rows = ["###########", "#S.....X..#", "#.........#", "#...o.....#", "###########"]
    lv = level_from_ascii(rows)
    e = GameEngine(lv)
    for _ in range(6):
        e.move(0, 1)
    assert e.player == lv.exit and e.status == GameStatus.PLAYING
    assert any("locked" in ev.lower() for ev in e.events)


def test_door_needs_key_then_opens():
    lv = level_from_ascii(LOCKED_OK)
    e = GameEngine(lv)
    for _ in range(4):
        e.move(0, 1)           # walks over the key at col 3
    assert 0 in e.keys
    for _ in range(4):
        e.move(0, 1)
    assert e.player[1] >= 8
    e2 = GameEngine(lv)
    for _ in range(6):
        e2.move(0, 1)
    # without detour the key is on the way here, so test the locked message directly
    lv2 = level_from_ascii(["############", "#S.....A.X.#", "############"])
    lv2.keys[(1, 9)] = 0
    e3 = GameEngine(lv2)
    for _ in range(5):
        e3.move(0, 1)
    ev = e3.move(0, 1)
    assert e3.player == (1, 6) and any("locked" in x.lower() for x in ev)


def test_trap_costs_a_life():
    rows = ["###########", "#S.^.....X#", "###########"]
    lv = level_from_ascii(rows)
    e = GameEngine(lv, lives=3)
    e.move(0, 1); e.move(0, 1)
    assert e.lives == 2


def test_patrol_moves_and_hits_player():
    rows = ["###############", "#S............#", "#.............#", "#............X#", "###############"]
    lv = level_from_ascii(rows)
    from game.level import EnemySpec
    lv.enemies.append(EnemySpec((1, 5), EnemyType.PATROL, [(1, 4), (1, 5), (1, 6), (1, 7)]))
    e = GameEngine(lv, lives=3)
    start = e.enemies[0].pos
    e.wait()
    assert e.enemies[0].pos != start
    for _ in range(12):
        e.move(0, 1) if e.status == GameStatus.PLAYING and e.player[1] < 12 else None
    assert e.hits >= 1


def test_guard_hurts_adjacent_player_and_lose_state():
    rows = ["###########", "#S..G.....#", "#.........#", "#........X#", "###########"]
    lv = level_from_ascii(rows)
    e = GameEngine(lv, lives=1)
    e.move(0, 1); e.move(0, 1)       # now adjacent to guard
    assert e.status == GameStatus.LOST and e.lives == 0


def test_chaser_follows_player():
    rows = ["###############", "#S............#", "#.............#", "#.............#", "#............X#",
            "###############"]
    lv = level_from_ascii(rows)
    from game.level import EnemySpec
    lv.enemies.append(EnemySpec((1, 7), EnemyType.CHASER))
    e = GameEngine(lv, lives=3)
    d0 = abs(e.enemies[0].pos[1] - e.player[1])
    for _ in range(4):
        e.wait()
    assert abs(e.enemies[0].pos[1] - e.player[1]) < d0


def test_engine_reset_restores_state():
    lv = build_level(1)
    e = GameEngine(lv, seed=2)
    for d in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        e.move(*d)
    e.reset()
    assert e.player == lv.start and e.turn == 0 and e.lives == lv.settings.lives and not e.keys


@pytest.mark.parametrize("seed", [2, 3, 5])
def test_optimized_level_is_completable_by_bot(seed):
    """The playtest feedback loop must deliver levels that the simulated player can actually finish."""
    from agents.coordinator_agent import PipelineConfig
    from agents.system import AgentSystem
    res = AgentSystem().coordinator.run_pipeline(LevelSettings(seed=seed, difficulty="easy"),
                                                 PipelineConfig(max_generations=30, population_size=14))
    assert res.final_report.valid
    assert res.final_report.simulation["win_rate"] > 0


# ------------------------------------------------------------------ persistence
def test_save_load_roundtrip(tmp_path):
    lv = build_level(4, "hard")
    path = save_level(lv, str(tmp_path / "sub" / "a.json"), {"quality": 91.2})
    back = load_level(path)
    assert back.fingerprint() == lv.fingerprint()
    assert back.settings.difficulty == "hard" and back.meta["quality"] == 91.2
    assert list_saved_levels(str(tmp_path / "sub")) == [path]


def test_load_errors_are_explicit(tmp_path):
    with pytest.raises(LevelFormatError):
        load_level(str(tmp_path / "missing.json"))
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(LevelFormatError):
        load_level(str(bad))
    bad.write_text(json.dumps({"grid": ["##", "#"], "start": [0, 0], "exit": [0, 1]}))
    with pytest.raises(LevelFormatError):
        load_level(str(bad))


# ------------------------------------------------------------------ PCG
@pytest.mark.parametrize("style", ["rooms", "caves"])
@pytest.mark.parametrize("size", [15, 21, 31])
def test_generator_makes_connected_levels(style, size):
    from algorithms.bfs import bfs_reachable
    from algorithms.level_graph import level_graph
    s = LevelSettings(width=size, height=size, seed=3, style=style)
    lv = MapGenerator(random.Random(3)).generate(s)
    reach = bfs_reachable(level_graph(lv), lv.start)
    assert lv.exit in reach.dist and len(reach.dist) == lv.n_floor()


def test_generator_is_deterministic():
    s = LevelSettings(seed=9)
    a = MapGenerator(random.Random(9)).generate(s)
    b = MapGenerator(random.Random(9)).generate(s)
    assert a.fingerprint() == b.fingerprint()


def test_settings_validation():
    with pytest.raises(ValueError):
        LevelSettings(difficulty="nightmare")
    with pytest.raises(ValueError):
        LevelSettings(width=5)


def test_shipped_sample_levels_load_validate_and_are_playable():
    """Every sample level in levels/ must load with the current code, validate, and be completable."""
    import glob
    from algorithms.validation import LevelValidator
    files = sorted(glob.glob(os.path.join(os.path.dirname(os.path.dirname(__file__)), "levels", "sample_*.json")))
    assert len(files) >= 5
    for path in files:
        lv = load_level(path)
        assert LevelValidator().validate(lv).valid, path
        assert any(simulate_playthrough(lv, seed=s).won for s in range(3)), path

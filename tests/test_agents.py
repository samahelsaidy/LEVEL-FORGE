"""Tests for agent communication, placement agents, tester and the coordinator workflow."""
import random

import pytest

from agents.coordinator_agent import PipelineConfig, STAGES
from agents.names import ENEMY, GENERATOR, OPTIMIZER, PUZZLE, TESTER
from agents.system import AgentSystem
from algorithms.solver import solve_level
from algorithms.validation import LevelValidator
from communication.message import Message, MessageType
from communication.message_bus import MessageBus, UnknownAgentError
from game.level import LevelSettings
from generation.map_generator import MapGenerator
from tests.helpers import SEALED, level_from_ascii


def build_level(seed: int, difficulty: str = "medium", size: int = 21, system: AgentSystem | None = None):
    system = system or AgentSystem()
    s = LevelSettings(seed=seed, difficulty=difficulty, width=size, height=size)
    lv = MapGenerator(random.Random(seed)).generate(s)
    rng = random.Random(seed)
    system.enemy.place_enemies(lv, rng, s.n_enemies)
    system.enemy.place_traps(lv, rng, s.resolved_traps)
    system.puzzle.place_puzzles(lv, rng, s.n_puzzles, s.n_objectives, s.resolved_coins)
    return lv


# ------------------------------------------------------------------ communication
def test_bus_request_reply_and_counters():
    system = AgentSystem()
    s = LevelSettings(seed=1)
    reply = system.coordinator.request(GENERATOR, MessageType.GENERATE_REQUEST, {"settings": s, "seed": 1})
    assert reply.type == MessageType.LEVEL_READY and reply.reply_to is not None
    assert system.coordinator.sent_count == 1 and system.generator.received_count == 1
    assert system.generator.sent_count == 1 and system.coordinator.received_count == 1
    assert [m.type for m in system.bus.log] == [MessageType.GENERATE_REQUEST, MessageType.LEVEL_READY]


def test_bus_unknown_receiver_and_unhandled_type():
    system = AgentSystem()
    with pytest.raises(UnknownAgentError):
        system.bus.request(Message("x", "nobody", MessageType.TEST_REQUEST))
    reply = system.bus.request(Message(system.coordinator.name, GENERATOR, MessageType.TEST_REQUEST, {}))
    assert reply.type == MessageType.ERROR


def test_agent_errors_become_error_messages():
    system = AgentSystem()
    reply = system.bus.request(Message(system.coordinator.name, TESTER, MessageType.TEST_REQUEST, {}))  # no level
    assert reply.type == MessageType.ERROR and "KeyError" in reply.payload["error"]


def test_bus_observers_see_every_message():
    system = AgentSystem()
    seen = []
    system.bus.subscribe(seen.append)
    system.coordinator.request(GENERATOR, MessageType.GENERATE_REQUEST, {"settings": LevelSettings(), "seed": 2})
    assert len(seen) == 2


# ------------------------------------------------------------------ enemy placement
@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
@pytest.mark.parametrize("seed", range(6))
def test_enemy_placement_is_fair(difficulty, seed):
    lv = build_level(seed, difficulty)
    v = LevelValidator().validate(lv)
    bad = [c for c in v.codes() if c in ("ENEMY_NEAR_START", "ENEMY_BAD_TILE", "ENEMY_BLOCKS_PATH",
                                          "ENTITY_OVERLAP", "ENTITY_IN_WALL")]
    assert not bad, bad
    assert len(lv.enemies) >= 1


def test_enemy_agent_fix_removes_unfair_enemy():
    system = AgentSystem()
    rows = ["###############", "#SC...........#", "#.............#", "#............X#", "###############"]
    lv = level_from_ascii(rows)
    assert not LevelValidator().validate(lv).valid
    system.enemy.fix_enemies(lv, random.Random(0))
    v = LevelValidator().validate(lv)
    assert not v.has("ENEMY_NEAR_START")


# ------------------------------------------------------------------ puzzles
@pytest.mark.parametrize("seed", range(12))
def test_puzzles_always_solvable(seed):
    lv = build_level(seed, "hard", 21)
    s = solve_level(lv)
    assert s.solvable, f"seed {seed} not solvable"
    assert set(lv.doors.values()) <= set(lv.keys.values())
    assert len(lv.orbs) >= 1


def test_puzzle_agent_repairs_broken_puzzle():
    system = AgentSystem()
    lv = build_level(3, "medium", system=system)
    # break: put a key behind its own door
    if lv.doors:
        (dpos, kid) = next(iter(lv.doors.items()))
        for kpos in [p for p, i in lv.keys.items() if i == kid]:
            del lv.keys[kpos]
        lv.keys[lv.exit] = kid if lv.exit not in lv.keys else kid
        lv.coins.discard(lv.exit)
        broken = not solve_level(lv, plan=False).solvable
        changed = system.puzzle.repair(lv, random.Random(1))
        assert solve_level(lv, plan=False).solvable
        assert changed == broken


# ------------------------------------------------------------------ tester
def test_tester_report_contains_real_measurements():
    system = AgentSystem()
    lv = build_level(2, system=system)
    rep = system.tester.test_level(lv, simulate=True, sim_runs=2)
    assert rep.valid and rep.exit_reachable and rep.solvable
    assert rep.pathfinding["A*"]["cost"] == rep.pathfinding["BFS"]["cost"] == rep.pathfinding["Dijkstra"]["cost"]
    assert rep.pathfinding["A*"]["nodes"] <= rep.pathfinding["BFS"]["nodes"] + 1
    assert rep.valid_paths >= 1 and rep.route_length > 0 and rep.simulation["runs"] == 2


def test_tester_flags_unreachable_exit():
    system = AgentSystem()
    rep = system.tester.test_level(level_from_ascii(SEALED), simulate=True)
    assert not rep.valid and "EXIT_UNREACHABLE" in rep.issue_codes()
    assert rep.fitness.total < 0.2


# ------------------------------------------------------------------ full pipeline
def test_full_pipeline_messages_and_result():
    system = AgentSystem()
    stages = []
    system.coordinator.on_stage = lambda n, st, d: stages.append((n, st))
    res = system.coordinator.run_pipeline(LevelSettings(seed=3), PipelineConfig(max_generations=12,
                                                                                population_size=12))
    assert res.accepted and res.final_report.valid
    assert res.final_report.fitness.total >= res.initial_report.fitness.total
    types = {m.type for m in system.bus.log}
    assert {MessageType.GENERATE_REQUEST, MessageType.PLACE_ENEMIES, MessageType.PLACE_PUZZLES,
            MessageType.TEST_REQUEST, MessageType.OPTIMIZE_REQUEST, MessageType.EVALUATE_POPULATION,
            MessageType.PROGRESS, MessageType.DECISION} <= types
    done = {n for n, st in stages if st == "done"}
    assert set(STAGES) <= done | {"Re-test"} or set(STAGES) - done <= {"Re-test"}
    # every agent took part in the conversation
    for a in system.agents:
        assert a.sent_count + a.received_count > 0, a.name


def test_pipeline_stops_at_max_generations():
    system = AgentSystem()
    cfg = PipelineConfig(max_generations=5, generations_per_round=5, min_first_generations=0,
                         target_quality=2.0, population_size=8, max_attempts=1)
    res = system.coordinator.run_pipeline(LevelSettings(seed=4), cfg)
    assert res.generations_used <= 5


def test_pipeline_stops_early_when_target_met():
    system = AgentSystem()
    cfg = PipelineConfig(target_quality=0.0, min_first_generations=0, population_size=8)
    res = system.coordinator.run_pipeline(LevelSettings(seed=6), cfg)
    assert res.generations_used == 0 and res.accepted


def test_pipeline_never_accepts_invalid_level(monkeypatch):
    """If the final level has errors the coordinator must reject it."""
    system = AgentSystem()
    original = system.tester.test_level

    def broken(level, **kw):
        rep = original(level, **kw)
        rep.valid = False
        rep.fitness.valid = False
        return rep

    monkeypatch.setattr(system.tester, "test_level", broken)
    cfg = PipelineConfig(max_generations=2, generations_per_round=2, population_size=6, max_attempts=2,
                         min_first_generations=0)
    res = system.coordinator.run_pipeline(LevelSettings(seed=7), cfg)
    assert not res.accepted

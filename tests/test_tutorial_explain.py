"""Tests for the tutorial level, the plain-English message translation and the new coordinator entry points."""
from agents.coordinator_agent import PipelineConfig
from agents.system import AgentSystem
from algorithms.solver import solve_level
from algorithms.validation import LevelValidator
from communication.message import Message, MessageType
from game.engine import GameEngine, GameStatus
from game.level import LevelSettings
from game.simulation import BotPlayer, simulate_playthrough
from generation.tutorial import build_tutorial_level, tutorial_settings
from gui.explain import PLAIN_ISSUES, RESPONSIBILITIES, explain_message, plain_issue


# ------------------------------------------------------------------ tutorial level
def test_tutorial_level_is_valid_small_and_simple():
    lv = build_tutorial_level(use_cache=False)
    v = LevelValidator().validate(lv)
    assert v.valid and not v.errors
    assert (lv.width, lv.height) == (15, 15) and lv.settings.difficulty == "easy"
    assert len(lv.enemies) == 1 and not lv.traps
    assert len(lv.keys) == 1 and len(lv.doors) >= 1 and len(lv.orbs) == 1     # key/door mechanic is included
    assert solve_level(lv).solvable


def test_tutorial_is_deterministic_and_winnable_in_the_real_engine():
    a, b = build_tutorial_level(use_cache=False), build_tutorial_level(use_cache=False)
    assert a.fingerprint() == b.fingerprint()
    # the simulated player (real GameEngine, real enemy behaviour) wins every run - no fake victory
    assert all(simulate_playthrough(a, seed=s).won for s in range(5))


def test_tutorial_is_built_by_the_agents_through_messages():
    system = AgentSystem()
    level, report = system.coordinator.generate_only(tutorial_settings(1), seed=1037, test=False)
    assert report is None
    types = [m.type for m in system.bus.log]
    assert types == [MessageType.GENERATE_REQUEST, MessageType.LEVEL_READY, MessageType.PLACE_ENEMIES,
                     MessageType.ENEMIES_PLACED, MessageType.PLACE_PUZZLES, MessageType.PUZZLES_PLACED]


# ------------------------------------------------------------------ coordinator entry points
def test_generate_only_can_skip_the_test_and_test_level_goes_through_the_tester():
    system = AgentSystem()
    level, report = system.coordinator.generate_only(LevelSettings(seed=5), test=False)
    assert report is None and MessageType.TEST_REQUEST not in {m.type for m in system.bus.log}
    rep = system.coordinator.test_level(level, PipelineConfig())
    assert rep.valid and rep.simulation                       # full test includes simulated playthroughs
    assert system.bus.count(MessageType.TEST_REPORT) == 1
    assert system.tester.received_count == 1


# ------------------------------------------------------------------ hint
def test_hint_route_starts_at_player_and_never_moves_or_changes_the_game():
    lv = build_tutorial_level(use_cache=False)
    e = GameEngine(lv, seed=0)
    before = (e.player, e.turn, e.lives, set(e.keys), set(e.orbs))
    path = BotPlayer(e).suggest_route()
    assert len(path) > 1 and path[0] == e.player
    assert (e.player, e.turn, e.lives, set(e.keys), set(e.orbs)) == before
    assert e.status == GameStatus.PLAYING


def test_hint_leads_towards_a_real_target():
    lv = build_tutorial_level(use_cache=False)
    e = GameEngine(lv, seed=0)
    end = BotPlayer(e).suggest_route()[-1]
    assert end in lv.orbs or end in lv.keys or end == lv.exit


# ------------------------------------------------------------------ plain-English translation
def test_every_real_message_has_a_readable_description():
    system = AgentSystem()
    system.coordinator.run_pipeline(LevelSettings(seed=3, width=15, height=15, difficulty="easy", n_enemies=1,
                                                  n_puzzles=1, n_objectives=1),
                                    PipelineConfig(max_generations=8, population_size=8))
    assert len(system.bus.log) > 20
    for m in system.bus.log:
        ex = explain_message(m)
        assert ex.readable and "<Level" not in ex.readable and "<TestReport" not in ex.readable, m.summary()
        assert m.sender.replace(" Agent", "") in ex.readable or m.type == MessageType.PROGRESS


def test_explanations_use_real_payload_values():
    system = AgentSystem()
    lv, _ = system.coordinator.generate_only(LevelSettings(seed=2, n_enemies=2, n_puzzles=1), test=False)
    by_type = {m.type: m for m in system.bus.log}
    placed = explain_message(by_type[MessageType.ENEMIES_PLACED]).action
    assert f"Placed {len(lv.enemies)} enem" in placed
    puzzles = explain_message(by_type[MessageType.PUZZLES_PLACED]).action
    assert f"{len(set(lv.keys.values()))} key" in puzzles and "solved" in puzzles
    created = explain_message(by_type[MessageType.LEVEL_READY]).action
    assert str(lv.meta["style"]) in created


def test_explain_failed_test_report_and_error_messages():
    system = AgentSystem()
    from tests.helpers import SEALED, level_from_ascii
    rep = system.tester.test_level(level_from_ascii(SEALED), simulate=False)
    msg = Message("Tester Agent", "Coordinator Agent", MessageType.TEST_REPORT, {"report": rep})
    ex = explain_message(msg)
    assert ex.failed and "INVALID" in ex.action and "can NOT be reached" in ex.action
    err = explain_message(Message("Tester Agent", "Coordinator Agent", MessageType.ERROR, {"error": "boom"}))
    assert err.failed and "boom" in err.readable


def test_all_agents_have_plain_responsibilities_and_issue_texts():
    system = AgentSystem()
    assert {a.name for a in system.agents} == set(RESPONSIBILITIES)
    assert plain_issue({"code": "EXIT_UNREACHABLE", "message": "x"}) == PLAIN_ISSUES["EXIT_UNREACHABLE"]
    assert plain_issue({"code": "SOMETHING_NEW", "message": "fallback text"}) == "fallback text"

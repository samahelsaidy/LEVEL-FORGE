"""Headless GUI tests (Qt "offscreen" platform) for the three-page interface.

These run on any OS, but they are NOT a substitute for trying the application on a real Windows desktop.
"""
import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from agents.coordinator_agent import PipelineConfig
from app_config import AppConfig, load_config
from game.engine import GameStatus
from game.level import LevelSettings
from game.persistence import LevelFormatError
from gui import theme
from gui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    a.setStyleSheet(theme.STYLESHEET)
    return a


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_idle(w, timeout: float = 90.0) -> None:
    t0 = time.time()
    while w.state.busy and time.time() - t0 < timeout:
        wait(30)
    wait(60)
    assert not w.state.busy, "operation did not finish"


@pytest.fixture()
def window(app):
    cfg = AppConfig(LevelSettings(width=15, height=15, difficulty="easy", n_enemies=1, n_puzzles=1, n_objectives=1,
                                  seed=7), PipelineConfig(max_generations=12, population_size=10))
    w = MainWindow(cfg)
    w.show()
    yield w
    w.close()


def buttons(w):
    c = w.pages["create"]
    return {"generate": c.btn_gen, "test": c.btn_test, "optimize": c.btn_opt, "save": c.btn_save, "play": c.btn_play}


# ------------------------------------------------------------------ navigation / defaults
def test_exactly_three_pages_and_starts_on_create_level(window):
    assert list(window.pages) == ["create", "agents", "play"]
    assert [b.text().strip() for b in window.nav_buttons.values()] == ["Create Level", "Agents", "Play"]
    assert window.current_page() == "create" and window.pages["create"].isVisible()
    for key in ("agents", "play", "create"):
        window.navigate(key, animate=False)
        wait(30)
        assert window.current_page() == key and window.pages[key].isVisible()
    with pytest.raises(KeyError):
        window.navigate("dashboard")


def test_navigation_buttons_never_take_keyboard_focus(window):
    assert all(b.focusPolicy() == Qt.NoFocus for b in window.nav_buttons.values())


def test_default_settings_are_the_beginner_defaults(window):
    c = window.pages["create"]
    s = c.read_settings()
    assert (s.width, s.height, s.difficulty, s.n_enemies, s.n_puzzles) == (15, 15, "easy", 1, 1)
    assert not c.adv.isVisible()                               # advanced settings are collapsed by default
    c.adv_toggle.setChecked(True)
    assert c.adv.isVisible()


def test_shipped_config_gives_beginner_defaults_in_the_gui(app):
    w = MainWindow(load_config())
    c = w.pages["create"]
    assert c.size.currentText().startswith("Small") and c.difficulty.currentText() == "Easy"
    assert (c.enemies.value(), c.puzzles.value()) == (1, 1)
    w.close()


def test_settings_never_produce_invalid_configurations(window):
    c = window.pages["create"]
    c.size.setCurrentIndex(0)
    assert c.enemies.maximum() == 6 and c.puzzles.maximum() == 2
    c.enemies.setValue(99); c.puzzles.setValue(99)
    s = c.read_settings()
    assert s.n_enemies == 6 and s.n_puzzles == 2 and s.width == 15
    c.size.setCurrentIndex(1)
    assert c.read_settings().width == 21 and c.enemies.maximum() == 10


# ------------------------------------------------------------------ generation / test / optimization workflow
def test_buttons_follow_the_workflow_prerequisites(window):
    b = buttons(window)
    assert b["generate"].isEnabled()
    assert not any(b[k].isEnabled() for k in ("test", "optimize", "save", "play"))
    b["generate"].click()
    assert not b["generate"].isEnabled()                       # disabled while the agents work
    wait_idle(window)
    assert all(b[k].isEnabled() for k in ("generate", "test", "save", "play")) and not b["optimize"].isEnabled()
    b["test"].click(); wait_idle(window)
    assert b["optimize"].isEnabled()
    b["generate"].click(); wait_idle(window)                   # a new level resets the test/optimize progress
    assert not b["optimize"].isEnabled() and window.state.report is None


def test_generate_creates_a_level_through_the_agents(window):
    st = window.state
    buttons(window)["generate"].click(); wait_idle(window)
    lv = st.level
    assert lv is not None and (lv.width, lv.height) == (15, 15) and lv.settings.difficulty == "easy"
    assert len(lv.enemies) <= 1 and st.level_valid
    types = [r.type for r in st.records]
    assert types[:2] == ["GENERATE_REQUEST", "LEVEL_READY"] and "ENEMIES_PLACED" in types and "PUZZLES_PLACED" in types
    assert "TEST_REQUEST" not in types                         # generating does not test
    assert len(st.records) == st.system.bus.count()            # GUI records == real MessageBus traffic
    assert window.pages["create"].stack.currentIndex() == 1    # the map is shown


def test_test_level_shows_real_report_values(window):
    st, c = window.state, window.pages["create"]
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    rep = st.report
    assert rep is not None and rep.simulation                  # full test: includes simulated playthroughs
    assert c.v_quality.text() == f"{rep.quality:.0f} / 100"
    assert c.v_issues.text() == str(rep.n_issues)
    assert c.v_exit.text() == ("Yes" if rep.exit_reachable else "No")
    assert c.v_verdict.text() == ("VALID" if rep.valid else "INVALID")
    assert "TEST_REPORT" in [r.type for r in st.records]


def test_invalid_level_is_reported_honestly_and_cannot_be_played(window):
    from tests.helpers import SEALED, level_from_ascii
    st, c = window.state, window.pages["create"]
    st._set_level(level_from_ascii(SEALED))                    # a level whose exit is unreachable
    assert not st.can_play and not c.btn_play.isEnabled()
    c.btn_test.click(); wait_idle(window)
    assert c.v_verdict.text() == "INVALID" and c.v_exit.text() == "No"
    assert "cannot reach the exit" in c.v_explain.text()


def test_optimize_shows_real_before_after_values(window):
    st, c = window.state, window.pages["create"]
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    buttons(window)["optimize"].click(); wait_idle(window)
    o, res = st.optimization, st.result
    assert o is not None and res is not None
    assert o.initial_quality == res.initial_report.quality and o.final_quality == res.final_report.quality
    assert o.generations == res.generations_used and o.final_valid == res.final_report.valid
    assert c.o_before.text() == f"{o.initial_quality:.1f}" and c.o_after.text() == f"{o.final_quality:.1f}"
    assert c.o_gain.text() == f"{o.improvement:+.1f} points" and c.o_gens.text() == str(o.generations)
    assert c.o_valid.text() == ("Valid" if o.final_valid else "Invalid")
    assert o.final_quality >= o.initial_quality - 1e-9 or "lower" in c.o_note.text()
    assert len(st.ga_history) >= 1 and int(st.ga_history[-1]["generation"]) >= 1    # real GA progress was recorded
    assert c.btn_before.isVisible() and c.btn_after.isVisible()     # before/after toggle appears
    assert c.steps.chips["Play"].property("chip") == "active"


def test_no_improvement_is_reported_honestly(window):
    """If the optimizer cannot improve a level, the page must say so instead of claiming success."""
    st, c = window.state, window.pages["create"]
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    buttons(window)["optimize"].click(); wait_idle(window)
    o = st.optimization
    o.final_quality = o.initial_quality                        # simulate an unchanged result
    c._refresh_optimization()
    assert "No improvement" in c.o_note.text() and c.o_gain.text() == "+0.0 points"


def test_state_signals_fire_on_changes(window):
    st = window.state
    seen = {"level": 0, "report": 0, "busy": []}
    st.level_changed.connect(lambda: seen.__setitem__("level", seen["level"] + 1))
    st.report_changed.connect(lambda: seen.__setitem__("report", seen["report"] + 1))
    st.busy_changed.connect(lambda b, t: seen["busy"].append(b))
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    assert seen["level"] >= 1 and seen["report"] >= 2
    assert seen["busy"] == [True, False, True, False]


def test_cannot_start_two_operations_at_once(window):
    st = window.state
    assert st.generate_level(window.pages["create"].read_settings())
    assert not st.generate_level(window.pages["create"].read_settings())     # second request refused while busy
    wait_idle(window)


# ------------------------------------------------------------------ agents page
def test_agents_page_shows_real_status_actions_and_messages(window):
    ag = window.pages["agents"]
    assert len(ag.cards) == 6
    assert all(card.pill.text() == "Waiting" for card in ag.cards.values())
    assert "No messages yet" in ag.log.toPlainText()
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    ag.refresh()
    for name in ("Coordinator Agent", "Environment Generator Agent", "Enemy Placement Agent", "Puzzle Agent",
                 "Tester Agent"):
        card = ag.cards[name]
        assert card.pill.text() == "Completed", name
        assert "Nothing yet" not in card.action.text(), name
    assert "Optimizer" in ag.cards["Optimizer Agent"].agent.name and ag.cards["Optimizer Agent"].pill.text() == "Waiting"
    text = ag.cards["Tester Agent"].action.text()
    rep = window.state.report
    assert f"quality {rep.quality:.0f}/100" in text
    log = ag.log.toPlainText()
    assert "No messages yet" not in log and "Coordinator asked Environment Generator" in log
    assert "GENERATE_REQUEST" not in log                       # technical names hidden by default
    ag.technical.setChecked(True)
    tech = ag.log.toPlainText()
    assert "GENERATE_REQUEST" in tech and "TEST_REPORT" in tech
    assert ag.count.text().startswith(f"{len(window.state.records)} messages")


def test_agents_page_hides_internal_scoring_messages_but_shows_them_in_technical_view(window):
    st, ag = window.state, window.pages["agents"]
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    buttons(window)["optimize"].click(); wait_idle(window)
    assert any(r.type == "EVALUATE_POPULATION" for r in st.records)
    plain = ag.log.toPlainText()
    assert "Generation" in plain and "EVALUATE_POPULATION" not in plain
    ag.technical.setChecked(True)
    assert "EVALUATE_POPULATION" in ag.log.toPlainText()
    assert ag.cards["Optimizer Agent"].action.text().count("generations") >= 1


# ------------------------------------------------------------------ play page
def key(w, k, text=""):
    QTest.keyClick(w, k)


def test_play_page_opens_a_tutorial_and_shows_instructions(window):
    window.navigate("play", animate=False)
    play = window.pages["play"]
    assert play.engine is not None and play.source == "tutorial"
    assert play.engine.level.meta.get("tutorial") is True
    assert not play.btn_mine.isEnabled()                       # no user level yet
    assert play.view.focusPolicy() == Qt.StrongFocus
    assert all(b.focusPolicy() == Qt.NoFocus for b in play.findChildren(QPushButton))
    assert play.banner.text() == "PLAYING"


def test_play_controls_arrows_wasd_wait_and_restart(window):
    window.navigate("play", animate=False)
    play = window.pages["play"]
    e = play.engine
    start = e.player
    moved = None
    for k in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
        QTest.keyClick(play.view, k)
        if e.player != start:
            moved = k
            break
    assert moved is not None, "no arrow key moved the player"
    assert e.turn == 1
    turn = e.turn
    QTest.keyClick(play.view, Qt.Key_Space)                    # wait: a turn passes, the player does not move
    pos = e.player
    assert e.turn == turn + 1 and e.player == pos
    back = {Qt.Key_Up: Qt.Key_S, Qt.Key_Down: Qt.Key_W, Qt.Key_Left: Qt.Key_D, Qt.Key_Right: Qt.Key_A}[moved]
    QTest.keyClick(play.view, back)                            # WASD works too
    assert e.player != pos
    QTest.keyClick(play.view, Qt.Key_R)
    assert e.turn == 0 and e.player == start and e.status == GameStatus.PLAYING


def test_play_keys_still_work_after_clicking_buttons(window):
    window.navigate("play", animate=False)
    play = window.pages["play"]
    play.btn_restart.click()                                   # buttons never take focus
    play.btn_hint.click()
    e = play.engine
    for k in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
        QTest.keyClick(play.view, k)
    assert e.turn >= 1
    # fallback: a key press delivered to the page itself is forwarded to the game
    turn = e.turn
    QTest.keyClick(play, Qt.Key_Space)
    assert e.turn == turn + 1


def test_hint_button_shows_route_without_moving_the_player(window):
    window.navigate("play", animate=False)
    play = window.pages["play"]
    e = play.engine
    before = (e.player, e.turn)
    play.btn_hint.click()
    assert len(play.view._hint) > 1 and play.view._hint[0] == e.player
    assert (e.player, e.turn) == before
    QTest.keyClick(play.view, Qt.Key_Space)                    # the hint disappears once the game moves on
    assert play.view._hint == []


def test_tutorial_can_be_won_through_the_gui(window):
    """Drive the real game through the GUI using the Hint route: collect everything and win."""
    window.navigate("play", animate=False)
    play = window.pages["play"]
    e = play.engine
    keys = {(-1, 0): Qt.Key_Up, (1, 0): Qt.Key_Down, (0, -1): Qt.Key_Left, (0, 1): Qt.Key_Right}
    for _ in range(400):
        if e.status != GameStatus.PLAYING:
            break
        play.btn_hint.click()
        path = play.view._hint
        if len(path) < 2:
            QTest.keyClick(play.view, Qt.Key_Space)
            continue
        step = path[1]
        QTest.keyClick(play.view, keys[(step[0] - e.player[0], step[1] - e.player[1])])
    assert e.status == GameStatus.WON
    assert play.banner.text() == "YOU WIN!" and "escaped" in play.message.text()
    assert e.orbs_collected == 1 and len(e.keys) == 1


def test_my_level_requires_generation_then_plays_the_created_level(window):
    play = window.pages["play"]
    buttons(window)["generate"].click(); wait_idle(window)
    assert play.btn_mine.isEnabled()
    buttons(window)["play"].click()
    assert window.current_page() == "play" and play.source == "mine"
    assert play.engine.level.fingerprint() == window.state.level.fingerprint()
    play.btn_back.click()
    assert window.current_page() == "create"
    play.btn_tutorial.click()
    assert play.source == "tutorial"


def test_game_over_state_is_shown(window):
    window.navigate("play", animate=False)
    play = window.pages["play"]
    e = play.engine
    e.lives = 0
    e.status = GameStatus.LOST
    play.sync()
    assert play.banner.text() == "GAME OVER" and "Restart" in play.message.text()
    assert not play.btn_hint.isEnabled()
    play.btn_restart.click()
    assert e.status == GameStatus.PLAYING and play.banner.text() == "PLAYING"


# ------------------------------------------------------------------ save / load through the GUI state
def test_save_and_load_roundtrip_through_state(window, tmp_path):
    st = window.state
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    path = str(tmp_path / "my level.json")                     # a path with a space, as on many Windows setups
    assert st.save_level(path) and os.path.isfile(path)
    saved = st.level.fingerprint()
    buttons(window)["generate"].click(); wait_idle(window)
    assert st.level.fingerprint() != saved
    st.load_level(path)
    assert st.level.fingerprint() == saved and st.report is None and st.level_valid
    assert window.pages["create"].btn_test.isEnabled() and not window.pages["create"].btn_opt.isEnabled()


def test_loading_a_broken_file_raises_a_clear_error(window, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    with pytest.raises(LevelFormatError):
        window.state.load_level(str(bad))
    with pytest.raises(LevelFormatError):
        window.state.load_level(str(tmp_path / "missing.json"))


def test_details_dialog_opens_with_real_data(window):
    from gui.details_dialog import DetailsDialog
    buttons(window)["generate"].click(); wait_idle(window)
    buttons(window)["test"].click(); wait_idle(window)
    buttons(window)["optimize"].click(); wait_idle(window)
    dlg = DetailsDialog(window.state, window)
    from PySide6.QtWidgets import QTableWidget
    tables = dlg.findChildren(QTableWidget)
    assert len(tables) >= 3
    assert any(t.horizontalHeaderItem(0).text() == "Algorithm" and t.rowCount() == 3 for t in tables)
    dlg.close()

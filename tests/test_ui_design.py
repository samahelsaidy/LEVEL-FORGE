"""Tests for the visual layer: theme, tile rendering, HUD, legend, stepper and agent status styling.

Headless (Qt offscreen). They check behaviour that the redesign introduced; the functional GUI tests live in
test_gui_smoke.py.
"""
import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from agents.coordinator_agent import PipelineConfig
from app_config import AppConfig
from game.level import LevelSettings
from gui import theme
from gui.level_view import LEGEND, LevelView, draw_symbol, draw_wall
from gui.legend import LegendPanel
from gui.main_window import MainWindow
from gui.widgets import HeartsStat, HudStat, MeterBar, StepBar


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    a.setStyleSheet(theme.STYLESHEET)
    return a


def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()


def wait_idle(w, timeout=90.0):
    t0 = time.time()
    while w.state.busy and time.time() - t0 < timeout:
        wait(30)
    wait(60)


@pytest.fixture()
def window(app):
    cfg = AppConfig(LevelSettings(width=15, height=15, difficulty="easy", n_enemies=1, n_puzzles=1, n_objectives=1,
                                  seed=7), PipelineConfig(max_generations=12, population_size=10))
    w = MainWindow(cfg)
    w.show()
    yield w
    w.close()


# ------------------------------------------------------------------ theme
def test_theme_assets_exist_and_are_referenced():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in ("chevron_down.png", "chevron_up.png", "chevron_down_hi.png", "chevron_up_hi.png", "check.png"):
        assert os.path.isfile(os.path.join(root, "assets", "ui", name)), name
    css = theme.build_stylesheet()
    assert "chevron_down.png" in css and "check.png" in css and "\\" not in css.split("url(")[1].split(")")[0]


def test_every_agent_has_a_distinct_identity_colour():
    from agents import names
    cols = [theme.AGENT_COLORS[n] for n in (names.COORDINATOR, names.GENERATOR, names.ENEMY, names.PUZZLE,
                                            names.TESTER, names.OPTIMIZER)]
    assert len(set(cols)) == 6


def test_text_has_strong_contrast_on_surfaces():
    def lum(hexcol):
        c = QColor(hexcol)
        f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(c.redF()) + 0.7152 * f(c.greenF()) + 0.0722 * f(c.blueF())
    def contrast(a, b):
        la, lb = sorted((lum(a), lum(b)), reverse=True)
        return (la + 0.05) / (lb + 0.05)
    for bg in (theme.BG, theme.SURFACE, theme.SURFACE2):
        assert contrast(theme.TEXT, bg) >= 7.0           # body text
        assert contrast(theme.MUTED, bg) >= 4.5          # secondary text meets WCAG AA
        assert contrast(theme.CYAN, bg) >= 7.0


# ------------------------------------------------------------------ tile rendering
@pytest.mark.parametrize("kind", [k for k, _, _ in LEGEND] + ["floor", "heart", "heart_off"])
def test_every_symbol_draws_visible_pixels(app, kind):
    img = QImage(48, 48, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    draw_symbol(p, kind, QRectF(0, 0, 48, 48))
    p.end()
    opaque = sum(1 for x in range(48) for y in range(48) if QColor(img.pixel(x, y)).alpha() > 0)
    assert opaque > 60, kind


def test_wall_bevels_only_on_exposed_edges(app):
    def render(**kw):
        img = QImage(40, 40, QImage.Format_ARGB32); img.fill(Qt.transparent)
        p = QPainter(img); draw_wall(p, QRectF(0, 0, 40, 40), **kw); p.end()
        return img
    inner = render(top_exposed=False, bottom_exposed=False)
    top = render(top_exposed=True, bottom_exposed=False)
    assert inner.pixelColor(20, 1) != top.pixelColor(20, 1)             # highlight appears only when exposed
    assert inner.pixelColor(20, 36) == top.pixelColor(20, 36)


def test_level_view_geometry_with_rulers_maps_pixels_to_cells(app):
    from tests.test_agents import build_level
    lv = build_level(3, "easy", 15)
    v = LevelView(); v.resize(500, 500); v.set_level(lv)
    v.show_rulers = True
    cell, ox, oy = v._geometry()
    assert v._cell_at(ox + cell * 3.5, oy + cell * 4.5) == (4, 3)
    assert v._cell_at(ox - 5, oy + 10) is None                             # ruler margin is outside the board
    assert 2 * v._margin() + cell * lv.width <= v.width() + 1e-6


# ------------------------------------------------------------------ widgets
def test_stepbar_marks_done_active_pending(app):
    bar = StepBar()
    bar.set_progress(False, False, False)
    assert [bar.chips[n].property("chip") for n in StepBar.STEPS] == ["active", "pending", "pending", "pending"]
    bar.set_progress(True, True, False)
    assert [bar.chips[n].property("chip") for n in StepBar.STEPS] == ["done", "done", "active", "pending"]
    assert bar.chips["Generate"].text().startswith("\u2713") and bar.chips["Optimize"].text().startswith("3")


def test_meter_clamps_and_hearts_track_lives(app):
    m = MeterBar(); m.set_value(250); assert m._value == 100.0
    m.set_value(-3); assert m._value == 0.0
    m.set_value(None); assert m._value is None
    h = HeartsStat(); h.set_lives(2, 5)
    assert h._hearts._lives == 2 and h._hearts._max == 5 and "2 of 5" in h.toolTip()
    s = HudStat("key", "Keys"); s.set_value("1 / 2", "tip")
    assert s.value.text() == "1 / 2" and s.caption.text() == "KEYS"


def test_legend_adapts_columns_to_width(app):
    leg = LegendPanel(compact=True, columns=6)
    leg.resize(700, 100); leg.show(); wait(30)
    wide = leg._columns
    leg.resize(260, 100); wait(30)
    narrow = leg._columns
    assert wide == 6 and narrow == 2 and narrow < wide
    assert len(leg._items) == len(LEGEND)


# ------------------------------------------------------------------ pages
def test_create_page_quality_meter_and_colours_follow_the_report(window):
    c = window.pages["create"]
    c.btn_gen.click(); wait_idle(window)
    c.btn_test.click(); wait_idle(window)
    rep = window.state.report
    assert c.meter._value == pytest.approx(rep.quality)
    col = theme.GREEN if rep.quality >= 80 else theme.AMBER if rep.quality >= 50 else theme.RED
    assert col in c.v_quality.styleSheet()
    c.btn_opt.click(); wait_idle(window)
    assert c.o_after.text() == f"{window.state.optimization.final_quality:.1f}"


def test_agent_cards_show_state_through_a_stylesheet_property(window):
    ag = window.pages["agents"]
    assert all(card.property("state") == "Waiting" for card in ag.cards.values())
    window.pages["create"].btn_gen.click(); wait_idle(window)
    ag.refresh()
    states = {n: card.property("state") for n, card in ag.cards.items()}
    assert states["Environment Generator Agent"] == "Completed" and states["Enemy Placement Agent"] == "Completed"
    assert states["Tester Agent"] == "Waiting"                 # the level has not been tested yet
    assert ag.cards["Tester Agent"].pill.text() == "Waiting"
    from agents import names
    assert theme.AGENT_COLORS[names.TESTER] in ag.cards[names.TESTER].styleSheet()


def test_play_hud_tracks_the_engine(window):
    window.navigate("play", animate=False)
    play = window.pages["play"]
    e = play.engine
    assert play.s_lives._hearts._lives == e.lives == e.max_lives
    assert play.s_obj.value.text() == f"0 / {len(e.level.orbs)}"
    assert play.s_keys.value.text() == f"0 / {len(set(e.level.keys.values()))}"
    e.lives -= 1                                               # the HUD mirrors the real engine state
    play.sync()
    assert play.s_lives._hearts._lives == e.lives
    e.lives = 0; e.status = type(e.status).LOST
    play.sync()
    assert play.banner.text() == "GAME OVER" and not play.btn_hint.isEnabled()
    assert theme.RED in play.banner.styleSheet()


def test_play_page_keycaps_document_the_real_controls(window):
    from PySide6.QtWidgets import QLabel
    play = window.pages["play"]
    caps = {l.text() for l in play.findChildren(QLabel) if l.objectName() == "KeyCap"}
    assert {"W", "A", "S", "D", "SPACE", "R", "\u2191", "\u2193", "\u2190", "\u2192"} <= caps


def test_top_bar_activity_indicator_reflects_busy_state(window):
    assert "AGENTS IDLE" in window.busy_label.text()
    window.pages["create"].btn_gen.click()
    assert "AGENTS WORKING" in window.busy_label.text()
    wait_idle(window)
    assert "AGENTS IDLE" in window.busy_label.text()

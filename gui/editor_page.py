"""Page 1 - Create Level: settings, generate, test, optimize, save and play, with results next to the map."""
from __future__ import annotations

import os
import random
import time
from typing import Callable, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QFrame, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
                               QScrollArea, QSpinBox, QStackedLayout, QToolButton, QVBoxLayout, QWidget)

from agents.coordinator_agent import PipelineConfig
from app_config import LEVELS_DIR
from game.level import LevelSettings
from game.persistence import LevelFormatError
from gui import theme
from gui.details_dialog import DetailsDialog
from gui.explain import plain_issue
from gui.icons import make_icon
from gui.legend import LegendPanel
from gui.level_view import LevelView
from gui.saved_levels_dialog import SavedLevelsDialog
from gui.state import AppState
from gui.explain import short
from gui.widgets import Card, MeterBar, StepBar, make_segmented, panel_title_label, rule

SIZES = {"Small (15 x 15)": 15, "Medium (21 x 21)": 21}
#: (max enemies, max puzzles) per map size - keeps the settings inside what the generator can place fairly.
LIMITS = {15: (6, 2), 21: (10, 3)}
DIFFICULTIES = ["easy", "medium", "hard"]

NEXT_STEP = {
    "start": "Welcome! Choose a few settings on the left, then press <b>Generate Level</b>.",
    "generated": "Level created. Next: press <b>Test Level</b> so the Tester Agent can check that it can be completed.",
    "tested": "Tested. Next: press <b>Optimize Level</b> to let the genetic algorithm improve it - or go straight to "
              "<b>Play Level</b>.",
    "optimized": "Optimized! Press <b>Play Level</b> to try it yourself, or generate a new level.",
}


def _row(label: str, value: QLabel) -> QHBoxLayout:
    lay = QHBoxLayout()
    name = QLabel(label); name.setObjectName("Muted")
    lay.addWidget(name, 1); lay.addWidget(value)
    return lay


class CreateLevelPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[str], None]) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.state, self.navigate = state, navigate
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 10); root.setSpacing(8)

        # ---------------------------------------------------------------- header: title + pipeline stepper
        head = QHBoxLayout(); head.setSpacing(18)
        titles = QVBoxLayout(); titles.setSpacing(0)
        t = QLabel("Create Level"); t.setObjectName("Title")
        sub = QLabel("Six cooperating agents build, test and improve a playable level."); sub.setObjectName("Subtitle")
        titles.addWidget(t); titles.addWidget(sub)
        head.addLayout(titles, 1)
        self.steps = StepBar(); self.steps.setMinimumWidth(400); self.steps.setMaximumWidth(460)
        head.addWidget(self.steps, 0, Qt.AlignBottom)
        root.addLayout(head)
        self.hint = QLabel(); self.hint.setObjectName("NextStep"); self.hint.setTextFormat(Qt.RichText)
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

        body = QHBoxLayout(); body.setSpacing(12)
        root.addLayout(body, 1)

        # ---------------------------------------------------------------- left: CONFIGURE + PIPELINE
        left = QVBoxLayout(); left.setSpacing(10); left.setContentsMargins(0, 0, 8, 0)
        settings = Card("Configure")
        form = QFormLayout(); form.setHorizontalSpacing(12); form.setVerticalSpacing(6)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.size = QComboBox(); self.size.addItems(list(SIZES))
        self.difficulty = QComboBox(); self.difficulty.addItems([d.title() for d in DIFFICULTIES])
        self.enemies = QSpinBox()
        self.puzzles = QSpinBox()
        self.size.setToolTip("Small maps are quicker to understand; medium maps are bigger and harder.")
        self.enemies.setToolTip("Enemies that can hurt the player. The Enemy Agent may place fewer if they do not "
                                "fit fairly.")
        self.puzzles.setToolTip("A puzzle is one key plus one locked door that blocks the way.")
        form.addRow("Map size", self.size); form.addRow("Difficulty", self.difficulty)
        form.addRow("Enemies", self.enemies); form.addRow("Puzzles", self.puzzles)
        settings.body.addLayout(form)

        self.adv_toggle = QToolButton(); self.adv_toggle.setText("Advanced settings"); self.adv_toggle.setCheckable(True)
        self.adv_toggle.setArrowType(Qt.RightArrow); self.adv_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        settings.body.addWidget(self.adv_toggle)
        self.adv = QFrame(); self.adv.setObjectName("CardInner"); self.adv.setVisible(False)
        af = QFormLayout(self.adv); af.setContentsMargins(10, 8, 10, 8); af.setVerticalSpacing(6)
        self.objectives = QSpinBox(); self.objectives.setRange(1, 4)
        self.traps = QSpinBox(); self.traps.setRange(-1, 20); self.traps.setSpecialValueText("Auto")
        self.random_seed = QCheckBox("New random seed each time"); self.random_seed.setChecked(True)
        self.seed = QSpinBox(); self.seed.setRange(0, 999999)
        self.pop = QSpinBox(); self.pop.setRange(4, 100)
        self.maxgen = QSpinBox(); self.maxgen.setRange(1, 300)
        self.mut = QDoubleSpinBox(); self.mut.setRange(0.01, 1.0); self.mut.setSingleStep(0.05)
        self.target = QSpinBox(); self.target.setRange(50, 100); self.target.setSuffix(" %")
        af.addRow("Objectives", self.objectives); af.addRow("Traps", self.traps)
        af.addRow(self.random_seed); af.addRow("Seed", self.seed)
        af.addRow("GA population", self.pop); af.addRow("GA max generations", self.maxgen)
        af.addRow("GA mutation rate", self.mut); af.addRow("Target quality", self.target)
        settings.body.addWidget(self.adv)
        left.addWidget(settings)

        actions = Card("Pipeline")
        self.btn_gen = self._button("Generate Level", "dice", "primary")
        self.btn_test = self._button("Test Level", "analytics")
        self.btn_opt = self._button("Optimize Level", "bolt")
        self.btn_save = self._button("Save", "save")
        self.btn_open = self._button("Open...", "folder")
        self.btn_play = self._button("Play Level", "play", "play")
        for b in (self.btn_gen, self.btn_test, self.btn_opt):
            actions.body.addWidget(b)
        actions.body.addWidget(rule())
        row = QHBoxLayout(); row.setSpacing(8); row.addWidget(self.btn_save); row.addWidget(self.btn_open)
        actions.body.addLayout(row)
        actions.body.addWidget(self.btn_play)
        left.addWidget(actions)
        left.addStretch(1)
        left_host = QWidget(); left_host.setLayout(left); left_host.setObjectName("Page")
        left_scroll = QScrollArea(); left_scroll.setWidgetResizable(True); left_scroll.setWidget(left_host)
        left_scroll.viewport().setObjectName("Page"); left_scroll.setFixedWidth(330)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.addWidget(left_scroll)

        # ---------------------------------------------------------------- centre: the map is the hero
        centre = Card()
        top = QHBoxLayout()
        self.map_title = panel_title_label("Level preview")
        top.addWidget(self.map_title, 1)
        self.btn_before = QPushButton("Before"); self.btn_after = QPushButton("After")
        make_segmented(self.btn_before, self.btn_after)
        for b in (self.btn_before, self.btn_after):
            b.setVisible(False)
        self.btn_after.setChecked(True)
        grp = QButtonGroup(self); grp.setExclusive(True); grp.addButton(self.btn_before); grp.addButton(self.btn_after)
        top.addWidget(self.btn_before); top.addWidget(self.btn_after)
        centre.body.addLayout(top)
        host = QWidget(); self.stack = QStackedLayout(host)
        agent_lines = "".join(
            f"<tr><td style='color:{theme.AGENT_COLORS[n]}'>&#9632;&nbsp;</td><td><b>{short(n)}</b></td>"
            f"<td style='color:{theme.MUTED}'>&nbsp;&nbsp;{d}</td></tr>"
            for n, d in (("Environment Generator Agent", "builds the map"),
                         ("Enemy Placement Agent", "places enemies and traps"),
                         ("Puzzle Agent", "adds keys, doors and objectives"),
                         ("Tester Agent", "checks the level can be completed"),
                         ("Optimizer Agent", "improves it with a genetic algorithm"),
                         ("Coordinator Agent", "manages the others")))
        self.welcome = QLabel(
            f"<div style='font-size:15pt; font-weight:600'>No level yet</div>"
            f"<p style='color:{theme.MUTED}'>LEVEL FORGE builds a small game level for you. Six agents each do one job "
            f"and cooperate by sending messages:</p><table cellspacing='5'>{agent_lines}</table>"
            f"<p style='color:{theme.MUTED}'>Press <b style='color:{theme.CYAN}'>Generate Level</b> to start, then "
            f"Test, Optimize and Play. Watch them work on the <b>Agents</b> page.</p>")
        self.welcome.setTextFormat(Qt.RichText); self.welcome.setWordWrap(True)
        self.welcome.setAlignment(Qt.AlignCenter); self.welcome.setContentsMargins(24, 10, 24, 10)
        self.view = LevelView(); self.view.setMinimumSize(240, 240); self.view.show_rulers = True
        self.stack.addWidget(self.welcome); self.stack.addWidget(self.view)
        centre.body.addWidget(host, 1)
        centre.body.addWidget(rule())
        centre.body.addWidget(LegendPanel(compact=True, columns=6))
        body.addWidget(centre, 1)

        # ---------------------------------------------------------------- right: ANALYSIS
        right = QVBoxLayout(); right.setSpacing(10); right.setContentsMargins(0, 0, 6, 0)
        res = Card("Test results")
        top_row = QHBoxLayout()
        self.v_verdict = QLabel("-"); self.v_verdict.setObjectName("Pill")
        quality_caption = panel_title_label("Quality")
        top_row.addWidget(self.v_verdict); top_row.addStretch(1); top_row.addWidget(quality_caption)
        res.body.addLayout(top_row)
        self.v_quality = QLabel("-"); self.v_quality.setObjectName("BigNumber"); self.v_quality.setAlignment(Qt.AlignRight)
        res.body.addWidget(self.v_quality)
        self.meter = MeterBar(); res.body.addWidget(self.meter)
        self.v_issues = QLabel("-"); self.v_exit = QLabel("-")
        for lab, w in (("Issues detected", self.v_issues), ("Player can reach exit", self.v_exit)):
            res.body.addLayout(_row(lab, w))
        self.v_explain = QLabel("Not tested yet."); self.v_explain.setWordWrap(True)
        self.v_explain.setObjectName("Muted"); self.v_explain.setTextFormat(Qt.RichText)
        res.body.addWidget(self.v_explain)
        right.addWidget(res)

        opt = Card("Optimization")
        cmp_row = QHBoxLayout(); cmp_row.setSpacing(6)
        self.o_before = QLabel("-"); self.o_after = QLabel("-")
        for lab in (self.o_before, self.o_after):
            lab.setObjectName("BigNumber"); lab.setAlignment(Qt.AlignCenter)
        self.o_before.setStyleSheet(f"color: {theme.MUTED};"); self.o_after.setStyleSheet(f"color: {theme.CYAN};")
        arrow = QLabel("\u2192"); arrow.setObjectName("Muted")
        before_col = QVBoxLayout(); before_col.setSpacing(0)
        before_col.addWidget(self.o_before); before_col.addWidget(panel_title_label("Before"), 0, Qt.AlignCenter)
        after_col = QVBoxLayout(); after_col.setSpacing(0)
        after_col.addWidget(self.o_after); after_col.addWidget(panel_title_label("After"), 0, Qt.AlignCenter)
        cmp_row.addLayout(before_col, 1); cmp_row.addWidget(arrow); cmp_row.addLayout(after_col, 1)
        opt.body.addLayout(cmp_row)
        self.o_gain = QLabel("-"); self.o_gens = QLabel("-"); self.o_valid = QLabel("-")
        for lab, w in (("Improvement", self.o_gain), ("Generations used", self.o_gens), ("Final validity", self.o_valid)):
            opt.body.addLayout(_row(lab, w))
        self.o_note = QLabel("Not optimized yet."); self.o_note.setWordWrap(True); self.o_note.setObjectName("Muted")
        opt.body.addWidget(self.o_note)
        right.addWidget(opt)
        self.btn_details = QPushButton("View Details...")
        right.addWidget(self.btn_details)
        right.addStretch(1)
        right_host = QWidget(); right_host.setLayout(right); right_host.setObjectName("Page")
        right_scroll = QScrollArea(); right_scroll.setWidgetResizable(True); right_scroll.setWidget(right_host)
        right_scroll.viewport().setObjectName("Page"); right_scroll.setFixedWidth(300)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.addWidget(right_scroll)

        # ---------------------------------------------------------------- footer: status + progress
        foot = QHBoxLayout(); foot.setSpacing(10)
        self.status = QLabel(""); self.status.setWordWrap(True); self.status.setObjectName("Muted")
        self.progress = QProgressBar(); self.progress.setFixedWidth(220); self.progress.setVisible(False)
        self.btn_stop = QPushButton("Stop"); self.btn_stop.setProperty("variant", "danger"); self.btn_stop.setVisible(False)
        foot.addWidget(self.status, 1); foot.addWidget(self.progress); foot.addWidget(self.btn_stop)
        root.addLayout(foot)

        # ---------------------------------------------------------------- initial values
        s, c = state.settings, state.pipeline_cfg
        self.load_settings(s, c)
        self._wire()
        self.refresh_all()

    # ------------------------------------------------------------------ construction helpers
    def _button(self, text: str, icon: str, variant: str = "") -> QPushButton:
        b = QPushButton("  " + text)
        b.setIcon(make_icon(icon, "#06242a" if variant == "primary" else "#2b1703" if variant == "play" else theme.TEXT))
        b.setMinimumHeight(34)
        if variant:
            b.setProperty("variant", variant)
        return b

    def _wire(self) -> None:
        st = self.state
        self.size.currentIndexChanged.connect(self._size_changed)
        self.adv_toggle.toggled.connect(self._toggle_advanced)
        self.btn_gen.clicked.connect(self.on_generate)
        self.btn_test.clicked.connect(st.test_level)
        self.btn_opt.clicked.connect(self.on_optimize)
        self.btn_save.clicked.connect(self.on_save)
        self.btn_play.clicked.connect(lambda: self.navigate("play:mine"))
        self.btn_open.clicked.connect(self.on_open)
        self.btn_details.clicked.connect(self.on_details)
        self.btn_stop.clicked.connect(st.cancel)
        self.btn_before.toggled.connect(lambda _: self._refresh_view())
        st.level_changed.connect(self.refresh_all)
        st.report_changed.connect(self.refresh_all)
        st.optimization_changed.connect(self.refresh_all)
        st.busy_changed.connect(self._busy_changed)
        st.status.connect(self.status.setText)
        st.progress.connect(self._on_progress)
        st.toast.connect(self.status.setText)

    # ------------------------------------------------------------------ settings <-> widgets
    def load_settings(self, s: LevelSettings, c: PipelineConfig) -> None:
        idx = 1 if s.width >= 21 else 0
        self.size.setCurrentIndex(idx)
        self._size_changed()
        self.difficulty.setCurrentIndex(DIFFICULTIES.index(s.difficulty))
        self.enemies.setValue(min(s.n_enemies, self.enemies.maximum()))
        self.puzzles.setValue(min(s.n_puzzles, self.puzzles.maximum()))
        self.objectives.setValue(max(1, min(4, s.n_objectives))); self.traps.setValue(s.n_traps); self.seed.setValue(s.seed)
        self.pop.setValue(c.population_size); self.maxgen.setValue(c.max_generations)
        self.mut.setValue(c.mutation_rate); self.target.setValue(int(round(c.target_quality * 100)))

    def _size_changed(self) -> None:
        n = SIZES[self.size.currentText()]
        max_e, max_p = LIMITS[n]
        self.enemies.setRange(0, max_e); self.puzzles.setRange(0, max_p)

    def _toggle_advanced(self, on: bool) -> None:
        self.adv.setVisible(on)
        self.adv_toggle.setArrowType(Qt.DownArrow if on else Qt.RightArrow)

    def read_settings(self) -> LevelSettings:
        n = SIZES[self.size.currentText()]
        if self.random_seed.isChecked():
            self.seed.setValue(random.randint(0, 99999))
        return LevelSettings(width=n, height=n, difficulty=DIFFICULTIES[self.difficulty.currentIndex()],
                             n_enemies=self.enemies.value(), n_puzzles=self.puzzles.value(),
                             n_objectives=self.objectives.value(), n_traps=self.traps.value(), n_coins=-1,
                             seed=self.seed.value(), style=self.state.settings.style)

    def read_pipeline_config(self) -> PipelineConfig:
        old = self.state.pipeline_cfg
        return PipelineConfig(max_generations=self.maxgen.value(), generations_per_round=min(old.generations_per_round,
                                                                                            self.maxgen.value()),
                              min_first_generations=old.min_first_generations, target_quality=self.target.value() / 100.0,
                              max_attempts=old.max_attempts, sim_runs=old.sim_runs, population_size=self.pop.value(),
                              mutation_rate=self.mut.value(), crossover_rate=old.crossover_rate, elitism=old.elitism,
                              tournament_size=old.tournament_size)

    # ------------------------------------------------------------------ actions
    def on_generate(self) -> None:
        try:
            settings = self.read_settings()
        except ValueError as exc:                    # invalid combination - never start with a bad configuration
            QMessageBox.warning(self, "Invalid settings", str(exc))
            return
        self.state.generate_level(settings)

    def on_optimize(self) -> None:
        self.state.optimize_level(self.read_pipeline_config())

    def on_save(self) -> None:
        if self.state.level is None:
            return
        os.makedirs(LEVELS_DIR, exist_ok=True)
        default = os.path.join(LEVELS_DIR, f"level_{self.state.level.settings.difficulty}_"
                                           f"{time.strftime('%Y%m%d_%H%M%S')}.json")
        path, _ = QFileDialog.getSaveFileName(self, "Save level", default, "Level files (*.json)")
        if not path:
            return
        try:
            self.state.save_level(path)
        except LevelFormatError as exc:
            QMessageBox.warning(self, "Could not save", str(exc))

    def on_open(self) -> None:
        dlg = SavedLevelsDialog(LEVELS_DIR, self)
        if dlg.exec() and dlg.chosen:
            try:
                self.state.load_level(dlg.chosen)
            except LevelFormatError as exc:
                QMessageBox.warning(self, "Could not open", str(exc))
                return
            if dlg.play_after:
                self.navigate("play:mine")

    def on_details(self) -> None:
        DetailsDialog(self.state, self).exec()

    # ------------------------------------------------------------------ refreshing
    def _busy_changed(self, busy: bool, text: str) -> None:
        self.progress.setVisible(busy)
        self.btn_stop.setVisible(busy and text.startswith("Optimizing"))
        if busy:
            if text.startswith("Optimizing"):
                self.progress.setRange(0, max(1, self.state.pipeline_cfg.max_generations)); self.progress.setValue(0)
                self.progress.setFormat("%v / %m generations")
            else:
                self.progress.setRange(0, 0)       # busy indicator
        self._refresh_buttons()

    def _on_progress(self, d: Dict[str, float]) -> None:
        self.progress.setMaximum(max(1, self.state.pipeline_cfg.max_generations))
        self.progress.setValue(min(self.progress.maximum(), int(d["generation"])))

    def refresh_all(self) -> None:
        self._refresh_view(); self._refresh_buttons(); self._refresh_results(); self._refresh_optimization()
        st = self.state
        self.steps.set_progress(st.level is not None, st.report is not None, st.optimization is not None)
        key = ("start" if st.level is None else "generated" if st.report is None
               else "optimized" if st.optimization is not None else "tested")
        self.hint.setText(NEXT_STEP[key])

    def _refresh_view(self) -> None:
        st = self.state
        has_before = st.initial_level is not None and st.optimization is not None
        self.btn_before.setVisible(has_before); self.btn_after.setVisible(has_before)
        if st.level is None:
            self.stack.setCurrentIndex(0)
            self.map_title.setText("LEVEL PREVIEW")
            return
        self.stack.setCurrentIndex(1)
        show_before = has_before and self.btn_before.isChecked()
        self.view.set_level(st.initial_level if show_before else st.level)
        lv = st.level
        self.map_title.setText(("ORIGINAL LEVEL" if show_before else "OPTIMIZED LEVEL" if has_before
                                else "LEVEL PREVIEW") + f"  \u00b7  {lv.width} \u00d7 {lv.height}")

    def _refresh_buttons(self) -> None:
        st = self.state
        busy = st.busy
        self.btn_gen.setEnabled(not busy)
        for b, ok, why in ((self.btn_test, st.can_test, "Generate a level first."),
                           (self.btn_opt, st.can_optimize, "Test the level first - the optimizer uses the test "
                                                             "report."),
                           (self.btn_save, st.can_save, "Generate a level first."),
                           (self.btn_play, st.can_play, "Generate a valid level first.")):
            b.setEnabled(ok)
            b.setToolTip("" if ok else why)
        self.btn_details.setEnabled(st.report is not None and not busy)
        for w in (self.size, self.difficulty, self.enemies, self.puzzles, self.btn_open):
            w.setEnabled(not busy)

    def _refresh_results(self) -> None:
        rep = self.state.report
        if rep is None:
            for lab in (self.v_quality, self.v_issues, self.v_exit):
                lab.setText("-")
            self.v_verdict.setText("-"); self.v_verdict.setStyleSheet("")
            self.v_quality.setStyleSheet(""); self.v_exit.setStyleSheet(""); self.meter.set_value(None)
            self.v_explain.setText("Not tested yet." if self.state.level is not None else "Generate a level first.")
            return
        color = theme.GREEN if rep.valid else theme.RED
        self.v_verdict.setText("VALID" if rep.valid else "INVALID")
        self.v_verdict.setStyleSheet(f"color: {color}; border: 1px solid {color};")
        self.v_quality.setText(f"{rep.quality:.0f} / 100")
        q_color = theme.GREEN if rep.quality >= 80 else theme.AMBER if rep.quality >= 50 else theme.RED
        self.v_quality.setStyleSheet(f"color: {q_color};")
        self.meter.set_value(rep.quality)
        self.v_issues.setText(str(rep.n_issues))
        self.v_exit.setText("Yes" if rep.exit_reachable else "No")
        self.v_exit.setStyleSheet(f"color: {theme.GREEN if rep.exit_reachable else theme.RED};")
        notes: List[str] = []
        important = [i for i in rep.issues if i["severity"] in ("error", "warning")]
        for i in important[:3]:
            notes.append("&bull; " + plain_issue(i))
        if rep.simulation and rep.simulation.get("win_rate", 1.0) == 0.0:
            notes.append("&bull; A test bot could not finish this level - it may be very hard.")
        if rep.valid and not notes:
            notes.append("No problems found. The player can finish this level." + (
                f" A test bot won {rep.simulation['win_rate'] * 100:.0f}% of its runs." if rep.simulation else ""))
        self.v_explain.setText("<br>".join(notes))

    def _refresh_optimization(self) -> None:
        o = self.state.optimization
        if o is None:
            for lab in (self.o_before, self.o_after, self.o_gain, self.o_gens, self.o_valid):
                lab.setText("-")
            self.o_gain.setStyleSheet("")
            self.o_note.setText("Not optimized yet." if self.state.report is None else
                                "Press Optimize Level to try to improve this level.")
            return
        self.o_before.setText(f"{o.initial_quality:.1f}")
        self.o_after.setText(f"{o.final_quality:.1f}")
        gain = o.improvement
        self.o_gain.setText(f"{gain:+.1f} points")
        self.o_gain.setStyleSheet(f"color: {theme.GREEN if gain > 0.05 else theme.AMBER}; font-weight: 700;")
        self.o_gens.setText(str(o.generations))
        self.o_valid.setText("Valid" if o.final_valid else "Invalid")
        self.o_valid.setStyleSheet(f"color: {theme.GREEN if o.final_valid else theme.RED};")
        if gain > 0.05:
            self.o_note.setText(f"The optimizer improved the level by {gain:.1f} points.")
        elif gain < -0.05:
            self.o_note.setText(f"The optimized level scored {-gain:.1f} points lower in the final re-test "
                                "(the re-test includes new bot playthroughs).")
        else:
            self.o_note.setText("No improvement: the level was already about as good as the optimizer could make it.")

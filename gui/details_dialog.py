"""Optional "View Details" dialog: the technical test report and optimization history.

This is where the content of the old Analytics and Optimization Lab screens lives now. Every value comes from the
Tester Agent's report or the optimizer's real per-generation statistics.
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHeaderView, QHBoxLayout, QLabel, QPushButton, QTabWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from agents.tester_agent import TestReport
from gui import theme
from gui.explain import plain_issue
from gui.state import AppState
from gui.widgets import make_canvas, panel_title_label, style_axes


def _table(headers: List[str], rows: List[List[object]], min_height: int = 0) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    for r, vals in enumerate(rows):
        for c, v in enumerate(vals):
            item = QTableWidgetItem(str(v))
            if c == 0 and v in ("error", "warning", "info"):
                item.setForeground(QColor({"error": theme.RED, "warning": theme.AMBER, "info": theme.CYAN}[str(v)]))
            t.setItem(r, c, item)
    if min_height:
        t.setMinimumHeight(min_height)
    return t


def _title(text: str) -> QLabel:
    return panel_title_label(text)


class DetailsDialog(QDialog):
    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Level details")
        self.resize(860, 620)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        rep = state.report
        tabs.addTab(self._test_tab(state, rep), "Test details")
        tabs.addTab(self._opt_tab(state), "Optimization details")
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row = QHBoxLayout(); row.addStretch(1); row.addWidget(close)
        lay.addLayout(row)

    # ------------------------------------------------------------------ test tab
    def _test_tab(self, state: AppState, rep: Optional[TestReport]) -> QWidget:
        w = QWidget(); lay = QVBoxLayout(w); lay.setSpacing(10)
        if rep is None:
            lay.addWidget(QLabel("The level has not been tested yet. Press 'Test Level' first."))
            lay.addStretch(1)
            return w
        pct = 100.0 * rep.reachable_cells / max(1, rep.floor_cells)
        facts = [
            f"Reachable floor tiles: <b>{rep.reachable_cells} of {rep.floor_cells}</b> ({pct:.0f} %)",
            f"Exit reachable: <b>{'yes' if rep.exit_reachable else 'NO'}</b>   |   puzzle solvable: "
            f"<b>{'yes' if rep.solvable else 'NO'}</b>",
            f"Valid paths start to exit (DFS, capped): <b>{rep.valid_paths}{'+' if rep.valid_paths_truncated else ''}</b>"
            f"   |   independent routes: <b>{rep.disjoint_routes}</b>",
            f"Planned route: <b>{rep.route_length} steps</b> (about {rep.estimated_seconds:.0f} s)",
            f"Difficulty score: <b>{rep.difficulty:.2f}</b> (target for this setting: {rep.target_difficulty:.2f})",
        ]
        if rep.simulation:
            sm = rep.simulation
            ticks = f"{sm['avg_ticks']:.0f} turns" if sm["avg_ticks"] >= 0 else "n/a"
            facts.append(f"Test bot: won <b>{sm['win_rate'] * 100:.0f} %</b> of {int(sm['runs'])} runs, average "
                         f"{ticks}, lives lost per run {sm['avg_lives_lost']:.2f}")
        for f in facts:
            lab = QLabel(f); lab.setTextFormat(Qt.RichText); lab.setWordWrap(True); lay.addWidget(lab)
        if rep.pathfinding:
            lay.addWidget(_title("Pathfinding algorithms (start to exit)"))
            rows = []
            for algo in ("BFS", "A*", "Dijkstra"):
                u, wt = rep.pathfinding.get(algo), rep.weighted_pathfinding.get(algo)
                if u and wt:
                    rows.append([algo, int(u["nodes"]), f"{u['cost']:.0f}", f"{u['ms']:.3f}", int(wt["nodes"]),
                                 f"{wt['cost']:.0f}"])
            lay.addWidget(_table(["Algorithm", "Nodes", "Cost", "Time (ms)", "Nodes (risk)", "Cost (risk)"], rows, 130))
        lay.addWidget(_title("Detected issues"))
        issues = [[i["severity"], i["code"], plain_issue(i)] for i in rep.issues] or [["info", "NONE", "No issues"]]
        lay.addWidget(_table(["Severity", "Code", "Meaning"], issues, 120))
        lay.addStretch(1)
        return w

    # ------------------------------------------------------------------ optimization tab
    def _opt_tab(self, state: AppState) -> QWidget:
        w = QWidget(); lay = QVBoxLayout(w); lay.setSpacing(10)
        res, o = state.result, state.optimization
        if res is None or o is None:
            lay.addWidget(QLabel("The level has not been optimized yet. Press 'Optimize Level' first."))
            lay.addStretch(1)
            return w
        info = QLabel(f"{o.generations} generation(s) in {o.rounds} round(s), {o.elapsed_s:.1f} s. {o.reason}")
        info.setWordWrap(True); lay.addWidget(info)
        canvas, fig = make_canvas(8, 3.2)
        canvas.setMinimumHeight(230)
        hist = state.ga_history
        ax1, ax2 = fig.add_subplot(121), fig.add_subplot(122)
        if hist:
            gens = [h["generation"] for h in hist]
            ax1.plot(gens, [h["best_ever"] for h in hist], color=theme.CYAN, lw=2, label="Best")
            ax1.plot(gens, [h["average"] for h in hist], color=theme.PURPLE, lw=1.6, label="Average")
            ax1.set_xlabel("Generation"); ax1.set_ylabel("Fitness"); ax1.set_title("Genetic algorithm progress", fontsize=10)
            ax1.legend(fontsize=7, frameon=False)
        else:
            ax1.text(0.5, 0.5, "no generations were needed", ha="center", va="center", color=theme.MUTED,
                     transform=ax1.transAxes)
        a, b = res.initial_report.fitness, res.final_report.fitness
        labels = ["Play-\nability", "Diff.\nmatch", "Time", "Diversity", "Distrib."]
        va = [a.playability, a.difficulty_match, a.completion_time, a.diversity, a.distribution]
        vb = [b.playability, b.difficulty_match, b.completion_time, b.diversity, b.distribution]
        x = range(5)
        ax2.bar([i - 0.2 for i in x], va, 0.4, color=theme.PINK, label="Before")
        ax2.bar([i + 0.2 for i in x], vb, 0.4, color=theme.CYAN, label="After")
        ax2.set_xticks(list(x)); ax2.set_xticklabels(labels, fontsize=7); ax2.set_ylim(0, 1.05)
        ax2.set_title("Fitness components", fontsize=10); ax2.legend(fontsize=7, frameon=False)
        for ax in (ax1, ax2):
            style_axes(ax)
        fig.subplots_adjust(left=0.08, right=0.98, top=0.88, bottom=0.2, wspace=0.25)
        lay.addWidget(canvas)
        rows = [[int(h["generation"]), f"{h['best']:.4f}", f"{h['average']:.4f}", f"{h.get('worst', 0):.4f}",
                 f"{h['valid_fraction'] * 100:.0f} %"] for h in hist]
        lay.addWidget(_title("Generation history"))
        lay.addWidget(_table(["Generation", "Best fitness", "Average", "Worst", "Valid candidates"], rows, 130), 1)
        return w

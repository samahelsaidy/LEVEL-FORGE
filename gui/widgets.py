"""Reusable GUI building blocks: cards, stat cards, workflow bar, fading page stack, matplotlib canvas."""
from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel,
                               QStackedWidget, QVBoxLayout, QWidget)

from agents.coordinator_agent import STAGES
from gui import theme


def repolish(w: QWidget) -> None:
    """Re-apply the stylesheet after a dynamic property changed."""
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def rule(vertical: bool = False) -> QFrame:
    """A hairline divider."""
    f = QFrame()
    f.setObjectName("VRule" if vertical else "Rule")
    return f


def panel_title_label(text: str) -> QLabel:
    """Small uppercase, letter-spaced section label (the 'tool panel header' look)."""
    lab = QLabel(text.upper())
    lab.setObjectName("PanelTitle")
    font = lab.font()
    font.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
    lab.setFont(font)
    return lab


class Card(QFrame):
    """Flat panel with a hairline border. Optional uppercase header; put content into ``self.body``."""

    def __init__(self, title: str = "", subtitle: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 11, 14, 13)
        outer.setSpacing(8)
        self.title_label = panel_title_label(title)
        self.title_label.setVisible(bool(title))
        outer.addWidget(self.title_label)
        if title:
            outer.addWidget(rule())
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("Muted")
            sub.setWordWrap(True)
            outer.addWidget(sub)
        self.body = QVBoxLayout()
        self.body.setSpacing(7)
        outer.addLayout(self.body)


class StatCard(QFrame):
    """Big number with a caption and a coloured accent bar."""

    def __init__(self, title: str, value: str = "-", accent: str = theme.CYAN, sub: str = "",
                 parent: Optional[QWidget] = None, compact: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(1)
        self.title = panel_title_label(title)
        self.value = QLabel(value)
        self.value.setObjectName("BigNumber")
        self.value.setStyleSheet(f"color: {accent};" + ("font-size: 14pt;" if compact else ""))
        self.sub = QLabel(sub)
        self.sub.setObjectName("Muted")
        self.sub.setStyleSheet("font-size: 8.5pt;")
        self.sub.setWordWrap(True)
        lay.addWidget(self.title)
        lay.addWidget(self.value)
        lay.addWidget(self.sub)

    def set_value(self, value: str, sub: Optional[str] = None) -> None:
        self.value.setText(value)
        if sub is not None:
            self.sub.setText(sub)


class WorkflowBar(QWidget):
    """The 10-stage workflow as two rows of chips: pending / active / done / failed / skipped."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.chips: Dict[str, QLabel] = {}
        for i, name in enumerate(STAGES):
            chip = QLabel(f"{i + 1}  {name.upper()}")
            chip.setAlignment(Qt.AlignCenter)
            chip.setProperty("chip", "pending")
            self.chips[name] = chip
            grid.addWidget(chip, i // 5, i % 5)
        for c in range(5):
            grid.setColumnStretch(c, 1)

    def reset(self) -> None:
        for name, chip in self.chips.items():
            chip.setProperty("chip", "pending")
            chip.setToolTip("")
            repolish(chip)

    def set_stage(self, stage: str, status: str, detail: str = "") -> None:
        chip = self.chips.get(stage)
        if chip is None:
            return
        chip.setProperty("chip", status if status in ("active", "done", "failed", "skipped") else "pending")
        chip.setToolTip(detail)
        repolish(chip)


class FadeStack(QStackedWidget):
    """Stacked widget that cross-fades to the new page."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._anim: Optional[QPropertyAnimation] = None

    def fade_to(self, index: int) -> None:
        if index == self.currentIndex():
            return
        self.setCurrentIndex(index)
        page = self.currentWidget()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(220)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda p=page: p.setGraphicsEffect(None))
        self._anim = anim
        anim.start()


def make_canvas(width: float = 6, height: float = 3.4):
    """A matplotlib canvas themed for the dark UI. Returns ``(canvas, figure)``."""
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=(width, height), dpi=100, facecolor=theme.PANEL)
    canvas = FigureCanvasQTAgg(fig)
    canvas.setStyleSheet(f"background: {theme.PANEL};")
    return canvas, fig


def style_axes(ax) -> None:
    """Dark styling for a matplotlib axes."""
    ax.set_facecolor(theme.PANEL2)
    for spine in ax.spines.values():
        spine.set_color(theme.BORDER)
    ax.tick_params(colors=theme.MUTED, labelsize=8)
    ax.xaxis.label.set_color(theme.MUTED)
    ax.yaxis.label.set_color(theme.MUTED)
    ax.title.set_color(theme.TEXT)
    ax.grid(alpha=0.18, color="#8c92bd")
    leg = ax.get_legend()
    if leg is not None:
        leg.get_frame().set_facecolor(theme.PANEL2)
        leg.get_frame().set_edgecolor(theme.BORDER)
        for t in leg.get_texts():
            t.set_color(theme.TEXT)


class StepBar(QWidget):
    """The pipeline stepper of the Create Level page: GENERATE - TEST - OPTIMIZE - PLAY.

    Finished steps are green with a check mark, the next step is cyan, the rest are dimmed. ``chips`` (name -> label)
    carries the state in the ``chip`` property, which the stylesheet turns into the underline colour.
    """

    STEPS = ["Generate", "Test", "Optimize", "Play"]

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.chips: Dict[str, QLabel] = {}
        for i, name in enumerate(self.STEPS):
            chip = QLabel(f"{i + 1}  {name.upper()}")
            chip.setAlignment(Qt.AlignCenter)
            chip.setProperty("chip", "pending")
            self.chips[name] = chip
            lay.addWidget(chip, 1)

    def set_progress(self, has_level: bool, tested: bool, optimized: bool) -> None:
        """Mark finished steps 'done' and the next step 'active'."""
        done = 0 + has_level + (has_level and tested) + (has_level and tested and optimized)
        for i, name in enumerate(self.STEPS):
            state = "done" if i < done else ("active" if i == done else "pending")
            chip = self.chips[name]
            chip.setText(("\u2713  " if state == "done" else f"{i + 1}  ") + name.upper())
            chip.setProperty("chip", state)
            repolish(chip)


def make_segmented(left: QAbstractButton, right: QAbstractButton) -> None:
    """Style two checkable buttons as one segmented control (the stylesheet joins their borders)."""
    for btn, pos in ((left, "left"), (right, "right")):
        btn.setProperty("seg", pos)
        btn.setCheckable(True)
        repolish(btn)


class HeartsStat(QWidget):
    """Lives shown as hearts (filled = remaining)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._lives, self._max = 0, 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        cap = QLabel("LIVES")
        cap.setObjectName("HudCaption")
        self._hearts = _HeartRow()
        lay.addWidget(cap)
        lay.addWidget(self._hearts)
        self.caption = cap

    def set_lives(self, lives: int, maximum: int) -> None:
        self._lives, self._max = lives, maximum
        self._hearts.set_lives(lives, maximum)
        self.setToolTip(f"{lives} of {maximum} lives left")

    def set_value(self, value: str, sub: Optional[str] = None) -> None:   # StatCard-compatible
        self.setToolTip(sub or value)


class _HeartRow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._lives, self._max = 0, 0
        self.setFixedHeight(22)
        self.setMinimumWidth(40)

    def set_lives(self, lives: int, maximum: int) -> None:
        self._lives, self._max = max(0, lives), max(0, maximum)
        self.setMinimumWidth(self._max * 22 + 4)
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        from gui.level_view import draw_symbol
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i in range(self._max):
            draw_symbol(p, "heart" if i < self._lives else "heart_off", QRectF(i * 22, 0, 20, 22))


class HudStat(QWidget):
    """HUD indicator: a game icon, a monospace value and a small caption (e.g. key icon, '0 / 1', 'KEYS')."""

    def __init__(self, icon_kind: Optional[str], caption: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        from gui.legend import legend_icon
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        icon = QLabel()
        if icon_kind:
            icon.setPixmap(legend_icon(icon_kind, 26, floor=False))
            icon.setFixedSize(28, 28)
        icon.setVisible(bool(icon_kind))
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = QLabel("-")
        self.value.setObjectName("HudValue")
        self.caption = QLabel(caption.upper())
        self.caption.setObjectName("HudCaption")
        col.addWidget(self.value)
        col.addWidget(self.caption)
        lay.addWidget(icon)
        lay.addLayout(col)

    def set_value(self, value: str, sub: Optional[str] = None) -> None:
        self.value.setText(value)
        if sub is not None:
            self.setToolTip(sub)


class MeterBar(QWidget):
    """Thin 0-100 meter used for the quality score (red < 50 <= amber < 80 <= green)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._value: Optional[float] = None
        self.setFixedHeight(8)

    def set_value(self, value: Optional[float]) -> None:
        self._value = None if value is None else max(0.0, min(100.0, value))
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        from PySide6.QtGui import QColor
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.SURFACE2))
        p.drawRect(0, 0, w, h)
        if self._value is not None:
            col = theme.GREEN if self._value >= 80 else theme.AMBER if self._value >= 50 else theme.RED
            p.setBrush(QColor(col))
            p.drawRect(0, 0, int(w * self._value / 100.0), h)
        p.setBrush(QColor(theme.BG))
        for frac in (0.5, 0.8):                       # tick marks at the colour thresholds
            p.drawRect(int(w * frac), 0, 1, h)

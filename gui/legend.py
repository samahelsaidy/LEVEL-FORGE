"""Legend widget (icons drawn by the same code that draws the map, so they always match)."""
from __future__ import annotations

from typing import Iterable, Optional, Sequence, Tuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from gui import theme
from gui.level_view import LEGEND, draw_symbol

#: Symbols that need a floor tile behind them.
_ON_FLOOR = {"player", "start", "exit", "patrol", "chaser", "guard", "trap", "key", "door", "orb", "coin"}

#: Short names used by the compact legend on the Create Level page.
COMPACT_NAMES = {"player": "Player", "start": "Start", "exit": "Exit", "wall": "Wall", "patrol": "Patrol",
                 "chaser": "Chaser", "guard": "Guard", "trap": "Trap", "key": "Key",
                 "door": "Door", "orb": "Objective", "coin": "Coin"}


def legend_icon(kind: str, size: int = 26, floor: bool = True) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if floor and kind in _ON_FLOOR:
        draw_symbol(p, "floor", QRectF(0, 0, size, size))
    draw_symbol(p, kind, QRectF(0, 0, size, size))
    p.end()
    return pm


class LegendPanel(QWidget):
    """Grid of icon + label. ``compact`` shows names only; otherwise names and descriptions.

    The number of columns adapts to the available width (``columns`` is the maximum), so the legend never truncates
    its labels and uses as few rows as possible.
    """

    CELL_WIDTH = 104     # approximate width of one compact entry (icon + label)

    def __init__(self, compact: bool = True, columns: int = 2, kinds: Optional[Iterable[str]] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.compact, self.max_columns = compact, columns
        self._columns = 0
        if compact:
            self.setMinimumWidth(self.CELL_WIDTH * 2)   # lets the window shrink; columns then reduce automatically
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(10 if compact else 10)
        self._grid.setVerticalSpacing(4)
        entries: Sequence[Tuple[str, str, str]] = [e for e in LEGEND if kinds is None or e[0] in set(kinds)]
        self._items = []
        for kind, label, desc in entries:
            icon = QLabel()
            icon.setPixmap(legend_icon(kind, 24 if compact else 28))
            icon.setFixedSize(26 if compact else 30, 26 if compact else 30)
            if compact:
                text = QLabel(COMPACT_NAMES.get(kind, label))
                text.setStyleSheet("font-size: 9pt;")
                text.setToolTip(desc)
                icon.setToolTip(desc)
            else:
                text = QLabel(f"<b>{label}</b> <span style='color:{theme.MUTED}'>- {desc}</span>")
                text.setWordWrap(True)
            self._items.append((icon, text))
        self._relayout(columns)

    def _relayout(self, columns: int) -> None:
        columns = max(1, min(self.max_columns, columns))
        if columns == self._columns:
            return
        self._columns = columns
        for i, (icon, text) in enumerate(self._items):
            self._grid.removeWidget(icon)
            self._grid.removeWidget(text)
            row, col = divmod(i, columns)
            self._grid.addWidget(icon, row, col * 2)
            self._grid.addWidget(text, row, col * 2 + 1)
        for c in range(columns):
            self._grid.setColumnStretch(c * 2 + 1, 1)
        self.updateGeometry()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.compact:
            self._relayout(max(1, self.width() // self.CELL_WIDTH))

"""Consistent vector icons drawn with QPainter (no image assets needed)."""
from __future__ import annotations

import math
from typing import Callable, Dict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

SIZE = 64


def _pen(color: QColor, w: float = 5.0) -> QPen:
    pen = QPen(color, w)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _dashboard(p: QPainter, c: QColor) -> None:
    p.setPen(Qt.NoPen); p.setBrush(c)
    for x, y, w, h in ((10, 10, 20, 26), (34, 10, 20, 14), (10, 40, 20, 14), (34, 28, 20, 26)):
        p.drawRoundedRect(QRectF(x, y, w, h), 5, 5)


def _editor(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 4)); p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(9, 9, 46, 46), 7, 7)
    for t in (24, 40):
        p.drawLine(QPointF(t, 9), QPointF(t, 55)); p.drawLine(QPointF(9, t), QPointF(55, t))
    p.setPen(Qt.NoPen); p.setBrush(c); p.drawRect(QRectF(26, 26, 12, 12))


def _agents(p: QPainter, c: QColor) -> None:
    pts = [QPointF(32, 12), QPointF(13, 46), QPointF(51, 46)]
    p.setPen(_pen(c, 3.5))
    for i in range(3):
        p.drawLine(pts[i], pts[(i + 1) % 3])
    p.setPen(Qt.NoPen); p.setBrush(c)
    for q in pts:
        p.drawEllipse(q, 8, 8)


def _lab(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 4)); p.setBrush(Qt.NoBrush)
    for sign in (1, -1):
        path = QPainterPath(QPointF(16, 32))
        for i in range(1, 41):
            x = 16 + i
            y = 32 + sign * 13 * math.sin(i / 40 * 2 * math.pi)
            path.lineTo(x, y)
        p.drawPath(path)
    for x in (22, 32, 42):
        p.drawLine(QPointF(x, 22), QPointF(x, 42))


def _analytics(p: QPainter, c: QColor) -> None:
    p.setPen(Qt.NoPen); p.setBrush(c)
    for x, h in ((11, 18), (26, 32), (41, 44)):
        p.drawRoundedRect(QRectF(x, 54 - h, 12, h), 4, 4)


def _play(p: QPainter, c: QColor) -> None:
    path = QPainterPath(QPointF(20, 12)); path.lineTo(52, 32); path.lineTo(20, 52); path.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(c); p.drawPath(path)


def _bolt(p: QPainter, c: QColor) -> None:
    path = QPainterPath(QPointF(36, 6)); path.lineTo(14, 36); path.lineTo(30, 36); path.lineTo(26, 58)
    path.lineTo(50, 26); path.lineTo(34, 26); path.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(c); p.drawPath(path)


def _plus(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 7)); p.drawLine(QPointF(32, 12), QPointF(32, 52)); p.drawLine(QPointF(12, 32), QPointF(52, 32))


def _folder(p: QPainter, c: QColor) -> None:
    path = QPainterPath(); path.moveTo(8, 18); path.lineTo(26, 18); path.lineTo(32, 26); path.lineTo(56, 26)
    path.lineTo(56, 52); path.lineTo(8, 52); path.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(c); p.drawPath(path)


def _save(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 4)); p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(10, 10, 44, 44), 7, 7)
    p.drawRect(QRectF(20, 10, 22, 14)); p.drawRect(QRectF(20, 36, 24, 18))


def _dice(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 4)); p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(10, 10, 44, 44), 9, 9)
    p.setPen(Qt.NoPen); p.setBrush(c)
    for x, y in ((22, 22), (42, 22), (32, 32), (22, 42), (42, 42)):
        p.drawEllipse(QPointF(x, y), 3.6, 3.6)


def _stop(p: QPainter, c: QColor) -> None:
    p.setPen(Qt.NoPen); p.setBrush(c); p.drawRoundedRect(QRectF(16, 16, 32, 32), 6, 6)


def _refresh(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 5)); p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(12, 12, 40, 40), 40 * 16, 270 * 16)
    p.setPen(Qt.NoPen); p.setBrush(c)
    path = QPainterPath(QPointF(46, 6)); path.lineTo(54, 24); path.lineTo(36, 22); path.closeSubpath()
    p.drawPath(path)


_DRAWERS: Dict[str, Callable[[QPainter, QColor], None]] = {
    "dashboard": _dashboard, "editor": _editor, "agents": _agents, "lab": _lab, "analytics": _analytics,
    "play": _play, "bolt": _bolt, "plus": _plus, "folder": _folder, "save": _save, "dice": _dice,
    "stop": _stop, "refresh": _refresh,
}


def make_icon(name: str, color: str = "#e8eaff") -> QIcon:
    """Return a crisp icon for ``name`` in the given colour."""
    pm = QPixmap(SIZE, SIZE)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    _DRAWERS[name](p, QColor(color))
    p.end()
    return QIcon(pm)


def logo_pixmap(size: int = 28) -> QPixmap:
    """The LEVEL FORGE mark: a 3x3 level grid (cyan path from start to exit, one orange hazard, one purple objective)."""
    scale = 4
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    cell = size * scale / 3.0
    pad = cell * 0.10
    colors = {(0, 0): "#34cfe0", (0, 1): "#34cfe0", (1, 1): "#34cfe0", (2, 1): "#34cfe0", (2, 2): "#4cc38a",
              (1, 0): "#2d3648", (0, 2): "#2d3648", (1, 2): "#e09145", (2, 0): "#9a86e6"}
    p.setPen(Qt.NoPen)
    for (r, c), col in colors.items():
        p.setBrush(QColor(col))
        p.drawRoundedRect(QRectF(c * cell + pad, r * cell + pad, cell - 2 * pad, cell - 2 * pad), cell * 0.12, cell * 0.12)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm

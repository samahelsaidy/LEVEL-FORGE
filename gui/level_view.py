"""Painter-based level renderer used by the editor, lab, dashboard and play mode."""
from __future__ import annotations

from typing import List, Optional, Set

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from algorithms.solver import enemy_threat_cells, solve_level
from game.engine import GameEngine, GameStatus
from game.level import Level
from game.tiles import EnemyType, Pos
from gui import theme

KEY_COLORS = [theme.AMBER, "#3dc9b8", theme.PURPLE, theme.RED, "#7fb0ff"]   # door/key pairs share a colour
FLOOR = QColor("#171c26")
FLOOR_LINE = QColor("#1f2633")
WALL_FACE = QColor("#2d3648")
WALL_TOP = QColor("#48546f")
WALL_SHADE = QColor("#1b212d")
OUTLINE = QColor("#080b10")

#: Legend entries: (symbol id, label, description)
LEGEND = [
    ("player", "Player", "Move with arrow keys / WASD"),
    ("start", "Start", "Where the player begins and respawns"),
    ("exit", "Exit", "Unlocks when all objectives are collected"),
    ("wall", "Wall", "Blocks movement"),
    ("patrol", "Patrol enemy", "Walks back and forth along a lane"),
    ("chaser", "Chaser enemy", "Hunts you when close (moves every 2nd turn)"),
    ("guard", "Guard enemy", "Stationary, hurts when you stand next to it"),
    ("trap", "Trap", "-1 life when stepped on"),
    ("key", "Key", "Opens the door of the same colour"),
    ("door", "Locked door", "Puzzle gate - needs the matching key"),
    ("orb", "Objective orb", "Required: collect all to unlock the exit"),
    ("coin", "Coin", "Optional bonus"),
]


def _shadow(p: QPainter, cx: float, cy: float, w: float, h: float) -> None:
    """Soft contact shadow under a sprite."""
    p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 90))
    p.drawEllipse(QPointF(cx, cy), w, h)


def _outlined(p: QPainter, fill: QColor, s: float, width: float = 0.055) -> None:
    p.setPen(QPen(OUTLINE, max(1.2, s * width), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(fill)


def _heart_path(cx: float, cy: float, s: float) -> QPainterPath:
    path = QPainterPath(QPointF(cx, cy + s * 0.30))
    path.cubicTo(QPointF(cx - s * 0.62, cy - s * 0.02), QPointF(cx - s * 0.30, cy - s * 0.46), QPointF(cx, cy - s * 0.16))
    path.cubicTo(QPointF(cx + s * 0.30, cy - s * 0.46), QPointF(cx + s * 0.62, cy - s * 0.02), QPointF(cx, cy + s * 0.30))
    return path


def draw_wall(p: QPainter, r: QRectF, top_exposed: bool = True, bottom_exposed: bool = True,
              left_exposed: bool = False, right_exposed: bool = False) -> None:
    """A wall tile. Bevels are drawn only on edges that face floor, so wall masses read as solid blocks."""
    s = min(r.width(), r.height())
    p.save()
    p.setPen(Qt.NoPen); p.setBrush(WALL_FACE); p.drawRect(r)
    p.setBrush(QColor(255, 255, 255, 9)); p.drawRect(r.adjusted(s * .12, s * .12, -s * .12, -s * .12))
    if bottom_exposed:
        p.setBrush(WALL_SHADE); p.drawRect(QRectF(r.left(), r.bottom() - s * .18, r.width(), s * .18))
    if top_exposed:
        p.setBrush(WALL_TOP); p.drawRect(QRectF(r.left(), r.top(), r.width(), s * .10))
    if left_exposed:
        p.setBrush(WALL_TOP); p.drawRect(QRectF(r.left(), r.top(), s * .06, r.height()))
    if right_exposed:
        p.setBrush(WALL_SHADE); p.drawRect(QRectF(r.right() - s * .08, r.top(), s * .08, r.height()))
    p.restore()


def draw_symbol(p: QPainter, kind: str, r: QRectF, key_id: int = 0, dim: bool = False) -> None:
    """Draw one map symbol inside rectangle ``r`` (shared by the map, the legend and the HUD)."""
    p.save()
    cx, cy = r.center().x(), r.center().y()
    s = min(r.width(), r.height())
    if kind == "wall":
        draw_wall(p, r)
    elif kind == "floor":
        p.setPen(Qt.NoPen); p.setBrush(FLOOR); p.drawRect(r)
        p.setPen(QPen(FLOOR_LINE, 1)); p.setBrush(Qt.NoBrush); p.drawRect(r)
    elif kind == "player":
        _shadow(p, cx, cy + s * .32, s * .26, s * .07)
        _outlined(p, QColor(theme.CYAN), s)
        p.drawRoundedRect(QRectF(cx - s * .28, cy - s * .30, s * .56, s * .58), s * .12, s * .12)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#06242a"))
        p.drawRoundedRect(QRectF(cx - s * .20, cy - s * .16, s * .40, s * .20), s * .05, s * .05)
        p.setBrush(QColor("#e9fdff"))
        p.drawRect(QRectF(cx - s * .13, cy - s * .10, s * .08, s * .09)); p.drawRect(QRectF(cx + s * .05, cy - s * .10, s * .08, s * .09))
    elif kind == "start":
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(theme.CYAN), max(1.5, s * .07), Qt.SolidLine, Qt.SquareCap))
        k, m = s * .22, s * .16
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x0, y0 = cx + sx * (s / 2 - m), cy + sy * (s / 2 - m)
            p.drawLine(QPointF(x0, y0), QPointF(x0 - sx * k, y0)); p.drawLine(QPointF(x0, y0), QPointF(x0, y0 - sy * k))
    elif kind == "exit":
        col = QColor(theme.FAINT) if dim else QColor(theme.GREEN)
        if not dim:
            grad = QRadialGradient(QPointF(cx, cy), s * .55)
            c2 = QColor(col); c2.setAlpha(90); grad.setColorAt(0, c2); c2.setAlpha(0); grad.setColorAt(1, c2)
            p.setPen(Qt.NoPen); p.setBrush(QBrush(grad)); p.drawEllipse(QPointF(cx, cy), s * .55, s * .55)
        p.setBrush(Qt.NoBrush); p.setPen(QPen(col, max(2.0, s * .09), Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        p.drawRect(QRectF(cx - s * .3, cy - s * .3, s * .6, s * .6))
        p.setPen(QPen(col, max(1.3, s * .05))); p.drawRect(QRectF(cx - s * .15, cy - s * .15, s * .3, s * .3))
        if dim:
            p.setPen(Qt.NoPen); p.setBrush(col); p.drawRect(QRectF(cx - s * .06, cy - s * .03, s * .12, s * .1))
    elif kind == "patrol":
        _shadow(p, cx, cy + s * .30, s * .26, s * .06)
        _outlined(p, QColor(theme.RED), s)
        p.drawPolygon(QPolygonF([QPointF(cx, cy - s * .34), QPointF(cx + s * .34, cy + s * .26), QPointF(cx - s * .34, cy + s * .26)]))
        p.setPen(Qt.NoPen); p.setBrush(QColor("#fff4ee")); p.drawEllipse(QPointF(cx, cy + s * .06), s * .08, s * .08)
        p.setBrush(QColor("#2a0d08")); p.drawEllipse(QPointF(cx, cy + s * .07), s * .035, s * .035)
    elif kind == "chaser":
        _shadow(p, cx, cy + s * .32, s * .26, s * .06)
        _outlined(p, QColor(theme.ORANGE), s)
        p.drawPolygon(QPolygonF([QPointF(cx, cy - s * .36), QPointF(cx + s * .34, cy), QPointF(cx, cy + s * .36), QPointF(cx - s * .34, cy)]))
        p.setPen(Qt.NoPen); p.setBrush(QColor("#2b1703"))
        p.drawRect(QRectF(cx - s * .15, cy - s * .08, s * .10, s * .12)); p.drawRect(QRectF(cx + s * .05, cy - s * .08, s * .10, s * .12))
    elif kind == "guard":
        _shadow(p, cx, cy + s * .32, s * .28, s * .06)
        _outlined(p, QColor(theme.PURPLE), s)
        p.drawRoundedRect(QRectF(cx - s * .30, cy - s * .28, s * .60, s * .58), s * .08, s * .08)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#f1edff")); p.drawEllipse(QPointF(cx, cy), s * .15, s * .15)
        p.setBrush(QColor("#1d1440")); p.drawEllipse(QPointF(cx, cy), s * .07, s * .07)
    elif kind == "trap":
        p.setPen(Qt.NoPen); p.setBrush(QColor("#2a1a1a")); p.drawRect(QRectF(cx - s * .36, cy + s * .12, s * .72, s * .2))
        _outlined(p, QColor(theme.RED), s, 0.035)
        for i in range(3):
            x0 = cx - s * .32 + i * s * .22
            p.drawPolygon(QPolygonF([QPointF(x0, cy + s * .16), QPointF(x0 + s * .10, cy - s * .26), QPointF(x0 + s * .20, cy + s * .16)]))
    elif kind == "key":
        col = QColor(KEY_COLORS[key_id % len(KEY_COLORS)])
        _shadow(p, cx, cy + s * .22, s * .30, s * .05)
        _outlined(p, col, s, 0.04)
        p.drawEllipse(QPointF(cx - s * .16, cy), s * .15, s * .15)
        p.drawRect(QRectF(cx - s * .02, cy - s * .045, s * .36, s * .09))
        p.drawRect(QRectF(cx + s * .22, cy, s * .07, s * .15)); p.drawRect(QRectF(cx + s * .10, cy, s * .06, s * .11))
        p.setPen(Qt.NoPen); p.setBrush(QColor(FLOOR)); p.drawEllipse(QPointF(cx - s * .16, cy), s * .05, s * .05)
    elif kind == "door":
        col = QColor(KEY_COLORS[key_id % len(KEY_COLORS)])
        _outlined(p, QColor("#10141b"), s, 0.04)
        p.drawRect(QRectF(cx - s * .36, cy - s * .40, s * .72, s * .80))
        p.setPen(QPen(col, max(2.0, s * .08), Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin)); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(cx - s * .31, cy - s * .35, s * .62, s * .70))
        p.setPen(Qt.NoPen); p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy - s * .06), s * .09, s * .09); p.drawRect(QRectF(cx - s * .035, cy - s * .02, s * .07, s * .18))
    elif kind == "orb":
        grad = QRadialGradient(QPointF(cx, cy), s * .5)
        grad.setColorAt(0, QColor(154, 134, 230, 150)); grad.setColorAt(1, QColor(154, 134, 230, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(grad)); p.drawEllipse(QPointF(cx, cy), s * .5, s * .5)
        _outlined(p, QColor(theme.PURPLE), s, 0.045)
        p.drawEllipse(QPointF(cx, cy), s * .22, s * .22)
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 200)); p.drawEllipse(QPointF(cx - s * .07, cy - s * .08), s * .06, s * .06)
    elif kind == "coin":
        _outlined(p, QColor(theme.AMBER), s, 0.045)
        p.drawEllipse(QPointF(cx, cy), s * .17, s * .17)
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor("#a87a1c"), max(1.0, s * .035))); p.drawEllipse(QPointF(cx, cy), s * .09, s * .09)
    elif kind in ("heart", "heart_off"):
        path = _heart_path(cx, cy, s * 1.5)
        if kind == "heart":
            p.setPen(QPen(OUTLINE, max(1.0, s * .05), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(QColor(theme.RED))
        else:
            p.setPen(QPen(QColor(theme.BORDER_STRONG), max(1.2, s * .07))); p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.restore()


class LevelView(QWidget):
    """Draws a level (or a running game). Emits ``keyMoved`` for arrow/WASD presses in play mode."""

    keyMoved = Signal(int, int)
    waitPressed = Signal()
    restartPressed = Signal()

    def __init__(self, parent: Optional[QWidget] = None, interactive: bool = False) -> None:
        super().__init__(parent)
        self.level: Optional[Level] = None
        self.engine: Optional[GameEngine] = None
        self.show_route = False
        self.show_threat = False
        self.show_lanes = True
        self.show_rulers = False          # coordinate rulers (used by the Create Level preview)
        self._route: List[Pos] = []
        self._hint: List[Pos] = []
        self._threat: Set[Pos] = set()
        self.interactive = interactive
        self.setMinimumSize(240, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        if interactive:
            self.setFocusPolicy(Qt.StrongFocus)

    # ------------------------------------------------------------------ data
    def set_level(self, level: Optional[Level]) -> None:
        self.level = level
        self.engine = None
        self._recompute_overlays()
        self.update()

    def set_engine(self, engine: Optional[GameEngine]) -> None:
        self.engine = engine
        self.level = engine.level if engine else None
        self._recompute_overlays()
        self.update()

    def set_overlays(self, route: Optional[bool] = None, threat: Optional[bool] = None) -> None:
        if route is not None:
            self.show_route = route
        if threat is not None:
            self.show_threat = threat
        self._recompute_overlays()
        self.update()

    def set_hint(self, path: Optional[List[Pos]]) -> None:
        """Show (or clear, with ``None``) a hint path. Purely visual - the player is never moved."""
        self._hint = list(path or [])
        self.update()

    def _recompute_overlays(self) -> None:
        self._route, self._threat = [], set()
        if self.level is None:
            return
        if self.show_route:
            self._route = solve_level(self.level).route
        if self.show_threat:
            self._threat = enemy_threat_cells(self.level)

    # ------------------------------------------------------------------ geometry
    def _margin(self) -> int:
        return 24 if self.show_rulers else 10

    def _geometry(self):
        lv = self.level
        assert lv is not None
        margin = self._margin()
        cell = min((self.width() - 2 * margin) / lv.width, (self.height() - 2 * margin) / lv.height)
        w, h = cell * lv.width, cell * lv.height
        return cell, (self.width() - w) / 2, (self.height() - h) / 2

    def _cell_at(self, x: float, y: float) -> Optional[Pos]:
        if self.level is None:
            return None
        cell, ox, oy = self._geometry()
        c, r = int((x - ox) // cell), int((y - oy) // cell)
        return (r, c) if 0 <= r < self.level.height and 0 <= c < self.level.width else None

    # ------------------------------------------------------------------ painting
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.BG_DEEP))
        if self.level is None:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "No level yet")
            return
        lv, eng = self.level, self.engine
        cell, ox, oy = self._geometry()
        bw, bh = cell * lv.width, cell * lv.height

        def rect(pos: Pos) -> QRectF:
            return QRectF(ox + pos[1] * cell, oy + pos[0] * cell, cell, cell)

        # board frame + crop marks
        p.setPen(QPen(QColor(theme.BORDER_STRONG), 1)); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(ox - 1, oy - 1, bw + 2, bh + 2))
        p.setPen(QPen(QColor(theme.CYAN), 1.5))
        m = 6
        for x0, y0, sx, sy in ((ox - 5, oy - 5, 1, 1), (ox + bw + 5, oy - 5, -1, 1),
                               (ox - 5, oy + bh + 5, 1, -1), (ox + bw + 5, oy + bh + 5, -1, -1)):
            p.drawLine(QPointF(x0, y0), QPointF(x0 + sx * m, y0)); p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + sy * m))
        if self.show_rulers:
            f = QFont(self.font()); f.setFamilies(theme.MONO_FALLBACKS); f.setPointSizeF(7.0); p.setFont(f)
            p.setPen(QColor(theme.FAINT))
            for c in range(0, lv.width, 5):
                p.drawText(QRectF(ox + c * cell, oy - 20, cell * 2, 14), Qt.AlignLeft | Qt.AlignVCenter, str(c))
            for r in range(0, lv.height, 5):
                p.drawText(QRectF(ox - 22, oy + r * cell, 18, cell), Qt.AlignRight | Qt.AlignVCenter, str(r))

        for r in range(lv.height):
            for c in range(lv.width):
                if lv.is_wall((r, c)):
                    draw_wall(p, rect((r, c)),
                              top_exposed=r > 0 and not lv.is_wall((r - 1, c)),
                              bottom_exposed=r + 1 < lv.height and not lv.is_wall((r + 1, c)),
                              left_exposed=c > 0 and not lv.is_wall((r, c - 1)),
                              right_exposed=c + 1 < lv.width and not lv.is_wall((r, c + 1)))
                else:
                    draw_symbol(p, "floor", rect((r, c)))
        # overlays under entities
        if self._threat:
            p.setPen(Qt.NoPen); p.setBrush(QColor(224, 103, 79, 48))
            for pos in self._threat:
                p.drawRect(rect(pos))
        if self.show_lanes:
            p.setPen(QPen(QColor(224, 103, 79, 130), max(1.5, cell * .07), Qt.DotLine))
            for e in lv.enemies:
                if e.kind == EnemyType.PATROL and len(e.patrol) > 1:
                    p.drawLine(rect(e.patrol[0]).center(), rect(e.patrol[-1]).center())
        if self._route:
            p.setPen(Qt.NoPen); p.setBrush(QColor(52, 207, 224, 150))
            for pos in self._route[1:-1]:
                c0 = rect(pos).center()
                p.drawRect(QRectF(c0.x() - cell * .07, c0.y() - cell * .07, cell * .14, cell * .14))
        if len(self._hint) > 1:
            p.setPen(QPen(QColor(theme.AMBER), max(2.0, cell * .10), Qt.DashLine, Qt.RoundCap))
            for a, b in zip(self._hint, self._hint[1:]):
                p.drawLine(rect(a).center(), rect(b).center())
            p.setPen(QPen(QColor(theme.AMBER), max(1.5, cell * .07))); p.setBrush(Qt.NoBrush)
            p.drawEllipse(rect(self._hint[-1]).center(), cell * .30, cell * .30)

        # entities
        orbs_left = len(eng.orbs) if eng else len(lv.orbs)
        draw_symbol(p, "start", rect(lv.start))
        draw_symbol(p, "exit", rect(lv.exit), dim=bool(eng and orbs_left > 0))
        for pos in lv.traps:
            draw_symbol(p, "trap", rect(pos))
        for pos, kid in lv.doors.items():
            if eng is None or (pos not in eng.open_doors and kid not in eng.keys):
                draw_symbol(p, "door", rect(pos), kid)
        for pos, kid in (eng.keys_on_map if eng else lv.keys).items():
            draw_symbol(p, "key", rect(pos), kid)
        for pos in (eng.coins if eng else lv.coins):
            draw_symbol(p, "coin", rect(pos))
        for pos in (eng.orbs if eng else lv.orbs):
            draw_symbol(p, "orb", rect(pos))
        if eng:
            for en in eng.enemies:
                draw_symbol(p, en.kind.value, rect(en.pos))
            blink = eng.invulnerable > 0 and eng.turn % 2 == 0
            if not blink:
                draw_symbol(p, "player", rect(eng.player))
        else:
            for e in lv.enemies:
                draw_symbol(p, e.kind.value, rect(e.pos))

        # end-of-game panel
        if eng and eng.status != GameStatus.PLAYING:
            won = eng.status == GameStatus.WON
            col = QColor(theme.GREEN if won else theme.RED)
            p.setPen(Qt.NoPen); p.setBrush(QColor(11, 14, 19, 190)); p.drawRect(QRectF(ox, oy, bw, bh))
            pw, ph = min(bw * 0.86, 380.0), min(bh * 0.34, 118.0)
            panel = QRectF(ox + (bw - pw) / 2, oy + (bh - ph) / 2, pw, ph)
            p.setPen(QPen(col, 2)); p.setBrush(QColor(theme.SURFACE)); p.drawRoundedRect(panel, 6, 6)
            p.setPen(Qt.NoPen); p.setBrush(col); p.drawRect(QRectF(panel.left(), panel.top() + 6, 4, panel.height() - 12))
            f = QFont(self.font()); f.setBold(True); f.setPointSizeF(max(13.0, min(22.0, pw / 15.0))); p.setFont(f)
            p.setPen(col)
            p.drawText(QRectF(panel.left() + 14, panel.top() + 8, panel.width() - 20, panel.height() * 0.55),
                       Qt.AlignLeft | Qt.AlignVCenter, "LEVEL COMPLETE" if won else "GAME OVER")
            f2 = QFont(self.font()); f2.setPointSizeF(9.5); p.setFont(f2); p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(panel.left() + 14, panel.top() + panel.height() * 0.55, panel.width() - 20, panel.height() * 0.4),
                       Qt.AlignLeft | Qt.AlignTop,
                       f"Escaped in {eng.turn} turns - press R to play again" if won else "Press R to restart the level")

    # ------------------------------------------------------------------ interaction
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = self._cell_at(event.position().x(), event.position().y())
        lv = self.level
        if pos is None or lv is None:
            QToolTip.hideText()
            return
        names = []
        if lv.is_wall(pos): names.append("Wall")
        if pos == lv.start: names.append("Start")
        if pos == lv.exit: names.append("Exit")
        if pos in lv.traps: names.append("Trap")
        if pos in lv.keys: names.append(f"Key #{lv.keys[pos] + 1}")
        if pos in lv.doors: names.append(f"Locked door #{lv.doors[pos] + 1}")
        if pos in lv.coins: names.append("Coin")
        if pos in lv.orbs: names.append("Objective orb")
        names += [f"{e.kind.value.title()} enemy" for e in lv.enemies if e.pos == pos]
        QToolTip.showText(event.globalPosition().toPoint(), f"({pos[0]}, {pos[1]})  " + (", ".join(names) or "Floor"), self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.interactive:
            self.setFocus()
        super().mousePressEvent(event)

    def handle_key(self, event) -> bool:
        """Translate a key press into a game signal. Returns True if the key was a game key."""
        moves = {Qt.Key_Up: (-1, 0), Qt.Key_W: (-1, 0), Qt.Key_Down: (1, 0), Qt.Key_S: (1, 0),
                 Qt.Key_Left: (0, -1), Qt.Key_A: (0, -1), Qt.Key_Right: (0, 1), Qt.Key_D: (0, 1)}
        if event.key() in moves:
            self.keyMoved.emit(*moves[event.key()])
        elif event.key() == Qt.Key_Space:
            self.waitPressed.emit()
        elif event.key() == Qt.Key_R:
            self.restartPressed.emit()
        else:
            return False
        return True

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self.interactive and self.handle_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

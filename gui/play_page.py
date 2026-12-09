"""Page 3 - Play: instructions, legend, a beginner tutorial level, and the playable game."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from game.engine import GameEngine, GameStatus
from game.level import Level
from game.simulation import BotPlayer
from gui import theme
from gui.icons import make_icon
from gui.legend import LegendPanel, legend_icon
from gui.level_view import LevelView
from gui.state import AppState
from gui.widgets import Card, HeartsStat, HudStat, make_segmented, panel_title_label, rule

MISSION_STEPS = [
    ("orb", "Collect every <b>objective</b>"),
    ("key", "Pick up <b>keys</b> to open matching <b>doors</b>"),
    ("trap", "Avoid <b>enemies</b> and <b>traps</b>"),
    ("exit", "Reach the <b>exit</b>"),
]
CONTROL_ROWS = [(["\u2191", "\u2190", "\u2193", "\u2192"], "Move"), (["W", "A", "S", "D"], "Move (alternative)"),
                (["SPACE"], "Wait one turn"), (["R"], "Restart the level")]


def _quiet(button: QPushButton) -> QPushButton:
    """Buttons on this page never take keyboard focus, so arrow keys / Space always reach the game board."""
    button.setFocusPolicy(Qt.NoFocus)
    return button


class PlayPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[str], None]) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.setFocusPolicy(Qt.StrongFocus)
        self.state, self.navigate = state, navigate
        self.engine: Optional[GameEngine] = None
        self.source = "tutorial"
        root = QHBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 10); root.setSpacing(12)

        # ---------------------------------------------------------------- board column
        board = Card()
        top = QHBoxLayout()
        self.title = panel_title_label("Play")
        top.addWidget(self.title, 1)
        self.btn_tutorial = _quiet(QPushButton("Tutorial level")); self.btn_mine = _quiet(QPushButton("My level"))
        make_segmented(self.btn_tutorial, self.btn_mine)
        grp = QButtonGroup(self); grp.setExclusive(True); grp.addButton(self.btn_tutorial); grp.addButton(self.btn_mine)
        top.addWidget(self.btn_tutorial); top.addWidget(self.btn_mine)
        board.body.addLayout(top)

        # HUD strip: lives / keys / objectives / coins / turn
        hud = QFrame(); hud.setObjectName("CardInner")
        hl = QHBoxLayout(hud); hl.setContentsMargins(14, 7, 14, 7); hl.setSpacing(18)
        self.s_lives = HeartsStat()
        self.s_keys = HudStat("key", "Keys")
        self.s_obj = HudStat("orb", "Objectives")
        self.s_coins = HudStat("coin", "Coins")
        self.s_turn = HudStat(None, "Turn")
        hl.addWidget(self.s_lives)
        for w in (self.s_keys, self.s_obj, self.s_coins):
            hl.addWidget(rule(vertical=True)); hl.addWidget(w)
        hl.addStretch(1)
        hl.addWidget(self.s_turn)
        board.body.addWidget(hud)

        self.view = LevelView(interactive=True); self.view.setMinimumSize(320, 320)
        board.body.addWidget(self.view, 1)
        self.message = QLabel("Press an arrow key to start."); self.message.setWordWrap(True)
        self.message.setObjectName("NextStep")
        board.body.addWidget(self.message)
        board.body.addWidget(LegendPanel(compact=True, columns=6))
        root.addWidget(board, 1)

        # ---------------------------------------------------------------- side panel
        side = QVBoxLayout(); side.setSpacing(10); side.setContentsMargins(0, 0, 6, 0)
        self.banner = QLabel("Ready"); self.banner.setObjectName("Banner"); self.banner.setAlignment(Qt.AlignCenter)
        side.addWidget(self.banner)

        mission = Card("Mission")
        for kind, text in MISSION_STEPS:
            row = QHBoxLayout(); row.setSpacing(8)
            icon = QLabel(); icon.setPixmap(legend_icon(kind, 22, floor=False)); icon.setFixedSize(24, 24)
            lab = QLabel(text); lab.setTextFormat(Qt.RichText); lab.setWordWrap(True)
            row.addWidget(icon); row.addWidget(lab, 1)
            mission.body.addLayout(row)
        side.addWidget(mission)

        controls = Card("Controls")
        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        for r, (keys, label) in enumerate(CONTROL_ROWS):
            caps = QHBoxLayout(); caps.setSpacing(3)
            for k in keys:
                cap = QLabel(k); cap.setObjectName("KeyCap"); cap.setAlignment(Qt.AlignCenter)
                caps.addWidget(cap)
            caps.addStretch(1)
            holder = QWidget(); holder.setLayout(caps); caps.setContentsMargins(0, 0, 0, 0)
            desc = QLabel(label); desc.setObjectName("Muted")
            grid.addWidget(holder, r, 0); grid.addWidget(desc, r, 1)
        grid.setColumnStretch(0, 1)
        controls.body.addLayout(grid)
        note = QLabel("Enemies move after you do. If keys stop working, click the board once.")
        note.setObjectName("Faint"); note.setWordWrap(True); note.setStyleSheet("font-size: 8pt;")
        controls.body.addWidget(note)
        side.addWidget(controls)

        row = QHBoxLayout(); row.setSpacing(8)
        self.btn_hint = _quiet(QPushButton("  Hint")); self.btn_hint.setIcon(make_icon("bolt"))
        self.btn_hint.setToolTip("Shows a route to the next target. It does not move you.")
        self.btn_restart = _quiet(QPushButton("  Restart")); self.btn_restart.setIcon(make_icon("refresh"))
        row.addWidget(self.btn_hint); row.addWidget(self.btn_restart)
        side.addLayout(row)
        self.btn_back = _quiet(QPushButton("  Create another level")); self.btn_back.setIcon(make_icon("dice", "#06242a"))
        self.btn_back.setProperty("variant", "primary")
        side.addWidget(self.btn_back)
        side.addStretch(1)
        host = QWidget(); host.setLayout(side); host.setObjectName("Page")
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(host)
        scroll.viewport().setObjectName("Page"); scroll.setFixedWidth(310)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); scroll.setFocusPolicy(Qt.NoFocus)
        root.addWidget(scroll)

        # ---------------------------------------------------------------- wiring
        self.view.keyMoved.connect(self.on_move)
        self.view.waitPressed.connect(self.on_wait)
        self.view.restartPressed.connect(self.restart)
        self.btn_restart.clicked.connect(self.restart)
        self.btn_hint.clicked.connect(self.show_hint)
        self.btn_back.clicked.connect(lambda: self.navigate("create"))
        self.btn_tutorial.clicked.connect(self.use_tutorial)
        self.btn_mine.clicked.connect(self.use_my_level)
        state.level_changed.connect(self._level_changed)
        state.busy_changed.connect(lambda *_: self._update_source_buttons())
        self.btn_tutorial.setChecked(True)
        self._update_source_buttons()

    # ------------------------------------------------------------------ choosing the level
    def _update_source_buttons(self) -> None:
        self.btn_mine.setEnabled(self.state.can_play)
        self.btn_mine.setToolTip("" if self.state.can_play else "Generate a valid level on the Create Level page first.")

    def use_tutorial(self) -> None:
        self.source = "tutorial"
        self.btn_tutorial.setChecked(True)
        self._load(self.state.tutorial_level(), "Beginner tutorial level - small, one enemy, one key and one door.")

    def use_my_level(self) -> None:
        if not self.state.can_play or self.state.level is None:
            self.use_tutorial()
            return
        self.source = "mine"
        self.btn_mine.setChecked(True)
        self._load(self.state.level.copy(), "Your level from the Create Level page.")

    def ensure_level(self) -> None:
        """Called when the page is shown: make sure there is something to play (tutorial by default)."""
        if self.engine is None:
            self.use_tutorial()

    def _level_changed(self) -> None:
        self._update_source_buttons()
        if self.source == "mine":
            self.use_my_level()

    def _load(self, level: Level, description: str) -> None:
        self.engine = GameEngine(level, seed=level.settings.seed)
        self.view.set_hint(None)
        self.view.set_engine(self.engine)
        self.title.setText("PLAY  \u00b7  " + ("TUTORIAL" if self.source == "tutorial" else "MY LEVEL"))
        self.message.setText(description + " Use the arrow keys to move.")
        self.sync()
        self.focus_game()

    # ------------------------------------------------------------------ game flow
    def focus_game(self) -> None:
        self.view.setFocus(Qt.OtherFocusReason)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.ensure_level()
        self.focus_game()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        """Fallback: if focus is on the page itself, game keys still work."""
        if not self.view.handle_key(event):
            super().keyPressEvent(event)

    def restart(self) -> None:
        if self.engine:
            self.engine.reset()
            self.view.set_hint(None)
            self.message.setText("Level restarted. Use the arrow keys to move.")
            self.sync()
            self.focus_game()

    def on_move(self, dr: int, dc: int) -> None:
        if self.engine:
            self.view.set_hint(None)
            self._after(self.engine.move(dr, dc))

    def on_wait(self) -> None:
        if self.engine:
            self.view.set_hint(None)
            self._after(self.engine.wait())

    def show_hint(self) -> None:
        """Display (not follow) a route to the next target, planned by the same Dijkstra/BFS logic as the bot."""
        e = self.engine
        if e is None or e.status != GameStatus.PLAYING:
            return
        path = BotPlayer(e).suggest_route()
        self.view.set_hint(path)
        self.message.setText("Hint: follow the dotted yellow line to your next target." if len(path) > 1
                             else "No route found from here - try restarting.")
        self.focus_game()

    def _after(self, events) -> None:
        if events:
            self.message.setText(events[-1] if len(events) == 1 else "  ".join(events[-2:]))
        self.sync()

    def sync(self) -> None:
        e = self.engine
        self.view.update()
        if e is None:
            self.banner.setText("No level loaded")
            return
        lv = e.level
        self.s_lives.set_lives(e.lives, e.max_lives)
        total_keys = len(set(lv.keys.values()))
        self.s_keys.set_value(f"{len(e.keys)} / {total_keys}", "keys collected / keys on this level")
        self.s_obj.set_value(f"{e.orbs_collected} / {len(lv.orbs)}", f"{e.objectives_remaining} objective(s) left")
        self.s_coins.set_value(f"{e.coins_collected} / {len(lv.coins)}", "optional bonus coins")
        self.s_turn.set_value(str(e.turn))
        text, color = {GameStatus.PLAYING: ("PLAYING", theme.CYAN), GameStatus.WON: ("YOU WIN!", theme.GREEN),
                       GameStatus.LOST: ("GAME OVER", theme.RED)}[e.status]
        self.banner.setText(text)
        self.banner.setStyleSheet(f"color: {color}; border: 1px solid {color};")
        if e.status == GameStatus.WON:
            self.message.setText(f"You escaped in {e.turn} turns with {e.lives} lives left! Press R to play again or "
                                 "create another level.")
        elif e.status == GameStatus.LOST:
            self.message.setText("You ran out of lives. Press R (or Restart) to try again.")
        self.btn_hint.setEnabled(e.status == GameStatus.PLAYING)

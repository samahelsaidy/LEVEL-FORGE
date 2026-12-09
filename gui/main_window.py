"""Main window: a slim top bar with exactly three pages - Create Level, Agents, Play."""
from __future__ import annotations

from typing import Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from app_config import AppConfig
from gui import theme
from gui.agent_page import AgentPage
from gui.editor_page import CreateLevelPage
from gui.icons import logo_pixmap, make_icon
from gui.play_page import PlayPage
from gui.state import AppState
from gui.widgets import FadeStack, repolish

#: (page key, button label, icon)
NAV = [("create", "Create Level", "editor"), ("agents", "Agents", "agents"), ("play", "Play", "play")]


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.setWindowTitle("LEVEL FORGE - Autonomous Multi-Agent Game Level Designer")
        self._fit_to_screen()
        self.state = AppState(config)

        central = QWidget(); self.setCentralWidget(central)
        root = QVBoxLayout(central); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        bar = QWidget(); bar.setObjectName("TopBar"); bar.setFixedHeight(48)
        bl = QHBoxLayout(bar); bl.setContentsMargins(16, 0, 16, 0); bl.setSpacing(0)
        mark = QLabel(); mark.setPixmap(logo_pixmap(26)); mark.setFixedSize(26, 26)
        logo = QLabel("LEVEL <span style='color:%s'>FORGE</span>" % theme.CYAN); logo.setObjectName("Wordmark")
        font = logo.font(); font.setLetterSpacing(QFont.AbsoluteSpacing, 1.6); logo.setFont(font)
        bl.addWidget(mark); bl.addSpacing(9); bl.addWidget(logo); bl.addSpacing(28)
        self.nav_buttons: Dict[str, QPushButton] = {}
        self.pages: Dict[str, QWidget] = {}
        self.stack = FadeStack()
        self.pages["create"] = CreateLevelPage(self.state, self.navigate)
        self.pages["agents"] = AgentPage(self.state)
        self.pages["play"] = PlayPage(self.state, self.navigate)
        for key, label, icon in NAV:
            b = QPushButton("  " + label)
            b.setProperty("nav", "true"); b.setProperty("active", "false")
            b.setIcon(make_icon(icon, theme.MUTED))
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)               # navigation buttons never steal the game's keyboard focus
            b.setFixedHeight(48)
            b.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self.nav_buttons[key] = b
            bl.addWidget(b)
            self.stack.addWidget(self.pages[key])
        bl.addStretch(1)
        self.busy_label = QLabel(); self._set_busy_label(False)
        bl.addWidget(self.busy_label)
        root.addWidget(bar)
        root.addWidget(self.stack, 1)

        self.state.toast.connect(lambda t: self.statusBar().showMessage(t, 6000))
        self.state.busy_changed.connect(lambda busy, _t: self._set_busy_label(busy))
        self.navigate("create", animate=False)        # the application always starts on Create Level

    def _set_busy_label(self, busy: bool) -> None:
        """Small activity indicator in the top bar: AGENTS WORKING (cyan) / AGENTS IDLE (dim)."""
        color = theme.CYAN if busy else theme.FAINT
        self.busy_label.setText(f"<span style='color:{color}'>\u25cf</span> "
                                f"<span style='color:{theme.TEXT if busy else theme.MUTED}'>"
                                f"{'AGENTS WORKING' if busy else 'AGENTS IDLE'}</span>")
        self.busy_label.setStyleSheet("font-size: 8pt; font-weight: 700;")

    def _fit_to_screen(self) -> None:
        """A comfortable default size that still fits typical 1366x768 Windows laptops."""
        screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        w, h = (min(1280, int(avail.width() * 0.96)), min(780, int(avail.height() * 0.94))) if avail else (1280, 780)
        self.setMinimumSize(1120, 690)
        self.resize(max(1120, w), max(690, h))

    # ------------------------------------------------------------------ navigation
    def current_page(self) -> str:
        return list(self.pages)[self.stack.currentIndex()]

    def navigate(self, key: str, animate: bool = True) -> None:
        """Show a page. ``"play:mine"`` opens Play with the level created on the Create Level page."""
        mine = key == "play:mine"
        key = "play" if mine else key
        if key not in self.pages:
            raise KeyError(f"unknown page: {key}")
        play: PlayPage = self.pages["play"]  # type: ignore[assignment]
        if mine:
            play.use_my_level()
        idx = list(self.pages).index(key)
        if animate:
            self.stack.fade_to(idx)
        else:
            self.stack.setCurrentIndex(idx)
        for k, b in self.nav_buttons.items():
            active = k == key
            b.setProperty("active", "true" if active else "false")
            b.setIcon(make_icon(dict((a, c) for a, _, c in NAV)[k], "#ffffff" if active else theme.MUTED))
            repolish(b)
        if key == "play":
            play.ensure_level()
            play.focus_game()

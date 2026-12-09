"""Page 2 - Agents: a monitoring console for the six agents and their communication.

Everything shown is driven by real events: the agent's live ``status`` and the real messages that crossed the
MessageBus (translated into plain English by :mod:`gui.explain`). Each agent has one identity colour (``theme``)
that is reused for its panel, its log entries and the charts.
"""
from __future__ import annotations

import html
from typing import Dict, List

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QTextEdit,
                               QVBoxLayout, QWidget)

from agents import names
from agents.base_agent import AgentStatus
from gui import theme
from gui.explain import RESPONSIBILITIES, short
from gui.state import AppState, MessageRecord
from gui.widgets import Card, panel_title_label, repolish, rule

AGENT_COLORS = theme.AGENT_COLORS
STATUS_COLORS = {"Waiting": theme.FAINT, "Working": theme.CYAN, "Completed": theme.GREEN, "Failed": theme.RED}
MAX_SHOWN = 700


def display_status(status: AgentStatus, has_acted: bool) -> str:
    """Beginner-friendly status: Waiting / Working / Completed / Failed."""
    if status == AgentStatus.ERROR:
        return "Failed"
    if status == AgentStatus.WORKING:
        return "Working"
    if status == AgentStatus.DONE:
        return "Completed"
    return "Completed" if has_acted else "Waiting"      # IDLE / WAITING after having done something = finished


class AgentCard(QFrame):
    """Status panel of one agent: identity colour bar, status indicator, latest action and latest message."""

    def __init__(self, state: AppState, agent) -> None:
        super().__init__()
        self.setObjectName("AgentCard")
        self.state, self.agent = state, agent
        color = AGENT_COLORS.get(agent.name, theme.PURPLE)
        self.setStyleSheet(f"QFrame#AgentCard {{ border-left: 4px solid {color}; }}")
        self.setMinimumHeight(132)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8); lay.setSpacing(4)
        head = QHBoxLayout(); head.setSpacing(6)
        name = QLabel(short(agent.name).upper())
        name.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 9.5pt;")
        font = name.font(); font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.0); name.setFont(font)
        self.dot = QLabel("\u25cf"); self.dot.setStyleSheet(f"color: {theme.FAINT}; font-size: 9pt;")
        self.pill = QLabel("Waiting"); self.pill.setObjectName("Pill")
        head.addWidget(name, 1); head.addWidget(self.dot); head.addWidget(self.pill)
        lay.addLayout(head)
        resp = QLabel(RESPONSIBILITIES.get(agent.name, agent.responsibility))
        resp.setWordWrap(True); resp.setObjectName("Muted"); resp.setStyleSheet(f"font-size: 8pt; color: {theme.MUTED};")
        lay.addWidget(resp)
        lay.addWidget(rule())
        self.action = QLabel(); self.action.setWordWrap(True); self.action.setTextFormat(Qt.RichText)
        self.message = QLabel(); self.message.setWordWrap(True); self.message.setTextFormat(Qt.RichText)
        lay.addWidget(self.action)
        lay.addWidget(self.message)
        lay.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        info = self.state.agent_info.get(self.agent.name)
        action = info.action if info else ""
        if not action and self.agent.last_decision not in ("", "-"):
            action = self.agent.last_decision            # the agent's own real decision text
        label = display_status(self.agent.status, bool(action))
        col = STATUS_COLORS[label]
        self.pill.setText(label)
        self.pill.setStyleSheet(f"color: {col}; background: transparent;")
        self.dot.setStyleSheet(f"color: {col}; font-size: 9pt;")
        if self.property("state") != label:
            self.setProperty("state", label)
            repolish(self)
        cap = f"color:{theme.FAINT}; font-size:7.5pt; font-weight:700"
        act_color = theme.RED if (info and info.failed) else theme.TEXT
        self.action.setText(f"<span style='{cap}'>LATEST ACTION</span><br>"
                            f"<span style='color:{act_color}; font-size:9pt'>{html.escape(action) if action else 'Nothing yet.'}</span>")
        msg = info.message if info else ""
        self.message.setText(f"<span style='{cap}'>LATEST MESSAGE</span><br>"
                             f"<span style='color:{theme.MUTED}; font-size:8pt'>"
                             f"{html.escape(msg) if msg else 'No messages yet.'}</span>")


class AgentPage(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.state = state
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.viewport().setObjectName("Page")
        outer.addWidget(scroll)
        host = QWidget(); host.setObjectName("Page"); scroll.setWidget(host)
        root = QVBoxLayout(host); root.setContentsMargins(18, 12, 18, 12); root.setSpacing(10)
        t = QLabel("Agents"); t.setObjectName("Title")
        s = QLabel("Six independent programs, one job each. They cooperate only by sending each other messages.")
        s.setObjectName("Subtitle"); s.setWordWrap(True)
        root.addWidget(t); root.addWidget(s)

        body = QHBoxLayout(); body.setSpacing(12)
        root.addLayout(body, 1)

        # ---------------------------------------------------------------- left: agent status panels
        left = QVBoxLayout(); left.setSpacing(6)
        left.addWidget(panel_title_label("Agent status"))
        grid = QGridLayout(); grid.setSpacing(8)
        self.cards: Dict[str, AgentCard] = {}
        order = [names.COORDINATOR, names.GENERATOR, names.ENEMY, names.PUZZLE, names.TESTER, names.OPTIMIZER]
        by_name = {a.name: a for a in state.system.agents}
        for i, n in enumerate(order):
            card = AgentCard(state, by_name[n])
            self.cards[n] = card
            grid.addWidget(card, i // 2, i % 2)
        left.addLayout(grid)
        left.addStretch(1)
        body.addLayout(left, 7)

        # ---------------------------------------------------------------- right: activity feed
        log = Card("Activity feed")
        bar = QHBoxLayout()
        self.live = QLabel(); self.live.setObjectName("Muted")
        self.count = QLabel("0 messages"); self.count.setObjectName("Muted")
        self.technical = QCheckBox("Show technical messages")
        self.technical.setToolTip("Show the raw MessageBus messages (type and payload summary) instead of "
                                  "plain English.")
        bar.addWidget(self.live); bar.addSpacing(10); bar.addWidget(self.count); bar.addStretch(1)
        bar.addWidget(self.technical)
        log.body.addLayout(bar)
        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(300)
        self.log.document().setMaximumBlockCount(MAX_SHOWN)
        log.body.addWidget(self.log, 1)
        body.addWidget(log, 5)

        self._showing_placeholder = True
        self.technical.toggled.connect(self.render_log)
        state.message_event.connect(self._on_message)
        state.log_cleared.connect(self.render_log)
        state.busy_changed.connect(lambda busy, _t: self._set_live(busy))
        self._set_live(False)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(250)
        self.render_log()

    def _set_live(self, busy: bool) -> None:
        color = theme.CYAN if busy else theme.FAINT
        self.live.setText(f"<span style='color:{color}'>\u25cf</span> "
                          f"<span style='font-weight:700; font-size:8pt'>{'LIVE' if busy else 'IDLE'}</span>")

    # ------------------------------------------------------------------ log
    def _line(self, r: MessageRecord) -> str:
        color = AGENT_COLORS.get(r.sender, theme.TEXT)
        body = html.escape(r.raw.replace("->", "\u2192")) if self.technical.isChecked() else html.escape(r.readable)
        text_color = theme.RED if r.failed else theme.TEXT
        return (f"<span style='color:{theme.FAINT}'>{r.time}</span>&nbsp; "
                f"<span style='color:{color}'>\u258c</span><span style='color:{text_color}'>{body}</span>")

    def _visible(self, r: MessageRecord) -> bool:
        return self.technical.isChecked() or not r.hidden_in_readable

    def _on_message(self, r: MessageRecord) -> None:
        if self._visible(r):
            if self._showing_placeholder:
                self.log.clear()
                self._showing_placeholder = False
            self.log.append(self._line(r))
            sb = self.log.verticalScrollBar(); sb.setValue(sb.maximum())
        self._update_count()
        self.refresh()

    def _update_count(self) -> None:
        shown = sum(1 for r in self.state.records if self._visible(r))
        self.count.setText(f"{shown} message{'s' if shown != 1 else ''}"
                           + ("" if self.technical.isChecked() else "  (internal scoring messages hidden)"))

    def render_log(self) -> None:
        self.log.clear()
        recs: List[MessageRecord] = [r for r in self.state.records if self._visible(r)][-MAX_SHOWN:]
        self._showing_placeholder = not recs
        if recs:
            self.log.setHtml("<br>".join(self._line(r) for r in recs))
            sb = self.log.verticalScrollBar(); sb.setValue(sb.maximum())
        else:
            self.log.setHtml(f"<span style='color:{theme.MUTED}'>No messages yet. Generate a level on the Create "
                             "Level page and the agents will start talking.</span>")
        self._update_count()
        self.refresh()

    def refresh(self) -> None:
        for c in self.cards.values():
            c.refresh()

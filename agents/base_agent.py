"""Common behaviour of all agents: identity, state, messaging and bookkeeping."""
from __future__ import annotations

from enum import Enum
from typing import Any, Callable, Dict, Optional

from communication.message import Message, MessageType
from communication.message_bus import MessageBus


class AgentStatus(str, Enum):
    IDLE = "Idle"
    WORKING = "Working"
    WAITING = "Waiting"
    DONE = "Done"
    ERROR = "Error"


class BaseAgent:
    """Base class: handlers are registered per :class:`MessageType`."""

    def __init__(self, name: str, responsibility: str, bus: MessageBus) -> None:
        self.name = name
        self.responsibility = responsibility
        self.bus = bus
        self.status = AgentStatus.IDLE
        self.current_task = "Waiting for instructions"
        self.last_decision = "-"
        self.sent_count = 0
        self.received_count = 0
        self._handlers: Dict[MessageType, Callable[[Message], Optional[Message]]] = {}
        bus.register(self)

    # ------------------------------------------------------------------ state
    def set_state(self, status: AgentStatus, task: Optional[str] = None) -> None:
        self.status = status
        if task is not None:
            self.current_task = task

    def decide(self, text: str) -> None:
        """Record the agent's latest decision (shown in the Agent Control Center)."""
        self.last_decision = text

    def reset(self) -> None:
        self.status = AgentStatus.IDLE
        self.current_task = "Waiting for instructions"
        self.last_decision = "-"
        self.sent_count = 0
        self.received_count = 0

    def snapshot(self) -> Dict[str, Any]:
        return {"name": self.name, "responsibility": self.responsibility, "status": self.status.value,
                "task": self.current_task, "decision": self.last_decision,
                "sent": self.sent_count, "received": self.received_count}

    # ------------------------------------------------------------------ messaging
    def on(self, mtype: MessageType, handler: Callable[[Message], Optional[Message]]) -> None:
        self._handlers[mtype] = handler

    def receive(self, msg: Message) -> Optional[Message]:
        """Dispatch ``msg`` to its handler; errors become ERROR replies (never silent)."""
        handler = self._handlers.get(msg.type)
        if handler is None:
            return self.reply(msg, MessageType.ERROR, {"error": f"{self.name} cannot handle {msg.type.value}"})
        try:
            return handler(msg)
        except Exception as exc:  # noqa: BLE001 - surfaced to the sender as an ERROR message
            self.set_state(AgentStatus.ERROR, f"Failed: {exc}")
            return self.reply(msg, MessageType.ERROR, {"error": f"{type(exc).__name__}: {exc}"})

    def reply(self, to: Message, mtype: MessageType, payload: Dict[str, Any]) -> Message:
        return Message(self.name, to.sender, mtype, payload, reply_to=to.id)

    def request(self, receiver: str, mtype: MessageType, payload: Dict[str, Any]) -> Message:
        """Send a request and return the reply; raises if the receiver answered with ERROR."""
        reply = self.bus.request(Message(self.name, receiver, mtype, payload))
        if reply is None:
            raise RuntimeError(f"{receiver} did not reply to {mtype.value}")
        if reply.type == MessageType.ERROR:
            raise RuntimeError(f"{receiver} failed: {reply.payload.get('error')}")
        return reply

    def notify(self, receiver: str, mtype: MessageType, payload: Dict[str, Any]) -> None:
        self.bus.notify(Message(self.name, receiver, mtype, payload))

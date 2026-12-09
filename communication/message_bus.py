"""A synchronous message bus connecting the agents.

``request`` delivers a message to its receiver, which handles it and returns a reply message;
both are logged and counted. Observers (the GUI) can subscribe to the live message stream.
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Callable, Dict, List, Optional

from communication.message import Message, MessageType

if TYPE_CHECKING:  # pragma: no cover
    from agents.base_agent import BaseAgent


class UnknownAgentError(KeyError):
    """Raised when a message is addressed to an agent that is not registered."""


class MessageBus:
    """Registry + router + log for agent messages."""

    def __init__(self) -> None:
        self._agents: Dict[str, "BaseAgent"] = {}
        self.log: List[Message] = []
        self._observers: List[Callable[[Message], None]] = []
        self._lock = threading.Lock()

    def register(self, agent: "BaseAgent") -> None:
        self._agents[agent.name] = agent

    def agent(self, name: str) -> "BaseAgent":
        try:
            return self._agents[name]
        except KeyError as exc:
            raise UnknownAgentError(name) from exc

    @property
    def agents(self) -> List["BaseAgent"]:
        return list(self._agents.values())

    def subscribe(self, callback: Callable[[Message], None]) -> None:
        self._observers.append(callback)

    def unsubscribe(self, callback: Callable[[Message], None]) -> None:
        if callback in self._observers:
            self._observers.remove(callback)

    def clear_log(self) -> None:
        with self._lock:
            self.log.clear()

    def _record(self, msg: Message) -> None:
        with self._lock:
            self.log.append(msg)
        sender = self._agents.get(msg.sender)
        receiver = self._agents.get(msg.receiver)
        if sender is not None:
            sender.sent_count += 1
        if receiver is not None:
            receiver.received_count += 1
        for cb in list(self._observers):
            cb(msg)

    def request(self, msg: Message) -> Optional[Message]:
        """Deliver ``msg`` and return the receiver's reply (``None`` for notifications)."""
        receiver = self.agent(msg.receiver)
        self._record(msg)
        reply = receiver.receive(msg)
        if reply is not None:
            self._record(reply)
        return reply

    def notify(self, msg: Message) -> None:
        """Deliver a fire-and-forget notification."""
        self.request(msg)

    def count(self, mtype: Optional[MessageType] = None) -> int:
        return len(self.log) if mtype is None else sum(1 for m in self.log if m.type == mtype)

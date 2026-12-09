"""Shared application state and the background workers that run the agents.

Every long operation (generate / test / optimize) runs in a ``QThread`` so the window never freezes. Agent
messages are forwarded from the worker thread to the GUI thread as Qt signals (queued connections are
thread-safe) and turned into plain-English records for the Agents page.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QObject, QThread, Signal

from agents.coordinator_agent import PipelineConfig, PipelineResult
from agents.system import AgentSystem
from agents.tester_agent import TestReport
from algorithms.validation import LevelValidator
from app_config import AppConfig
from communication.message import Message
from game.level import Level, LevelSettings
from game.persistence import load_level, save_level
from gui.explain import Explained, explain_message

MAX_RECORDS = 3000


# ---------------------------------------------------------------------------------------------------- workers
class _BaseWorker(QThread):
    """Runs a callable on a thread and forwards every bus message as a signal."""

    message = Signal(object)          # communication.message.Message
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, system: AgentSystem) -> None:
        super().__init__()
        self.system = system

    def _on_message(self, msg: Message) -> None:
        self.message.emit(msg)

    def work(self) -> Any:             # pragma: no cover - overridden
        raise NotImplementedError

    def run(self) -> None:  # noqa: D401 - Qt entry point
        self.system.bus.subscribe(self._on_message)
        try:
            self.finished_ok.emit(self.work())
        except Exception as exc:  # noqa: BLE001 - shown to the user, never swallowed
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.system.bus.unsubscribe(self._on_message)


class TaskWorker(_BaseWorker):
    """Runs ``fn()`` (which talks to the agents) in the background."""

    def __init__(self, system: AgentSystem, fn: Callable[[], Any]) -> None:
        super().__init__(system)
        self.fn = fn

    def work(self) -> Any:
        return self.fn()


class PipelineWorker(_BaseWorker):
    """Runs ``Coordinator.run_pipeline`` in the background and reports stages and GA progress."""

    stage = Signal(str, str, str)
    progress = Signal(dict)

    def __init__(self, system: AgentSystem, settings: LevelSettings, cfg: PipelineConfig,
                 start_level: Optional[Level] = None, reset: bool = True) -> None:
        super().__init__(system)
        self.settings, self.cfg, self.start_level, self.reset = settings, cfg, start_level, reset

    def cancel(self) -> None:
        self.system.coordinator.request_stop()

    def work(self) -> PipelineResult:
        coord = self.system.coordinator
        if self.reset:
            self.system.reset()
        coord.on_stage = lambda n, s, d: self.stage.emit(n, s, d)
        coord.on_progress = lambda d: self.progress.emit(dict(d))
        try:
            return coord.run_pipeline(self.settings, self.cfg, self.start_level)
        finally:
            coord.on_stage = None
            coord.on_progress = None


# ---------------------------------------------------------------------------------------------------- records
@dataclass
class MessageRecord:
    """One message in the log: the technical form and the plain-English form."""

    time: str
    sender: str
    receiver: str
    type: str
    raw: str
    readable: str
    hidden_in_readable: bool = False
    failed: bool = False


@dataclass
class AgentInfo:
    """What the Agents page shows for one agent besides its live status."""

    action: str = ""
    message: str = ""
    failed: bool = False


@dataclass
class OptimizationSummary:
    """Before/after numbers taken directly from the pipeline result (nothing is computed from guesses)."""

    initial_quality: float
    final_quality: float
    generations: int
    rounds: int
    final_valid: bool
    accepted: bool
    reason: str
    elapsed_s: float

    @property
    def improvement(self) -> float:
        return self.final_quality - self.initial_quality


# ---------------------------------------------------------------------------------------------------- state
class AppState(QObject):
    """Single source of truth shared by the three pages."""

    level_changed = Signal()
    report_changed = Signal()
    optimization_changed = Signal()
    busy_changed = Signal(bool, str)     # busy, what is happening
    status = Signal(str)                  # short status line / progress text
    progress = Signal(dict)               # GA generation progress
    message_event = Signal(object)        # MessageRecord
    log_cleared = Signal()
    toast = Signal(str)
    level_saved = Signal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.system = AgentSystem()
        self.settings: LevelSettings = config.settings
        self.pipeline_cfg: PipelineConfig = config.pipeline
        self.level: Optional[Level] = None
        self.level_valid = False
        self.report: Optional[TestReport] = None
        self.initial_level: Optional[Level] = None
        self.result: Optional[PipelineResult] = None
        self.optimization: Optional[OptimizationSummary] = None
        self.ga_history: List[Dict[str, float]] = []
        self.records: List[MessageRecord] = []
        self.agent_info: Dict[str, AgentInfo] = {a.name: AgentInfo() for a in self.system.agents}
        self.busy = False
        self.busy_text = ""
        self.worker: Optional[_BaseWorker] = None
        self.last_path: Optional[str] = None
        self._tutorial: Optional[Level] = None
        self._before: Optional[Level] = None

    # ------------------------------------------------------------------ derived flags used to enable buttons
    @property
    def can_test(self) -> bool:
        return self.level is not None and not self.busy

    @property
    def can_optimize(self) -> bool:
        return self.level is not None and self.report is not None and not self.busy

    @property
    def can_save(self) -> bool:
        return self.level is not None and not self.busy

    @property
    def can_play(self) -> bool:
        return self.level is not None and self.level_valid and not self.busy

    # ------------------------------------------------------------------ message bookkeeping
    def _record(self, msg: Message) -> None:
        ex: Explained = explain_message(msg)
        rec = MessageRecord(time.strftime("%H:%M:%S"), msg.sender, msg.receiver, msg.type.value, msg.summary(),
                            ex.readable, msg.type.value in ("EVALUATE_POPULATION", "POPULATION_EVALUATED"),
                            ex.failed)
        self.records.append(rec)
        if len(self.records) > MAX_RECORDS:
            del self.records[:len(self.records) - MAX_RECORDS]
        sender = self.agent_info.get(msg.sender)
        if sender is not None:
            if ex.action:
                sender.action, sender.failed = ex.action, ex.failed
            sender.message = ex.readable
        receiver = self.agent_info.get(msg.receiver)
        if receiver is not None:
            receiver.message = ex.readable
        self.message_event.emit(rec)

    def clear_log(self) -> None:
        self.records.clear()
        self.agent_info = {a.name: AgentInfo() for a in self.system.agents}
        self.log_cleared.emit()

    # ------------------------------------------------------------------ busy handling
    def _begin(self, text: str) -> bool:
        if self.busy:
            self.toast.emit("Please wait - the agents are still working.")
            return False
        self.busy, self.busy_text = True, text
        self.status.emit(text)
        self.busy_changed.emit(True, text)
        return True

    def _end(self, text: str = "") -> None:
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.wait(10000)      # the thread is only finishing its last lines; never drop a running QThread
        self.busy, self.busy_text = False, ""
        if text:
            self.status.emit(text)
        self.busy_changed.emit(False, text)

    def _start_task(self, worker: _BaseWorker, on_done: Callable[[Any], None]) -> None:
        self.worker = worker
        worker.message.connect(self._record)
        worker.finished_ok.connect(on_done)
        worker.failed.connect(self._on_failed)
        worker.start()

    def _on_failed(self, text: str) -> None:
        self._end(f"Something went wrong: {text}")
        self.toast.emit(f"Error: {text}")

    # ------------------------------------------------------------------ level management
    def _set_level(self, level: Level, report: Optional[TestReport] = None) -> None:
        self.level = level
        self.report = report
        self.level_valid = LevelValidator().validate(level, plan_route=False).valid
        self.initial_level, self.result, self.optimization, self.ga_history = None, None, None, []
        self.level_changed.emit()
        self.report_changed.emit()
        self.optimization_changed.emit()

    # ------------------------------------------------------------------ actions
    def generate_level(self, settings: Optional[LevelSettings] = None) -> bool:
        """Ask the Generator, Enemy and Puzzle agents (via the Coordinator) for a new level."""
        if settings is not None:
            self.settings = settings
        if not self._begin("Generating a level - the agents are collaborating..."):
            return False
        self.system.reset()
        self.clear_log()
        s = self.settings
        worker = TaskWorker(self.system, lambda: self.system.coordinator.generate_only(s, test=False))
        self._start_task(worker, self._on_generated)
        return True

    def _on_generated(self, result: Any) -> None:
        level, _ = result
        self._set_level(level, None)
        n_e = len(level.enemies)
        self._end(f"Level generated ({level.width}x{level.height}, {self.settings.difficulty}, {n_e} "
                  f"enem{'y' if n_e == 1 else 'ies'}). Next: test it.")

    def test_level(self) -> bool:
        """Ask the Tester Agent (via the Coordinator) to test the current level."""
        if self.level is None:
            return False
        if not self._begin("Testing the level - the Tester Agent is checking it and a bot is playing it..."):
            return False
        level = self.level
        worker = TaskWorker(self.system, lambda: self.system.coordinator.test_level(level, self.pipeline_cfg))
        self._start_task(worker, self._on_tested)
        return True

    def _on_tested(self, report: TestReport) -> None:
        self.report = report
        self.report_changed.emit()
        if report.valid:
            self._end(f"Test finished: valid, quality {report.quality:.0f}/100. Next: optimize or play.")
        else:
            self._end("Test finished: the level is INVALID - see the problems below. Try optimizing it.")

    def optimize_level(self, cfg: Optional[PipelineConfig] = None) -> bool:
        """Run the Optimizer Agent's genetic algorithm (through the Coordinator) on the current level."""
        if self.level is None:
            return False
        if cfg is not None:
            self.pipeline_cfg = cfg
        if not self._begin("Optimizing - evolving better versions of the level..."):
            return False
        self.ga_history = []
        before = self.level.copy()
        self._before = before
        worker = PipelineWorker(self.system, self.level.settings, self.pipeline_cfg, before, reset=False)
        worker.progress.connect(self._on_progress)
        worker.stage.connect(self._on_stage)
        self._start_task(worker, self._on_optimized)
        return True

    def _on_progress(self, d: dict) -> None:
        self.ga_history.append(d)
        self.progress.emit(d)
        self.status.emit(f"Optimizing - generation {int(d['generation'])} of up to "
                         f"{self.pipeline_cfg.max_generations} (best fitness {d['best_ever']:.3f})")

    def _on_stage(self, stage: str, status: str, detail: str) -> None:
        if status == "active" and stage in ("Test", "Re-test"):
            self.status.emit("Testing the level...")

    def _on_optimized(self, result: PipelineResult) -> None:
        self.result = result
        self.initial_level = self._before
        self.optimization = OptimizationSummary(result.initial_report.quality, result.final_report.quality,
                                                result.generations_used, result.rounds, result.final_report.valid,
                                                result.accepted, result.reason, result.elapsed_s)
        self.level = result.final_level
        self.report = result.final_report
        self.level_valid = LevelValidator().validate(self.level, plan_route=False).valid
        self.level_changed.emit()
        self.report_changed.emit()
        self.optimization_changed.emit()
        o = self.optimization
        if o.improvement > 0.05:
            self._end(f"Optimization finished: quality {o.initial_quality:.0f} -> {o.final_quality:.0f}. Next: play!")
        else:
            self._end("Optimization finished: the level was already about as good as the optimizer could make it.")

    def cancel(self) -> None:
        if isinstance(self.worker, PipelineWorker):
            self.worker.cancel()

    # ------------------------------------------------------------------ persistence
    def save_level(self, path: str) -> bool:
        if self.level is None:
            return False
        meta = {"quality": round(self.report.quality, 1)} if self.report else {}
        save_level(self.level, path, meta)       # raises LevelFormatError on problems (shown by the caller)
        self.last_path = path
        self.level_saved.emit(path)
        self.status.emit(f"Saved to {os.path.basename(path)}")
        return True

    def load_level(self, path: str) -> Level:
        level = load_level(path)                 # raises LevelFormatError
        self.settings = level.settings
        self.last_path = path
        self._set_level(level, None)
        self.status.emit(f"Loaded {os.path.basename(path)}. Next: test it.")
        return level

    # ------------------------------------------------------------------ tutorial (separate agent system, so
    # building it does not pollute the Agents page)
    def tutorial_level(self) -> Level:
        if self._tutorial is None:
            from generation.tutorial import build_tutorial_level
            self._tutorial = build_tutorial_level()
        return self._tutorial.copy()

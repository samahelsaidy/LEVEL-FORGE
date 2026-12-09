"""Coordinator Agent: runs the whole generate -> test -> optimize workflow and decides when to stop."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from agents.base_agent import AgentStatus, BaseAgent
from agents.names import COORDINATOR, ENEMY, GENERATOR, OPTIMIZER, PUZZLE, TESTER
from agents.tester_agent import TestReport
from communication.message import Message, MessageType
from communication.message_bus import MessageBus
from game.level import Level, LevelSettings
from optimization.genetic_algorithm import GAConfig

STAGES = ["Settings", "Generate", "Enemies", "Puzzles", "Test", "Report", "Optimize", "Re-test",
          "Quality check", "Final"]

StageCallback = Callable[[str, str, str], None]


@dataclass
class PipelineConfig:
    """Workflow parameters (stop criteria and GA settings)."""

    max_generations: int = 60
    generations_per_round: int = 12
    min_first_generations: int = 6     # the first optimization round always runs at least this many generations
    target_quality: float = 0.95       # fitness threshold (0..1) for accepting a level
    max_attempts: int = 3              # fresh restarts if the level cannot be made valid
    sim_runs: int = 3
    population_size: int = 24
    mutation_rate: float = 0.15
    crossover_rate: float = 0.8
    elitism: int = 2
    tournament_size: int = 3

    def ga_config(self, seed: int, target: float) -> GAConfig:
        return GAConfig(population_size=self.population_size, generations=self.generations_per_round,
                        crossover_rate=self.crossover_rate, mutation_rate=self.mutation_rate,
                        elitism=self.elitism, tournament_size=self.tournament_size,
                        target_fitness=target, seed=seed)


@dataclass
class PipelineResult:
    settings: LevelSettings
    config: PipelineConfig
    initial_level: Level
    initial_report: TestReport
    final_level: Level
    final_report: TestReport
    accepted: bool
    reason: str
    generations_used: int
    rounds: int
    attempts: int
    elapsed_s: float
    ga_history: List[Dict[str, float]] = field(default_factory=list)
    message_count: int = 0


class CoordinatorAgent(BaseAgent):
    """Assigns tasks, relays information and applies the acceptance rule: a level is accepted when it is
    valid (no errors) and its quality reaches ``target_quality`` - or the generation budget is spent."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(COORDINATOR, "Coordinates all agents, controls the generate/test/optimize workflow "
                                      "and decides when a level is good enough.", bus)
        self.on_stage: Optional[StageCallback] = None
        self.on_progress: Optional[Callable[[Dict[str, float]], None]] = None
        self.ga_history: List[Dict[str, float]] = []
        self.stop_requested = False
        self.on(MessageType.PROGRESS, self._on_progress)

    # ------------------------------------------------------------------ helpers
    def _stage(self, name: str, status: str, detail: str = "") -> None:
        if self.on_stage:
            self.on_stage(name, status, detail)

    def _on_progress(self, msg: Message) -> None:
        entry = dict(msg.payload)
        self.ga_history.append(entry)
        if self.on_progress:
            self.on_progress(entry)
        return None

    def request_stop(self) -> None:
        """Ask the running pipeline to stop after the current step (also stops the GA)."""
        self.stop_requested = True
        try:
            self.bus.agent(OPTIMIZER).stop_flag = True  # type: ignore[attr-defined]
        except KeyError:
            pass

    def _test(self, level: Level, cfg: PipelineConfig, seed: int, simulate: bool = True) -> TestReport:
        reply = self.request(TESTER, MessageType.TEST_REQUEST,
                             {"level": level, "simulate": simulate, "sim_runs": cfg.sim_runs, "seed": 0})
        return reply.payload["report"]

    @staticmethod
    def _good_enough(report: TestReport, cfg: PipelineConfig) -> bool:
        playtest_ok = (not report.simulation) or report.simulation.get("win_rate", 0.0) > 0.0
        return report.valid and playtest_ok and report.fitness.total >= cfg.target_quality

    # ------------------------------------------------------------------ main workflow
    def generate_only(self, settings: LevelSettings, seed: Optional[int] = None,
                      test: bool = True) -> "tuple[Level, Optional[TestReport]]":
        """Steps 1-3 (generate, place enemies, place puzzles) and, if ``test`` is True, a quick test (step 4).
        No optimization. With ``test=False`` the report is ``None`` and the user tests the level explicitly."""
        seed = settings.seed * 1000 + 37 if seed is None else seed
        self.set_state(AgentStatus.WORKING, "Generating a level (no optimization)")
        level = self.request(GENERATOR, MessageType.GENERATE_REQUEST, {"settings": settings, "seed": seed}).payload["level"]
        level = self.request(ENEMY, MessageType.PLACE_ENEMIES, {"level": level, "seed": seed + 1}).payload["level"]
        level = self.request(PUZZLE, MessageType.PLACE_PUZZLES, {"level": level, "seed": seed + 2}).payload["level"]
        if not test:
            self.decide(f"Generated a {level.width}x{level.height} level (not tested yet)")
            self.set_state(AgentStatus.DONE, "Level generated")
            return level, None
        report = self._test(level, PipelineConfig(), seed, simulate=False)
        self.decide(f"Generated level: {'valid' if report.valid else 'INVALID'}, quality {report.quality:.1f}")
        self.set_state(AgentStatus.DONE, "Level generated")
        return level, report

    def test_level(self, level: Level, cfg: Optional[PipelineConfig] = None) -> TestReport:
        """Ask the Tester Agent (through the message bus) for a full test including simulated playthroughs."""
        cfg = cfg or PipelineConfig()
        self.set_state(AgentStatus.WORKING, "Asking the Tester Agent to test the level")
        report = self._test(level, cfg, 0, simulate=True)
        self.decide(f"Test finished: {'valid' if report.valid else 'INVALID'}, quality {report.quality:.1f}")
        self.set_state(AgentStatus.DONE, "Test finished")
        return report

    def run_pipeline(self, settings: LevelSettings, cfg: Optional[PipelineConfig] = None,
                     start_level: Optional[Level] = None) -> PipelineResult:
        """Run the whole workflow. With ``start_level`` the generation stages are skipped and that level is
        optimized instead (it is never replaced by a fresh one)."""
        cfg = cfg or PipelineConfig()
        t0 = time.perf_counter()
        self.stop_requested = False
        self.bus.agent(OPTIMIZER).stop_flag = False  # type: ignore[attr-defined]
        self.ga_history = []
        total_gens = rounds = 0
        best: Optional[Dict[str, Any]] = None
        initial: Optional[Dict[str, Any]] = None
        attempt = 0
        accepted = False
        reason = ""

        self._stage("Settings", "done", f"{settings.width}x{settings.height} {settings.difficulty}, "
                                        f"{settings.n_enemies} enemies, {settings.n_puzzles} puzzle(s)")
        max_attempts = 1 if start_level is not None else cfg.max_attempts
        while attempt < max_attempts and not accepted and not self.stop_requested:
            attempt += 1
            seed = settings.seed * 1000 + attempt * 37
            for st in STAGES[1:]:
                self._stage(st, "pending", "")
            self.set_state(AgentStatus.WORKING, f"Attempt {attempt}: generating level")
            # 1-3: generate terrain, enemies, puzzles (skipped when optimizing an existing level)
            if start_level is not None:
                level = start_level.copy()
                for st in ("Generate", "Enemies", "Puzzles"):
                    self._stage(st, "skipped", "using the supplied level")
            else:
                self._stage("Generate", "active", "Environment Generator Agent")
                level = self.request(GENERATOR, MessageType.GENERATE_REQUEST,
                                     {"settings": settings, "seed": seed}).payload["level"]
                self._stage("Generate", "done", f"{level.n_floor()} floor cells")
                self._stage("Enemies", "active", "Enemy Placement Agent")
                r = self.request(ENEMY, MessageType.PLACE_ENEMIES, {"level": level, "seed": seed + 1})
                level = r.payload["level"]
                self._stage("Enemies", "done", f"{r.payload['enemies']} enemies, {r.payload['traps']} traps")
                self._stage("Puzzles", "active", "Puzzle Agent")
                r = self.request(PUZZLE, MessageType.PLACE_PUZZLES, {"level": level, "seed": seed + 2})
                level = r.payload["level"]
                self._stage("Puzzles", "done", f"{r.payload['doors']} door(s), {r.payload['orbs']} objective(s)")

            # 4-6: test and report
            self._stage("Test", "active", "Tester Agent")
            report = self._test(level, cfg, seed)
            self._stage("Test", "done", f"{'valid' if report.valid else 'INVALID'}, quality {report.quality:.1f}")
            self._stage("Report", "done", f"{report.n_issues} issue(s) detected")
            if initial is None or attempt == 1:
                initial = {"level": level, "report": report}
            current_level, current_report = level, report

            # 7-9: optimize / re-test until good enough or budget spent
            used_here = 0
            first_round = True
            while not self.stop_requested:
                if self._good_enough(current_report, cfg) and not (first_round and cfg.min_first_generations > 0):
                    break
                if used_here >= cfg.max_generations:
                    break
                budget = min(cfg.generations_per_round, cfg.max_generations - used_here)
                self._stage("Optimize", "active", f"round {rounds + 1}: up to {budget} generation(s)")
                ga_cfg = cfg.ga_config(seed, cfg.target_quality)
                reply = self.request(OPTIMIZER, MessageType.OPTIMIZE_REQUEST, {
                    "level": current_level, "report": current_report, "config": ga_cfg,
                    "generations": budget, "reset": first_round,
                    "min_generations": cfg.min_first_generations if first_round else 0})
                rounds += 1
                used_here += reply.payload["generations_run"]
                total_gens += reply.payload["generations_run"]
                self._stage("Optimize", "done", f"{reply.payload['generations_run']} generation(s), "
                                                f"fitness {reply.payload['fitness'].total:.3f}")
                self._stage("Re-test", "active", "Tester Agent")
                unchanged = reply.payload["level"].fingerprint() == current_level.fingerprint()
                current_level = reply.payload["level"]
                current_report = self._test(current_level, cfg, seed + 11 * rounds)
                self._stage("Re-test", "done", f"quality {current_report.quality:.1f}")
                first_round = False
                if reply.payload["generations_run"] == 0 and unchanged:
                    break      # the optimizer has nothing more to offer
            if best is None or (current_report.valid, current_report.fitness.total) > \
                    (best["report"].valid, best["report"].fitness.total):
                best = {"level": current_level, "report": current_report}

            # 9: quality check
            self._stage("Quality check", "active", f"target {cfg.target_quality * 100:.0f}")
            accepted = self._good_enough(current_report, cfg)
            if accepted:
                reason = (f"Quality {current_report.quality:.1f} reached the target "
                          f"({cfg.target_quality * 100:.0f}) after {total_gens} generation(s)")
            elif current_report.valid:
                reason = (f"Generation budget spent ({total_gens}); best valid level has quality "
                          f"{current_report.quality:.1f} (< {cfg.target_quality * 100:.0f})"
                          + ("; WARNING: the simulated player could not finish it"
                             if current_report.simulation and current_report.simulation.get("win_rate", 1) == 0 else ""))
                accepted = True   # best valid level available is presented; flagged as below target
                self._stage("Quality check", "done", "below target, best valid level kept")
                break
            else:
                reason = f"Attempt {attempt}: level still invalid after {used_here} generation(s) - restarting"
                self._stage("Quality check", "failed", reason)
            if accepted:
                self._stage("Quality check", "done", reason)

        if self.stop_requested and best is None:
            raise RuntimeError("Pipeline stopped before a level was produced")
        assert best is not None and initial is not None
        final_valid = best["report"].valid
        if not final_valid:
            accepted = False
            reason = "No valid level could be produced within the attempt budget"
        self.notify(OPTIMIZER, MessageType.DECISION, {"verdict": ("ACCEPT: " if accepted else "REJECT: ") + reason})
        self.decide(("Accepted - " if accepted else "Rejected - ") + reason)
        self.set_state(AgentStatus.DONE, "Pipeline finished")
        self._stage("Final", "done" if accepted else "failed", reason)
        return PipelineResult(settings, cfg, initial["level"], initial["report"], best["level"], best["report"],
                              accepted, reason, total_gens, rounds, attempt, time.perf_counter() - t0,
                              list(self.ga_history), self.bus.count())

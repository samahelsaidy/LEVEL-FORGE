"""Optimizer Agent: improves levels with the Genetic Algorithm, using the Tester's feedback."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from agents.base_agent import AgentStatus, BaseAgent
from agents.names import COORDINATOR, ENEMY, PUZZLE, TESTER, OPTIMIZER
from communication.message import Message, MessageType
from communication.message_bus import MessageBus
from game.level import Level
from optimization.fitness import FitnessBreakdown
from optimization.genetic_algorithm import GAConfig, GAResult, GenerationStats, GeneticAlgorithm

ENEMY_CODES = {"ENEMY_NEAR_START", "ENEMY_BAD_TILE", "PATROL_THROUGH_DOOR", "ENEMY_BLOCKS_PATH"}
PUZZLE_CODES = {"PUZZLE_UNSOLVABLE", "DOOR_UNOPENABLE", "DOOR_WITHOUT_KEY", "KEY_UNREACHABLE",
                "OBJECTIVE_UNREACHABLE"}


class OptimizerAgent(BaseAgent):
    """Runs the genetic algorithm. Candidate scores come from the Tester Agent (one EVALUATE_POPULATION
    message per generation); when the Tester's report lists problems the Optimizer asks the Enemy/Puzzle
    agents to repair them (REQUEST_CHANGE) and seeds the population with their repaired levels."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(OPTIMIZER, "Improves the level with a Genetic Algorithm (difficulty balance, completion "
                                    "time, path diversity, distribution) using the Tester's feedback.", bus)
        self.ga: Optional[GeneticAlgorithm] = None
        self.stop_flag = False
        self._target_difficulty = 0.5
        self._repairs = 0
        self.on(MessageType.OPTIMIZE_REQUEST, self._on_optimize)
        self.on(MessageType.DECISION, self._on_decision)

    def reset(self) -> None:
        super().reset()
        self.ga = None
        self.stop_flag = False

    # ------------------------------------------------------------------ GA plumbing
    def _evaluate_via_tester(self, levels: List[Level]) -> List[FitnessBreakdown]:
        reply = self.request(TESTER, MessageType.EVALUATE_POPULATION,
                             {"levels": levels, "target": self._target_difficulty})
        return reply.payload["fitness"]

    def _on_generation(self, stats: GenerationStats, best: Level, fit: FitnessBreakdown) -> None:
        self.set_state(AgentStatus.WORKING, f"Generation {stats.generation}: best {stats.best_ever:.3f}")
        self.notify(COORDINATOR, MessageType.PROGRESS, {"generation": stats.generation, "best": stats.best,
                                                        "average": stats.average, "worst": stats.worst, "best_ever": stats.best_ever,
                                                        "valid_fraction": stats.valid_fraction})

    def _after_generation(self, ga: GeneticAlgorithm, fit: FitnessBreakdown, best: Level) -> List[Level]:
        """If even the best candidate is invalid, ask the specialists to repair it."""
        if fit.valid:
            return []
        self._repairs += 1
        injected: List[Level] = []
        for agent in (ENEMY, PUZZLE):
            reply = self.request(agent, MessageType.REQUEST_CHANGE,
                                 {"level": best, "seed": self._repairs * 7919, "reason": "best candidate invalid"})
            injected.append(reply.payload["level"])
        self.decide(f"Best candidate invalid at generation {ga.generation}: asked Enemy+Puzzle agents to repair")
        return injected

    # ------------------------------------------------------------------ handlers
    def _on_optimize(self, msg: Message) -> Message:
        p = msg.payload
        level: Level = p["level"]
        cfg: GAConfig = p["config"]
        report = p.get("report")
        self._target_difficulty = level.settings.target_difficulty
        budget = int(p.get("generations", cfg.generations))
        self.set_state(AgentStatus.WORKING, f"Optimizing: {budget} generation(s), population {cfg.population_size}")

        if self.ga is None or p.get("reset", False):
            extra: List[Level] = []
            if report is not None:
                codes = set(report.issue_codes())
                if codes & ENEMY_CODES:
                    r = self.request(ENEMY, MessageType.REQUEST_CHANGE,
                                     {"level": level, "seed": cfg.seed + 1, "reason": "tester report"})
                    extra.append(r.payload["level"])
                if codes & PUZZLE_CODES:
                    r = self.request(PUZZLE, MessageType.REQUEST_CHANGE,
                                     {"level": level, "seed": cfg.seed + 2, "reason": "tester report"})
                    extra.append(r.payload["level"])
            self.ga = GeneticAlgorithm(cfg, _NullEvaluator(), batch_evaluate=self._evaluate_via_tester,
                                       on_generation=self._on_generation, after_generation=self._after_generation,
                                       should_stop=lambda: self.stop_flag)
            self.ga.initialize(level, extra)
        result: GAResult = self.ga.evolve(budget, min_generations=int(p.get("min_generations", 0)))
        best = result.best_fitness
        self.decide(f"{result.generations_run} generation(s): best fitness {best.total:.3f} "
                    f"(valid={best.valid}), stop: {result.stop_reason}")
        self.set_state(AgentStatus.DONE, "Optimization round finished")
        return self.reply(msg, MessageType.OPTIMIZED_LEVEL, {
            "level": result.best_level, "fitness": best, "generations_run": result.generations_run,
            "evaluations": result.evaluations, "stop_reason": result.stop_reason,
            "history": [s.to_dict() for s in result.history]})

    def _on_decision(self, msg: Message) -> None:
        self.decide(f"Coordinator says: {msg.payload.get('verdict', '')}")
        self.set_state(AgentStatus.IDLE, "Waiting for instructions")
        return None


class _NullEvaluator:
    """Placeholder: all scoring is delegated to the Tester Agent through ``batch_evaluate``."""

    def evaluate_many(self, levels: List[Level]) -> List[FitnessBreakdown]:  # pragma: no cover
        raise RuntimeError("Evaluation must go through the Tester Agent")

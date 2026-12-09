"""Genetic Algorithm that evolves complete levels.

Loop per generation:  evaluate -> keep elites -> tournament selection -> crossover -> mutation -> repair.
Complexity: O(G * P * F) where G generations, P population size and F the cost of one fitness
evaluation (O(k*(V+E)) BFS/A* work on the grid; cached for unchanged individuals, e.g. elites).
The best individual ever seen is always preserved (elitism) so the best fitness never decreases.
"""
from __future__ import annotations

import random
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional

from game.level import Level
from optimization.fitness import FitnessBreakdown, FitnessEvaluator
from optimization.operators import LevelOperators


@dataclass
class GAConfig:
    population_size: int = 24
    generations: int = 30
    crossover_rate: float = 0.8
    mutation_rate: float = 0.15
    elitism: int = 2
    tournament_size: int = 3
    target_fitness: float = 0.85
    seed: int = 0

    def validate(self) -> None:
        if self.population_size < 4:
            raise ValueError("population_size must be >= 4")
        if not 0.0 <= self.crossover_rate <= 1.0 or not 0.0 < self.mutation_rate <= 1.0:
            raise ValueError("crossover_rate must be in [0,1] and mutation_rate in (0,1]")
        if not 0 <= self.elitism < self.population_size:
            raise ValueError("elitism must be in [0, population_size)")
        if self.tournament_size < 1:
            raise ValueError("tournament_size must be >= 1")

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


@dataclass
class GenerationStats:
    generation: int
    best: float
    average: float
    worst: float
    valid_fraction: float
    best_ever: float
    evaluations: int

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


@dataclass
class GAResult:
    best_level: Level
    best_fitness: FitnessBreakdown
    history: List[GenerationStats]
    generations_run: int
    evaluations: int
    elapsed_s: float
    stop_reason: str
    population: List[Level] = field(default_factory=list)


class GeneticAlgorithm:
    """Continuable GA: call :meth:`initialize` once, then :meth:`evolve` any number of times."""

    def __init__(self, config: GAConfig, evaluator: FitnessEvaluator,
                 batch_evaluate: Optional[Callable[[List[Level]], List[FitnessBreakdown]]] = None,
                 on_generation: Optional[Callable[[GenerationStats, Level, FitnessBreakdown], None]] = None,
                 after_generation: Optional[Callable[["GeneticAlgorithm", FitnessBreakdown, Level],
                                                     List[Level]]] = None,
                 should_stop: Optional[Callable[[], bool]] = None) -> None:
        config.validate()
        self.cfg = config
        self.evaluator = evaluator
        self.rng = random.Random(config.seed)
        self.ops = LevelOperators(self.rng)
        self._batch = batch_evaluate or evaluator.evaluate_many
        self.on_generation = on_generation
        self.after_generation = after_generation
        self.should_stop = should_stop
        self.population: List[Level] = []
        self.fitness: List[FitnessBreakdown] = []
        self.history: List[GenerationStats] = []
        self.generation = 0
        self.evaluations = 0
        self.best_level: Optional[Level] = None
        self.best_fitness: Optional[FitnessBreakdown] = None

    # ------------------------------------------------------------------ setup
    def initialize(self, seed_level: Level, extra: Optional[List[Level]] = None) -> None:
        """Create the initial population: the seed level plus increasingly mutated variants."""
        self.population = [seed_level.copy()] + [l.copy() for l in (extra or [])]
        while len(self.population) < self.cfg.population_size:
            variant = self.ops.mutate(seed_level, min(0.9, self.cfg.mutation_rate * 3))
            if self.rng.random() < 0.5:
                variant = self.ops.mutate(variant, self.cfg.mutation_rate * 2)
            self.population.append(self.ops.repair(variant))
        self.population = self.population[:self.cfg.population_size]
        self.generation = 0
        self.history = []
        self.best_level = None
        self.best_fitness = None
        self._evaluate_population()
        self._record()

    # ------------------------------------------------------------------ evolution
    def _evaluate_population(self) -> None:
        self.fitness = self._batch(self.population)
        self.evaluations += len(self.population)
        i = max(range(len(self.population)), key=lambda k: self.fitness[k].total)
        if self.best_fitness is None or self.fitness[i].total >= self.best_fitness.total:
            self.best_fitness = self.fitness[i]
            self.best_level = self.population[i].copy()

    def _record(self) -> GenerationStats:
        tot = [f.total for f in self.fitness]
        stats = GenerationStats(self.generation, max(tot), sum(tot) / len(tot), min(tot),
                                sum(1 for f in self.fitness if f.valid) / len(tot),
                                self.best_fitness.total if self.best_fitness else max(tot), self.evaluations)
        self.history.append(stats)
        if self.on_generation and self.best_level is not None and self.best_fitness is not None:
            self.on_generation(stats, self.best_level, self.best_fitness)
        return stats

    def _tournament(self) -> Level:
        k = min(self.cfg.tournament_size, len(self.population))
        idx = self.rng.sample(range(len(self.population)), k)
        return self.population[max(idx, key=lambda i: self.fitness[i].total)]

    def _target_reached(self) -> bool:
        return bool(self.best_fitness and self.best_fitness.valid
                    and self.best_fitness.total >= self.cfg.target_fitness)

    def step(self) -> GenerationStats:
        """Advance one generation."""
        cfg = self.cfg
        order = sorted(range(len(self.population)), key=lambda i: self.fitness[i].total, reverse=True)
        nxt: List[Level] = [self.population[i].copy() for i in order[:cfg.elitism]]   # elitism
        if self.best_level is not None and cfg.elitism > 0:
            nxt[0] = self.best_level.copy()                                            # never lose the best
        while len(nxt) < cfg.population_size:
            p1 = self._tournament()
            if self.rng.random() < cfg.crossover_rate:
                child = self.ops.crossover(p1, self._tournament())
            else:
                child = p1.copy()
            child = self.ops.mutate(child, cfg.mutation_rate)
            nxt.append(self.ops.repair(child))
        self.population = nxt
        self.generation += 1
        self._evaluate_population()
        if self.after_generation and self.best_fitness and self.best_level:
            injected = self.after_generation(self, self.best_fitness, self.best_level)
            if injected:
                worst = sorted(range(len(self.population)), key=lambda i: self.fitness[i].total)[:len(injected)]
                for slot, lv in zip(worst, injected):
                    self.population[slot] = lv
                self._evaluate_population()
        return self._record()

    def evolve(self, generations: Optional[int] = None, min_generations: int = 0) -> GAResult:
        """Run up to ``generations`` more generations. Stops early when the target fitness is reached, but
        never before ``min_generations`` generations have been run in this call."""
        if not self.population:
            raise RuntimeError("call initialize() first")
        t0 = time.perf_counter()
        # the evaluator may have learned something since the last call (e.g. a failed playtest penalty):
        # re-score the current population and recompute the best individual from scratch
        self.best_level, self.best_fitness = None, None
        self._evaluate_population()
        n = generations if generations is not None else self.cfg.generations
        reason = "max generations"
        run = 0
        if self._target_reached() and min_generations <= 0:
            reason = "target fitness reached"
        else:
            for _ in range(n):
                if self.should_stop and self.should_stop():
                    reason = "stopped by user"
                    break
                self.step()
                run += 1
                if self._target_reached() and run >= min_generations:
                    reason = "target fitness reached"
                    break
        assert self.best_level is not None and self.best_fitness is not None
        return GAResult(self.best_level.copy(), self.best_fitness, list(self.history), run,
                        self.evaluations, time.perf_counter() - t0, reason,
                        [l.copy() for l in self.population])

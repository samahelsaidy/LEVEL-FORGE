"""Fitness function of the genetic algorithm.

fitness = 0.2 + 0.8 * (w_play*playability + w_diff*difficulty_match + w_time*time_score
                       + w_div*diversity + w_dist*distribution)           for valid levels
fitness = 0.15 / (1 + n_errors) scaled by progress                           for invalid levels

Valid levels therefore *always* outrank invalid ones: an unreachable exit can never win.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Dict, List, Optional

from algorithms.validation import LevelValidator
from game.level import Level
from optimization.metrics import LevelAnalysis, analyze_level


@dataclass
class FitnessWeights:
    playability: float = 0.35
    difficulty: float = 0.25
    completion_time: float = 0.15
    diversity: float = 0.15
    distribution: float = 0.10

    def normalized(self) -> "FitnessWeights":
        total = sum(asdict(self).values()) or 1.0
        return FitnessWeights(**{k: v / total for k, v in asdict(self).items()})


@dataclass
class FitnessBreakdown:
    total: float
    valid: bool
    playability: float = 0.0
    difficulty_match: float = 0.0
    completion_time: float = 0.0
    diversity: float = 0.0
    distribution: float = 0.0
    difficulty_score: float = 0.0
    route_length: int = 0
    n_errors: int = 0
    n_warnings: int = 0

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


class FitnessEvaluator:
    """Scores levels; results are cached by level fingerprint (elites are free)."""

    def __init__(self, target_difficulty: float = 0.5, weights: Optional[FitnessWeights] = None,
                 cache_size: int = 20000) -> None:
        self.target_difficulty = target_difficulty
        self.weights = (weights or FitnessWeights()).normalized()
        self.validator = LevelValidator()
        self._cache: Dict[str, FitnessBreakdown] = {}
        self._cache_size = cache_size
        self.penalties: Dict[str, float] = {}   # fingerprint -> fitness multiplier (playtest feedback)
        self.evaluations = 0
        self.cache_hits = 0

    def set_target(self, target: float) -> None:
        if abs(target - self.target_difficulty) > 1e-9:
            self.target_difficulty = target
            self._cache.clear()
            self.penalties.clear()

    def score(self, a: LevelAnalysis) -> FitnessBreakdown:
        v = a.validation
        if not a.valid:
            total = 0.15 * a.progress / (1 + len(v.errors))
            return FitnessBreakdown(total, False, n_errors=len(v.errors), n_warnings=len(v.warnings))
        w = self.weights
        playability = max(0.4, 1.0 - 0.2 * len(v.warnings))
        match = max(0.0, 1.0 - abs(a.difficulty - self.target_difficulty) / 0.35)
        composite = (w.playability * playability + w.difficulty * match + w.completion_time * a.time_score
                     + w.diversity * a.diversity + w.distribution * a.distribution)
        return FitnessBreakdown(0.2 + 0.8 * composite, True, playability, match, a.time_score, a.diversity,
                                a.distribution, a.difficulty, a.route_length, 0, len(v.warnings))

    def evaluate(self, level: Level) -> FitnessBreakdown:
        key = level.fingerprint()
        hit = self._cache.get(key)
        if hit is None:
            self.evaluations += 1
            hit = self.score(analyze_level(level, self.validator))
            if len(self._cache) >= self._cache_size:
                self._cache.clear()
            self._cache[key] = hit
        else:
            self.cache_hits += 1
        factor = self.penalties.get(key)
        return replace(hit, total=hit.total * factor) if factor else hit

    def evaluate_many(self, levels: List[Level]) -> List[FitnessBreakdown]:
        return [self.evaluate(lv) for lv in levels]

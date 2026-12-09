"""Tests for fitness evaluation, genetic operators and the genetic algorithm."""
import random

import pytest

from algorithms.validation import LevelValidator
from game.tiles import Terrain
from optimization.fitness import FitnessEvaluator, FitnessWeights
from optimization.genetic_algorithm import GAConfig, GeneticAlgorithm
from optimization.operators import LevelOperators
from tests.helpers import OPEN_ROOM, SEALED, level_from_ascii
from tests.test_agents import build_level


def test_fitness_penalises_invalid_levels_below_valid():
    ev = FitnessEvaluator(0.5)
    good = ev.evaluate(build_level(1))
    bad = ev.evaluate(level_from_ascii(SEALED))
    assert good.valid and not bad.valid
    assert bad.total < 0.2 <= good.total


def test_fitness_components_in_range_and_cached():
    ev = FitnessEvaluator(0.5)
    lv = build_level(2)
    f = ev.evaluate(lv)
    for v in (f.playability, f.difficulty_match, f.completion_time, f.diversity, f.distribution, f.total):
        assert 0.0 <= v <= 1.0 + 1e-9
    n = ev.evaluations
    assert ev.evaluate(lv.copy()).total == f.total and ev.evaluations == n and ev.cache_hits == 1


def test_fitness_prefers_matching_difficulty():
    lv = build_level(2)
    d = ev_d = FitnessEvaluator(0.5).evaluate(lv).difficulty_score
    near = FitnessEvaluator(d).evaluate(lv)
    far = FitnessEvaluator(min(1.0, d + 0.5) if d < 0.5 else max(0.0, d - 0.5)).evaluate(lv)
    assert near.difficulty_match > far.difficulty_match


def test_weights_normalise():
    w = FitnessWeights(2, 2, 2, 2, 2).normalized()
    assert abs(w.playability + w.difficulty + w.completion_time + w.diversity + w.distribution - 1) < 1e-9


def test_mutation_returns_new_level_and_changes_something():
    lv = build_level(3)
    ops = LevelOperators(random.Random(1))
    changed = 0
    for _ in range(10):
        m = ops.mutate(lv, 0.3)
        assert m is not lv
        if m.fingerprint() != lv.fingerprint():
            changed += 1
    assert changed >= 8


def test_crossover_and_repair_produce_sane_children():
    a, b = build_level(4), build_level(4)
    ops = LevelOperators(random.Random(2))
    for _ in range(15):
        a = ops.mutate(a, 0.4); b = ops.mutate(b, 0.4)
        child = ops.crossover(a, b)
        v = LevelValidator().validate(child, plan_route=False)
        structural = [c for c in v.codes() if c in ("ENTITY_IN_WALL", "ENTITY_OVERLAP", "EXIT_UNREACHABLE",
                                                     "KEY_UNREACHABLE", "OBJECTIVE_UNREACHABLE")]
        assert not structural, structural
        assert child.grid[child.start] == Terrain.FLOOR and child.grid[child.exit] == Terrain.FLOOR


def test_ga_config_validation():
    with pytest.raises(ValueError):
        GAConfig(population_size=2).validate()
    with pytest.raises(ValueError):
        GAConfig(mutation_rate=0.0).validate()
    with pytest.raises(ValueError):
        GAConfig(elitism=100).validate()


def test_ga_evolution_improves_and_preserves_best():
    lv = build_level(5, "hard")
    ev = FitnessEvaluator(lv.settings.target_difficulty)
    ga = GeneticAlgorithm(GAConfig(population_size=14, generations=12, seed=3, target_fitness=2.0), ev)
    ga.initialize(lv)
    initial = ga.history[0].best_ever
    res = ga.evolve()
    bests = [h.best_ever for h in res.history]
    assert res.generations_run == 12 and len(res.history) == 13
    assert all(b2 >= b1 - 1e-12 for b1, b2 in zip(bests, bests[1:]))     # best is never lost (elitism)
    assert res.best_fitness.total >= initial
    assert res.best_fitness.valid and LevelValidator().validate(res.best_level).valid


def test_ga_is_reproducible_with_seed():
    lv = build_level(6)
    def run():
        ev = FitnessEvaluator(0.5)
        ga = GeneticAlgorithm(GAConfig(population_size=10, generations=5, seed=11, target_fitness=2.0), ev)
        ga.initialize(lv)
        return ga.evolve().best_level.fingerprint()
    assert run() == run()


def test_ga_stops_when_target_reached_and_supports_continuation():
    lv = build_level(7)
    ev = FitnessEvaluator(0.5)
    ga = GeneticAlgorithm(GAConfig(population_size=10, generations=4, seed=1, target_fitness=0.0), ev)
    ga.initialize(lv)
    assert ga.evolve().stop_reason == "target fitness reached"
    ga2 = GeneticAlgorithm(GAConfig(population_size=10, generations=3, seed=1, target_fitness=2.0), FitnessEvaluator(0.5))
    ga2.initialize(lv)
    ga2.evolve(3); r = ga2.evolve(2)
    assert ga2.generation == 5 and len(r.history) == 6


def test_ga_repairs_invalid_seed_level_over_time():
    """A level whose exit is unreachable must never be reported as the best valid solution."""
    lv = level_from_ascii(SEALED)
    ev = FitnessEvaluator(0.5)
    ga = GeneticAlgorithm(GAConfig(population_size=8, generations=3, seed=1, target_fitness=2.0), ev)
    ga.initialize(lv)
    res = ga.evolve()
    # repair/mutation may or may not connect it, but the validity flag must be truthful
    assert res.best_fitness.valid == LevelValidator().validate(res.best_level).valid


def test_ga_rescores_best_after_evaluator_penalty():
    """Regression: a playtest penalty learned between rounds must change which individual is 'best'."""
    lv = build_level(8)
    ev = FitnessEvaluator(0.5)
    ga = GeneticAlgorithm(GAConfig(population_size=10, generations=3, seed=2, target_fitness=2.0), ev)
    ga.initialize(lv)
    ga.evolve(2)
    champion = ga.best_level.fingerprint()
    before = ga.best_fitness.total
    ev.penalties[champion] = 0.5            # simulate "the bot could not beat this level"
    ga.evolve(0)                              # no new generations, but the population is re-scored
    assert ga.best_fitness.total < before
    assert ga.best_level.fingerprint() != champion or ga.best_fitness.total <= before * 0.5 + 1e-9

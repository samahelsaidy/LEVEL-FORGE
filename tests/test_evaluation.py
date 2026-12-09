"""Tests for the experiments, charts, benchmark runner and configuration loading."""
import json
import os

import pytest

from app_config import DEFAULT_CONFIG_PATH, load_config
from evaluation.baselines import agent_level, random_level
from evaluation.charts import CHARTS
from evaluation.experiments import BenchmarkConfig, exp_pathfinding, exp_random_vs_ga, exp_difficulty
from game.level import LevelSettings
from optimization.fitness import FitnessEvaluator

TINY = BenchmarkConfig(seeds=2, base_seed=5, ga_generations=3, population=6, sim_runs=1, population_sizes=(6, 8),
                       mutation_rates=(0.1, 0.3), timing_repeats=1)


def test_random_baseline_is_less_reliable_than_agents():
    ev = FitnessEvaluator(0.5)
    rnd = [ev.evaluate(random_level(LevelSettings(seed=s), s)).valid for s in range(25)]
    agt = [ev.evaluate(agent_level(LevelSettings(seed=s), s)).valid for s in range(25)]
    assert sum(agt) == 25
    assert sum(rnd) < sum(agt)


def test_pathfinding_experiment_is_reproducible_and_astar_explores_less():
    a, b = exp_pathfinding(TINY), exp_pathfinding(TINY)
    key = lambda r: (r["size"], r["seed"], r["mode"], r["algorithm"])
    ra = {key(r): (r["nodes"], r["cost"]) for r in a["rows"]}
    rb = {key(r): (r["nodes"], r["cost"]) for r in b["rows"]}
    assert ra == rb                                   # same seeds -> identical measurements (except timing)
    unit = [s for s in a["summary"] if s["mode"] == "unit cost"]
    by = {(s["size"], s["algorithm"]): s for s in unit}
    for size in {s["size"] for s in unit}:
        assert by[(size, "A*")]["nodes"] <= by[(size, "BFS")]["nodes"]
        assert abs(by[(size, "A*")]["cost"] - by[(size, "BFS")]["cost"]) < 1e-9
    weighted = {(s["size"], s["algorithm"]): s for s in a["summary"] if s["mode"] == "danger weights"}
    for size in {s["size"] for s in unit}:
        assert weighted[(size, "Dijkstra")]["cost"] <= weighted[(size, "BFS")]["cost"] + 1e-9


def test_experiments_and_charts_run(tmp_path):
    for fn, name in ((exp_random_vs_ga, "random_vs_ga"), (exp_difficulty, "difficulty")):
        result = fn(TINY)
        assert result["rows"] and result["summary"]
        out = tmp_path / f"{name}.png"
        CHARTS[name](result, str(out))
        assert out.exists() and out.stat().st_size > 5000


def test_benchmark_cli_quick_subset(tmp_path):
    from evaluation.run_benchmarks import main
    assert main(["--quick", "--seeds", "2", "--out", str(tmp_path), "--only", "pathfinding"]) == 0
    assert (tmp_path / "pathfinding.png").exists()
    data = json.loads((tmp_path / "pathfinding.json").read_text())
    assert data["rows"] and (tmp_path / "pathfinding_summary.csv").exists()


def test_default_config_loads_beginner_defaults():
    """The shipped config starts the GUI with the beginner defaults: small, easy, 1 enemy, 1 puzzle."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    s = cfg.settings
    assert (s.width, s.height, s.difficulty, s.n_enemies, s.n_puzzles) == (15, 15, "easy", 1, 1)
    assert cfg.pipeline.population_size == 24


def test_bad_config_raises(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{oops")
    with pytest.raises(ValueError):
        load_config(str(p))
    p.write_text(json.dumps({"level": {"difficulty": "impossible"}}))
    with pytest.raises(ValueError):
        load_config(str(p))

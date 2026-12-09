"""Reproducible experiments. Every number is measured by running the real code - nothing is hard-coded.

All experiments take a ``base_seed`` and derive per-run seeds from it, so a run can be repeated exactly.
Each function returns a dict ``{"name", "description", "rows": [...], "summary": [...]}``.
"""
from __future__ import annotations

import statistics
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from agents.coordinator_agent import PipelineConfig
from agents.system import AgentSystem
from algorithms.astar import astar
from algorithms.bfs import bfs_shortest_path
from algorithms.dijkstra import dijkstra
from algorithms.level_graph import level_graph
from algorithms.solver import enemy_threat_cells
from evaluation.baselines import agent_level, random_level
from game.level import MAP_SIZES, Level, LevelSettings
from game.simulation import simulate_playthrough
from optimization.fitness import FitnessEvaluator
from optimization.genetic_algorithm import GAConfig, GeneticAlgorithm

Progress = Optional[Callable[[str], None]]


@dataclass
class BenchmarkConfig:
    """Size of the benchmark (``quick`` keeps it to a minute or two)."""

    seeds: int = 8
    base_seed: int = 42
    size: int = 21
    ga_generations: int = 25
    population: int = 20
    sim_runs: int = 2
    population_sizes: tuple = (8, 16, 32, 48)
    mutation_rates: tuple = (0.02, 0.05, 0.15, 0.3, 0.5)
    timing_repeats: int = 20

    @classmethod
    def quick(cls, base_seed: int = 42) -> "BenchmarkConfig":
        return cls(seeds=3, base_seed=base_seed, ga_generations=10, population=12, sim_runs=1,
                   population_sizes=(8, 16), mutation_rates=(0.05, 0.3), timing_repeats=3)


def _mean(xs: List[float]) -> float:
    return statistics.fmean(xs) if xs else float("nan")


def _std(xs: List[float]) -> float:
    return statistics.pstdev(xs) if len(xs) > 1 else 0.0


def _settings(cfg: BenchmarkConfig, seed: int, difficulty: str = "medium", size: Optional[int] = None) -> LevelSettings:
    n = size or cfg.size
    scale = n * n / (21 * 21)
    dens = {"easy": 0.7, "medium": 1.0, "hard": 1.4}[difficulty]
    return LevelSettings(width=n, height=n, difficulty=difficulty, seed=seed, n_enemies=max(2, round(4 * scale * dens)),
                         n_puzzles=1 if n <= 15 else 2, n_objectives=2)


def _playtest(level: Level, cfg: BenchmarkConfig, seed: int) -> Dict[str, float]:
    runs = [simulate_playthrough(level, seed=seed + i) for i in range(cfg.sim_runs)]
    wins = [r for r in runs if r.won]
    return {"bot_win_rate": len(wins) / len(runs),
            "bot_ticks": _mean([r.ticks for r in wins]) if wins else float("nan")}


def _run_ga(level: Level, settings: LevelSettings, cfg: BenchmarkConfig, seed: int, population: Optional[int] = None,
            mutation: float = 0.15, generations: Optional[int] = None):
    ev = FitnessEvaluator(settings.target_difficulty)
    ga = GeneticAlgorithm(GAConfig(population_size=population or cfg.population,
                                   generations=generations or cfg.ga_generations, mutation_rate=mutation,
                                   target_fitness=2.0, seed=seed), ev)   # target 2.0: never stop early -> fair comparison
    t0 = time.perf_counter()
    ga.initialize(level)
    res = ga.evolve()
    return res, time.perf_counter() - t0, ev


def _first_gen_reaching(history, threshold: float) -> Optional[int]:
    for h in history:
        if h.best_ever >= threshold:
            return h.generation
    return None


# ----------------------------------------------------------------------------------------------- experiment 1
def exp_random_vs_ga(cfg: BenchmarkConfig, progress: Progress = None) -> Dict[str, Any]:
    """Random generation vs agent placement, each with and without GA optimisation."""
    rows: List[Dict[str, Any]] = []
    ev = FitnessEvaluator(0.5)
    system = AgentSystem()
    for i in range(cfg.seeds):
        seed = cfg.base_seed + i
        s = _settings(cfg, seed)
        variants = {"Random placement": random_level(s, seed), "Agent placement": agent_level(s, seed, system)}
        for name, lv in list(variants.items()):
            f = ev.evaluate(lv)
            rows.append({"seed": seed, "method": name, "valid": f.valid, "fitness": f.total,
                         "route_steps": f.route_length, "generations": 0, "time_s": 0.0,
                         **(_playtest(lv, cfg, seed) if f.valid else {"bot_win_rate": 0.0, "bot_ticks": float("nan")})})
            res, secs, _ = _run_ga(lv, s, cfg, seed)
            opt = res.best_level
            fo = FitnessEvaluator(0.5).evaluate(opt)
            rows.append({"seed": seed, "method": name.replace("placement", "+ GA"), "valid": fo.valid,
                         "fitness": fo.total, "route_steps": fo.route_length, "generations": res.generations_run,
                         "time_s": secs, **(_playtest(opt, cfg, seed) if fo.valid else
                                            {"bot_win_rate": 0.0, "bot_ticks": float("nan")})})
        if progress: progress(f"exp1 seed {seed} done")
    return {"name": "random_vs_ga", "description": "Random level generation vs Genetic Algorithm optimisation",
            "rows": rows, "summary": _summarise(rows, "method", ["valid", "fitness", "route_steps", "bot_win_rate",
                                                                   "bot_ticks", "generations", "time_s"])}


# ----------------------------------------------------------------------------------------------- experiment 2
def exp_pathfinding(cfg: BenchmarkConfig, progress: Progress = None) -> Dict[str, Any]:
    """BFS vs A* vs Dijkstra on unit-cost and danger-weighted grids, for three map sizes."""
    rows: List[Dict[str, Any]] = []
    system = AgentSystem()
    for size_name, n in MAP_SIZES.items():
        for i in range(cfg.seeds):
            seed = cfg.base_seed + i
            lv = agent_level(_settings(cfg, seed, size=n), seed, system)
            weights = {t: 8.0 for t in lv.traps}
            for p in enemy_threat_cells(lv):
                weights[p] = weights.get(p, 0.0) + 3.0
            for mode, graph in (("unit cost", level_graph(lv, open_all_doors=True)),
                                ("danger weights", level_graph(lv, open_all_doors=True, weights=weights))):
                for name, fn in (("BFS", bfs_shortest_path), ("A*", astar), ("Dijkstra", dijkstra)):
                    times, res = [], None
                    for _ in range(cfg.timing_repeats):
                        res = fn(graph, lv.start, lv.exit)
                        times.append(res.elapsed_ms)
                    assert res is not None and res.found
                    rows.append({"size": f"{size_name} ({n}x{n})", "seed": seed, "mode": mode, "algorithm": name,
                                 "nodes": res.nodes_explored, "cost": graph.path_cost(res.path),
                                 "path_moves": res.length, "ms": min(times)})
        if progress: progress(f"exp2 size {size_name} done")
    summary = _group(rows, ("size", "mode", "algorithm"), ["nodes", "cost", "path_moves", "ms"])
    return {"name": "pathfinding", "description": "BFS vs A* vs Dijkstra (nodes explored, path cost, time)",
            "rows": rows, "summary": summary}


# ----------------------------------------------------------------------------------------------- experiment 3
def exp_initial_vs_optimized(cfg: BenchmarkConfig, progress: Progress = None) -> Dict[str, Any]:
    """Run the complete multi-agent pipeline and compare the initial and the final level."""
    rows: List[Dict[str, Any]] = []
    for i in range(cfg.seeds):
        seed = cfg.base_seed + i
        system = AgentSystem()
        pcfg = PipelineConfig(max_generations=cfg.ga_generations, generations_per_round=cfg.ga_generations,
                              population_size=cfg.population, target_quality=0.97, min_first_generations=1,
                              sim_runs=cfg.sim_runs)
        res = system.coordinator.run_pipeline(_settings(cfg, seed), pcfg)
        rows.append({"seed": seed, "initial_quality": res.initial_report.quality,
                     "final_quality": res.final_report.quality, "initial_valid": res.initial_report.valid,
                     "final_valid": res.final_report.valid, "initial_issues": res.initial_report.n_issues,
                     "final_issues": res.final_report.n_issues, "generations": res.generations_used,
                     "messages": res.message_count, "time_s": res.elapsed_s})
        if progress: progress(f"exp3 seed {seed} done")
    summary = [{"metric": k, "mean": _mean([r[k] for r in rows]), "std": _std([r[k] for r in rows])}
               for k in ("initial_quality", "final_quality", "initial_issues", "final_issues", "generations",
                         "messages", "time_s")]
    return {"name": "initial_vs_optimized", "description": "Initial level quality vs optimized level quality "
                                                           "(full agent pipeline)", "rows": rows, "summary": summary}


# ----------------------------------------------------------------------------------------------- experiments 4 and 5
def _sweep(cfg: BenchmarkConfig, name: str, description: str, param: str, values, progress: Progress,
           population_fn, mutation_fn) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    system = AgentSystem()
    for i in range(cfg.seeds):
        seed = cfg.base_seed + i
        s = _settings(cfg, seed)
        lv = agent_level(s, seed, system)
        for v in values:
            res, secs, ev = _run_ga(lv, s, cfg, seed, population=population_fn(v), mutation=mutation_fn(v))
            rows.append({"seed": seed, param: v, "fitness": res.best_fitness.total, "valid": res.best_fitness.valid,
                         "initial_fitness": res.history[0].best_ever, "evaluations": res.evaluations,
                         "generations_to_0.95": _first_gen_reaching(res.history, 0.95),
                         "generations": res.generations_run, "time_s": secs,
                         "curve": [h.best_ever for h in res.history]})
        if progress: progress(f"{name} seed {seed} done")
    summary = _group(rows, (param,), ["fitness", "initial_fitness", "evaluations", "generations", "time_s"])
    for srow in summary:
        reached = [r["generations_to_0.95"] for r in rows if r[param] == srow[param]]
        srow["reached_0.95_pct"] = 100.0 * sum(x is not None for x in reached) / len(reached)
        srow["valid_pct"] = 100.0 * _mean([float(r["valid"]) for r in rows if r[param] == srow[param]])
    return {"name": name, "description": description, "rows": rows, "summary": summary}


def exp_population_size(cfg: BenchmarkConfig, progress: Progress = None) -> Dict[str, Any]:
    return _sweep(cfg, "population_size", "GA population sizes", "population", cfg.population_sizes, progress,
                  lambda v: v, lambda v: 0.15)


def exp_mutation_rate(cfg: BenchmarkConfig, progress: Progress = None) -> Dict[str, Any]:
    return _sweep(cfg, "mutation_rate", "GA mutation rates", "mutation_rate", cfg.mutation_rates, progress,
                  lambda v: cfg.population, lambda v: v)


# ----------------------------------------------------------------------------------------------- experiment 6
def exp_difficulty(cfg: BenchmarkConfig, progress: Progress = None) -> Dict[str, Any]:
    """Behaviour for easy / medium / hard settings (initial vs optimised)."""
    rows: List[Dict[str, Any]] = []
    system = AgentSystem()
    for diff in ("easy", "medium", "hard"):
        for i in range(cfg.seeds):
            seed = cfg.base_seed + i
            s = _settings(cfg, seed, diff)
            lv = agent_level(s, seed, system)
            ev0 = FitnessEvaluator(s.target_difficulty)
            f0 = ev0.evaluate(lv)
            res, secs, ev = _run_ga(lv, s, cfg, seed)
            fo = ev.evaluate(res.best_level)
            rows.append({"difficulty": diff, "seed": seed, "target_difficulty": s.target_difficulty,
                         "initial_difficulty": f0.difficulty_score, "final_difficulty": fo.difficulty_score,
                         "initial_fitness": f0.total, "final_fitness": fo.total, "valid": fo.valid,
                         "generations_to_0.95": _first_gen_reaching(res.history, 0.95),
                         "time_s": secs, **(_playtest(res.best_level, cfg, seed) if fo.valid else
                                            {"bot_win_rate": 0.0, "bot_ticks": float("nan")})})
        if progress: progress(f"exp6 {diff} done")
    summary = _group(rows, ("difficulty",), ["target_difficulty", "initial_difficulty", "final_difficulty",
                                              "initial_fitness", "final_fitness", "bot_win_rate", "bot_ticks",
                                              "time_s"])
    for srow in summary:
        sub = [r for r in rows if r["difficulty"] == srow["difficulty"]]
        srow["valid_pct"] = 100.0 * _mean([float(r["valid"]) for r in sub])
        reached = [r["generations_to_0.95"] for r in sub if r["generations_to_0.95"] is not None]
        srow["avg_generations_to_0.95"] = _mean([float(x) for x in reached]) if reached else float("nan")
    return {"name": "difficulty", "description": "Different difficulty settings", "rows": rows, "summary": summary}


# ----------------------------------------------------------------------------------------------- helpers
def _group(rows: List[Dict[str, Any]], keys: tuple, metrics: List[str]) -> List[Dict[str, Any]]:
    groups: Dict[tuple, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(tuple(r[k] for k in keys), []).append(r)
    out = []
    for gk, sub in groups.items():
        entry: Dict[str, Any] = dict(zip(keys, gk))
        entry["n"] = len(sub)
        for m in metrics:
            vals = [float(r[m]) for r in sub if r.get(m) is not None and r[m] == r[m]]
            entry[m] = _mean(vals)
            entry[m + "_std"] = _std(vals)
        out.append(entry)
    return out


def _summarise(rows: List[Dict[str, Any]], key: str, metrics: List[str]) -> List[Dict[str, Any]]:
    out = _group(rows, (key,), [m for m in metrics if m != "valid"])
    for entry in out:
        sub = [r for r in rows if r[key] == entry[key]]
        entry["valid_pct"] = 100.0 * _mean([float(r["valid"]) for r in sub])
    return out


ALL_EXPERIMENTS = {
    "random_vs_ga": exp_random_vs_ga,
    "pathfinding": exp_pathfinding,
    "initial_vs_optimized": exp_initial_vs_optimized,
    "population_size": exp_population_size,
    "mutation_rate": exp_mutation_rate,
    "difficulty": exp_difficulty,
}

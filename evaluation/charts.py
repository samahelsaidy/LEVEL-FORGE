"""Matplotlib charts for the experiments (and the GA convergence chart used by the GUI).

Every function draws from the result dicts produced by :mod:`evaluation.experiments`.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Sequence

import matplotlib

import numpy as np

PURPLE, BLUE, CYAN, PINK, AMBER = "#8b5cf6", "#3b82f6", "#22d3ee", "#f472b6", "#fbbf24"
PALETTE = [PURPLE, CYAN, PINK, AMBER, BLUE]


def _fig(ncols: int = 1, figsize=(8, 4.4)):
    from matplotlib.figure import Figure
    fig = Figure(figsize=figsize, dpi=110)
    axes = fig.subplots(1, ncols) if ncols > 1 else [fig.subplots()]
    for ax in axes:
        ax.grid(alpha=0.25)
        ax.set_axisbelow(True)
    return fig, list(axes)


def _save(fig, path: Optional[str]) -> None:
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        fig.tight_layout()
        fig.savefig(path)


def _by(summary: List[Dict[str, Any]], key: str) -> Dict[Any, Dict[str, Any]]:
    return {s[key]: s for s in summary}


def convergence_chart(fig, history: Sequence[Dict[str, float]], dark: bool = False) -> None:
    """Best / average fitness per generation (used by the Optimization Lab and benchmarks)."""
    fig.clear()
    ax = fig.add_subplot(111)
    gens = [h["generation"] for h in history]
    ax.plot(gens, [h["best_ever"] for h in history], color=CYAN, lw=2.2, label="Best fitness")
    ax.plot(gens, [h["average"] for h in history], color=PURPLE, lw=1.8, label="Average fitness")
    ax.fill_between(gens, [h["worst"] for h in history], [h["best"] for h in history], color=PURPLE, alpha=0.12,
                    label="Population range")
    ax.set_xlabel("Generation")
    ax.set_ylabel("Fitness")
    ax.set_ylim(0, 1.05)
    ax.grid(alpha=0.25)
    ax.legend(loc="lower right", frameon=False)


def chart_random_vs_ga(result: Dict[str, Any], path: Optional[str] = None):
    summ = result["summary"]
    order = ["Random placement", "Random + GA", "Agent placement", "Agent + GA"]
    order = [o for o in order if any(s["method"] == o for s in summ)]
    d = _by(summ, "method")
    fig, axes = _fig(3, (13, 4.2))
    cols = [PINK, AMBER, CYAN, PURPLE]
    axes[0].bar(order, [d[o]["valid_pct"] for o in order], color=cols[:len(order)])
    axes[0].set_ylabel("Valid levels (%)"); axes[0].set_title("Valid level percentage"); axes[0].set_ylim(0, 105)
    axes[1].bar(order, [d[o]["fitness"] for o in order], yerr=[d[o]["fitness_std"] for o in order],
                color=cols[:len(order)], capsize=4)
    axes[1].set_ylabel("Fitness"); axes[1].set_title("Mean fitness (±1 std)")
    axes[2].bar(order, [d[o]["bot_win_rate"] * 100 for o in order], color=cols[:len(order)])
    axes[2].set_ylabel("Simulated player win rate (%)"); axes[2].set_title("Playtest win rate"); axes[2].set_ylim(0, 105)
    for ax in axes:
        ax.tick_params(axis="x", rotation=18)
    fig.suptitle("Experiment 1 - Random generation vs Genetic Algorithm optimisation")
    _save(fig, path); return fig


def chart_pathfinding(result: Dict[str, Any], path: Optional[str] = None):
    summ = result["summary"]
    sizes = sorted({s["size"] for s in summ}, key=lambda x: int(x.split("(")[1].split("x")[0]))
    modes = ["unit cost", "danger weights"]
    algos = ["BFS", "A*", "Dijkstra"]
    fig, axes = _fig(3, (14, 4.4))
    width = 0.26
    for ai, metric, title, ylabel in ((0, "nodes", "Nodes explored (unit cost)", "nodes"),
                                      (1, "ms", "Execution time (unit cost)", "ms (best of repeats)")):
        for k, algo in enumerate(algos):
            vals = [next(s[metric] for s in summ if s["size"] == sz and s["mode"] == "unit cost"
                         and s["algorithm"] == algo) for sz in sizes]
            axes[ai].bar(np.arange(len(sizes)) + (k - 1) * width, vals, width, label=algo, color=PALETTE[k])
        axes[ai].set_xticks(range(len(sizes))); axes[ai].set_xticklabels(sizes, fontsize=8)
        axes[ai].set_title(title); axes[ai].set_ylabel(ylabel); axes[ai].legend(frameon=False)
    for k, algo in enumerate(algos):
        vals = [next(s["cost"] for s in summ if s["size"] == sz and s["mode"] == "danger weights"
                     and s["algorithm"] == algo) for sz in sizes]
        axes[2].bar(np.arange(len(sizes)) + (k - 1) * width, vals, width, label=algo, color=PALETTE[k])
    axes[2].set_xticks(range(len(sizes))); axes[2].set_xticklabels(sizes, fontsize=8)
    axes[2].set_title("Path cost on danger-weighted grid"); axes[2].set_ylabel("cost"); axes[2].legend(frameon=False)
    fig.suptitle("Experiment 2 - BFS vs A* vs Dijkstra")
    _save(fig, path); return fig


def chart_initial_vs_optimized(result: Dict[str, Any], path: Optional[str] = None):
    rows = result["rows"]
    fig, axes = _fig(2, (11, 4.4))
    x = np.arange(len(rows))
    axes[0].bar(x - 0.2, [r["initial_quality"] for r in rows], 0.4, label="Initial", color=PINK)
    axes[0].bar(x + 0.2, [r["final_quality"] for r in rows], 0.4, label="Optimized", color=CYAN)
    axes[0].set_xticks(x); axes[0].set_xticklabels([str(r["seed"]) for r in rows])
    axes[0].set_xlabel("Seed"); axes[0].set_ylabel("Quality score (0-100)"); axes[0].set_title("Quality per level")
    axes[0].legend(frameon=False)
    means = [np.mean([r["initial_quality"] for r in rows]), np.mean([r["final_quality"] for r in rows])]
    axes[1].bar(["Initial", "Optimized"], means, color=[PINK, CYAN])
    for i, m in enumerate(means):
        axes[1].text(i, m + 0.5, f"{m:.1f}", ha="center")
    axes[1].set_ylabel("Mean quality"); axes[1].set_title("Mean over seeds")
    fig.suptitle("Experiment 3 - Initial vs optimized level quality (full agent pipeline)")
    _save(fig, path); return fig


def _chart_sweep(result: Dict[str, Any], param: str, xlabel: str, title: str, path: Optional[str]):
    summ = sorted(result["summary"], key=lambda s: s[param])
    fig, axes = _fig(3, (14, 4.4))
    xs = [str(s[param]) for s in summ]
    axes[0].errorbar(xs, [s["fitness"] for s in summ], yerr=[s["fitness_std"] for s in summ], marker="o", color=CYAN,
                     capsize=4, lw=2)
    axes[0].set_xlabel(xlabel); axes[0].set_ylabel("Final best fitness"); axes[0].set_title("Final fitness (±1 std)")
    for k, s in enumerate(summ):
        curves = [r["curve"] for r in result["rows"] if r[param] == s[param]]
        n = min(len(c) for c in curves)
        axes[1].plot(range(n), np.mean([c[:n] for c in curves], axis=0), label=str(s[param]), lw=2,
                     color=PALETTE[k % len(PALETTE)])
    axes[1].set_xlabel("Generation"); axes[1].set_ylabel("Best fitness (mean)"); axes[1].set_title("Convergence")
    axes[1].legend(title=xlabel, frameon=False)
    axes[2].bar(xs, [s["time_s"] for s in summ], color=PURPLE)
    axes[2].set_xlabel(xlabel); axes[2].set_ylabel("Seconds per GA run"); axes[2].set_title("Execution time")
    fig.suptitle(title)
    _save(fig, path); return fig


def chart_population(result: Dict[str, Any], path: Optional[str] = None):
    return _chart_sweep(result, "population", "Population size", "Experiment 4 - Population size", path)


def chart_mutation(result: Dict[str, Any], path: Optional[str] = None):
    return _chart_sweep(result, "mutation_rate", "Mutation rate", "Experiment 5 - Mutation rate", path)


def chart_difficulty(result: Dict[str, Any], path: Optional[str] = None):
    summ = result["summary"]
    order = [d for d in ("easy", "medium", "hard") if any(s["difficulty"] == d for s in summ)]
    d = _by(summ, "difficulty")
    fig, axes = _fig(3, (14, 4.4))
    x = np.arange(len(order))
    axes[0].bar(x - 0.27, [d[o]["target_difficulty"] for o in order], 0.27, label="Target", color=AMBER)
    axes[0].bar(x, [d[o]["initial_difficulty"] for o in order], 0.27, label="Initial", color=PINK)
    axes[0].bar(x + 0.27, [d[o]["final_difficulty"] for o in order], 0.27, label="Optimized", color=CYAN)
    axes[0].set_xticks(x); axes[0].set_xticklabels(order); axes[0].set_ylabel("Difficulty score"); axes[0].legend(frameon=False)
    axes[0].set_title("Difficulty vs target")
    axes[1].bar(x - 0.2, [d[o]["initial_fitness"] for o in order], 0.4, label="Initial", color=PINK)
    axes[1].bar(x + 0.2, [d[o]["final_fitness"] for o in order], 0.4, label="Optimized", color=CYAN)
    axes[1].set_xticks(x); axes[1].set_xticklabels(order); axes[1].set_ylabel("Fitness"); axes[1].legend(frameon=False)
    axes[1].set_title("Fitness")
    axes[2].bar(order, [d[o]["bot_win_rate"] * 100 for o in order], color=PURPLE)
    axes[2].set_ylabel("Simulated player win rate (%)"); axes[2].set_title("Playtest win rate"); axes[2].set_ylim(0, 105)
    fig.suptitle("Experiment 6 - Difficulty settings")
    _save(fig, path); return fig


CHARTS = {"random_vs_ga": chart_random_vs_ga, "pathfinding": chart_pathfinding,
          "initial_vs_optimized": chart_initial_vs_optimized, "population_size": chart_population,
          "mutation_rate": chart_mutation, "difficulty": chart_difficulty}

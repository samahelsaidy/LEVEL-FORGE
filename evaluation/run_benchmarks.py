"""Run every experiment, write JSON/CSV results and Matplotlib charts.

    python -m evaluation.run_benchmarks                 # full run (a few minutes)
    python -m evaluation.run_benchmarks --quick         # small run (about a minute)
    python -m evaluation.run_benchmarks --seed 7 --only pathfinding difficulty
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
from typing import Any, Dict, List

os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation.charts import CHARTS  # noqa: E402
from evaluation.experiments import ALL_EXPERIMENTS, BenchmarkConfig  # noqa: E402


def _clean(o: Any) -> Any:
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def write_csv(path: str, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    keys = [k for k in rows[0] if k != "curve"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="results", help="output directory")
    ap.add_argument("--seed", type=int, default=42, help="base random seed (runs are reproducible)")
    ap.add_argument("--seeds", type=int, default=None, help="number of levels per experiment")
    ap.add_argument("--quick", action="store_true", help="small, fast benchmark")
    ap.add_argument("--only", nargs="*", choices=list(ALL_EXPERIMENTS), help="run only these experiments")
    args = ap.parse_args(argv)

    cfg = BenchmarkConfig.quick(args.seed) if args.quick else BenchmarkConfig(base_seed=args.seed)
    if args.seeds:
        cfg.seeds = args.seeds
    os.makedirs(args.out, exist_ok=True)
    names = args.only or list(ALL_EXPERIMENTS)
    index_path = os.path.join(args.out, "benchmark_index.json")
    index: Dict[str, Any] = {"config": cfg.__dict__ | {"population_sizes": list(cfg.population_sizes),
                                                      "mutation_rates": list(cfg.mutation_rates)},
                             "experiments": {}}
    if args.only and os.path.isfile(index_path):          # merge with earlier partial runs (same seed/config)
        with open(index_path, encoding="utf-8") as fh:
            previous = json.load(fh)
        if previous.get("config") == index["config"]:
            index["experiments"] = previous.get("experiments", {})
    t_all = time.perf_counter()
    for name in names:
        t0 = time.perf_counter()
        print(f"[{name}] running ...", flush=True)
        result = ALL_EXPERIMENTS[name](cfg, progress=lambda m: print("   ", m, flush=True))
        result["elapsed_s"] = time.perf_counter() - t0
        with open(os.path.join(args.out, f"{name}.json"), "w", encoding="utf-8") as fh:
            json.dump(_clean(result), fh, indent=1)
        write_csv(os.path.join(args.out, f"{name}_rows.csv"), result["rows"])
        write_csv(os.path.join(args.out, f"{name}_summary.csv"), result["summary"])
        CHARTS[name](result, os.path.join(args.out, f"{name}.png"))
        index["experiments"][name] = {"elapsed_s": result["elapsed_s"], "rows": len(result["rows"])}
        print(f"[{name}] done in {result['elapsed_s']:.1f}s", flush=True)
    index["total_elapsed_s"] = sum(e["elapsed_s"] for e in index["experiments"].values())
    with open(index_path, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)
    print(f"Experiments recorded: {len(index['experiments'])}; total {index['total_elapsed_s']:.1f}s -> {os.path.abspath(args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

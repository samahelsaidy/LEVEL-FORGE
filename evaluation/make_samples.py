"""Generate the sample levels in ``levels/`` by running the real multi-agent pipeline.

    python -m evaluation.make_samples
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.coordinator_agent import PipelineConfig  # noqa: E402
from agents.system import AgentSystem  # noqa: E402
from app_config import LEVELS_DIR  # noqa: E402
from game.level import LevelSettings  # noqa: E402
from game.persistence import save_level  # noqa: E402

SAMPLES = [("small", "easy", 15, 11), ("small", "hard", 15, 12), ("medium", "easy", 21, 21), ("medium", "medium", 21, 22),
           ("medium", "hard", 21, 23), ("large", "medium", 31, 31), ("large", "hard", 31, 32)]


def main() -> None:
    os.makedirs(LEVELS_DIR, exist_ok=True)
    for name, diff, n, seed in SAMPLES:
        system = AgentSystem()
        s = LevelSettings.for_size(name, diff, seed)
        res = system.coordinator.run_pipeline(s, PipelineConfig(max_generations=40, population_size=20))
        path = os.path.join(LEVELS_DIR, f"sample_{name}_{diff}_seed{seed}.json")
        meta = {"quality": round(res.final_report.quality, 1), "generations": res.generations_used,
                "accepted": res.accepted, "generated_by": "LEVEL FORGE multi-agent pipeline"}
        save_level(res.final_level, path, meta)
        sim = res.final_report.simulation
        print(f"{os.path.basename(path):42s} valid={res.final_report.valid} quality={res.final_report.quality:.1f} "
              f"gens={res.generations_used:2d} bot_win={sim.get('win_rate', 0) * 100:.0f}%")


if __name__ == "__main__":
    main()

"""Load the sample/user configuration file (``config/default_config.json``)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from typing import Any, Dict

from agents.coordinator_agent import PipelineConfig
from game.level import LevelSettings

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(ROOT, "config", "default_config.json")
LEVELS_DIR = os.path.join(ROOT, "levels")
RESULTS_DIR = os.path.join(ROOT, "results")


@dataclass
class AppConfig:
    settings: LevelSettings = field(default_factory=LevelSettings)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)


def load_config(path: str = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Read the JSON config; missing files or keys fall back to defaults, invalid values raise ``ValueError``."""
    if not os.path.isfile(path):
        return AppConfig()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data: Dict[str, Any] = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read configuration {path}: {exc}") from exc
    pipe_keys = {f.name for f in fields(PipelineConfig)}
    return AppConfig(LevelSettings.from_dict(data.get("level", {})),
                     PipelineConfig(**{k: v for k, v in data.get("pipeline", {}).items() if k in pipe_keys}))

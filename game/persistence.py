"""Saving and loading levels as JSON."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

from game.level import Level


class LevelFormatError(Exception):
    """Raised when a level file is missing, malformed or fails validation."""


def save_level(level: Level, path: str, extra_meta: Optional[Dict[str, Any]] = None) -> str:
    """Write ``level`` to ``path`` (directories are created). Returns the path."""
    data = level.to_dict()
    data["meta"] = {**data.get("meta", {}), **(extra_meta or {}), "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
    except OSError as exc:
        raise LevelFormatError(f"Cannot write level to {path}: {exc}") from exc
    return path


def load_level(path: str) -> Level:
    """Read a level from ``path``; raises :class:`LevelFormatError` on any problem."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return Level.from_dict(data)
    except FileNotFoundError as exc:
        raise LevelFormatError(f"Level file not found: {path}") from exc
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        raise LevelFormatError(f"Corrupt level file {path}: {exc}") from exc


def list_saved_levels(directory: str) -> List[str]:
    """Return the ``*.json`` files in ``directory`` (newest first)."""
    if not os.path.isdir(directory):
        return []
    files = [os.path.join(directory, f) for f in os.listdir(directory) if f.endswith(".json")]
    return sorted(files, key=os.path.getmtime, reverse=True)

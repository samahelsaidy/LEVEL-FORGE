"""LEVEL FORGE - Autonomous Multi-Agent Game Level Designer.

    python main.py                   # launch the GUI
    python main.py --config config/default_config.json
    python main.py --cli --seed 7 --difficulty hard    # run the pipeline in the terminal (no GUI)
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app_config import DEFAULT_CONFIG_PATH, load_config  # noqa: E402


def run_cli(args: argparse.Namespace) -> int:
    """Run the full multi-agent pipeline in the terminal and print the outcome."""
    from agents.system import AgentSystem
    cfg = load_config(args.config)
    cfg.settings.seed = args.seed
    cfg.settings.difficulty = args.difficulty
    system = AgentSystem()
    system.bus.subscribe(lambda m: print("  " + m.summary()) if args.verbose else None)
    system.coordinator.on_stage = lambda n, s, d: print(f"[{s:>7}] {n}: {d}") if s != "pending" else None
    result = system.coordinator.run_pipeline(cfg.settings, cfg.pipeline)
    print()
    print(result.final_level.ascii())
    print(f"\n{'ACCEPTED' if result.accepted else 'REJECTED'}: {result.reason}")
    print(f"quality {result.initial_report.quality:.1f} -> {result.final_report.quality:.1f}, "
          f"{result.generations_used} generations, {result.message_count} messages, {result.elapsed_s:.1f}s")
    if args.save:
        from game.persistence import save_level
        save_level(result.final_level, args.save, {"quality": round(result.final_report.quality, 1)})
        print(f"saved to {args.save}")
    return 0 if result.accepted else 1


def run_gui(args: argparse.Namespace) -> int:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from gui import theme
    from gui.main_window import MainWindow
    from PySide6.QtCore import Qt
    try:   # fractional Windows scaling (125 % / 150 %) is rendered smoothly instead of being rounded
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except AttributeError:      # pragma: no cover - older Qt builds
        pass
    app = QApplication(sys.argv)
    app.setApplicationName("LEVEL FORGE")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLESHEET)
    icon_path = os.path.join(ROOT, "assets", "icon.png")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    window = MainWindow(load_config(args.config))
    window.show()
    return app.exec()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="JSON configuration file")
    ap.add_argument("--cli", action="store_true", help="run the pipeline in the terminal instead of the GUI")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--difficulty", choices=["easy", "medium", "hard"], default="medium")
    ap.add_argument("--verbose", action="store_true", help="(cli) print every agent message")
    ap.add_argument("--save", metavar="FILE", help="(cli) save the final level to FILE")
    args = ap.parse_args()
    try:
        return run_cli(args) if args.cli else run_gui(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

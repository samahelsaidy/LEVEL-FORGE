# GUI simplification - change note

Status: **complete**. Nothing is pending.

## What changed
* Navigation reduced from six screens to three: **Create Level**, **Agents**, **Play** (`gui/main_window.py`).
* Create Level (`gui/editor_page.py`) now contains generation, testing, optimization, save/load and play, with a
  4-step guide, plain-English results and a "View Details" dialog (`gui/details_dialog.py`).
* Agents page (`gui/agent_page.py`) shows status / latest action / latest message per agent plus a readable log; the
  translation lives in `gui/explain.py` and is built from real MessageBus messages.
* Play page (`gui/play_page.py`): instructions, legend, tutorial level (`generation/tutorial.py`), hint, reliable focus.
* `gui/state.py`: background workers (no GUI freezing), explicit busy state, message records.
* Removed because their content moved: `dashboard_page.py` (statistics dropped), `lab_page.py` and `analytics_page.py`
  (now `details_dialog.py`).
* Backend additions (small, additive): `Coordinator.generate_only(test=False)`, `Coordinator.test_level()`,
  `BotPlayer.suggest_route()`, `generation/tutorial.py`.
* Config defaults: Small 15x15, Easy, 1 enemy, 1 puzzle, 1 objective (`config/default_config.json`).
* Bug fixed on the way: dropping a still-running QThread aborted the process (`AppState._end` now waits for it).

## Not changed
Agents, MessageBus, BFS/DFS/A*/Dijkstra, solver, GA, PCG, engine, validation, persistence, evaluation/benchmarks,
CLI (`python main.py --cli`).

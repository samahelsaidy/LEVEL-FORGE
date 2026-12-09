# UI redesign - change note

Status: **complete**. Visual layer only: no agent, algorithm, engine, workflow or data-model code was changed.

## Design system (`gui/theme.py`)
Charcoal-navy surfaces (not pure black), flat panels with hairline borders and a 5-6 px radius, uppercase
letter-spaced panel headers, monospace for numbers and the activity feed. Cyan = primary / player, orange = enemies and
the Play action, purple = objectives / coordinator, green = success, coral = danger. One colour per agent
(`theme.AGENT_COLORS`). No gradients on controls, no glass effects, no animation beyond the existing page fade.

## Pages
* **Create Level** - zones CONFIGURE | MAP | ANALYSIS; underlined pipeline stepper (GENERATE - TEST - OPTIMIZE -
  PLAY); one filled cyan primary action; quality shown as a number plus a threshold meter; BEFORE -> AFTER comparison;
  map with coordinate rulers and crop marks.
* **Agents** - monitoring console: six status panels (identity colour, status dot, working-state border) beside a
  monospace activity feed.
* **Play** - game HUD (hearts, key/objective/coin counters, turn), key-cap controls, mission list, victory and game-over
  panels drawn on the board.
* **Map tiles** - new sprite-style tiles: blueprint floor grid, wall blocks with bevels only on exposed edges,
  outlined sprites with contact shadows, distinct shapes per enemy type.

## Also
* Responsive legend (columns follow the width; fixes a bug where it prevented the window from shrinking).
* App icon and top-bar logo mark share one drawing (`gui/icons.py: logo_pixmap`).
* Minimum window size 1120x690; Qt high-DPI rounding set to PassThrough in `main.py`.
* New tests: `tests/test_ui_design.py` (28 tests).

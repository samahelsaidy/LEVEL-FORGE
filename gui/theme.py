"""LEVEL FORGE visual identity: design tokens and the application stylesheet.

Concept: a game-development workstation. Deep charcoal-navy surfaces, flat panels with hairline borders and small
radii, one primary accent (cyan) and two muted secondary accents (orange, purple). Colour is used to carry meaning,
never as decoration: cyan = the player / primary action, orange = enemies and the final "play" action, purple =
objectives and the Coordinator, green = success, coral = danger.

All colours, fonts and the stylesheet live here so no other module hard-codes styling.
"""
from __future__ import annotations

import os
from typing import Dict

# ---------------------------------------------------------------------------------------------- surfaces
BG = "#0f1218"          # window / page background (deep charcoal-navy, not pure black)
BG_DEEP = "#0b0e13"     # top bar, terminal-like areas
SURFACE = "#151a23"     # panels
SURFACE2 = "#1b212c"    # inputs, inner areas
RAISED = "#232b39"      # pressed / hovered surfaces
BORDER = "#2a3342"      # hairline borders
BORDER_STRONG = "#3a455a"

# ---------------------------------------------------------------------------------------------- text
TEXT = "#d9dfeb"
MUTED = "#8591a6"
FAINT = "#5b667a"

# ---------------------------------------------------------------------------------------------- accents
CYAN = "#34cfe0"        # primary accent
ORANGE = "#e09145"      # secondary: enemies, "play" action
PURPLE = "#9a86e6"      # secondary: objectives, coordinator
GREEN = "#4cc38a"       # success / completed / exit
RED = "#e0674f"         # danger / failed / traps (coral)
AMBER = "#e4b64c"       # keys, doors, coins
BLUE = "#4f8ee0"

# legacy names kept so older modules keep working
PANEL = SURFACE
PANEL2 = SURFACE2
PINK = ORANGE

#: One stable identity colour per agent (muted, distinguishable, shared by cards, log tags and charts).
AGENT_COLORS: Dict[str, str] = {
    "Coordinator Agent": PURPLE,
    "Environment Generator Agent": CYAN,
    "Enemy Placement Agent": RED,
    "Puzzle Agent": AMBER,
    "Tester Agent": GREEN,
    "Optimizer Agent": ORANGE,
}

# ---------------------------------------------------------------------------------------------- typography
FONT_FAMILY = '"Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans", Arial, sans-serif'
MONO_FAMILY = '"Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Courier New", monospace'
MONO_FALLBACKS = ["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Courier New"]

RADIUS = 5              # px - panels and controls share one small radius


def _asset(name: str) -> str:
    """CSS ``url()`` for a bundled UI image (forward slashes work on Windows); empty if the file is missing."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "ui", name)
    return f"url({path.replace(os.sep, '/')})" if os.path.isfile(path) else "none"


def build_stylesheet() -> str:
    """Return the complete application stylesheet."""
    r = RADIUS
    down, up = _asset("chevron_down.png"), _asset("chevron_up.png")
    down_hi, up_hi = _asset("chevron_down_hi.png"), _asset("chevron_up_hi.png")
    check = _asset("check.png")
    return f"""
* {{ font-family: {FONT_FAMILY}; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#Page {{ background: {BG}; }}
QWidget#TopBar {{ background: {BG_DEEP}; border-bottom: 1px solid {BORDER}; }}
QLabel {{ background: transparent; }}

/* ---- panels: flat, hairline border, small radius */
QFrame#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: {r + 1}px; }}
QFrame#CardInner {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: {r}px; }}
QFrame#Rule {{ background: {BORDER}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#VRule {{ background: {BORDER}; border: none; max-width: 1px; min-width: 1px; }}

/* ---- typography */
QLabel#Title {{ font-size: 16pt; font-weight: 600; }}
QLabel#Subtitle {{ color: {MUTED}; }}
QLabel#PanelTitle {{ color: {MUTED}; font-size: 8pt; font-weight: 700; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Faint {{ color: {FAINT}; }}
QLabel#Mono {{ font-family: {MONO_FAMILY}; }}
QLabel#Wordmark {{ font-size: 12pt; font-weight: 700; }}
QLabel#NextStep {{ background: {SURFACE}; border: 1px solid {BORDER}; border-left: 3px solid {CYAN};
                   border-radius: {r}px; padding: 6px 10px; color: {TEXT}; }}
QLabel#BigNumber {{ font-family: {MONO_FAMILY}; font-size: 20pt; font-weight: 700; }}
QLabel#HudValue {{ font-family: {MONO_FAMILY}; font-size: 13pt; font-weight: 700; }}
QLabel#HudCaption {{ color: {MUTED}; font-size: 7.5pt; font-weight: 700; }}
QLabel#Pill {{ border-radius: 3px; padding: 1px 8px; font-size: 8pt; font-weight: 700; background: {SURFACE2}; }}
QLabel#Banner {{ border-radius: {r}px; padding: 5px 12px; font-weight: 700; font-size: 10pt; background: {SURFACE2};
                 border: 1px solid {BORDER_STRONG}; }}
QLabel#KeyCap {{ font-family: {MONO_FAMILY}; font-size: 9pt; font-weight: 700; background: {RAISED};
                 border: 1px solid {BORDER_STRONG}; border-bottom: 3px solid {BORDER_STRONG}; border-radius: 4px;
                 padding: 1px 7px; }}

/* ---- agent status panels */
QFrame#AgentCard {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: {r}px; }}
QFrame#AgentCard[state="Working"] {{ border: 1px solid {CYAN}; }}
QFrame#AgentCard[state="Failed"] {{ border: 1px solid {RED}; }}

/* ---- buttons */
QPushButton {{ background: {SURFACE2}; border: 1px solid {BORDER_STRONG}; border-radius: {r}px; padding: 7px 14px;
               font-weight: 600; }}
QPushButton:hover {{ border-color: {CYAN}; background: {RAISED}; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled {{ color: {FAINT}; border-color: {BORDER}; background: {SURFACE}; }}
QPushButton:checked {{ border: 1px solid {CYAN}; background: rgba(52,207,224,0.14); color: {CYAN}; }}
QPushButton[variant="primary"] {{ background: {CYAN}; border: 1px solid {CYAN}; color: #06242a; }}
QPushButton[variant="primary"]:hover {{ background: #5ddbe9; border-color: #5ddbe9; }}
QPushButton[variant="primary"]:pressed {{ background: #28b4c3; }}
QPushButton[variant="primary"]:disabled {{ background: #1c2c33; border-color: #1c2c33; color: #4a6a72; }}
QPushButton[variant="play"] {{ background: {ORANGE}; border: 1px solid {ORANGE}; color: #2b1703; }}
QPushButton[variant="play"]:hover {{ background: #eba35f; border-color: #eba35f; }}
QPushButton[variant="play"]:pressed {{ background: #c97d36; }}
QPushButton[variant="play"]:disabled {{ background: #2f261c; border-color: #2f261c; color: #6e5a43; }}
QPushButton[variant="danger"] {{ border-color: #7a3a30; color: {RED}; }}
QPushButton[variant="danger"]:hover {{ border-color: {RED}; }}
QPushButton[variant="ghost"] {{ background: transparent; border: none; color: {MUTED}; padding: 4px 6px; }}
QPushButton[variant="ghost"]:hover {{ color: {CYAN}; background: transparent; }}
QPushButton[seg="left"] {{ border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 4px 14px; }}
QPushButton[seg="right"] {{ border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: none; padding: 4px 14px; }}
QPushButton[nav="true"] {{ background: transparent; border: none; border-bottom: 2px solid transparent;
                           border-radius: 0; padding: 14px 18px 12px 18px; color: {MUTED}; font-weight: 600; }}
QPushButton[nav="true"]:hover {{ color: {TEXT}; background: transparent; }}
QPushButton[nav="true"][active="true"] {{ color: {TEXT}; border-bottom: 2px solid {CYAN}; }}
QToolButton {{ background: transparent; border: none; color: {MUTED}; font-weight: 600; }}
QToolButton:hover {{ color: {CYAN}; }}

/* ---- inputs */
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: {r}px;
    padding: 4px 8px; min-height: 22px; selection-background-color: {CYAN}; selection-color: #06242a; }}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{ border-color: {BORDER_STRONG}; }}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{ border-color: {CYAN}; }}
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {FAINT}; background: {SURFACE}; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: {down}; width: 16px; height: 16px; }}
QComboBox::down-arrow:hover {{ image: {down_hi}; }}
QComboBox QAbstractItemView {{ background: {SURFACE2}; border: 1px solid {BORDER_STRONG}; outline: none;
    selection-background-color: rgba(52,207,224,0.20); selection-color: {TEXT}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 20px;
    border: none; border-left: 1px solid {BORDER}; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 20px; border: none; border-left: 1px solid {BORDER}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: {up}; width: 14px; height: 14px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: {down}; width: 14px; height: 14px; }}
QSpinBox::up-arrow:hover, QDoubleSpinBox::up-arrow:hover {{ image: {up_hi}; }}
QSpinBox::down-arrow:hover, QDoubleSpinBox::down-arrow:hover {{ image: {down_hi}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 3px; border: 1px solid {BORDER_STRONG}; background: {SURFACE2}; }}
QCheckBox::indicator:hover {{ border-color: {CYAN}; }}
QCheckBox::indicator:checked {{ background: {CYAN}; border-color: {CYAN}; image: {check}; }}

/* ---- text areas, lists, tables */
QPlainTextEdit, QTextEdit {{ background: {BG_DEEP}; border: 1px solid {BORDER}; border-radius: {r}px; padding: 6px;
    selection-background-color: rgba(52,207,224,0.30); font-family: {MONO_FAMILY}; font-size: 9pt; }}
QListWidget {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: {r}px; padding: 4px; outline: none; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 3px; }}
QListWidget::item:selected {{ background: rgba(52,207,224,0.18); color: {TEXT}; }}
QTableWidget {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: {r}px; gridline-color: {BORDER};
    selection-background-color: rgba(52,207,224,0.18); alternate-background-color: {SURFACE}; }}
QHeaderView::section {{ background: {SURFACE}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 5px 8px; font-weight: 700; font-size: 8.5pt; }}
QTableCornerButton::section {{ background: {SURFACE}; border: none; }}

/* ---- scrollbars, progress, tabs, misc */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER_STRONG}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {CYAN}; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDER_STRONG}; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: 3px; text-align: center; height: 14px;
    font-size: 8pt; color: {TEXT}; }}
QProgressBar::chunk {{ background: {CYAN}; border-radius: 2px; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {BORDER}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 16px; border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {CYAN}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QToolTip {{ background: {SURFACE2}; color: {TEXT}; border: 1px solid {CYAN}; padding: 5px 8px; }}
QStatusBar {{ background: {BG_DEEP}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}
QSplitter::handle {{ background: transparent; }}

/* ---- pipeline steps (Create Level) and workflow chips: flat tabs with an underline, not pills */
QLabel[chip] {{ padding: 5px 6px 4px 6px; font-size: 8.5pt; font-weight: 700; border-bottom: 2px solid {BORDER}; color: {FAINT}; }}
QLabel[chip="active"] {{ color: {CYAN}; border-bottom: 2px solid {CYAN}; }}
QLabel[chip="done"] {{ color: {GREEN}; border-bottom: 2px solid #2c6d52; }}
QLabel[chip="failed"] {{ color: {RED}; border-bottom: 2px solid #7a3a30; }}
QLabel[chip="skipped"] {{ color: {FAINT}; border-bottom: 2px dashed {BORDER}; }}
"""


STYLESHEET = build_stylesheet()

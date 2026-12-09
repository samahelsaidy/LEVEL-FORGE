"""Dialog listing saved level files with a live preview."""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

from game.persistence import LevelFormatError, list_saved_levels, load_level
from gui.level_view import LevelView


class SavedLevelsDialog(QDialog):
    def __init__(self, directory: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Saved levels")
        self.resize(780, 520)
        self.directory = directory
        self.chosen: Optional[str] = None
        self.play_after = False
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        left.addWidget(QLabel(f"Levels in {directory}"))
        left.addWidget(self.list, 1)
        browse = QPushButton("Browse for a file...")
        left.addWidget(browse)
        lay.addLayout(left, 1)
        right = QVBoxLayout()
        self.preview = LevelView(); self.preview.setMinimumSize(320, 320)
        self.info = QLabel("Select a level"); self.info.setWordWrap(True)
        right.addWidget(self.preview, 1); right.addWidget(self.info)
        row = QHBoxLayout()
        self.btn_edit = QPushButton("Open in editor"); self.btn_play = QPushButton("Play")
        self.btn_play.setProperty("variant", "primary")
        for b in (self.btn_edit, self.btn_play):
            b.setEnabled(False); row.addWidget(b)
        right.addLayout(row)
        lay.addLayout(right, 1)

        for path in list_saved_levels(directory):
            item = QListWidgetItem(os.path.basename(path)); item.setData(32, path)
            self.list.addItem(item)
        self.list.currentItemChanged.connect(self._select)
        browse.clicked.connect(self._browse)
        self.btn_edit.clicked.connect(self.accept)
        self.btn_play.clicked.connect(self._play)

    def _select(self, item: Optional[QListWidgetItem]) -> None:
        if item is None:
            return
        self._preview(item.data(32))

    def _preview(self, path: str) -> None:
        try:
            lv = load_level(path)
        except LevelFormatError as exc:
            self.info.setText(str(exc)); self.preview.set_level(None)
            self.btn_edit.setEnabled(False); self.btn_play.setEnabled(False)
            return
        self.chosen = path
        self.preview.set_level(lv)
        q = lv.meta.get("quality")
        self.info.setText(f"{lv.width}x{lv.height}, {lv.settings.difficulty}, {len(lv.enemies)} enemies, "
                          f"{len(lv.doors)} door(s), {len(lv.orbs)} objective(s)" + (f", quality {q}" if q else ""))
        self.btn_edit.setEnabled(True); self.btn_play.setEnabled(True)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open level", self.directory, "Level files (*.json)")
        if path:
            self._preview(path)

    def _play(self) -> None:
        self.play_after = True
        self.accept()

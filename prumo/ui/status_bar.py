"""Sublime-style bottom status bar showing cursor, indentation, encoding, EOL, and language."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QStatusBar, QToolButton, QWidget


class EditorStatusBar(QStatusBar):
    """Displays sidebar toggle, cursor coordinates, indentation, encoding, EOL, and language."""

    toggle_project_panel_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("EditorStatusBar")
        self.setSizeGripEnabled(False)

        self._sidebar_btn = QToolButton(self)
        self._sidebar_btn.setObjectName("SidebarToggleButton")
        self._sidebar_btn.setText("◨")
        self._sidebar_btn.setToolTip("Toggle Project Panel (Ctrl+B)")
        self._sidebar_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sidebar_btn.clicked.connect(self.toggle_project_panel_requested.emit)
        self.addWidget(self._sidebar_btn)

        self._cursor_label = QLabel("Line 1, Column 1", self)
        self._cursor_label.setObjectName("StatusBarLabel")
        self.addWidget(self._cursor_label)

        self._indent_label = QLabel("Spaces: 4", self)
        self._indent_label.setObjectName("StatusBarLabel")
        self.addPermanentWidget(self._indent_label)

        self._encoding_label = QLabel("UTF-8", self)
        self._encoding_label.setObjectName("StatusBarLabel")
        self.addPermanentWidget(self._encoding_label)

        self._eol_label = QLabel("LF", self)
        self._eol_label.setObjectName("StatusBarLabel")
        self.addPermanentWidget(self._eol_label)

        self._language_label = QLabel("Plain Text", self)
        self._language_label.setObjectName("StatusBarLabel")
        self.addPermanentWidget(self._language_label)

    def set_cursor_position(self, line: int, column: int) -> None:
        self._cursor_label.setText(f"Line {line}, Column {column}")

    def set_indent_label(self, label: str) -> None:
        self._indent_label.setText(label)

    def set_encoding(self, encoding: str) -> None:
        self._encoding_label.setText(encoding)

    def set_line_ending(self, line_ending: str) -> None:
        self._eol_label.setText(line_ending)

    def set_language(self, language: str) -> None:
        self._language_label.setText(language)

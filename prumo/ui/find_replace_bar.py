"""VS Code-style Find & Replace bar emitting decoupled signals."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from prumo.core.search_service import SearchOptions


class FindReplaceBar(QWidget):
    """Collapsible Find & Replace widget styled after VS Code."""

    search_changed = Signal(object)       # SearchOptions
    find_next_requested = Signal()
    find_prev_requested = Signal()
    replace_one_requested = Signal(str)
    replace_all_requested = Signal(str)
    closed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("FindReplaceBar")
        self._replace_expanded = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(6)

        # Left chevron toggle for Replace row (just like VS Code)
        self._toggle_replace_btn = QToolButton(self)
        self._toggle_replace_btn.setObjectName("FindToggleReplaceButton")
        self._toggle_replace_btn.setText("›")
        self._toggle_replace_btn.setToolTip("Toggle Replace (Ctrl+H)")
        self._toggle_replace_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_replace_btn.clicked.connect(self._toggle_replace_row)
        outer.addWidget(self._toggle_replace_btn, 0, Qt.AlignmentFlag.AlignTop)

        rows = QVBoxLayout()
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(5)
        outer.addLayout(rows, 1)

        # --- Row 1: Find ---
        find_row = QHBoxLayout()
        find_row.setContentsMargins(0, 0, 0, 0)
        find_row.setSpacing(4)

        self._find_input = QLineEdit(self)
        self._find_input.setObjectName("FindInput")
        self._find_input.setPlaceholderText("Find")
        self._find_input.setMinimumWidth(220)
        self._find_input.textChanged.connect(self._emit_search_changed)
        self._find_input.installEventFilter(self)
        find_row.addWidget(self._find_input, 1)

        # Toggle buttons: Aa (Match Case), ab (Whole Word), .* (Regex)
        self._case_btn = self._make_option_button("Aa", "Match Case")
        self._word_btn = self._make_option_button("ab", "Match Whole Word")
        self._regex_btn = self._make_option_button(".*", "Use Regular Expression")
        find_row.addWidget(self._case_btn)
        find_row.addWidget(self._word_btn)
        find_row.addWidget(self._regex_btn)

        self._count_label = QLabel("", self)
        self._count_label.setObjectName("FindCountLabel")
        self._count_label.setMinimumWidth(78)
        self._count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        find_row.addWidget(self._count_label)

        self._prev_btn = self._make_action_button("↑", "Previous Match (Shift+Enter)")
        self._prev_btn.clicked.connect(self.find_prev_requested.emit)
        find_row.addWidget(self._prev_btn)

        self._next_btn = self._make_action_button("↓", "Next Match (Enter)")
        self._next_btn.clicked.connect(self.find_next_requested.emit)
        find_row.addWidget(self._next_btn)

        self._close_btn = self._make_action_button("×", "Close (Esc)")
        self._close_btn.clicked.connect(self.close_bar)
        find_row.addWidget(self._close_btn)

        rows.addLayout(find_row)

        # --- Row 2: Replace (collapsible) ---
        self._replace_container = QWidget(self)
        replace_row = QHBoxLayout(self._replace_container)
        replace_row.setContentsMargins(0, 0, 0, 0)
        replace_row.setSpacing(4)

        self._replace_input = QLineEdit(self._replace_container)
        self._replace_input.setObjectName("ReplaceInput")
        self._replace_input.setPlaceholderText("Replace")
        self._replace_input.setMinimumWidth(220)
        self._replace_input.returnPressed.connect(self._emit_replace_one)
        replace_row.addWidget(self._replace_input, 1)

        self._replace_btn = QPushButton("Replace", self._replace_container)
        self._replace_btn.setObjectName("ReplaceActionButton")
        self._replace_btn.setToolTip("Replace current match (Enter)")
        self._replace_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._replace_btn.clicked.connect(self._emit_replace_one)
        replace_row.addWidget(self._replace_btn)

        self._replace_all_btn = QPushButton("Replace All", self._replace_container)
        self._replace_all_btn.setObjectName("ReplaceActionButton")
        self._replace_all_btn.setToolTip("Replace all matches")
        self._replace_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._replace_all_btn.clicked.connect(self._emit_replace_all)
        replace_row.addWidget(self._replace_all_btn)

        self._replace_container.hide()
        rows.addWidget(self._replace_container)

        self.hide()

    def _make_option_button(self, text: str, tooltip: str) -> QToolButton:
        btn = QToolButton(self)
        btn.setObjectName("FindOptionButton")
        btn.setText(text)
        btn.setToolTip(tooltip)
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.toggled.connect(self._emit_search_changed)
        return btn

    def _make_action_button(self, text: str, tooltip: str) -> QToolButton:
        btn = QToolButton(self)
        btn.setObjectName("FindActionButton")
        btn.setText(text)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def current_options(self) -> SearchOptions:
        return SearchOptions(
            query=self._find_input.text(),
            case_sensitive=self._case_btn.isChecked(),
            whole_word=self._word_btn.isChecked(),
            use_regex=self._regex_btn.isChecked(),
        )

    def replacement_text(self) -> str:
        return self._replace_input.text()

    def open_find(self, initial_query: str = "", show_replace: bool = False) -> None:
        self._set_replace_visible(show_replace)
        self.show()
        if initial_query:
            self._find_input.setText(initial_query)
        self._find_input.setFocus()
        self._find_input.selectAll()
        self._emit_search_changed()

    def close_bar(self) -> None:
        if self.isVisible():
            self.hide()
            self.closed.emit()

    def set_match_status(self, current_1based: int, total: int, error: str = "") -> None:
        if error:
            self._count_label.setText("Invalid regex")
            self._find_input.setProperty("invalid", True)
        else:
            self._find_input.setProperty("invalid", False)
            if not self._find_input.text():
                self._count_label.setText("")
            elif total == 0:
                self._count_label.setText("No results")
            else:
                self._count_label.setText(f"{current_1based} of {total}")
        self._find_input.style().unpolish(self._find_input)
        self._find_input.style().polish(self._find_input)

    def _set_replace_visible(self, visible: bool) -> None:
        self._replace_expanded = visible
        self._replace_container.setVisible(visible)
        self._toggle_replace_btn.setText("⌄" if visible else "›")

    def _toggle_replace_row(self) -> None:
        self._set_replace_visible(not self._replace_expanded)
        if self._replace_expanded:
            self._replace_input.setFocus()
            self._replace_input.selectAll()

    def _emit_search_changed(self) -> None:
        self.search_changed.emit(self.current_options())

    def _emit_replace_one(self) -> None:
        self.replace_one_requested.emit(self._replace_input.text())

    def _emit_replace_all(self) -> None:
        self.replace_all_requested.emit(self._replace_input.text())

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        if obj is self._find_input and isinstance(event, QKeyEvent):
            if event.type() == event.Type.KeyPress:
                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        self.find_prev_requested.emit()
                    else:
                        self.find_next_requested.emit()
                    return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_bar()
            return
        super().keyPressEvent(event)

"""Sublime-style tabbed editor container."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMenu,
    QSizePolicy,
    QTabBar,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from prumo.core.document import Document
from prumo.core.repo_colors import RepoColorResolver
from prumo.theme import DARK_PALETTE, ThemePalette
from prumo.ui.code_editor import CodeEditor
from prumo.ui.file_icons import create_outline_icon


class RepoTabBar(QTabBar):
    """Tab bar that paints a color indicator for tabs belonging to a repository."""

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        current = self.currentIndex()
        for index in range(self.count()):
            raw_color = self.tabData(index)
            if not raw_color:
                continue
            color = QColor(str(raw_color))
            if not color.isValid():
                continue
            rect = self.tabRect(index)
            if not rect.intersects(event.rect()):
                continue
            color.setAlpha(255 if index == current else 150)
            painter.fillRect(
                rect.left() + 7,
                rect.bottom() - 2,
                max(0, rect.width() - 14),
                3,
                color,
            )
        painter.end()


class EditorTabsWidget(QTabWidget):
    """Manages multiple CodeEditor tabs with Sublime-style tab bar and '+' button."""

    active_editor_changed = Signal(object)  # CodeEditor | None
    cursor_info_changed = Signal(int, int)
    close_tab_requested = Signal(int)
    close_tabs_requested = Signal(list)
    new_tab_requested = Signal()
    font_size_changed = Signal(int)

    def __init__(
        self,
        palette: ThemePalette = DARK_PALETTE,
        bracket_colorization: bool = True,
        font_size: Optional[int] = None,
        repo_colors_enabled: bool = True,
        repo_color_resolver: Optional[RepoColorResolver] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("EditorTabs")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._palette = palette
        self._bracket_colorization = bracket_colorization
        self._font_size = font_size if font_size is not None else self._palette.editor_font_size
        self._bracket_seed_hue = random.random()
        self._repo_colors_enabled = repo_colors_enabled
        self._repo_color_resolver = (
            repo_color_resolver
            if repo_color_resolver is not None
            else RepoColorResolver()
        )

        tab_bar = RepoTabBar(self)
        tab_bar.setObjectName("EditorTabBar")
        tab_bar.setExpanding(False)
        tab_bar.setMovable(True)
        tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        tab_bar.setUsesScrollButtons(True)
        tab_bar.setIconSize(QSize(15, 15))
        tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(self._show_tab_context_menu)
        self.setTabBar(tab_bar)
        self._style_scroll_buttons()

        self.setDocumentMode(True)

        # '+' button on the right side of the tab bar, pinned flush to the bottom edge
        corner = QWidget(self)
        corner.setObjectName("TabCornerContainer")
        corner.setStyleSheet("QWidget#TabCornerContainer { background: transparent; }")
        corner_layout = QVBoxLayout(corner)
        corner_layout.setContentsMargins(2, 0, 6, 0)
        corner_layout.setSpacing(0)
        corner_layout.addStretch(1)

        self._new_tab_btn = QToolButton(corner)
        self._new_tab_btn.setObjectName("NewTabButton")
        self._new_tab_btn.setText("+")
        self._new_tab_btn.setToolTip("New File (Ctrl+N)")
        self._new_tab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_tab_btn.setFixedHeight(28)
        self._new_tab_btn.clicked.connect(self.new_tab_requested.emit)
        corner_layout.addWidget(self._new_tab_btn)
        self.setCornerWidget(corner, Qt.Corner.TopRightCorner)

        self.currentChanged.connect(self._on_current_tab_changed)

    def current_editor(self) -> Optional[CodeEditor]:
        widget = self.currentWidget()
        return widget if isinstance(widget, CodeEditor) else None

    def editor_at(self, index: int) -> Optional[CodeEditor]:
        widget = self.widget(index)
        return widget if isinstance(widget, CodeEditor) else None

    def find_tab_by_path(self, path: Path) -> int:
        resolved = path.resolve()
        for i in range(self.count()):
            editor = self.editor_at(i)
            if editor and editor.doc_meta.path and editor.doc_meta.path.resolve() == resolved:
                return i
        return -1

    def add_editor_tab(
        self,
        path: Optional[Path] = None,
        content: str = "",
        document_meta: Optional[Document] = None,
    ) -> CodeEditor:
        meta = document_meta or Document(path=path)
        if path is not None:
            meta.path = path
        editor = CodeEditor(
            meta,
            palette=self._palette,
            bracket_colorization=self._bracket_colorization,
            bracket_seed_hue=self._bracket_seed_hue,
            font_size=self._font_size,
            parent=self,
        )
        if content or path is not None:
            editor.load_content(content, path=meta.path)
        editor.update_indentation_settings()

        index = self.addTab(editor, editor.doc_meta.title)
        if path is not None:
            self.setTabToolTip(index, str(path))

        self._attach_close_button(index, editor)

        editor.cursor_info_changed.connect(
            lambda line, col, ed=editor: self._relay_cursor_info(ed, line, col)
        )
        editor.document_state_changed.connect(
            lambda ed=editor: self._sync_tab_metadata(ed)
        )
        editor.font_size_delta_requested.connect(self.adjust_font_size)

        self.setCurrentIndex(index)
        self._apply_repo_color(index, editor)
        self._refresh_tab_icons()
        editor.setFocus()
        return editor

    def force_close_tab(self, index: int) -> None:
        if 0 <= index < self.count():
            widget = self.widget(index)
            self.removeTab(index)
            if widget is not None:
                widget.deleteLater()

    def update_paths_after_move(self, old_path: Path, new_path: Path) -> None:
        old_resolved = old_path.resolve()
        new_resolved = new_path.resolve()
        for i in range(self.count()):
            editor = self.editor_at(i)
            if editor is None or editor.doc_meta.path is None:
                continue
            tab_path = editor.doc_meta.path.resolve()
            if tab_path == old_resolved:
                editor.set_file_path(new_resolved)
            elif old_resolved in tab_path.parents:
                rel = tab_path.relative_to(old_resolved)
                editor.set_file_path(new_resolved / rel)

    def close_tabs_for_deleted_path(self, deleted_path: Path) -> None:
        deleted_resolved = deleted_path.resolve()
        for i in range(self.count() - 1, -1, -1):
            editor = self.editor_at(i)
            if editor is None or editor.doc_meta.path is None:
                continue
            tab_path = editor.doc_meta.path.resolve()
            if tab_path == deleted_resolved or deleted_resolved in tab_path.parents:
                self.force_close_tab(i)

    def _attach_close_button(self, index: int, editor: CodeEditor) -> None:
        wrapper = QWidget(self.tabBar())
        wrapper.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(wrapper)
        layout.setContentsMargins(0, 4, 6, 0)
        layout.setSpacing(0)

        close_btn = QToolButton(wrapper)
        close_btn.setObjectName("TabCloseButton")
        close_btn.setText("×")
        close_btn.setFixedSize(20, 20)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setToolTip("Close Tab (Ctrl+W)")
        close_btn.clicked.connect(lambda _checked=False, ed=editor: self._request_close_for(ed))
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, wrapper)

    def _request_close_for(self, editor: CodeEditor) -> None:
        index = self.indexOf(editor)
        if index != -1:
            self.close_tab_requested.emit(index)

    def _show_tab_context_menu(self, pos: QPoint) -> None:
        index = self.tabBar().tabAt(pos)
        if index == -1:
            return
        menu = self._build_tab_context_menu(index)
        menu.exec(self.tabBar().mapToGlobal(pos))

    def _build_tab_context_menu(self, index: int) -> QMenu:
        menu = QMenu(self)

        close_action = QAction("Close", menu)
        close_action.triggered.connect(
            lambda _checked=False, idx=index: self.close_tab_requested.emit(idx)
        )
        menu.addAction(close_action)

        menu.addSeparator()

        close_others_action = QAction("Close Others", menu)
        close_others_action.setEnabled(self.count() > 1)
        close_others_action.triggered.connect(
            lambda _checked=False, idx=index: self.close_tabs_requested.emit(
                [i for i in range(self.count()) if i != idx]
            )
        )
        menu.addAction(close_others_action)

        close_right_action = QAction("Close to the Right", menu)
        close_right_action.setEnabled(index < self.count() - 1)
        close_right_action.triggered.connect(
            lambda _checked=False, idx=index: self.close_tabs_requested.emit(
                list(range(idx + 1, self.count()))
            )
        )
        menu.addAction(close_right_action)

        close_left_action = QAction("Close to the Left", menu)
        close_left_action.setEnabled(index > 0)
        close_left_action.triggered.connect(
            lambda _checked=False, idx=index: self.close_tabs_requested.emit(
                list(range(0, idx))
            )
        )
        menu.addAction(close_left_action)

        return menu

    def _style_scroll_buttons(self) -> None:
        """Tag QTabBar's built-in left/right scroll buttons for segmented tab QSS styling."""
        scroll_btns = [
            btn
            for btn in self.tabBar().findChildren(QToolButton)
            if btn.objectName() != "TabCloseButton"
        ]
        for idx, btn in enumerate(scroll_btns[:2]):
            if btn.arrowType() == Qt.ArrowType.LeftArrow or (
                btn.arrowType() == Qt.ArrowType.NoArrow and idx == 0
            ):
                btn.setObjectName("TabScrollLeftButton")
            else:
                btn.setObjectName("TabScrollRightButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        for i in range(self.count()):
            editor = self.editor_at(i)
            if editor is not None:
                editor.apply_palette(palette)
        self._style_scroll_buttons()
        self._refresh_tab_icons()

    def set_bracket_colorization(self, enabled: bool) -> None:
        self._bracket_colorization = enabled
        for i in range(self.count()):
            editor = self.editor_at(i)
            if editor is not None:
                editor.set_bracket_colorization(enabled)

    def set_repo_colors_enabled(self, enabled: bool) -> None:
        if self._repo_colors_enabled == enabled:
            return
        self._repo_colors_enabled = enabled
        self.refresh_repo_colors()

    def refresh_repo_colors(self) -> None:
        """Recompute the repository color indicator for every open tab."""
        for i in range(self.count()):
            editor = self.editor_at(i)
            if editor is not None:
                self._apply_repo_color(i, editor)
        self._refresh_tab_icons()
        self.tabBar().update()

    def _apply_repo_color(self, index: int, editor: CodeEditor) -> None:
        path = editor.doc_meta.path
        color = ""
        if self._repo_colors_enabled and path is not None:
            color = self._repo_color_resolver.color_for(path) or ""
        self.tabBar().setTabData(index, color)

        tooltip = str(path) if path is not None else ""
        if color and path is not None:
            repository = self._repo_color_resolver.repo_for(path)
            if repository is not None:
                tooltip = f"{tooltip}\nRepository: {repository.name}"
        self.setTabToolTip(index, tooltip)

    def adjust_font_size(self, delta: int) -> None:
        self.set_font_size(self._font_size + delta)

    def set_font_size(self, size: int) -> None:
        clamped = max(7, min(36, size))
        if clamped == self._font_size:
            return
        self._font_size = clamped
        for i in range(self.count()):
            editor = self.editor_at(i)
            if editor is not None:
                editor.set_font_size(clamped)
        self.font_size_changed.emit(clamped)

    def _refresh_tab_icons(self) -> None:
        current = self.currentIndex()
        for i in range(self.count()):
            editor = self.editor_at(i)
            is_code = editor is not None and editor.doc_meta.language != "Plain Text"
            kind = "code" if is_code else "file"
            repo_color = self.tabBar().tabData(i)
            color = (
                str(repo_color)
                if repo_color
                else (
                    self._palette.tab_active_text
                    if i == current
                    else self._palette.tab_inactive_text
                )
            )
            self.setTabIcon(i, create_outline_icon(kind, color, 15))

    def _sync_tab_metadata(self, editor: CodeEditor) -> None:
        index = self.indexOf(editor)
        if index == -1:
            return
        self.setTabText(index, editor.doc_meta.title)
        self._apply_repo_color(index, editor)
        self._refresh_tab_icons()
        if editor is self.current_editor():
            self.active_editor_changed.emit(editor)

    def _relay_cursor_info(self, editor: CodeEditor, line: int, col: int) -> None:
        if editor is self.current_editor():
            self.cursor_info_changed.emit(line, col)

    def _on_current_tab_changed(self, _index: int) -> None:
        self._refresh_tab_icons()
        editor = self.current_editor()
        self.active_editor_changed.emit(editor)
        if editor is not None:
            line, col = editor.cursor_line_column()
            self.cursor_info_changed.emit(line, col)

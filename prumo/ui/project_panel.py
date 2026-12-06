"""Right-side 'PROJECT' panel with context menu, drag-and-drop move, search, and 1s auto-refresh."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (
    QDir,
    QFileInfo,
    QModelIndex,
    QPoint,
    QRect,
    QSize,
    QSortFilterProxyModel,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileSystemModel,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from prumo.core.git_service import GitStatusMap, query_git_status
from prumo.theme import DARK_PALETTE, ThemePalette
from prumo.ui.file_icons import (
    BadgeFileIconProvider,
    create_badge_icon,
    create_chevron_pixmap,
    create_outline_icon,
    create_search_icon,
)

MAX_SEARCH_RESULTS = 200
SKIP_SEARCH_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


GIT_COLORS_DARK: dict[str, str] = {
    "ignored": "#6b727c",
    "modified": "#e5a454",
    "added": "#73c991",
}
GIT_COLORS_LIGHT: dict[str, str] = {
    "ignored": "#9aa0a8",
    "modified": "#b86b11",
    "added": "#2b823f",
}


def git_status_color(status: Optional[str], theme_type: str) -> Optional[QColor]:
    if status is None:
        return None
    table = GIT_COLORS_LIGHT if theme_type.lower() == "light" else GIT_COLORS_DARK
    hex_val = table.get(status)
    return QColor(hex_val) if hex_val else None


class FolderFirstSortProxyModel(QSortFilterProxyModel):
    """Sorts folders before files, hides '.git', and tints items by Git status."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._git_status: Optional[GitStatusMap] = None
        self._git_colors_enabled: bool = True
        self._theme_type: str = "dark"

    def set_git_status(self, status_map: Optional[GitStatusMap]) -> None:
        self._git_status = status_map
        self._emit_all_changed()

    def set_git_colors_enabled(self, enabled: bool) -> None:
        if self._git_colors_enabled != enabled:
            self._git_colors_enabled = enabled
            self._emit_all_changed()

    def set_theme_type(self, theme_type: str) -> None:
        if self._theme_type != theme_type:
            self._theme_type = theme_type
            self._emit_all_changed()

    def _emit_all_changed(self) -> None:
        self.layoutChanged.emit()

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):  # type: ignore[override]
        if (
            role == Qt.ItemDataRole.ForegroundRole
            and self._git_colors_enabled
            and self._git_status is not None
            and index.isValid()
        ):
            model = self.sourceModel()
            if isinstance(model, QFileSystemModel):
                src = self.mapToSource(index)
                raw = model.filePath(src)
                if raw:
                    status = self._git_status.status_for(Path(raw))
                    color = git_status_color(status, self._theme_type)
                    if color is not None:
                        return QBrush(color)
        return super().data(index, role)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if isinstance(model, QFileSystemModel):
            idx = model.index(source_row, 0, source_parent)
            if idx.isValid() and model.fileName(idx) == ".git" and model.isDir(idx):
                return False
        return super().filterAcceptsRow(source_row, source_parent)

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        model = self.sourceModel()
        if isinstance(model, QFileSystemModel):
            left_is_dir = model.isDir(left)
            right_is_dir = model.isDir(right)
            if left_is_dir != right_is_dir:
                return left_is_dir
            return model.fileName(left).lower() < model.fileName(right).lower()
        return super().lessThan(left, right)


class HierarchyTreeView(QTreeView):
    """Tree view with minimal chevrons, full-width selection, and safe drag-and-drop move."""

    item_move_requested = Signal(Path, Path)     # source_path, target_dir
    root_drop_highlight_changed = Signal(bool)   # True when drop targets project root

    def __init__(
        self,
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._root_dir: Optional[Path] = None
        self._drag_source: Optional[Path] = None
        self._drop_target_index: QModelIndex = QModelIndex()
        self._drop_on_root: bool = False

        self.setObjectName("ProjectTree")
        self.setHeaderHidden(True)
        self.setAnimated(True)
        self.setIndentation(18)
        self.setIconSize(QSize(22, 22))
        self.setUniformRowHeights(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        # Safe internal drag-and-drop for moving files & folders
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        self._chevron_right = create_chevron_pixmap("right", self._palette.text_muted, 12)
        self._chevron_down = create_chevron_pixmap("down", self._palette.text_muted, 12)

    def set_root_dir(self, root_dir: Optional[Path]) -> None:
        self._root_dir = root_dir

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._chevron_right = create_chevron_pixmap("right", self._palette.text_muted, 12)
        self._chevron_down = create_chevron_pixmap("down", self._palette.text_muted, 12)
        self.viewport().update()

    def _path_for_proxy_index(self, proxy_index: QModelIndex) -> Optional[Path]:
        if not proxy_index.isValid():
            return None
        proxy = self.model()
        if not isinstance(proxy, QSortFilterProxyModel):
            return None
        fs_model = proxy.sourceModel()
        if not isinstance(fs_model, QFileSystemModel):
            return None
        source_index = proxy.mapToSource(proxy_index)
        raw = fs_model.filePath(source_index)
        return Path(raw) if raw else None

    def _clear_drop_highlight(self) -> None:
        had_highlight = self._drop_target_index.isValid() or self._drop_on_root
        self._drop_target_index = QModelIndex()
        if self._drop_on_root:
            self._drop_on_root = False
            self.root_drop_highlight_changed.emit(False)
        if had_highlight:
            self.viewport().update()

    def _resolve_drop_target(self, pos: QPoint) -> tuple[Optional[Path], QModelIndex, bool]:
        """Return (target_dir, highlight_proxy_index, highlight_root)."""
        if self._root_dir is None:
            return None, QModelIndex(), False

        hovered = self.indexAt(pos)
        hovered_path = self._path_for_proxy_index(hovered)
        if hovered_path is None:
            return self._root_dir, QModelIndex(), True

        if hovered_path.is_dir():
            return hovered_path, hovered, False

        parent_idx = hovered.parent()
        if parent_idx.isValid() and parent_idx != self.rootIndex():
            return hovered_path.parent, parent_idx, False

        return self._root_dir, QModelIndex(), True

    def _is_valid_drop(self, source: Path, target_dir: Path) -> bool:
        src = source.resolve()
        dst = target_dir.resolve()
        if src.parent == dst:
            return False
        if src.is_dir() and (dst == src or src in dst.parents):
            return False
        return True

    def startDrag(self, supportedActions) -> None:  # type: ignore[override]
        self._drag_source = self._path_for_proxy_index(self.currentIndex())
        if self._drag_source is None:
            return
        super().startDrag(supportedActions)
        self._clear_drop_highlight()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._drag_source is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if self._drag_source is None or self._root_dir is None:
            self._clear_drop_highlight()
            event.ignore()
            return

        target_dir, highlight_idx, on_root = self._resolve_drop_target(
            event.position().toPoint()
        )
        if target_dir is None or not self._is_valid_drop(self._drag_source, target_dir):
            self._clear_drop_highlight()
            event.ignore()
            return

        changed = (highlight_idx != self._drop_target_index) or (on_root != self._drop_on_root)
        self._drop_target_index = highlight_idx
        if on_root != self._drop_on_root:
            self._drop_on_root = on_root
            self.root_drop_highlight_changed.emit(on_root)
        if changed:
            self.viewport().update()

        event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._clear_drop_highlight()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        source = self._drag_source
        self._drag_source = None
        self._clear_drop_highlight()

        if source is None or self._root_dir is None:
            event.ignore()
            return

        target_dir, _highlight_idx, _on_root = self._resolve_drop_target(
            event.position().toPoint()
        )
        if target_dir is None or not self._is_valid_drop(source, target_dir):
            event.ignore()
            return

        event.acceptProposedAction()
        self.item_move_requested.emit(source, target_dir)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if not self._drop_target_index.isValid() and not self._drop_on_root:
            return

        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = QColor(self._palette.accent)
        fill = QColor(accent)
        fill.setAlpha(45)
        border = QColor(accent)
        border.setAlpha(220)
        pen = QPen(border, 1.5)
        painter.setPen(pen)

        if self._drop_target_index.isValid():
            row_rect = self.visualRect(self._drop_target_index)
            if row_rect.isValid():
                highlight_rect = QRect(
                    2,
                    row_rect.top() + 1,
                    self.viewport().width() - 4,
                    row_rect.height() - 2,
                )
                painter.setBrush(fill)
                painter.drawRoundedRect(highlight_rect, 4, 4)
        elif self._drop_on_root:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            border_rect = QRect(
                2,
                2,
                self.viewport().width() - 4,
                self.viewport().height() - 4,
            )
            painter.drawRoundedRect(border_rect, 4, 4)

        painter.end()

    def drawBranches(self, painter: QPainter, rect: QRect, index: QModelIndex) -> None:
        sel_model = self.selectionModel()
        is_selected = sel_model is not None and sel_model.isSelected(index)
        bg = (
            QColor(self._palette.sidebar_selected)
            if is_selected
            else QColor(self._palette.sidebar_bg)
        )
        painter.fillRect(rect, bg)

        model = self.model()
        if model is None or not model.hasChildren(index):
            return

        pixmap = self._chevron_down if self.isExpanded(index) else self._chevron_right
        x = rect.right() - pixmap.width() - 3
        y = rect.center().y() - pixmap.height() // 2
        painter.drawPixmap(x, y, pixmap)


class ProjectPanel(QWidget):
    """Right-side project hierarchy panel with search, context menu, drag-and-drop, and 1s refresh."""

    file_activated = Signal(Path)
    new_file_in_dir_requested = Signal(Path)
    new_folder_in_dir_requested = Signal(Path)
    rename_requested = Signal(Path)
    move_requested = Signal(Path, Path)        # source_path, target_dir
    move_dialog_requested = Signal(Path)       # source_path (opens folder picker)
    delete_requested = Signal(Path)

    def __init__(
        self,
        palette: ThemePalette = DARK_PALETTE,
        git_status_colors: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._git_colors_enabled = git_status_colors
        self._git_status: Optional[GitStatusMap] = None
        self._git_tick_counter = 0
        self.setObjectName("ProjectPanel")
        self.setMinimumWidth(220)
        self._root_path: Optional[Path] = None
        self._tree_expanded = True
        self._dir_mtimes: dict[Path, int] = {}
        self._last_search_paths: list[str] = []

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(120)
        self._search_timer.timeout.connect(self._execute_search)

        # Lightweight 1s auto-refresh timer while the panel is visible
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(1000)
        self._refresh_timer.timeout.connect(self._auto_refresh_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top tab strip with active "Project" tab
        tab_strip = QWidget(self)
        tab_strip.setObjectName("ProjectTabStrip")
        tab_strip_layout = QHBoxLayout(tab_strip)
        tab_strip_layout.setContentsMargins(0, 4, 0, 0)
        tab_strip_layout.setSpacing(0)

        self._header = QPushButton(" Project", tab_strip)
        self._header.setObjectName("ProjectPanelTab")
        self._header.setFlat(True)
        self._header.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._header.setIcon(create_outline_icon("folder", self._palette.tab_active_text, 15))
        self._header.setIconSize(QSize(15, 15))
        tab_strip_layout.addWidget(self._header)
        tab_strip_layout.addStretch(1)
        layout.addWidget(tab_strip)

        # Search bar + '+' toolbar row
        toolbar = QWidget(self)
        toolbar.setObjectName("ProjectToolbar")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(10, 6, 8, 8)
        toolbar_layout.setSpacing(6)

        self._search_input = QLineEdit(toolbar)
        self._search_input.setObjectName("ProjectSearchInput")
        self._search_input.setPlaceholderText("Search files...")
        self._search_input.setClearButtonEnabled(True)
        self._search_action = self._search_input.addAction(
            create_search_icon(self._palette.text_muted),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self._search_input.textChanged.connect(self._on_search_changed)
        toolbar_layout.addWidget(self._search_input, 1)

        self._add_btn = QToolButton(toolbar)
        self._add_btn.setObjectName("ProjectAddButton")
        self._add_btn.setText("+")
        self._add_btn.setToolTip("New File or Folder")
        self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        add_menu = QMenu(self._add_btn)
        new_file_act = QAction("New File...", add_menu)
        new_file_act.triggered.connect(self._emit_new_file)
        add_menu.addAction(new_file_act)

        new_folder_act = QAction("New Folder...", add_menu)
        new_folder_act.triggered.connect(self._emit_new_folder)
        add_menu.addAction(new_folder_act)

        self._add_btn.setMenu(add_menu)
        toolbar_layout.addWidget(self._add_btn)
        layout.addWidget(toolbar)

        # Root project row
        self._root_button = QPushButton(self)
        self._root_button.setObjectName("ProjectRootRow")
        self._root_button.setFlat(True)
        self._root_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._root_button.setIcon(create_badge_icon("project", 22))
        self._root_button.setIconSize(QSize(22, 22))
        self._root_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._root_button.customContextMenuRequested.connect(self._show_root_context_menu)
        self._root_button.clicked.connect(self._toggle_root_tree)
        self._root_button.hide()
        layout.addWidget(self._root_button)

        # Empty state
        self._empty_label = QLabel(
            "No folder opened.\nUse File → Open Folder...", self
        )
        self._empty_label.setObjectName("ProjectEmptyState")
        self._empty_label.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self._empty_label.setWordWrap(True)
        layout.addWidget(self._empty_label, 1)

        # File system model + folder-first sort proxy
        self._icon_provider = BadgeFileIconProvider()
        self._fs_model = QFileSystemModel(self)
        self._fs_model.setIconProvider(self._icon_provider)
        self._fs_model.setFilter(
            QDir.Filter.AllDirs
            | QDir.Filter.Files
            | QDir.Filter.Hidden
            | QDir.Filter.NoDotAndDotDot
        )

        self._proxy_model = FolderFirstSortProxyModel(self)
        self._proxy_model.setSourceModel(self._fs_model)
        self._proxy_model.set_git_colors_enabled(self._git_colors_enabled)
        self._proxy_model.set_theme_type(self._palette.theme_type)

        self._tree = HierarchyTreeView(palette=self._palette, parent=self)
        self._tree.setModel(self._proxy_model)
        self._tree.setSortingEnabled(True)
        self._tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        for col in (1, 2, 3):
            self._tree.hideColumn(col)

        self._tree.clicked.connect(self._on_item_clicked)
        self._tree.customContextMenuRequested.connect(self._show_tree_context_menu)
        self._tree.item_move_requested.connect(self.move_requested.emit)
        self._tree.root_drop_highlight_changed.connect(self._set_root_drop_highlight)
        self._tree.hide()
        layout.addWidget(self._tree, 1)

        # Dedicated crash-safe search results list (shown while searching)
        self._search_results = QListWidget(self)
        self._search_results.setObjectName("ProjectSearchResults")
        self._search_results.setIconSize(QSize(22, 22))
        self._search_results.setUniformItemSizes(True)
        self._search_results.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._search_results.customContextMenuRequested.connect(
            self._show_search_context_menu
        )
        self._search_results.itemClicked.connect(self._on_search_result_clicked)
        self._search_results.hide()
        layout.addWidget(self._search_results, 1)

        # Keeps top controls anchored when the project tree is collapsed
        self._collapsed_filler = QWidget(self)
        self._collapsed_filler.setStyleSheet("background: transparent;")
        self._collapsed_filler.hide()
        layout.addWidget(self._collapsed_filler, 1)

    @property
    def root_path(self) -> Optional[Path]:
        return self._root_path

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._header.setIcon(create_outline_icon("folder", palette.tab_active_text, 15))
        self._search_action.setIcon(create_search_icon(palette.text_muted))
        self._proxy_model.set_theme_type(palette.theme_type)
        self._tree.apply_palette(palette)
        if self._search_results.isVisible():
            self._execute_search(force=True)

    def set_git_status_colors(self, enabled: bool) -> None:
        self._git_colors_enabled = enabled
        self._proxy_model.set_git_colors_enabled(enabled)
        if enabled:
            self.refresh_git_status()
        else:
            self._tree.viewport().update()
        if self._search_results.isVisible():
            self._execute_search(force=True)

    def refresh_git_status(self) -> None:
        if self._root_path is None or not self._git_colors_enabled:
            return
        new_status = query_git_status(self._root_path)
        if new_status != self._git_status:
            self._git_status = new_status
            self._proxy_model.set_git_status(new_status)
            self._tree.viewport().update()
            if self._search_results.isVisible():
                self._execute_search(force=True)

    def set_project_folder(self, folder: Path) -> None:
        resolved = folder.resolve()
        self._root_path = resolved
        self._dir_mtimes.clear()
        self._last_search_paths.clear()

        self._search_timer.stop()
        self._search_input.blockSignals(True)
        self._search_input.clear()
        self._search_input.blockSignals(False)
        self._search_results.clear()
        self._search_results.hide()

        source_root = self._fs_model.setRootPath(str(resolved))
        proxy_root = self._proxy_model.mapFromSource(source_root)
        self._tree.set_root_dir(resolved)
        self._tree.setRootIndex(proxy_root)

        self._tree_expanded = True
        self._root_button.setText(f"  {resolved.name}")
        self._empty_label.hide()
        self._collapsed_filler.hide()
        self._root_button.show()
        self._tree.show()

        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

        self._git_status = None
        self.refresh_git_status()

    def refresh_now(self) -> None:
        """Manually refresh the current project view without collapsing expanded folders."""
        if self._root_path is None:
            return
        self.refresh_git_status()
        if self._search_input.text().strip():
            self._execute_search(force=True)
            return
        source_root = self._fs_model.index(str(self._root_path))
        if source_root.isValid():
            self._fs_model.fetchMore(source_root)
        self._proxy_model.sort(0, Qt.SortOrder.AscendingOrder)

    # --- 1-Second Auto-Refresh ---

    def _auto_refresh_tick(self) -> None:
        if self._root_path is None or not self.isVisible():
            return
        if not self._root_path.is_dir():
            return

        if self._search_input.text().strip():
            self._execute_search(force=False)
            return

        if not self._tree_expanded:
            return

        # Check mtime of root and expanded directories only (very fast, zero flicker)
        dirs_to_check = [self._root_path]
        self._collect_expanded_dirs(self._tree.rootIndex(), dirs_to_check)

        changed = False
        for directory in dirs_to_check:
            try:
                mtime = directory.stat().st_mtime_ns
            except OSError:
                continue
            prev = self._dir_mtimes.get(directory)
            if prev is None:
                self._dir_mtimes[directory] = mtime
            elif mtime != prev:
                self._dir_mtimes[directory] = mtime
                src_idx = self._fs_model.index(str(directory))
                if src_idx.isValid():
                    self._fs_model.fetchMore(src_idx)
                changed = True

        if changed:
            self._proxy_model.sort(0, Qt.SortOrder.AscendingOrder)

        # Refresh Git status every ~2s (or immediately when filesystem changed)
        self._git_tick_counter += 1
        if changed or self._git_tick_counter >= 2:
            self._git_tick_counter = 0
            self.refresh_git_status()

    def _collect_expanded_dirs(self, parent_proxy: QModelIndex, out: list[Path]) -> None:
        rows = self._proxy_model.rowCount(parent_proxy)
        for row in range(rows):
            idx = self._proxy_model.index(row, 0, parent_proxy)
            if not idx.isValid() or not self._tree.isExpanded(idx):
                continue
            src = self._proxy_model.mapToSource(idx)
            if self._fs_model.isDir(src):
                p = Path(self._fs_model.filePath(src))
                out.append(p)
                self._collect_expanded_dirs(idx, out)

    # --- Context Menus ---

    def _show_root_context_menu(self, pos: QPoint) -> None:
        if self._root_path is None:
            return
        menu = QMenu(self)
        self._add_create_actions(menu, self._root_path)
        menu.addSeparator()
        refresh_act = QAction("Refresh", menu)
        refresh_act.triggered.connect(self.refresh_now)
        menu.addAction(refresh_act)
        menu.exec(self._root_button.mapToGlobal(pos))

    def _show_tree_context_menu(self, pos: QPoint) -> None:
        if self._root_path is None:
            return
        proxy_idx = self._tree.indexAt(pos)
        menu = QMenu(self)

        if not proxy_idx.isValid():
            self._add_create_actions(menu, self._root_path)
            menu.addSeparator()
            refresh_act = QAction("Refresh", menu)
            refresh_act.triggered.connect(self.refresh_now)
            menu.addAction(refresh_act)
            menu.exec(self._tree.viewport().mapToGlobal(pos))
            return

        self._tree.setCurrentIndex(proxy_idx)
        source_idx = self._proxy_model.mapToSource(proxy_idx)
        target_path = Path(self._fs_model.filePath(source_idx))
        self._populate_item_context_menu(menu, target_path)
        menu.exec(self._tree.viewport().mapToGlobal(pos))

    def _show_search_context_menu(self, pos: QPoint) -> None:
        if self._root_path is None:
            return
        item = self._search_results.itemAt(pos)
        if item is None:
            return
        raw_path = item.data(Qt.ItemDataRole.UserRole)
        if not raw_path:
            return
        target_path = Path(raw_path)
        menu = QMenu(self)
        self._populate_item_context_menu(menu, target_path)
        menu.exec(self._search_results.viewport().mapToGlobal(pos))

    def _populate_item_context_menu(self, menu: QMenu, target_path: Path) -> None:
        is_dir = target_path.is_dir()
        create_dir = target_path if is_dir else target_path.parent

        if not is_dir:
            open_act = QAction("Open", menu)
            open_act.triggered.connect(lambda: self.file_activated.emit(target_path))
            menu.addAction(open_act)
            menu.addSeparator()

        self._add_create_actions(menu, create_dir)
        menu.addSeparator()

        rename_act = QAction("Rename...", menu)
        rename_act.triggered.connect(lambda: self.rename_requested.emit(target_path))
        menu.addAction(rename_act)

        move_act = QAction("Move To...", menu)
        move_act.triggered.connect(lambda: self.move_dialog_requested.emit(target_path))
        menu.addAction(move_act)

        delete_act = QAction("Delete", menu)
        delete_act.triggered.connect(lambda: self.delete_requested.emit(target_path))
        menu.addAction(delete_act)

    def _add_create_actions(self, menu: QMenu, target_dir: Path) -> None:
        new_file_act = QAction("New File...", menu)
        new_file_act.triggered.connect(
            lambda: self.new_file_in_dir_requested.emit(target_dir)
        )
        menu.addAction(new_file_act)

        new_folder_act = QAction("New Folder...", menu)
        new_folder_act.triggered.connect(
            lambda: self.new_folder_in_dir_requested.emit(target_dir)
        )
        menu.addAction(new_folder_act)

    # --- Search & Collapse ---

    def _set_root_drop_highlight(self, active: bool) -> None:
        self._root_button.setProperty("dropTarget", active)
        self._root_button.style().unpolish(self._root_button)
        self._root_button.style().polish(self._root_button)

    def _toggle_root_tree(self) -> None:
        if self._search_input.text().strip():
            return
        self._tree_expanded = not self._tree_expanded
        self._tree.setVisible(self._tree_expanded)
        self._collapsed_filler.setVisible(not self._tree_expanded)

    def _on_search_changed(self, text: str) -> None:
        if self._root_path is None:
            return
        if not text.strip():
            self._search_timer.stop()
            self._last_search_paths.clear()
            self._search_results.clear()
            self._search_results.hide()
            self._tree.setVisible(self._tree_expanded)
            self._collapsed_filler.setVisible(not self._tree_expanded)
            return
        self._search_timer.start()

    def _execute_search(self, force: bool = True) -> None:
        if self._root_path is None:
            return
        query = self._search_input.text().strip().lower()
        if not query:
            return

        matches: list[Path] = []
        root_str = str(self._root_path)
        try:
            for dirpath, dirnames, filenames in os.walk(root_str, followlinks=False):
                dirnames[:] = sorted(
                    d for d in dirnames if d not in SKIP_SEARCH_DIRS
                )
                for fname in sorted(filenames, key=str.lower):
                    if query in fname.lower():
                        matches.append(Path(dirpath) / fname)
                        if len(matches) >= MAX_SEARCH_RESULTS:
                            break
                if len(matches) >= MAX_SEARCH_RESULTS:
                    break
        except OSError:
            pass

        match_strs = [str(p) for p in matches]
        if not force and match_strs == self._last_search_paths and self._search_results.isVisible():
            return

        self._last_search_paths = match_strs
        self._tree.hide()
        self._collapsed_filler.hide()
        self._search_results.clear()

        for path in matches:
            try:
                rel = path.relative_to(self._root_path).as_posix()
            except ValueError:
                rel = path.name
            item = QListWidgetItem(
                self._icon_provider.icon(QFileInfo(str(path))),
                rel,
            )
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            if self._git_colors_enabled and self._git_status is not None:
                st = self._git_status.status_for(path)
                col = git_status_color(st, self._palette.theme_type)
                if col is not None:
                    item.setForeground(QBrush(col))
            self._search_results.addItem(item)

        self._search_results.show()

    def _on_search_result_clicked(self, item: QListWidgetItem) -> None:
        raw_path = item.data(Qt.ItemDataRole.UserRole)
        if raw_path:
            file_path = Path(raw_path)
            if file_path.is_file():
                self.file_activated.emit(file_path)

    def _selected_target_dir(self) -> Optional[Path]:
        if self._root_path is None:
            return None
        current = self._tree.currentIndex()
        if current.isValid():
            source_idx = self._proxy_model.mapToSource(current)
            path = Path(self._fs_model.filePath(source_idx))
            return path if path.is_dir() else path.parent
        return self._root_path

    def _emit_new_file(self) -> None:
        target_dir = self._selected_target_dir()
        if target_dir is not None:
            self.new_file_in_dir_requested.emit(target_dir)

    def _emit_new_folder(self) -> None:
        target_dir = self._selected_target_dir()
        if target_dir is not None:
            self.new_folder_in_dir_requested.emit(target_dir)

    def _on_item_clicked(self, proxy_index: QModelIndex) -> None:
        if not proxy_index.isValid():
            return
        source_index = self._proxy_model.mapToSource(proxy_index)
        if self._fs_model.isDir(source_index):
            self._tree.setExpanded(proxy_index, not self._tree.isExpanded(proxy_index))
            return
        file_path = Path(self._fs_model.filePath(source_index))
        if file_path.is_file():
            self.file_activated.emit(file_path)

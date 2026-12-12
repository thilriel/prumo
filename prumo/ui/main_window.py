"""Main application window coordinating decoupled UI components and services."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QFileSystemWatcher, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from prumo.core.document import Document
from prumo.core.file_service import FileService
from prumo.core.project_config import resolve_file_config
from prumo.core.repo_colors import RepoColorResolver
from prumo.core.search_service import (
    InvalidRegexError,
    SearchOptions,
    find_all_matches,
    replace_single_text,
)
from prumo.core.settings import AppSettings
from prumo.theme import ThemePalette, ThemeRegistry, build_stylesheet
from prumo.ui.code_editor import CodeEditor
from prumo.ui.editor_tabs import EditorTabsWidget
from prumo.ui.find_replace_bar import FindReplaceBar
from prumo.ui.menu_bar import EditorMenuBar
from prumo.ui.project_panel import ProjectPanel
from prumo.ui.status_bar import EditorStatusBar


class MainWindow(QMainWindow):
    """Composition root connecting MenuBar, EditorTabs, ProjectPanel, and StatusBar."""

    def __init__(
        self,
        file_service: Optional[FileService] = None,
        theme_registry: Optional[ThemeRegistry] = None,
        palette: Optional[ThemePalette] = None,
        settings: Optional[AppSettings] = None,
    ) -> None:
        super().__init__()
        self._file_service = file_service or FileService()
        self._theme_registry = theme_registry or ThemeRegistry()
        self._settings = settings or AppSettings()
        self._palette = palette or self._theme_registry.default_theme()
        self._repo_color_resolver = RepoColorResolver()

        self.resize(1200, 760)

        # Menu bar
        self._menu_bar = EditorMenuBar(
            theme_names=self._theme_registry.list_names(),
            active_theme=self._palette.name,
            bracket_colorization=self._settings.bracket_pair_colorization,
            remember_last_folder=self._settings.remember_last_folder,
            remember_open_files=self._settings.remember_open_files,
            git_status_colors=self._settings.git_status_colors,
            repo_tab_colors=self._settings.repo_tab_colors,
            parent=self,
        )
        self.setMenuBar(self._menu_bar)

        # Central layout: Editor area (Tabs + Find/Replace) on the LEFT, Project Panel on the RIGHT
        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setHandleWidth(1)
        self._splitter.setChildrenCollapsible(False)

        editor_container = QWidget(self._splitter)
        editor_layout = QVBoxLayout(editor_container)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(0)

        self._tabs = EditorTabsWidget(
            palette=self._palette,
            bracket_colorization=self._settings.bracket_pair_colorization,
            font_size=self._settings.editor_font_size,
            repo_colors_enabled=self._settings.repo_tab_colors,
            repo_color_resolver=self._repo_color_resolver,
            parent=editor_container,
        )
        self._find_bar = FindReplaceBar(parent=editor_container)
        self._search_matches: list[tuple[int, int]] = []
        self._search_index: int = -1

        editor_layout.addWidget(self._tabs, 1)
        editor_layout.addWidget(self._find_bar)

        self._project_panel = ProjectPanel(
            palette=self._palette,
            git_status_colors=self._settings.git_status_colors,
            parent=self._splitter,
        )

        self._splitter.addWidget(editor_container)
        self._splitter.addWidget(self._project_panel)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        self._panel_width_applied = False
        self._apply_saved_panel_width()
        self.setCentralWidget(self._splitter)

        # Bottom status bar
        self._status_bar = EditorStatusBar(self)
        self.setStatusBar(self._status_bar)

        self._connect_signals()

        # Real-time OS file watcher (inotify/ReadDirectoryChanges) + 1s fallback poll
        self._file_watcher = QFileSystemWatcher(self)
        self._file_watcher.fileChanged.connect(self._on_watched_path_changed)
        self._file_watcher.directoryChanged.connect(self._on_watched_path_changed)

        self._file_watch_timer = QTimer(self)
        self._file_watch_timer.setInterval(1000)
        self._file_watch_timer.timeout.connect(self._check_external_file_changes)
        self._file_watch_timer.start()

        # Start with one clean untitled tab (matching Sublime's startup state)
        self.new_file()

    def _connect_signals(self) -> None:
        # Menu actions
        self._menu_bar.new_file_requested.connect(self.new_file)
        self._menu_bar.open_file_requested.connect(self.open_file_dialog)
        self._menu_bar.open_folder_requested.connect(self.open_folder_dialog)
        self._menu_bar.save_file_requested.connect(self.save_current_file)
        self._menu_bar.save_as_requested.connect(self.save_current_file_as)
        self._menu_bar.close_tab_requested.connect(self.close_current_tab)
        self._menu_bar.exit_requested.connect(self.close)
        self._menu_bar.find_requested.connect(lambda: self.open_find_bar(show_replace=False))
        self._menu_bar.replace_requested.connect(lambda: self.open_find_bar(show_replace=True))
        self._menu_bar.find_next_requested.connect(self.find_next_match)
        self._menu_bar.find_prev_requested.connect(self.find_prev_match)
        self._menu_bar.toggle_project_panel_requested.connect(self.toggle_project_panel)
        self._menu_bar.reset_font_size_requested.connect(self.reset_font_size)
        self._menu_bar.fold_current_requested.connect(self.fold_current_block)
        self._menu_bar.unfold_current_requested.connect(self.unfold_current_block)
        self._menu_bar.fold_all_requested.connect(self.fold_all_blocks)
        self._menu_bar.unfold_all_requested.connect(self.unfold_all_blocks)
        self._menu_bar.theme_selected.connect(self.apply_theme)
        self._menu_bar.reload_themes_requested.connect(self.reload_themes)
        self._menu_bar.bracket_colorization_toggled.connect(self.set_bracket_colorization)
        self._menu_bar.remember_last_folder_toggled.connect(self.set_remember_last_folder)
        self._menu_bar.remember_open_files_toggled.connect(self.set_remember_open_files)
        self._menu_bar.git_status_colors_toggled.connect(self.set_git_status_colors)
        self._menu_bar.repo_tab_colors_toggled.connect(self.set_repo_tab_colors)

        # Find & Replace bar
        self._find_bar.search_changed.connect(self._on_find_options_changed)
        self._find_bar.find_next_requested.connect(self.find_next_match)
        self._find_bar.find_prev_requested.connect(self.find_prev_match)
        self._find_bar.replace_one_requested.connect(self.replace_current_match)
        self._find_bar.replace_all_requested.connect(self.replace_all_matches)
        self._find_bar.closed.connect(self._on_find_bar_closed)

        # Tabs
        self._tabs.new_tab_requested.connect(self.new_file)
        self._tabs.close_tab_requested.connect(self.close_tab)
        self._tabs.close_tabs_requested.connect(self.close_tabs)
        self._tabs.active_editor_changed.connect(self._on_active_editor_changed)
        self._tabs.cursor_info_changed.connect(self._status_bar.set_cursor_position)
        self._tabs.font_size_changed.connect(self._on_font_size_changed)

        # Project panel (right side)
        self._project_panel.file_activated.connect(self.open_file_path)
        self._project_panel.new_file_in_dir_requested.connect(self.create_file_in_dir)
        self._project_panel.new_folder_in_dir_requested.connect(self.create_folder_in_dir)
        self._project_panel.rename_requested.connect(self.rename_project_item)
        self._project_panel.move_requested.connect(self.move_project_item)
        self._project_panel.move_dialog_requested.connect(self.move_project_item_dialog)
        self._project_panel.delete_requested.connect(self.delete_project_item)

        # Status bar
        self._status_bar.toggle_project_panel_requested.connect(self.toggle_project_panel)

        # Splitter resize persistence
        self._splitter.splitterMoved.connect(self._on_splitter_moved)

    # --- File & Project Actions ---

    def new_file(self) -> None:
        meta = Document()
        if self._project_panel.root_path is not None:
            cfg = resolve_file_config(
                self._project_panel.root_path / "untitled",
                project_root=self._project_panel.root_path,
            )
            meta.apply_effective_config(cfg, override_eol_and_encoding=True)
        self._tabs.add_editor_tab(document_meta=meta)

    def open_new_file_at_path(self, path: Path) -> None:
        """Open a new buffer bound to a non-existent file path (created on Ctrl+S)."""
        resolved = path.resolve()
        meta = Document(path=resolved)
        cfg = resolve_file_config(resolved, project_root=self._project_panel.root_path)
        meta.apply_effective_config(cfg, override_eol_and_encoding=True)

        # Reuse the initial untouched 'untitled' tab if it's the only tab open
        if self._tabs.count() == 1:
            only_editor = self._tabs.editor_at(0)
            if (
                only_editor is not None
                and only_editor.doc_meta.path is None
                and not only_editor.doc_meta.is_modified
                and not only_editor.toPlainText()
            ):
                only_editor.doc_meta = meta
                only_editor.load_content("", path=resolved)
                only_editor.update_indentation_settings()
                self._on_active_editor_changed(only_editor)
                return

        self._tabs.add_editor_tab(path=resolved, content="", document_meta=meta)

    def create_file_in_dir(self, directory: Path) -> None:
        name, ok = QInputDialog.getText(
            self,
            "New File",
            f"Create file in '{directory.name}':",
        )
        if not ok or not name.strip():
            return
        new_path = directory / name.strip()
        try:
            if not new_path.exists():
                self._file_service.write_text(new_path, "")
        except OSError as exc:
            QMessageBox.critical(
                self, "Error Creating File", f"Could not create '{name}':\n{exc}"
            )
            return
        self.open_file_path(new_path)

    def create_folder_in_dir(self, directory: Path) -> None:
        name, ok = QInputDialog.getText(
            self,
            "New Folder",
            f"Create folder in '{directory.name}':",
        )
        if not ok or not name.strip():
            return
        new_dir = directory / name.strip()
        try:
            new_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(
                self, "Error Creating Folder", f"Could not create '{name}':\n{exc}"
            )
            return
        self._project_panel.refresh_now()

    def rename_project_item(self, target: Path) -> None:
        new_name, ok = QInputDialog.getText(
            self,
            "Rename",
            f"New name for '{target.name}':",
            text=target.name,
        )
        if not ok or not new_name.strip() or new_name.strip() == target.name:
            return
        try:
            new_path = self._file_service.rename_path(target, new_name)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(
                self, "Error Renaming", f"Could not rename '{target.name}':\n{exc}"
            )
            return
        self._tabs.update_paths_after_move(target, new_path)
        self._project_panel.refresh_now()
        self._update_window_title()

    def move_project_item_dialog(self, source: Path) -> None:
        start_dir = (
            str(self._project_panel.root_path)
            if self._project_panel.root_path
            else str(source.parent)
        )
        dest_folder = QFileDialog.getExistingDirectory(
            self, f"Move '{source.name}' To", start_dir
        )
        if dest_folder:
            self.move_project_item(source, Path(dest_folder))

    def move_project_item(self, source: Path, target_dir: Path) -> None:
        try:
            new_path = self._file_service.move_path(source, target_dir)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(
                self, "Error Moving", f"Could not move '{source.name}':\n{exc}"
            )
            return
        self._tabs.update_paths_after_move(source, new_path)
        self._project_panel.refresh_now()
        self._update_window_title()

    def delete_project_item(self, target: Path) -> None:
        kind = "folder and all its contents" if target.is_dir() else "file"
        answer = QMessageBox.warning(
            self,
            "Confirm Delete",
            f"Permanently delete the {kind} '{target.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._file_service.delete_path(target)
        except OSError as exc:
            QMessageBox.critical(
                self, "Error Deleting", f"Could not delete '{target.name}':\n{exc}"
            )
            return
        self._tabs.close_tabs_for_deleted_path(target)
        if self._tabs.count() == 0:
            self.new_file()
        self._project_panel.refresh_now()
        self._update_window_title()

    def open_file_dialog(self) -> None:
        start_dir = (
            str(self._project_panel.root_path)
            if self._project_panel.root_path
            else str(Path.home())
        )
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Open File",
            start_dir,
            "All Files (*)",
        )
        for path_str in paths:
            self.open_file_path(Path(path_str))

    def open_folder_dialog(self) -> None:
        start_dir = (
            str(self._project_panel.root_path)
            if self._project_panel.root_path
            else str(Path.home())
        )
        folder = QFileDialog.getExistingDirectory(self, "Open Folder", start_dir)
        if folder:
            self.open_folder_path(Path(folder))

    def open_folder_path(self, folder: Path) -> None:
        if folder.is_dir():
            resolved = folder.resolve()
            self._project_panel.set_project_folder(resolved)
            self._repo_color_resolver.scan(resolved)
            self._tabs.refresh_repo_colors()
            if not self._project_panel.isVisible():
                self._project_panel.show()
            if self._settings.remember_last_folder:
                self._settings.last_folder = str(resolved)
                self._settings.save()
            self._update_window_title()

    def open_file_path(self, path: Path) -> None:
        if not path.is_file():
            return

        existing_index = self._tabs.find_tab_by_path(path)
        if existing_index != -1:
            self._tabs.setCurrentIndex(existing_index)
            return

        try:
            read_result = self._file_service.read_file(path)
            st = path.stat()
            disk_sig = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError as exc:
            QMessageBox.critical(
                self,
                "Error Opening File",
                f"Could not open '{path.name}':\n{exc}",
            )
            return

        meta = Document(
            path=path,
            encoding=read_result.encoding,
            line_ending=read_result.line_ending,
            disk_signature=disk_sig,
        )
        cfg = resolve_file_config(path, project_root=self._project_panel.root_path)
        has_newlines = "\n" in read_result.content
        meta.apply_effective_config(
            cfg,
            override_eol_and_encoding=(not read_result.content or not has_newlines),
        )
        # If .editorconfig / .gitattributes explicitly specifies charset on an empty file,
        # keep it; if file already had content, display the file's real detected encoding.
        if read_result.content:
            meta.encoding = read_result.encoding

        # Reuse the initial untouched 'untitled' tab if it's the only tab open
        if self._tabs.count() == 1:
            only_editor = self._tabs.editor_at(0)
            if (
                only_editor is not None
                and only_editor.doc_meta.path is None
                and not only_editor.doc_meta.is_modified
                and not only_editor.toPlainText()
            ):
                only_editor.doc_meta = meta
                only_editor.load_content(read_result.content, path=path)
                only_editor.update_indentation_settings()
                self._sync_file_watcher()
                self._on_active_editor_changed(only_editor)
                return

        self._tabs.add_editor_tab(
            path=path,
            content=read_result.content,
            document_meta=meta,
        )
        self._sync_file_watcher()

    def save_current_file(self) -> bool:
        editor = self._tabs.current_editor()
        if editor is None:
            return False
        if editor.doc_meta.path is None:
            return self.save_current_file_as()
        return self._write_editor_to_path(editor, editor.doc_meta.path)

    def save_current_file_as(self) -> bool:
        editor = self._tabs.current_editor()
        if editor is None:
            return False

        default_dir = (
            str(editor.doc_meta.path.parent)
            if editor.doc_meta.path
            else (
                str(self._project_panel.root_path)
                if self._project_panel.root_path
                else str(Path.home())
            )
        )
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save File As",
            default_dir,
            "All Files (*)",
        )
        if not file_path:
            return False
        return self._write_editor_to_path(editor, Path(file_path))

    def _write_editor_to_path(self, editor: CodeEditor, path: Path) -> bool:
        # Re-resolve .editorconfig & .gitattributes for the target save path
        cfg = resolve_file_config(path, project_root=self._project_panel.root_path)
        editor.doc_meta.apply_effective_config(cfg, override_eol_and_encoding=True)
        editor.update_indentation_settings()

        try:
            self._file_service.write_file(
                path,
                editor.toPlainText(),
                encoding=editor.doc_meta.encoding,
                line_ending=editor.doc_meta.line_ending,
                trim_trailing_whitespace=editor.doc_meta.trim_trailing_whitespace,
                insert_final_newline=editor.doc_meta.insert_final_newline,
            )
        except OSError as exc:
            QMessageBox.critical(
                self,
                "Error Saving File",
                f"Could not save '{path.name}':\n{exc}",
            )
            return False
        try:
            st = path.stat()
            editor.doc_meta.disk_signature = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            pass
        editor.mark_saved(path)
        self._sync_file_watcher()
        self._on_active_editor_changed(editor)
        self._project_panel.refresh_git_status()
        return True

    # --- Tab & Panel Management ---

    def close_current_tab(self) -> None:
        index = self._tabs.currentIndex()
        if index != -1:
            self.close_tab(index)

    def close_tab(self, index: int) -> bool:
        editor = self._tabs.editor_at(index)
        if editor is None:
            return True

        if editor.doc_meta.is_modified:
            self._tabs.setCurrentIndex(index)
            name = editor.doc_meta.path.name if editor.doc_meta.path else "untitled"
            answer = QMessageBox.question(
                self,
                "Unsaved Changes",
                f"Save changes to '{name}' before closing?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if answer == QMessageBox.StandardButton.Cancel:
                return False
            if answer == QMessageBox.StandardButton.Save and not self.save_current_file():
                return False

        self._tabs.force_close_tab(index)
        if self._tabs.count() == 0:
            self.new_file()
        self._sync_file_watcher()
        return True

    def close_tabs(self, indexes: list[int]) -> None:
        """Close several tabs, stopping if the user cancels an unsaved-changes prompt."""
        for index in sorted(indexes, reverse=True):
            if not self.close_tab(index):
                break

    def toggle_project_panel(self) -> None:
        self._project_panel.setVisible(not self._project_panel.isVisible())

    def fold_current_block(self) -> None:
        editor = self._tabs.current_editor()
        if editor is not None:
            editor.fold_current_block()

    def unfold_current_block(self) -> None:
        editor = self._tabs.current_editor()
        if editor is not None:
            editor.unfold_current_block()

    def fold_all_blocks(self) -> None:
        editor = self._tabs.current_editor()
        if editor is not None:
            editor.fold_all()

    def unfold_all_blocks(self) -> None:
        editor = self._tabs.current_editor()
        if editor is not None:
            editor.unfold_all()

    def apply_theme(self, theme_name: str) -> None:
        palette = self._theme_registry.get(theme_name)
        self._palette = palette

        app = QApplication.instance()
        if isinstance(app, QApplication):
            from prumo.app import apply_qt_palette

            apply_qt_palette(app, palette)
            app.setStyleSheet(build_stylesheet(palette))

        self._tabs.apply_palette(palette)
        self._project_panel.apply_palette(palette)
        self._menu_bar.set_themes(self._theme_registry.list_names(), palette.name)
        self._settings.theme = palette.name
        self._settings.save()

    def reload_themes(self) -> None:
        self._theme_registry.reload()
        self.apply_theme(self._palette.name)

    def set_bracket_colorization(self, enabled: bool) -> None:
        self._settings.bracket_pair_colorization = enabled
        self._settings.save()
        self._tabs.set_bracket_colorization(enabled)

    def set_remember_last_folder(self, enabled: bool) -> None:
        self._settings.remember_last_folder = enabled
        if enabled and self._project_panel.root_path is not None:
            self._settings.last_folder = str(self._project_panel.root_path)
        elif not enabled:
            self._settings.last_folder = None
        self._settings.save()

    def set_remember_open_files(self, enabled: bool) -> None:
        self._settings.remember_open_files = enabled
        if not enabled:
            self._settings.last_open_files = []
            self._settings.last_active_file = None
        self._settings.save()

    def set_git_status_colors(self, enabled: bool) -> None:
        self._settings.git_status_colors = enabled
        self._settings.save()
        self._project_panel.set_git_status_colors(enabled)

    def set_repo_tab_colors(self, enabled: bool) -> None:
        self._settings.repo_tab_colors = enabled
        self._settings.save()
        if enabled and self._project_panel.root_path is not None:
            self._repo_color_resolver.scan(self._project_panel.root_path)
        self._tabs.set_repo_colors_enabled(enabled)

    def _on_font_size_changed(self, size: int) -> None:
        self._settings.editor_font_size = size
        self._settings.save()

    def reset_font_size(self) -> None:
        self._tabs.set_font_size(self._palette.editor_font_size)

    def save_open_files_session(self) -> None:
        if not self._settings.remember_open_files:
            self._settings.last_open_files = []
            self._settings.last_active_file = None
            self._settings.save()
            return

        project_root = self._project_panel.root_path
        open_paths: list[str] = []
        for i in range(self._tabs.count()):
            ed = self._tabs.editor_at(i)
            if ed is None or ed.doc_meta.path is None:
                continue
            resolved = ed.doc_meta.path.resolve()
            if not resolved.is_file():
                continue
            if project_root is not None and project_root not in resolved.parents:
                continue
            open_paths.append(str(resolved))

        active_ed = self._tabs.current_editor()
        active_path: Optional[str] = None
        if active_ed is not None and active_ed.doc_meta.path is not None:
            cand = str(active_ed.doc_meta.path.resolve())
            if cand in open_paths:
                active_path = cand

        self._settings.last_open_files = open_paths
        self._settings.last_active_file = active_path
        self._settings.save()

    def restore_open_files_session(self) -> None:
        if not self._settings.remember_open_files or not self._settings.last_open_files:
            return
        project_root = self._project_panel.root_path
        for raw_path in self._settings.last_open_files:
            path = Path(raw_path)
            if not path.is_file():
                continue
            if project_root is not None and project_root not in path.resolve().parents:
                continue
            self.open_file_path(path)

        if self._settings.last_active_file:
            active_idx = self._tabs.find_tab_by_path(Path(self._settings.last_active_file))
            if active_idx != -1:
                self._tabs.setCurrentIndex(active_idx)

    # --- Find & Replace ---

    def open_find_bar(self, show_replace: bool = False) -> None:
        editor = self._tabs.current_editor()
        initial_query = ""
        if editor is not None:
            selected = editor.textCursor().selectedText()
            if selected and "\u2029" not in selected and "\n" not in selected:
                initial_query = selected
        self._find_bar.open_find(initial_query=initial_query, show_replace=show_replace)

    def _on_find_options_changed(self, options: SearchOptions) -> None:
        editor = self._tabs.current_editor()
        if editor is None:
            self._search_matches = []
            self._search_index = -1
            self._find_bar.set_match_status(0, 0)
            return

        try:
            matches = find_all_matches(editor.toPlainText(), options)
        except InvalidRegexError as exc:
            self._search_matches = []
            self._search_index = -1
            editor.clear_search_highlights()
            self._find_bar.set_match_status(0, 0, error=str(exc))
            return

        self._search_matches = matches
        if not matches:
            self._search_index = -1
            editor.clear_search_highlights()
            self._find_bar.set_match_status(0, 0)
            return

        # Pick the first match at or after the current cursor position
        cursor_pos = editor.textCursor().selectionStart()
        chosen = 0
        for i, (start, _end) in enumerate(matches):
            if start >= cursor_pos:
                chosen = i
                break

        self._search_index = chosen
        editor.set_search_matches(matches, chosen)
        self._find_bar.set_match_status(chosen + 1, len(matches))

    def find_next_match(self) -> None:
        editor = self._tabs.current_editor()
        if editor is None:
            return
        if not self._find_bar.isVisible():
            self.open_find_bar(show_replace=False)
            return
        if not self._search_matches:
            self._on_find_options_changed(self._find_bar.current_options())
            if not self._search_matches:
                return
        self._search_index = (self._search_index + 1) % len(self._search_matches)
        start, end = self._search_matches[self._search_index]
        editor.select_span(start, end)
        editor.set_search_matches(self._search_matches, self._search_index)
        self._find_bar.set_match_status(self._search_index + 1, len(self._search_matches))

    def find_prev_match(self) -> None:
        editor = self._tabs.current_editor()
        if editor is None:
            return
        if not self._find_bar.isVisible():
            self.open_find_bar(show_replace=False)
            return
        if not self._search_matches:
            self._on_find_options_changed(self._find_bar.current_options())
            if not self._search_matches:
                return
        self._search_index = (self._search_index - 1) % len(self._search_matches)
        start, end = self._search_matches[self._search_index]
        editor.select_span(start, end)
        editor.set_search_matches(self._search_matches, self._search_index)
        self._find_bar.set_match_status(self._search_index + 1, len(self._search_matches))

    def replace_current_match(self, replacement: str) -> None:
        editor = self._tabs.current_editor()
        if editor is None or not self._search_matches or self._search_index < 0:
            return
        options = self._find_bar.current_options()
        start, end = self._search_matches[self._search_index]
        matched_text = editor.toPlainText()[start:end]
        try:
            new_text = replace_single_text(matched_text, replacement, options)
        except InvalidRegexError:
            return

        editor.replace_span(start, end, new_text)
        # Refresh matches and advance to the next occurrence
        self._on_find_options_changed(options)
        if self._search_matches and self._search_index >= 0:
            s, e = self._search_matches[self._search_index]
            editor.select_span(s, e)

    def replace_all_matches(self, replacement: str) -> None:
        editor = self._tabs.current_editor()
        if editor is None or not self._search_matches:
            return
        options = self._find_bar.current_options()
        full_text = editor.toPlainText()
        replacements: list[tuple[int, int, str]] = []
        try:
            for start, end in self._search_matches:
                new_text = replace_single_text(full_text[start:end], replacement, options)
                replacements.append((start, end, new_text))
        except InvalidRegexError:
            return

        editor.replace_all_spans(replacements)
        self._on_find_options_changed(options)

    def _on_find_bar_closed(self) -> None:
        self._search_matches = []
        self._search_index = -1
        for i in range(self._tabs.count()):
            ed = self._tabs.editor_at(i)
            if ed is not None:
                ed.clear_search_highlights()
        editor = self._tabs.current_editor()
        if editor is not None:
            editor.setFocus()

    # --- UI Sync ---

    def _on_active_editor_changed(self, editor: Optional[CodeEditor]) -> None:
        if editor is None:
            self._status_bar.set_cursor_position(1, 1)
            self._status_bar.set_indent_label("Spaces: 4")
            self._status_bar.set_encoding("UTF-8")
            self._status_bar.set_line_ending("LF")
            self._status_bar.set_language("Plain Text")
        else:
            line, col = editor.cursor_line_column()
            self._status_bar.set_cursor_position(line, col)
            self._status_bar.set_indent_label(editor.doc_meta.indent_label)
            self._status_bar.set_encoding(editor.doc_meta.encoding)
            self._status_bar.set_line_ending(editor.doc_meta.line_ending)
            self._status_bar.set_language(editor.doc_meta.language)
        if self._find_bar.isVisible():
            self._on_find_options_changed(self._find_bar.current_options())
        self._update_window_title()

    def _update_window_title(self) -> None:
        editor = self._tabs.current_editor()
        doc_name = editor.doc_meta.title if editor else "untitled"
        if self._project_panel.root_path:
            self.setWindowTitle(f"{doc_name} — {self._project_panel.root_path.name}")
        else:
            self.setWindowTitle(f"{doc_name} — Prumo")

    def _apply_saved_panel_width(self) -> None:
        panel_w = max(180, min(900, self._settings.project_panel_width))
        total_w = max(self._splitter.width(), self.width(), panel_w + 400)
        self._splitter.setSizes([max(200, total_w - panel_w), panel_w])

    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        if not self._project_panel.isVisible():
            return
        sizes = self._splitter.sizes()
        if len(sizes) >= 2 and sizes[1] >= 180:
            self._settings.project_panel_width = sizes[1]

    def _sync_file_watcher(self) -> None:
        """Keep QFileSystemWatcher synced with all open tab files and their parent dirs."""
        desired_files: set[str] = set()
        desired_dirs: set[str] = set()
        for i in range(self._tabs.count()):
            editor = self._tabs.editor_at(i)
            if editor is None or editor.doc_meta.path is None:
                continue
            p = editor.doc_meta.path.resolve()
            if p.is_file():
                desired_files.add(str(p))
            if p.parent.is_dir():
                desired_dirs.add(str(p.parent))

        watched_files = set(self._file_watcher.files())
        watched_dirs = set(self._file_watcher.directories())

        to_remove = list((watched_files - desired_files) | (watched_dirs - desired_dirs))
        if to_remove:
            self._file_watcher.removePaths(to_remove)

        to_add = list((desired_files - watched_files) | (desired_dirs - watched_dirs))
        if to_add:
            self._file_watcher.addPaths(to_add)

    def _on_watched_path_changed(self, _changed_path: str) -> None:
        # Small delay lets atomic write+rename complete before reading
        QTimer.singleShot(50, self._check_external_file_changes)

    def _check_external_file_changes(self) -> None:
        """Auto-reload open tabs that changed on disk if they have no unsaved local edits."""
        for i in range(self._tabs.count()):
            editor = self._tabs.editor_at(i)
            if editor is None or editor.doc_meta.path is None:
                continue
            path = editor.doc_meta.path
            try:
                st = path.stat()
                current_sig = (st.st_mtime_ns, st.st_size, st.st_ino)
            except OSError:
                continue

            if editor.doc_meta.disk_signature is None:
                editor.doc_meta.disk_signature = current_sig
                continue

            if current_sig == editor.doc_meta.disk_signature:
                continue

            # File changed on disk: re-register watch (in case of atomic replace)
            editor.doc_meta.disk_signature = current_sig
            if str(path.resolve()) not in self._file_watcher.files():
                self._file_watcher.addPath(str(path.resolve()))

            if editor.doc_meta.is_modified or editor.document().isModified():
                continue

            try:
                read_result = self._file_service.read_file(path)
            except OSError:
                continue

            if (
                read_result.content != editor.toPlainText()
                or read_result.encoding != editor.doc_meta.encoding
                or read_result.line_ending != editor.doc_meta.line_ending
            ):
                editor.reload_content_preserving_view(
                    read_result.content,
                    encoding=read_result.encoding,
                    line_ending=read_result.line_ending,
                    disk_signature=current_sig,
                )
                if editor is self._tabs.current_editor():
                    self._on_active_editor_changed(editor)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._check_external_file_changes()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._panel_width_applied:
            self._panel_width_applied = True
            QTimer.singleShot(0, self._apply_saved_panel_width)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._project_panel.isVisible():
            sizes = self._splitter.sizes()
            if len(sizes) >= 2 and sizes[1] >= 180:
                self._settings.project_panel_width = sizes[1]
        # Capture open tabs BEFORE closing dirty prompts remove any tabs
        self.save_open_files_session()
        for i in range(self._tabs.count() - 1, -1, -1):
            editor = self._tabs.editor_at(i)
            if editor and editor.doc_meta.is_modified:
                if not self.close_tab(i):
                    event.ignore()
                    return
        event.accept()

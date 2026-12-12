"""Application menu bar emitting decoupled action signals."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QMenu, QMenuBar, QWidget


class EditorMenuBar(QMenuBar):
    """Builds the File, View, and Themes menus without coupling to window logic."""

    new_file_requested = Signal()
    open_file_requested = Signal()
    open_folder_requested = Signal()
    save_file_requested = Signal()
    save_as_requested = Signal()
    close_tab_requested = Signal()
    exit_requested = Signal()
    find_requested = Signal()
    replace_requested = Signal()
    find_next_requested = Signal()
    find_prev_requested = Signal()
    toggle_project_panel_requested = Signal()
    reset_font_size_requested = Signal()
    fold_current_requested = Signal()
    unfold_current_requested = Signal()
    fold_all_requested = Signal()
    unfold_all_requested = Signal()
    theme_selected = Signal(str)
    reload_themes_requested = Signal()
    bracket_colorization_toggled = Signal(bool)
    remember_last_folder_toggled = Signal(bool)
    remember_open_files_toggled = Signal(bool)
    git_status_colors_toggled = Signal(bool)
    repo_tab_colors_toggled = Signal(bool)

    def __init__(
        self,
        theme_names: Optional[list[str]] = None,
        active_theme: str = "",
        bracket_colorization: bool = True,
        remember_last_folder: bool = True,
        remember_open_files: bool = True,
        git_status_colors: bool = True,
        repo_tab_colors: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._themes_menu: Optional[QMenu] = None
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)

        self._build_file_menu()
        self._build_edit_menu()
        self._build_view_menu()
        self._build_themes_menu(theme_names or [], active_theme)
        self._build_settings_menu(
            bracket_colorization,
            remember_last_folder,
            remember_open_files,
            git_status_colors,
            repo_tab_colors,
        )

    def _build_file_menu(self) -> None:
        file_menu = self.addMenu("&File")

        new_action = QAction("&New File", self)
        new_action.setShortcut(QKeySequence.StandardKey.New)
        new_action.triggered.connect(self.new_file_requested.emit)
        file_menu.addAction(new_action)

        open_file_action = QAction("&Open File...", self)
        open_file_action.setShortcut(QKeySequence.StandardKey.Open)
        open_file_action.triggered.connect(self.open_file_requested.emit)
        file_menu.addAction(open_file_action)

        open_folder_action = QAction("Open &Folder...", self)
        open_folder_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        open_folder_action.triggered.connect(self.open_folder_requested.emit)
        file_menu.addAction(open_folder_action)

        file_menu.addSeparator()

        save_action = QAction("&Save", self)
        save_action.setShortcut(QKeySequence.StandardKey.Save)
        save_action.triggered.connect(self.save_file_requested.emit)
        file_menu.addAction(save_action)

        save_as_action = QAction("Save &As...", self)
        save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        save_as_action.triggered.connect(self.save_as_requested.emit)
        file_menu.addAction(save_as_action)

        file_menu.addSeparator()

        close_tab_action = QAction("&Close Tab", self)
        close_tab_action.setShortcut(QKeySequence.StandardKey.Close)
        close_tab_action.triggered.connect(self.close_tab_requested.emit)
        file_menu.addAction(close_tab_action)

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self.exit_requested.emit)
        file_menu.addAction(exit_action)

    def _build_edit_menu(self) -> None:
        edit_menu = self.addMenu("&Edit")

        find_action = QAction("&Find...", self)
        find_action.setShortcut(QKeySequence.StandardKey.Find)
        find_action.triggered.connect(self.find_requested.emit)
        edit_menu.addAction(find_action)

        replace_action = QAction("&Replace...", self)
        replace_action.setShortcut(QKeySequence("Ctrl+H"))
        replace_action.triggered.connect(self.replace_requested.emit)
        edit_menu.addAction(replace_action)

        edit_menu.addSeparator()

        next_action = QAction("Find &Next", self)
        next_action.setShortcut(QKeySequence("F3"))
        next_action.triggered.connect(self.find_next_requested.emit)
        edit_menu.addAction(next_action)

        prev_action = QAction("Find &Previous", self)
        prev_action.setShortcut(QKeySequence("Shift+F3"))
        prev_action.triggered.connect(self.find_prev_requested.emit)
        edit_menu.addAction(prev_action)

    def _build_view_menu(self) -> None:
        view_menu = self.addMenu("&View")

        toggle_panel_action = QAction("Toggle &Project Panel", self)
        toggle_panel_action.setShortcut(QKeySequence("Ctrl+B"))
        toggle_panel_action.triggered.connect(self.toggle_project_panel_requested.emit)
        view_menu.addAction(toggle_panel_action)

        view_menu.addSeparator()

        reset_font_action = QAction("&Reset Font Size", self)
        reset_font_action.setShortcut(QKeySequence("Ctrl+0"))
        reset_font_action.triggered.connect(self.reset_font_size_requested.emit)
        view_menu.addAction(reset_font_action)

        view_menu.addSeparator()

        fold_current_action = QAction("&Fold Current Block", self)
        fold_current_action.setShortcut(QKeySequence("Ctrl+Shift+["))
        fold_current_action.triggered.connect(self.fold_current_requested.emit)
        view_menu.addAction(fold_current_action)

        unfold_current_action = QAction("&Unfold Current Block", self)
        unfold_current_action.setShortcut(QKeySequence("Ctrl+Shift+]"))
        unfold_current_action.triggered.connect(self.unfold_current_requested.emit)
        view_menu.addAction(unfold_current_action)

        fold_all_action = QAction("Fold A&ll", self)
        fold_all_action.triggered.connect(self.fold_all_requested.emit)
        view_menu.addAction(fold_all_action)

        unfold_all_action = QAction("Unfold Al&l", self)
        unfold_all_action.triggered.connect(self.unfold_all_requested.emit)
        view_menu.addAction(unfold_all_action)

    def _build_themes_menu(self, theme_names: list[str], active_theme: str) -> None:
        self._themes_menu = self.addMenu("&Themes")
        self.set_themes(theme_names, active_theme)

    def set_themes(self, theme_names: list[str], active_theme: str) -> None:
        if self._themes_menu is None:
            return
        self._themes_menu.clear()
        for act in list(self._theme_group.actions()):
            self._theme_group.removeAction(act)

        for name in theme_names:
            action = QAction(name, self)
            action.setCheckable(True)
            action.setChecked(name == active_theme)
            action.triggered.connect(
                lambda _checked=False, theme_name=name: self.theme_selected.emit(theme_name)
            )
            self._theme_group.addAction(action)
            self._themes_menu.addAction(action)

        self._themes_menu.addSeparator()
        reload_action = QAction("Reload Themes Folder", self)
        reload_action.triggered.connect(self.reload_themes_requested.emit)
        self._themes_menu.addAction(reload_action)

    def _build_settings_menu(
        self,
        bracket_colorization: bool,
        remember_last_folder: bool,
        remember_open_files: bool,
        git_status_colors: bool,
        repo_tab_colors: bool,
    ) -> None:
        settings_menu = self.addMenu("&Settings")

        bracket_action = QAction("Rainbow &Bracket Pairs (HSL)", self)
        bracket_action.setCheckable(True)
        bracket_action.setChecked(bracket_colorization)
        bracket_action.toggled.connect(self.bracket_colorization_toggled.emit)
        settings_menu.addAction(bracket_action)

        git_colors_action = QAction("&Git Status Colors", self)
        git_colors_action.setCheckable(True)
        git_colors_action.setChecked(git_status_colors)
        git_colors_action.toggled.connect(self.git_status_colors_toggled.emit)
        settings_menu.addAction(git_colors_action)

        repo_colors_action = QAction("&Repository Tab Colors", self)
        repo_colors_action.setCheckable(True)
        repo_colors_action.setChecked(repo_tab_colors)
        repo_colors_action.toggled.connect(self.repo_tab_colors_toggled.emit)
        settings_menu.addAction(repo_colors_action)

        settings_menu.addSeparator()

        remember_action = QAction("&Remember Last Opened Folder", self)
        remember_action.setCheckable(True)
        remember_action.setChecked(remember_last_folder)
        remember_action.toggled.connect(self.remember_last_folder_toggled.emit)
        settings_menu.addAction(remember_action)

        remember_files_action = QAction("Remember &Open Files", self)
        remember_files_action.setCheckable(True)
        remember_files_action.setChecked(remember_open_files)
        remember_files_action.toggled.connect(self.remember_open_files_toggled.emit)
        settings_menu.addAction(remember_files_action)

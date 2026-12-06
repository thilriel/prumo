"""QSS stylesheet generator decoupled from widget implementations (supports dark & light themes)."""

from .palette import DARK_PALETTE, ThemePalette


def build_stylesheet(p: ThemePalette = DARK_PALETTE) -> str:
    return f"""
    QMainWindow {{
        background-color: {p.window_bg};
        color: {p.text_primary};
    }}

    /* Menu Bar */
    QMenuBar {{
        background-color: {p.menu_bg};
        color: {p.text_primary};
        border-bottom: 1px solid {p.border};
        padding: 2px 4px;
        spacing: 2px;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 4px 10px;
        border-radius: 3px;
    }}
    QMenuBar::item:selected {{
        background-color: {p.menu_hover};
    }}
    QMenu {{
        background-color: {p.menu_bg};
        color: {p.text_primary};
        border: 1px solid {p.border};
        padding: 4px 0px;
    }}
    QMenu::item {{
        padding: 6px 28px 6px 14px;
    }}
    QMenu::item:selected {{
        background-color: {p.sidebar_selected};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 4px 8px;
    }}

    /* Splitter */
    QSplitter::handle {{
        background-color: {p.tab_bar_bg};
        width: 1px;
    }}

    /* Editor Tab Bar */
    QTabWidget#EditorTabs {{
        background-color: {p.tab_bar_bg};
    }}
    QTabWidget#EditorTabs::pane {{
        border: none;
        background-color: {p.editor_bg};
    }}
    QTabWidget#EditorTabs::tab-bar {{
        left: 0px;
    }}
    QTabBar#EditorTabBar {{
        background-color: {p.tab_bar_bg};
        border: none;
        qproperty-drawBase: 0;
    }}
    QTabBar#EditorTabBar::tab {{
        background-color: {p.tab_inactive_bg};
        color: {p.tab_inactive_text};
        padding: 7px 12px 7px 12px;
        margin-top: 4px;
        margin-right: 2px;
        min-width: 96px;
        max-width: 220px;
        border: none;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        font-size: 13px;
    }}
    QTabBar#EditorTabBar::tab:hover:!selected {{
        background-color: {p.tab_inactive_hover};
        color: {p.text_primary};
    }}
    QTabBar#EditorTabBar::tab:selected {{
        background-color: {p.tab_active_bg};
        color: {p.tab_active_text};
        font-weight: 500;
    }}
    QTabBar#EditorTabBar::scroller {{
        width: 64px;
    }}
    QTabBar#EditorTabBar QToolButton#TabScrollLeftButton,
    QTabBar#EditorTabBar QToolButton#TabScrollRightButton {{
        background-color: {p.tab_bar_bg};
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-bottom: none;
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
        padding: 0px;
    }}
    QTabBar#EditorTabBar QToolButton#TabScrollLeftButton {{
        border-top-left-radius: 6px;
        border-top-right-radius: 0px;
        margin: 14px 0px 0px 2px;
    }}
    QTabBar#EditorTabBar QToolButton#TabScrollRightButton {{
        border-top-left-radius: 0px;
        border-top-right-radius: 6px;
        margin: 14px 4px 0px 0px;
    }}
    QTabBar#EditorTabBar QToolButton#TabScrollLeftButton:hover,
    QTabBar#EditorTabBar QToolButton#TabScrollRightButton:hover {{
        background-color: {p.tab_active_bg};
        color: {p.tab_active_text};
        border: 1px solid {p.sidebar_input_border};
        border-bottom: none;
    }}
    QTabBar#EditorTabBar QToolButton#TabScrollLeftButton:disabled,
    QTabBar#EditorTabBar QToolButton#TabScrollRightButton:disabled {{
        background-color: {p.tab_bar_bg};
        border-color: transparent;
        color: {p.text_muted};
    }}
    QToolButton#NewTabButton {{
        background-color: {p.tab_bar_bg};
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
        margin: 0px;
        padding: 0px 10px;
        font-size: 15px;
        font-weight: 500;
    }}
    QToolButton#NewTabButton:hover {{
        background-color: {p.tab_active_bg};
        color: {p.tab_active_text};
        border: 1px solid {p.sidebar_input_border};
        border-bottom: none;
    }}
    QToolButton#TabCloseButton {{
        background: transparent;
        color: {p.tab_inactive_text};
        border: none;
        border-radius: 4px;
        padding: 0px 0px 1px 0px;
        font-size: 16px;
        font-weight: 500;
    }}
    QToolButton#TabCloseButton:hover {{
        color: {p.tab_active_text};
        background-color: {p.close_btn_hover};
    }}

    /* Code Editor */
    QPlainTextEdit#CodeEditor {{
        background-color: {p.editor_bg};
        color: {p.text_primary};
        selection-background-color: {p.editor_selection};
        selection-color: {p.text_primary};
        border: none;
    }}

    /* VS Code-style Find & Replace Bar */
    QWidget#FindReplaceBar {{
        background-color: {p.sidebar_bg};
        border-top: 1px solid {p.sidebar_divider};
    }}
    QLineEdit#FindInput, QLineEdit#ReplaceInput {{
        background-color: {p.sidebar_input_bg};
        color: {p.text_primary};
        border: 1px solid {p.sidebar_input_border};
        border-radius: 5px;
        padding: 3px 8px;
        font-size: 12px;
        min-height: 22px;
    }}
    QLineEdit#FindInput:focus, QLineEdit#ReplaceInput:focus {{
        border-color: {p.accent};
    }}
    QLineEdit#FindInput[invalid="true"] {{
        border-color: #e05252;
    }}
    QToolButton#FindToggleReplaceButton, QToolButton#FindActionButton {{
        background: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 4px;
        min-width: 24px;
        min-height: 24px;
        font-size: 14px;
    }}
    QToolButton#FindToggleReplaceButton:hover, QToolButton#FindActionButton:hover {{
        background-color: {p.sidebar_hover};
        color: {p.text_primary};
    }}
    QToolButton#FindOptionButton {{
        background: transparent;
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-radius: 4px;
        padding: 2px 6px;
        min-height: 22px;
        font-size: 11px;
        font-weight: 600;
    }}
    QToolButton#FindOptionButton:hover {{
        background-color: {p.sidebar_hover};
        color: {p.text_primary};
    }}
    QToolButton#FindOptionButton:checked {{
        background-color: {p.sidebar_selected};
        color: {p.tab_active_text};
        border-color: {p.accent};
    }}
    QLabel#FindCountLabel {{
        color: {p.text_muted};
        font-size: 11px;
        padding: 0px 4px;
    }}
    QPushButton#ReplaceActionButton {{
        background-color: {p.sidebar_hover};
        color: {p.text_primary};
        border: 1px solid {p.sidebar_input_border};
        border-radius: 4px;
        padding: 4px 10px;
        font-size: 12px;
    }}
    QPushButton#ReplaceActionButton:hover {{
        background-color: {p.sidebar_selected};
        border-color: {p.accent};
    }}

    /* Project Panel (Right Sidebar) */
    QWidget#ProjectPanel {{
        background-color: {p.sidebar_bg};
        border: none;
    }}
    QWidget#ProjectTabStrip {{
        background-color: {p.tab_bar_bg};
    }}
    QPushButton#ProjectPanelTab {{
        background-color: {p.sidebar_bg};
        color: {p.tab_active_text};
        border: none;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        padding: 7px 14px 7px 12px;
        font-size: 13px;
        font-weight: 500;
    }}
    QWidget#ProjectToolbar {{
        background-color: {p.sidebar_bg};
        border-bottom: 1px solid {p.sidebar_divider};
    }}
    QLineEdit#ProjectSearchInput {{
        background-color: {p.sidebar_input_bg};
        color: {p.text_primary};
        border: 1px solid {p.sidebar_input_border};
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 12px;
        min-height: 22px;
    }}
    QLineEdit#ProjectSearchInput:focus {{
        border-color: {p.accent};
    }}
    QToolButton#ProjectAddButton {{
        background: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 5px;
        font-size: 18px;
        font-weight: 500;
        min-width: 28px;
        min-height: 28px;
    }}
    QToolButton#ProjectAddButton:hover {{
        background-color: {p.sidebar_hover};
        color: {p.text_primary};
    }}
    QToolButton#ProjectAddButton::menu-indicator {{
        image: none;
    }}
    QPushButton#ProjectRootRow {{
        text-align: left;
        padding: 6px 10px;
        border: none;
        color: {p.text_primary};
        font-size: 13px;
        font-weight: 500;
        background-color: {p.sidebar_bg};
    }}
    QPushButton#ProjectRootRow:hover {{
        background-color: {p.sidebar_hover};
    }}
    QPushButton#ProjectRootRow[dropTarget="true"] {{
        background-color: {p.sidebar_selected};
        border: 1px solid {p.accent};
        border-radius: 4px;
    }}
    QLabel#ProjectEmptyState {{
        color: {p.text_muted};
        font-size: 12px;
        padding: 14px 12px;
        background-color: {p.sidebar_bg};
    }}
    QTreeView#ProjectTree {{
        background-color: {p.sidebar_bg};
        color: {p.text_primary};
        border: none;
        outline: none;
        font-size: 13px;
        show-decoration-selected: 1;
    }}
    QTreeView#ProjectTree::item {{
        height: 30px;
        padding: 2px 8px 2px 4px;
        border: none;
    }}
    QTreeView#ProjectTree::item:hover {{
        background-color: {p.sidebar_hover};
        color: {p.text_primary};
    }}
    QTreeView#ProjectTree::item:selected {{
        background-color: {p.sidebar_selected};
        color: {p.text_primary};
    }}
    QTreeView#ProjectTree::branch {{
        background-color: {p.sidebar_bg};
    }}
    QTreeView#ProjectTree::branch:hover {{
        background-color: {p.sidebar_hover};
    }}
    QTreeView#ProjectTree::branch:selected {{
        background-color: {p.sidebar_selected};
    }}
    QListWidget#ProjectSearchResults {{
        background-color: {p.sidebar_bg};
        color: {p.text_primary};
        border: none;
        outline: none;
        font-size: 13px;
    }}
    QListWidget#ProjectSearchResults::item {{
        height: 30px;
        padding: 2px 10px;
        border: none;
    }}
    QListWidget#ProjectSearchResults::item:hover {{
        background-color: {p.sidebar_hover};
        color: {p.text_primary};
    }}
    QListWidget#ProjectSearchResults::item:selected {{
        background-color: {p.sidebar_selected};
        color: {p.text_primary};
    }}

    /* Status Bar */
    QStatusBar#EditorStatusBar {{
        background-color: {p.status_bar_bg};
        color: {p.text_secondary};
        border-top: 1px solid {p.border};
        min-height: 24px;
    }}
    QStatusBar#EditorStatusBar::item {{
        border: none;
    }}
    QLabel#StatusBarLabel {{
        color: {p.text_secondary};
        font-size: 11px;
        padding: 0px 8px;
    }}
    QToolButton#SidebarToggleButton {{
        background: transparent;
        color: {p.text_secondary};
        border: none;
        padding: 2px 6px;
        border-radius: 3px;
        font-size: 13px;
    }}
    QToolButton#SidebarToggleButton:hover {{
        background-color: {p.menu_hover};
        color: {p.text_primary};
    }}

    /* Scrollbars */
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar_handle};
        min-height: 28px;
        border-radius: 4px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.scrollbar_handle_hover};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 0px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.scrollbar_handle};
        min-width: 28px;
        border-radius: 4px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.scrollbar_handle_hover};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: none;
        width: 0px;
    }}
    """

"""Theme palette dataclass supporting both dark and light themes."""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class ThemePalette:
    name: str = "Mariana Dark"
    theme_type: str = "dark"  # "dark" or "light"

    # Surfaces
    window_bg: str = "#24282e"
    menu_bg: str = "#262a30"
    menu_hover: str = "#363d46"
    sidebar_bg: str = "#23262b"
    sidebar_hover: str = "#2c3138"
    sidebar_selected: str = "#363c44"
    sidebar_input_bg: str = "#1a1d21"
    sidebar_input_border: str = "#333840"
    sidebar_divider: str = "#2e333a"
    editor_bg: str = "#303841"
    editor_active_line: str = "#3b444f"
    editor_selection: str = "#4e5a65"
    gutter_bg: str = "#303841"
    tab_bar_bg: str = "#16191d"
    tab_inactive_bg: str = "#16191d"
    tab_inactive_hover: str = "#21252b"
    tab_active_bg: str = "#303841"
    tab_active_text: str = "#eef2f7"
    tab_inactive_text: str = "#7e8590"
    status_bar_bg: str = "#2b3036"

    # Borders & dividers
    border: str = "#1c2024"
    tab_divider: str = "#414952"

    # Text
    text_primary: str = "#d8dee9"
    text_secondary: str = "#a6b2c0"
    text_muted: str = "#7b8794"
    gutter_text: str = "#7f8a96"
    gutter_active_text: str = "#d8dee9"
    sidebar_header: str = "#cfd6e0"

    # Scrollbars & subtle overlays
    scrollbar_handle: str = "rgba(255, 255, 255, 0.16)"
    scrollbar_handle_hover: str = "rgba(255, 255, 255, 0.28)"
    close_btn_hover: str = "rgba(255, 255, 255, 0.10)"

    # Accents
    caret: str = "#f9ae58"
    accent: str = "#6699cc"
    modified_dot: str = "#f9ae58"

    # Syntax highlighting
    syntax_keyword: str = "#c594c5"
    syntax_string: str = "#99c794"
    syntax_comment: str = "#7f8a96"
    syntax_number: str = "#f9ae58"
    syntax_function: str = "#6699cc"
    syntax_type: str = "#5fb3b3"
    syntax_tag: str = "#ec5f67"
    syntax_attribute: str = "#c594c5"

    # Typography
    ui_font_family: str = "Inter, Segoe UI, Ubuntu, sans-serif"
    mono_font_family: str = (
        "JetBrains Mono, Fira Code, Cascadia Code, Consolas, DejaVu Sans Mono, monospace"
    )
    editor_font_size: int = 11

    @classmethod
    def from_dict(cls, data: dict) -> "ThemePalette":
        """Build a ThemePalette from a JSON theme dict with sensible dark/light defaults."""
        theme_type = str(data.get("type", "dark")).lower()
        base = LIGHT_DEFAULTS if theme_type == "light" else DARK_PALETTE
        values = {f.name: getattr(base, f.name) for f in fields(cls)}

        if "name" in data:
            values["name"] = str(data["name"])
        values["theme_type"] = theme_type

        colors = data.get("colors", {})
        if isinstance(colors, dict):
            for key, val in colors.items():
                if key in values:
                    values[key] = val

        syntax = data.get("syntax", {})
        if isinstance(syntax, dict):
            for key, val in syntax.items():
                target = f"syntax_{key}"
                if target in values:
                    values[target] = val

        return cls(**values)


DARK_PALETTE = ThemePalette()

LIGHT_DEFAULTS = ThemePalette(
    name="Default Light",
    theme_type="light",
    window_bg="#f3f3f3",
    menu_bg="#ececec",
    menu_hover="#dcdcdc",
    sidebar_bg="#f0f0f1",
    sidebar_hover="#e4e5e7",
    sidebar_selected="#d7dae0",
    sidebar_input_bg="#ffffff",
    sidebar_input_border="#d0d3d9",
    sidebar_divider="#dcdfe4",
    editor_bg="#fafafa",
    editor_active_line="#f0f0f2",
    editor_selection="#cfe2ff",
    gutter_bg="#fafafa",
    tab_bar_bg="#e1e3e6",
    tab_inactive_bg="#e1e3e6",
    tab_inactive_hover="#d5d8dc",
    tab_active_bg="#fafafa",
    tab_active_text="#24292f",
    tab_inactive_text="#6c7078",
    status_bar_bg="#e8e9ec",
    border="#d0d3d9",
    tab_divider="#c8ccd4",
    text_primary="#383a42",
    text_secondary="#5c6068",
    text_muted="#8b909a",
    gutter_text="#9d9fa6",
    gutter_active_text="#383a42",
    sidebar_header="#4b4f58",
    scrollbar_handle="rgba(0, 0, 0, 0.16)",
    scrollbar_handle_hover="rgba(0, 0, 0, 0.28)",
    close_btn_hover="rgba(0, 0, 0, 0.08)",
    caret="#526fff",
    accent="#4078f2",
    modified_dot="#d97706",
    syntax_keyword="#a626a4",
    syntax_string="#50a14f",
    syntax_comment="#a0a1a7",
    syntax_number="#986801",
    syntax_function="#4078f2",
    syntax_type="#c18401",
    syntax_tag="#e45649",
    syntax_attribute="#986801",
)

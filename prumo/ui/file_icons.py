"""Vector badge icon factory for the right-side Project panel."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QFileInfo, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFileIconProvider


def _draw_badge_base(size: int, bg_hex: str) -> tuple[QPixmap, QPainter]:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(bg_hex))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    return pixmap, painter


@lru_cache(maxsize=32)
def create_badge_icon(kind: str, size: int = 22) -> QIcon:
    """Generate a crisp circular colored badge icon inspired by modern hierarchy panels."""
    styles: dict[str, tuple[str, str]] = {
        "project": ("#1b4540", "#34d399"),   # Teal/emerald (root)
        "folder": ("#47391b", "#e5a93c"),    # Amber/gold (folders)
        "python": ("#1d3754", "#63b3ed"),    # Blue
        "c": ("#243652", "#7aa2f7"),         # Steel blue
        "cpp": ("#1e3a5f", "#5da9e9"),       # C++ blue
        "d": ("#4d2228", "#e85d6f"),         # D red
        "csharp": ("#332554", "#a78bfa"),    # C# purple
        "java": ("#4d2f1b", "#f0944d"),      # Java orange
        "lua": ("#1d2c54", "#6b8afd"),       # Lua indigo
        "js": ("#4a3e1a", "#f6c945"),        # Yellow
        "ts": ("#1c3b57", "#4fa8e8"),        # Sky blue
        "html": ("#4d2428", "#f06a6a"),      # Coral/red
        "css": ("#3a2654", "#b580f5"),       # Purple
        "json": ("#1b424c", "#4fd1e0"),      # Cyan
        "markdown": ("#2b3b52", "#90b8f8"),  # Soft blue
        "config": ("#3c2d4a", "#c094e8"),    # Lavender
        "file": ("#303640", "#a6b2c0"),      # Neutral slate
    }
    bg_hex, fg_hex = styles.get(kind, styles["file"])
    pixmap, p = _draw_badge_base(size, bg_hex)

    pen = QPen(QColor(fg_hex))
    pen.setWidthF(1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    cx = size / 2.0
    cy = size / 2.0

    if kind == "project":
        # Grid / hash-like project icon (matching "Main Stage")
        p.drawLine(QPointF(cx - 2.2, cy - 4.5), QPointF(cx - 2.2, cy + 4.5))
        p.drawLine(QPointF(cx + 2.2, cy - 4.5), QPointF(cx + 2.2, cy + 4.5))
        p.drawLine(QPointF(cx - 4.8, cy - 1.8), QPointF(cx + 4.8, cy - 1.8))
        p.drawLine(QPointF(cx - 4.8, cy + 1.8), QPointF(cx + 4.8, cy + 1.8))

    elif kind == "folder":
        # Rounded folder outline
        path = QPainterPath()
        path.moveTo(cx - 5.0, cy - 3.5)
        path.lineTo(cx - 1.5, cy - 3.5)
        path.lineTo(cx - 0.2, cy - 2.0)
        path.lineTo(cx + 5.0, cy - 2.0)
        path.lineTo(cx + 5.0, cy + 4.0)
        path.lineTo(cx - 5.0, cy + 4.0)
        path.closeSubpath()
        p.drawPath(path)

    elif kind in ("python", "c", "cpp", "d", "csharp", "java", "lua", "js", "ts", "html"):
        # Crisp code chevrons < >
        p.drawLine(QPointF(cx - 1.8, cy - 3.2), QPointF(cx - 4.6, cy))
        p.drawLine(QPointF(cx - 4.6, cy), QPointF(cx - 1.8, cy + 3.2))
        p.drawLine(QPointF(cx + 1.8, cy - 3.2), QPointF(cx + 4.6, cy))
        p.drawLine(QPointF(cx + 4.6, cy), QPointF(cx + 1.8, cy + 3.2))

    elif kind in ("css", "json", "config"):
        # Braces / structured icon { }
        p.drawArc(QRectF(cx - 4.2, cy - 4.0, 3.6, 8.0), 90 * 16, 180 * 16)
        p.drawArc(QRectF(cx + 0.6, cy - 4.0, 3.6, 8.0), -90 * 16, 180 * 16)
        p.setBrush(QColor(fg_hex))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), 1.3, 1.3)

    else:
        # Clean document page with text lines
        p.drawRoundedRect(QRectF(cx - 4.0, cy - 4.8, 8.0, 9.6), 1.3, 1.3)
        p.drawLine(QPointF(cx - 2.0, cy - 1.2), QPointF(cx + 2.0, cy - 1.2))
        p.drawLine(QPointF(cx - 2.0, cy + 1.5), QPointF(cx + 1.2, cy + 1.5))

    p.end()
    return QIcon(pixmap)


@lru_cache(maxsize=16)
def create_outline_icon(kind: str, color_hex: str = "#9aa3af", size: int = 15) -> QIcon:
    """Draw a crisp monochrome outline icon for tabs (folder, file, code)."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pen = QPen(QColor(color_hex))
    pen.setWidthF(1.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    cx = size / 2.0
    cy = size / 2.0

    if kind == "folder":
        path = QPainterPath()
        path.moveTo(cx - 5.2, cy - 3.8)
        path.lineTo(cx - 1.5, cy - 3.8)
        path.lineTo(cx - 0.1, cy - 2.1)
        path.lineTo(cx + 5.2, cy - 2.1)
        path.lineTo(cx + 5.2, cy + 4.2)
        path.lineTo(cx - 5.2, cy + 4.2)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "code":
        p.drawLine(QPointF(cx - 1.8, cy - 3.4), QPointF(cx - 5.0, cy))
        p.drawLine(QPointF(cx - 5.0, cy), QPointF(cx - 1.8, cy + 3.4))
        p.drawLine(QPointF(cx + 1.8, cy - 3.4), QPointF(cx + 5.0, cy))
        p.drawLine(QPointF(cx + 5.0, cy), QPointF(cx + 1.8, cy + 3.4))
    else:
        p.drawRoundedRect(QRectF(cx - 4.2, cy - 5.2, 8.4, 10.4), 1.4, 1.4)
        p.drawLine(QPointF(cx - 2.0, cy - 1.4), QPointF(cx + 2.0, cy - 1.4))
        p.drawLine(QPointF(cx - 2.0, cy + 1.6), QPointF(cx + 1.2, cy + 1.6))

    p.end()
    return QIcon(pixmap)


@lru_cache(maxsize=4)
def create_search_icon(color_hex: str = "#7b8794", size: int = 15) -> QIcon:
    """Draw a clean magnifying glass icon for the search input."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pen = QPen(QColor(color_hex))
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)

    p.drawEllipse(QRectF(2.0, 2.0, 7.6, 7.6))
    p.drawLine(QPointF(8.6, 8.6), QPointF(12.8, 12.8))
    p.end()
    return QIcon(pixmap)


@lru_cache(maxsize=8)
def create_chevron_pixmap(direction: str, color_hex: str = "#7b8794", size: int = 12) -> QPixmap:
    """Draw a minimal chevron arrow ('left', 'right', or 'down') for tree branches and tab scrollers."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pen = QPen(QColor(color_hex))
    pen.setWidthF(1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    c = size / 2.0
    if direction == "down":
        p.drawLine(QPointF(c - 3.2, c - 1.5), QPointF(c, c + 1.8))
        p.drawLine(QPointF(c, c + 1.8), QPointF(c + 3.2, c - 1.5))
    elif direction == "left":
        p.drawLine(QPointF(c + 1.5, c - 3.2), QPointF(c - 1.8, c))
        p.drawLine(QPointF(c - 1.8, c), QPointF(c + 1.5, c + 3.2))
    else:
        p.drawLine(QPointF(c - 1.5, c - 3.2), QPointF(c + 1.8, c))
        p.drawLine(QPointF(c + 1.8, c), QPointF(c - 1.5, c + 3.2))

    p.end()
    return pixmap


EXTENSION_TO_BADGE: dict[str, str] = {
    ".py": "python",
    ".pyw": "python",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",
    ".d": "d",
    ".di": "d",
    ".cs": "csharp",
    ".java": "java",
    ".lua": "lua",
    ".js": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".jsx": "js",
    ".ts": "ts",
    ".tsx": "ts",
    ".html": "html",
    ".htm": "html",
    ".xml": "html",
    ".css": "css",
    ".scss": "css",
    ".json": "json",
    ".yaml": "config",
    ".yml": "config",
    ".toml": "config",
    ".ini": "config",
    ".md": "markdown",
    ".rst": "markdown",
}


class BadgeFileIconProvider(QFileIconProvider):
    """Supplies colored circular badge icons to QFileSystemModel."""

    def icon(self, arg) -> QIcon:  # type: ignore[override]
        if isinstance(arg, QFileInfo):
            if arg.isDir():
                return create_badge_icon("folder")
            name = arg.fileName()
            if name.startswith("."):
                return create_badge_icon("config")
            suffix = Path(name).suffix.lower()
            return create_badge_icon(EXTENSION_TO_BADGE.get(suffix, "file"))
        if arg == QFileIconProvider.IconType.Folder:
            return create_badge_icon("folder")
        return create_badge_icon("file")

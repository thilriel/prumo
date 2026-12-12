"""Code editor widget with Sublime-style line number gutter and active-line highlight."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygon,
    QResizeEvent,
    QShowEvent,
    QTextCursor,
    QTextFormat,
    QWheelEvent,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from prumo.core.bracket_colors import (
    analyze_brackets,
    find_enclosing_bracket_pair,
    find_matched_pair_at_cursor,
    generate_hsl_bracket_colors,
)
from prumo.core.document import Document
from prumo.core.folding import FoldRegion, compute_fold_regions
from prumo.core.syntax import CodeSyntaxHighlighter
from prumo.theme import DARK_PALETTE, ThemePalette

AUTO_CLOSE_PAIRS: dict[str, str] = {
    "(": ")",
    "[": "]",
    "{": "}",
    '"': '"',
    "'": "'",
    "`": "`",
}
CLOSING_DELIMITERS: set[str] = {")", "]", "}"}
QUOTE_CHARS: set[str] = {'"', "'", "`"}

# Bracket analysis scans the whole document after edits, while rainbow-bracket
# selections are cached for the visible viewport. These limits keep both the scan
# and the tracked bracket set bounded for very large or bracket-dense files.
MAX_BRACKET_ANALYSIS_CHARS = 1_000_000
MAX_RAINBOW_BRACKETS = 100_000
BRACKET_RECOMPUTE_DEBOUNCE_CHARS = 100_000
BRACKET_RECOMPUTE_DELAY_MS = 150
MAX_FOLD_ANALYSIS_CHARS = 1_000_000
MAX_WHITESPACE_RENDER_CHARS = 1_000_000


class LineNumberArea(QWidget):
    """Left gutter rendering line numbers and fold markers for the editor."""

    FOLD_MARKER_WIDTH = 16

    def __init__(self, editor: "CodeEditor") -> None:
        super().__init__(editor)
        self._editor = editor
        self.setMouseTracking(True)

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event: QPaintEvent) -> None:
        self._editor.paint_line_number_area(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if event.position().x() < self.width() - self.FOLD_MARKER_WIDTH:
            return
        line = self._editor.block_number_at_gutter_y(event.position().y())
        if line >= 0 and self._editor.toggle_fold_at_line(line):
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.position().x() >= self.width() - self.FOLD_MARKER_WIDTH:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()


class CodeEditor(QPlainTextEdit):
    """Plain-text code editor with gutter, active line highlight, and syntax highlighting."""

    cursor_info_changed = Signal(int, int)
    document_state_changed = Signal()
    font_size_delta_requested = Signal(int)

    def __init__(
        self,
        document_meta: Optional[Document] = None,
        palette: ThemePalette = DARK_PALETTE,
        bracket_colorization: bool = True,
        bracket_seed_hue: Optional[float] = None,
        font_size: Optional[int] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CodeEditor")
        self._palette = palette
        self._font_size = font_size if font_size is not None else self._palette.editor_font_size
        self.doc_meta = document_meta or Document()
        self._bracket_colorization = bracket_colorization
        self._bracket_seed_hue = bracket_seed_hue
        self._bracket_colors = generate_hsl_bracket_colors(
            self._palette.theme_type, seed_hue=self._bracket_seed_hue
        )
        self._bracket_depths: list[tuple[int, int]] = []
        self._pair_map: dict[int, int] = {}
        self._depth_map: dict[int, int] = {}
        self._bracket_selections: list[QTextEdit.ExtraSelection] = []
        self._bracket_selection_range: Optional[tuple[int, int]] = None
        self._fold_regions: list[FoldRegion] = []
        self._fold_regions_by_start: dict[int, FoldRegion] = {}
        self._fold_region_keys: dict[FoldRegion, tuple[str, str, int]] = {}
        self._collapsed_folds: set[tuple[str, str, int]] = set()
        self._folds_hidden = False

        self._setup_font()
        self.document().setDocumentMargin(0)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setCursorWidth(2)

        self._line_number_area = LineNumberArea(self)
        self._search_matches: list[tuple[int, int]] = []
        self._active_match_index: int = -1
        self._highlighter = CodeSyntaxHighlighter(
            self.document(),
            language=self.doc_meta.language,
            palette=self._palette,
        )
        self._bracket_recompute_timer = QTimer(self)
        self._bracket_recompute_timer.setSingleShot(True)
        self._bracket_recompute_timer.setInterval(BRACKET_RECOMPUTE_DELAY_MS)
        self._bracket_recompute_timer.timeout.connect(self._refresh_brackets_after_edit)

        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._on_cursor_position_changed)
        self.selectionChanged.connect(self._on_selection_changed)
        self.modificationChanged.connect(self._on_modification_changed)
        self.textChanged.connect(self._on_text_changed)
        self.verticalScrollBar().valueChanged.connect(self._on_viewport_changed)

        self._update_line_number_area_width(0)
        self._recompute_brackets()
        self._highlight_current_line()

    def _setup_font(self) -> None:
        font = QFont()
        font.setFamilies(
            ["JetBrains Mono", "Fira Code", "Cascadia Code", "Consolas", "DejaVu Sans Mono"]
        )
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFixedPitch(True)
        font.setPointSize(self._font_size)
        self.setFont(font)
        self.update_indentation_settings()

    def set_font_size(self, size: int) -> None:
        clamped = max(7, min(36, size))
        if clamped == self._font_size:
            return
        self._font_size = clamped
        font = self.font()
        font.setPointSize(clamped)
        self.setFont(font)
        self.update_indentation_settings()
        self._update_line_number_area_width(0)
        self._line_number_area.update()
        self.viewport().update()

    def duplicate_current_line(self) -> None:
        """Duplicate the current line (or all lines spanned by selection) right below."""
        cursor = self.textCursor()
        doc = self.document()

        if cursor.hasSelection():
            start_block = doc.findBlock(cursor.selectionStart())
            end_block = doc.findBlock(cursor.selectionEnd())
            # If selection ends right at the start of a new line, don't include that trailing line
            if cursor.selectionEnd() == end_block.position() and end_block.blockNumber() > start_block.blockNumber():
                end_block = end_block.previous()

            lines = []
            b = start_block
            while b.isValid():
                lines.append(b.text())
                if b == end_block:
                    break
                b = b.next()

            insert_text = "\n" + "\n".join(lines)
            end_pos = end_block.position() + len(end_block.text())

            cursor.beginEditBlock()
            cursor.setPosition(end_pos)
            cursor.insertText(insert_text)
            cursor.endEditBlock()
            self.setTextCursor(cursor)
            return

        col = cursor.positionInBlock()
        block = cursor.block()
        line_text = block.text()
        end_pos = block.position() + len(line_text)

        cursor.beginEditBlock()
        cursor.setPosition(end_pos)
        cursor.insertText("\n" + line_text)
        new_block = cursor.block()
        cursor.setPosition(new_block.position() + min(col, len(new_block.text())))
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def update_indentation_settings(self) -> None:
        self.setTabStopDistance(
            self.fontMetrics().horizontalAdvance(" ") * self.doc_meta.tab_size
        )

    def _indent_unit(self) -> str:
        if self.doc_meta.indent_style == "tab":
            return "\t"
        return " " * self.doc_meta.tab_size

    def set_file_path(self, path: Optional[Path]) -> None:
        self.doc_meta.path = path
        self._highlighter.set_language(self.doc_meta.language)
        self._recompute_folds()
        self.document_state_changed.emit()

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._bracket_colors = generate_hsl_bracket_colors(
            self._palette.theme_type, seed_hue=self._bracket_seed_hue
        )
        self._highlighter.set_palette(palette)
        self._bracket_selection_range = None
        self._highlight_current_line()
        self._line_number_area.update()

    def set_bracket_colorization(self, enabled: bool) -> None:
        if self._bracket_colorization != enabled:
            self._bracket_colorization = enabled
            self._recompute_brackets()
            self._highlight_current_line()
            self.viewport().update()

    def _recompute_brackets(self) -> None:
        self._bracket_selection_range = None
        if self.document().characterCount() > MAX_BRACKET_ANALYSIS_CHARS:
            self._pair_map = {}
            self._depth_map = {}
            self._bracket_depths = []
            self._bracket_selections = []
            return

        depths, pair_map, depth_map = analyze_brackets(
            self.toPlainText(), self.doc_meta.language
        )
        self._pair_map = pair_map
        self._depth_map = depth_map
        self._bracket_depths = (
            depths
            if self._bracket_colorization and len(depths) <= MAX_RAINBOW_BRACKETS
            else []
        )

    def _visible_character_range(self) -> tuple[int, int]:
        """Return the character range covered by the visible viewport."""
        viewport = self.viewport()
        top_cursor = self.cursorForPosition(QPoint(0, 0))
        bottom_cursor = self.cursorForPosition(
            QPoint(viewport.width(), max(0, viewport.height() - 1))
        )
        start_block = top_cursor.block()
        end_block = bottom_cursor.block()
        return (
            start_block.position(),
            end_block.position() + end_block.length(),
        )

    def _rebuild_bracket_selections(self) -> None:
        """Cache rainbow-bracket selections for visible blocks only."""
        if (
            not self._bracket_colorization
            or not self._bracket_depths
            or not self._bracket_colors
        ):
            self._bracket_selections = []
            self._bracket_selection_range = None
            return

        visible_range = self._visible_character_range()
        if visible_range == self._bracket_selection_range:
            return
        self._bracket_selection_range = visible_range

        start, end = visible_range
        left = bisect_left(self._bracket_depths, (start, -1))
        right = bisect_right(self._bracket_depths, (end, 1 << 30))
        doc_len = self.document().characterCount()
        num_colors = len(self._bracket_colors)
        selections: list[QTextEdit.ExtraSelection] = []
        for pos, depth in self._bracket_depths[left:right]:
            if 0 <= pos < doc_len - 1:
                extra = QTextEdit.ExtraSelection()
                extra.format.setForeground(self._bracket_colors[depth % num_colors])
                cursor = self.textCursor()
                cursor.setPosition(pos)
                cursor.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
                extra.cursor = cursor
                selections.append(extra)
        self._bracket_selections = selections

    def _on_viewport_changed(self, _value: int = 0) -> None:
        previous_range = self._bracket_selection_range
        self._rebuild_bracket_selections()
        if self._bracket_selection_range != previous_range:
            self._highlight_current_line()

    def _on_text_changed(self) -> None:
        if self.document().characterCount() > BRACKET_RECOMPUTE_DEBOUNCE_CHARS:
            # Defer the full-document scan while typing so keystrokes stay
            # responsive in large files. Bracket decorations update on idle.
            self._bracket_recompute_timer.start()
            self._pair_map = {}
            self._depth_map = {}
            self._bracket_depths = []
            self._bracket_selections = []
            self._bracket_selection_range = None
        else:
            self._bracket_recompute_timer.stop()
            self._recompute_brackets()
            self._recompute_folds()
        self._highlight_current_line()

    def _refresh_brackets_after_edit(self) -> None:
        self._recompute_brackets()
        self._recompute_folds()
        self._highlight_current_line()

    # --- Code Folding ---

    def _fold_key(self, region: FoldRegion) -> tuple[str, str, int]:
        return self._fold_region_keys.get(
            region, (region.kind, region.header, 0)
        )

    def _recompute_folds(self) -> None:
        if self.document().characterCount() > MAX_FOLD_ANALYSIS_CHARS:
            self._fold_regions = []
            self._fold_regions_by_start = {}
            self._fold_region_keys = {}
            self._collapsed_folds.clear()
            self._apply_fold_visibility()
            return

        regions = compute_fold_regions(
            self.toPlainText(),
            self.doc_meta.language,
            brace_pairs=self._pair_map,
        )
        self._fold_regions = regions
        self._fold_regions_by_start = {}
        self._fold_region_keys = {}
        occurrences: dict[tuple[str, str], int] = {}
        for region in regions:
            self._fold_regions_by_start.setdefault(region.start_line, region)
            base = (region.kind, region.header)
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            self._fold_region_keys[region] = (region.kind, region.header, occurrence)

        available_keys = set(self._fold_region_keys.values())
        self._collapsed_folds.intersection_update(available_keys)
        self._apply_fold_visibility()

    def _apply_fold_visibility(self) -> None:
        collapsed = [
            region
            for region in self._fold_regions
            if self._fold_key(region) in self._collapsed_folds
        ]
        if not collapsed and not self._folds_hidden:
            self._line_number_area.update()
            return

        document = self.document()
        block = document.firstBlock()
        while block.isValid():
            if not block.isVisible():
                block.setVisible(True)
                block.setLineCount(1)
            block = block.next()

        for region in collapsed:
            for line_number in range(region.start_line + 1, region.end_line + 1):
                block = document.findBlockByNumber(line_number)
                if block.isValid():
                    block.setVisible(False)
                    block.setLineCount(0)

        self._folds_hidden = bool(collapsed)
        document.markContentsDirty(0, document.characterCount())
        self._move_cursor_out_of_hidden_block()
        self._line_number_area.update()
        self.viewport().update()

    def _move_cursor_out_of_hidden_block(self) -> None:
        line_number = self.textCursor().blockNumber()
        block = self.document().findBlockByNumber(line_number)
        if not block.isValid() or block.isVisible():
            return
        for candidate in range(line_number, -1, -1):
            block = self.document().findBlockByNumber(candidate)
            if block.isValid() and block.isVisible():
                self.setTextCursor(QTextCursor(block))
                return

    def _ensure_cursor_block_visible(self) -> None:
        line_number = self.textCursor().blockNumber()
        block = self.document().findBlockByNumber(line_number)
        if not block.isValid() or block.isVisible():
            return

        changed = False
        for region in self._fold_regions:
            if (
                region.start_line < line_number <= region.end_line
                and self._fold_key(region) in self._collapsed_folds
            ):
                self._collapsed_folds.discard(self._fold_key(region))
                changed = True
        if changed:
            self._apply_fold_visibility()

    def _enclosing_region(self, line_number: int) -> Optional[FoldRegion]:
        best: Optional[FoldRegion] = None
        for region in self._fold_regions:
            if region.start_line < line_number <= region.end_line:
                if best is None or region.start_line > best.start_line:
                    best = region
        return best

    def _region_for_line(self, line_number: int) -> Optional[FoldRegion]:
        region = self._fold_regions_by_start.get(line_number)
        if region is not None:
            return region
        return self._enclosing_region(line_number)

    def toggle_fold_at_line(self, line_number: int) -> bool:
        region = self._fold_regions_by_start.get(line_number)
        if region is None:
            return False
        key = self._fold_key(region)
        if key in self._collapsed_folds:
            self._collapsed_folds.discard(key)
        else:
            self._collapsed_folds.add(key)
        self._apply_fold_visibility()
        return True

    def fold_current_block(self) -> None:
        region = self._region_for_line(self.textCursor().blockNumber())
        if region is not None:
            self._collapsed_folds.add(self._fold_key(region))
            self._apply_fold_visibility()

    def unfold_current_block(self) -> None:
        region = self._region_for_line(self.textCursor().blockNumber())
        if region is not None and self._fold_key(region) in self._collapsed_folds:
            self._collapsed_folds.discard(self._fold_key(region))
            self._apply_fold_visibility()

    def fold_all(self) -> None:
        self._collapsed_folds = {self._fold_key(region) for region in self._fold_regions}
        self._apply_fold_visibility()

    def unfold_all(self) -> None:
        if not self._collapsed_folds and not self._folds_hidden:
            return
        self._collapsed_folds.clear()
        self._apply_fold_visibility()

    def load_content(self, text: str, path: Optional[Path] = None) -> None:
        if path is not None:
            self.doc_meta.path = path
            self._highlighter.set_language(self.doc_meta.language)
        self.setPlainText(text)
        self.document().setModified(False)
        self.doc_meta.is_modified = False
        self.document_state_changed.emit()

    def reload_content_preserving_view(
        self,
        text: str,
        encoding: str,
        line_ending: str,
        disk_signature: Optional[tuple[int, int, int]] = None,
    ) -> None:
        """Reload externally updated file contents while preserving scroll and cursor position."""
        v_scroll = self.verticalScrollBar().value()
        h_scroll = self.horizontalScrollBar().value()
        line, col = self.cursor_line_column()

        self.doc_meta.encoding = encoding
        self.doc_meta.line_ending = line_ending
        if disk_signature is not None:
            self.doc_meta.disk_signature = disk_signature

        self.setPlainText(text)
        self.document().setModified(False)
        self.doc_meta.is_modified = False

        # Restore cursor position clamped to the new document bounds
        target_block = self.document().findBlockByNumber(
            min(line - 1, max(0, self.blockCount() - 1))
        )
        if target_block.isValid():
            target_col = min(col - 1, len(target_block.text()))
            cursor = self.textCursor()
            cursor.setPosition(target_block.position() + max(0, target_col))
            self.setTextCursor(cursor)

        self.verticalScrollBar().setValue(v_scroll)
        self.horizontalScrollBar().setValue(h_scroll)
        self.document_state_changed.emit()

    def mark_saved(self, path: Optional[Path] = None) -> None:
        if path is not None:
            self.doc_meta.path = path
            self._highlighter.set_language(self.doc_meta.language)
            self._recompute_folds()
        self.document().setModified(False)
        self.doc_meta.is_modified = False
        self.document_state_changed.emit()

    def cursor_line_column(self) -> tuple[int, int]:
        cursor = self.textCursor()
        return cursor.blockNumber() + 1, cursor.positionInBlock() + 1

    # --- Line Number Gutter ---

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        char_width = self.fontMetrics().horizontalAdvance("9")
        return 28 + char_width * digits

    def _update_line_number_area_width(self, _new_block_count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(
                0, rect.y(), self._line_number_area.width(), rect.height()
            )
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )
        if self._bracket_depths:
            self._on_viewport_changed()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._bracket_depths:
            self._on_viewport_changed()

    def block_number_at_gutter_y(self, y: float) -> int:
        """Return the document block whose gutter row contains the given y coordinate."""
        block = self.firstVisibleBlock()
        top = round(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= y:
            if block.isVisible() and bottom >= y:
                return block.blockNumber()
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
        return -1

    def paint_line_number_area(self, event: QPaintEvent) -> None:
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor(self._palette.gutter_bg))

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        bottom = top + round(self.blockBoundingRect(block).height())
        current_block = self.textCursor().blockNumber()

        base_font = self.font()
        active_font = QFont(base_font)
        active_font.setWeight(QFont.Weight.DemiBold)

        while block.isValid() and top <= event.rect().bottom():
            block_height = round(self.blockBoundingRect(block).height())
            if block.isVisible() and bottom >= event.rect().top():
                is_current = block_number == current_block
                if is_current:
                    painter.fillRect(
                        0,
                        top,
                        self._line_number_area.width(),
                        block_height,
                        QColor(self._palette.editor_active_line),
                    )
                    painter.setFont(active_font)
                    painter.setPen(QColor(self._palette.accent))
                else:
                    painter.setFont(base_font)
                    painter.setPen(QColor(self._palette.gutter_text))

                painter.drawText(
                    0,
                    top,
                    self._line_number_area.width() - 16,
                    block_height,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    str(block_number + 1),
                )

                region = self._fold_regions_by_start.get(block_number)
                if region is not None:
                    collapsed = self._fold_key(region) in self._collapsed_folds
                    marker_color = QColor(
                        self._palette.accent if collapsed else self._palette.gutter_text
                    )
                    center_x = self._line_number_area.width() - 8
                    center_y = top + block_height // 2
                    painter.save()
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(marker_color)
                    if collapsed:
                        points = [
                            QPoint(center_x - 3, center_y - 4),
                            QPoint(center_x + 3, center_y),
                            QPoint(center_x - 3, center_y + 4),
                        ]
                    else:
                        points = [
                            QPoint(center_x - 4, center_y - 3),
                            QPoint(center_x + 4, center_y - 3),
                            QPoint(center_x, center_y + 3),
                        ]
                    painter.drawPolygon(QPolygon(points))
                    painter.restore()

            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1

    # --- Search & Replace Helpers ---

    def set_search_matches(
        self, matches: list[tuple[int, int]], current_index: int = -1
    ) -> None:
        self._search_matches = matches
        self._active_match_index = current_index
        self._highlight_current_line()

    def clear_search_highlights(self) -> None:
        if self._search_matches or self._active_match_index != -1:
            self._search_matches = []
            self._active_match_index = -1
            self._highlight_current_line()

    def select_span(self, start: int, end: int) -> None:
        cursor = self.textCursor()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)
        self.centerCursor()

    def replace_span(self, start: int, end: int, replacement: str) -> None:
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(replacement)
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def replace_all_spans(self, replacements: list[tuple[int, int, str]]) -> None:
        if not replacements:
            return
        cursor = self.textCursor()
        cursor.beginEditBlock()
        for start, end, text in sorted(replacements, key=lambda item: item[0], reverse=True):
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(text)
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    # --- Active Line & Editing Helpers ---

    def _highlight_current_line(self) -> None:
        selections: list[QTextEdit.ExtraSelection] = []
        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor(self._palette.editor_active_line))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            selections.append(selection)

        if self._search_matches:
            match_bg = QColor(self._palette.accent)
            match_bg.setAlpha(60)
            active_bg = QColor(self._palette.accent)
            active_bg.setAlpha(135)

            doc_len = self.document().characterCount()
            for idx, (start, end) in enumerate(self._search_matches):
                if start < 0 or end > doc_len:
                    continue
                extra = QTextEdit.ExtraSelection()
                extra.format.setBackground(
                    active_bg if idx == self._active_match_index else match_bg
                )
                c = self.textCursor()
                c.setPosition(start)
                c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                extra.cursor = c
                selections.append(extra)

        if self._bracket_colorization and self._bracket_depths and self._bracket_colors:
            self._rebuild_bracket_selections()
            selections.extend(self._bracket_selections)

        # Highlight matching open/close pair when cursor is adjacent to (), [], {}, "", '', ``
        self._matched_pair: Optional[tuple[int, int]] = None
        if self._pair_map:
            cursor_pos = self.textCursor().position()
            matched = find_matched_pair_at_cursor(cursor_pos, self._pair_map)
            if matched is not None:
                self._matched_pair = matched
                doc_len = self.document().characterCount()
                open_pos, close_pos = matched
                pair_bg = QColor(self._palette.accent)
                pair_bg.setAlpha(65)
                for pos in (open_pos, close_pos):
                    if 0 <= pos < doc_len - 1:
                        extra = QTextEdit.ExtraSelection()
                        extra.format.setBackground(pair_bg)
                        if (
                            self._bracket_colorization
                            and pos in self._depth_map
                            and self._bracket_colors
                        ):
                            extra.format.setForeground(
                                self._bracket_colors[
                                    self._depth_map[pos] % len(self._bracket_colors)
                                ]
                            )
                        c = self.textCursor()
                        c.setPosition(pos)
                        c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
                        extra.cursor = c
                        selections.append(extra)

        self.setExtraSelections(selections)
        self._line_number_area.update()
        self.viewport().update()

    # --- Indent Guides & Active Bracket Scope Line ---

    def _leading_indent_columns(self, text: str) -> int:
        cols = 0
        tab_size = max(1, self.doc_meta.tab_size)
        for ch in text:
            if ch == " ":
                cols += 1
            elif ch == "\t":
                cols += tab_size - (cols % tab_size)
            else:
                break
        return cols

    def _paint_selection_whitespace(self, painter: QPainter, clip: QRect) -> None:
        """Draw space and tab markers only for characters inside the selection."""
        cursor = self.textCursor()
        if not cursor.hasSelection():
            return
        if self.document().characterCount() > MAX_WHITESPACE_RENDER_CHARS:
            return

        selection_start = cursor.selectionStart()
        selection_end = cursor.selectionEnd()
        space_w = self.fontMetrics().horizontalAdvance(" ")
        if space_w <= 0:
            return
        tab_stop = self.tabStopDistance()
        if tab_stop <= 0:
            tab_stop = space_w * max(1, self.doc_meta.tab_size)

        color = QColor(self._palette.text_secondary)
        color.setAlpha(200)
        painter.save()
        painter.setPen(QPen(color, 1.0))
        painter.setBrush(color)

        block = self.firstVisibleBlock()
        if not block.isValid():
            return
        geometry = self.blockBoundingGeometry(block).translated(self.contentOffset())
        top = round(geometry.top())
        height = round(self.blockBoundingRect(block).height())

        while block.isValid() and top <= clip.bottom():
            if block.isVisible() and top + height >= clip.top():
                block_start = block.position()
                text = block.text()
                start = max(selection_start, block_start)
                end = min(selection_end, block_start + len(text))
                if end > start:
                    layout = block.layout()
                    if layout is not None and layout.lineCount() > 0:
                        line = layout.lineAt(0)
                        line_start = line.textStart()
                        base_x = geometry.left()
                        center_y = int(top + height / 2)
                        for index in range(start - block_start, end - block_start):
                            ch = text[index]
                            if ch == " ":
                                x, _edge = line.cursorToX(line_start + index)
                                painter.drawEllipse(
                                    QPoint(int(base_x + x + space_w / 2), center_y),
                                    1,
                                    1,
                                )
                            elif ch == "\t":
                                x, _edge = line.cursorToX(line_start + index)
                                width = tab_stop - (x % tab_stop) if tab_stop else space_w
                                x1 = int(base_x + x) + 1
                                x2 = int(base_x + x + width) - 2
                                if x2 > x1:
                                    painter.drawLine(x1, center_y, x2, center_y)
                                    painter.drawLine(x2 - 3, center_y - 3, x2, center_y)
                                    painter.drawLine(x2 - 3, center_y + 3, x2, center_y)

            block = block.next()
            geometry = self.blockBoundingGeometry(block).translated(
                self.contentOffset()
            )
            top = round(geometry.top())
            height = round(self.blockBoundingRect(block).height())

        painter.restore()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        space_w = self.fontMetrics().horizontalAdvance(" ")
        if space_w <= 0:
            return
        tab_size = max(1, self.doc_meta.tab_size)
        offset_x = self.contentOffset().x()

        painter = QPainter(self.viewport())

        # 1. Subtle vertical indent guides for visible lines
        guide_color = QColor(self._palette.text_muted)
        guide_color.setAlpha(38)
        painter.setPen(QPen(guide_color, 1.0))

        block = self.firstVisibleBlock()
        top = round(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        bottom = top + round(self.blockBoundingRect(block).height())
        viewport_bottom = event.rect().bottom()

        while block.isValid() and top <= viewport_bottom:
            if block.isVisible() and bottom >= event.rect().top():
                text = block.text()
                if text.strip():
                    indent_cols = self._leading_indent_columns(text)
                else:
                    # Keep guides continuous through blank lines inside blocks
                    prev_b = block.previous()
                    while prev_b.isValid() and not prev_b.text().strip():
                        prev_b = prev_b.previous()
                    next_b = block.next()
                    while next_b.isValid() and not next_b.text().strip():
                        next_b = next_b.next()
                    prev_cols = (
                        self._leading_indent_columns(prev_b.text())
                        if prev_b.isValid()
                        else 0
                    )
                    next_cols = (
                        self._leading_indent_columns(next_b.text())
                        if next_b.isValid()
                        else 0
                    )
                    indent_cols = min(prev_cols, next_cols)

                level = tab_size
                while level < indent_cols:
                    x = round(offset_x + level * space_w) + 1
                    painter.drawLine(x, top, x, bottom)
                    level += tab_size

            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())

        # 2. Active bracket scope guide line connecting open & close lines (VS Code style)
        if self._pair_map and self._depth_map:
            enclosing = find_enclosing_bracket_pair(
                self.textCursor().position(), self._pair_map, self._depth_map
            )
            if enclosing is not None:
                open_pos, close_pos = enclosing
                open_block = self.document().findBlock(open_pos)
                close_block = self.document().findBlock(close_pos)
                if (
                    open_block.isValid()
                    and close_block.isValid()
                    and open_block.isVisible()
                    and close_block.isVisible()
                    and close_block.blockNumber() > open_block.blockNumber()
                ):
                    open_indent = self._leading_indent_columns(open_block.text())
                    close_indent = self._leading_indent_columns(close_block.text())
                    guide_col = min(open_indent, close_indent)
                    x = round(offset_x + guide_col * space_w) + 1

                    open_geom = self.blockBoundingGeometry(open_block).translated(
                        self.contentOffset()
                    )
                    close_geom = self.blockBoundingGeometry(close_block).translated(
                        self.contentOffset()
                    )
                    y_start = max(0, round(open_geom.bottom()))
                    y_end = min(self.viewport().height(), round(close_geom.top()))

                    if y_end > y_start:
                        if (
                            self._bracket_colorization
                            and open_pos in self._depth_map
                            and self._bracket_colors
                        ):
                            scope_color = QColor(
                                self._bracket_colors[
                                    self._depth_map[open_pos] % len(self._bracket_colors)
                                ]
                            )
                            scope_color.setAlpha(170)
                        else:
                            scope_color = QColor(self._palette.accent)
                            scope_color.setAlpha(165)

                        painter.setPen(QPen(scope_color, 1.0))
                        painter.drawLine(x, y_start, x, y_end)

        # 3. Clean 1px border around matched open/close delimiter (avoids Qt OutlinePen seam bug)
        matched_pair = getattr(self, "_matched_pair", None)
        if matched_pair is not None:
            doc_len = self.document().characterCount()
            border_color = QColor(self._palette.accent)
            border_color.setAlpha(200)
            painter.setPen(QPen(border_color, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            vp_rect = self.viewport().rect()
            for pos in matched_pair:
                if 0 <= pos < doc_len - 1:
                    c1 = self.textCursor()
                    c1.setPosition(pos)
                    r1 = self.cursorRect(c1)
                    c2 = self.textCursor()
                    c2.setPosition(pos + 1)
                    r2 = self.cursorRect(c2)
                    if r1.top() == r2.top() and r2.left() > r1.left():
                        box = QRect(
                            r1.left(),
                            r1.top(),
                            r2.left() - r1.left() - 1,
                            r1.height() - 1,
                        )
                        if vp_rect.intersects(box):
                            painter.drawRect(box)

        # 4. Space/tab markers, limited to characters inside the selection
        self._paint_selection_whitespace(painter, event.rect())

        painter.end()

    def _on_cursor_position_changed(self) -> None:
        self._ensure_cursor_block_visible()
        self._highlight_current_line()
        line, col = self.cursor_line_column()
        self.cursor_info_changed.emit(line, col)

    def _on_selection_changed(self) -> None:
        self.viewport().update()

    def _on_modification_changed(self, modified: bool) -> None:
        self.doc_meta.is_modified = modified
        self.document_state_changed.emit()

    def _char_around_cursor(self) -> tuple[str, str]:
        cursor = self.textCursor()
        block_text = cursor.block().text()
        col = cursor.positionInBlock()
        prev_ch = block_text[col - 1] if col > 0 else ""
        next_ch = block_text[col] if col < len(block_text) else ""
        return prev_ch, next_ch

    def _should_increase_indent(self, line_before_cursor: str) -> bool:
        stripped = line_before_cursor.rstrip()
        if not stripped:
            return False
        if stripped[-1] in ("{", "(", "[", ":"):
            return True
        if self.doc_meta.language == "Lua":
            if re.search(r"\b(then|do|else|repeat)\s*$", stripped):
                return True
            if re.search(r"\bfunction\b[^)]*\)\s*$", stripped):
                return True
        return False

    def _indent_selected_lines(self, unindent: bool = False) -> None:
        cursor = self.textCursor()
        doc = self.document()
        has_sel = cursor.hasSelection()

        if has_sel:
            sel_start = cursor.selectionStart()
            sel_end = cursor.selectionEnd()
            start_block = doc.findBlock(sel_start)
            end_block = doc.findBlock(sel_end)
            if sel_end == end_block.position() and end_block.blockNumber() > start_block.blockNumber():
                end_block = end_block.previous()
        else:
            start_block = cursor.block()
            end_block = start_block

        indent_unit = self._indent_unit()
        tab_size = max(1, self.doc_meta.tab_size)

        cursor.beginEditBlock()
        block = start_block
        while block.isValid():
            line_cursor = QTextCursor(block)
            line_text = block.text()
            if unindent:
                if line_text.startswith("\t"):
                    line_cursor.movePosition(
                        QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, 1
                    )
                    line_cursor.removeSelectedText()
                else:
                    spaces = len(line_text) - len(line_text.lstrip(" "))
                    to_remove = min(spaces, tab_size)
                    if to_remove > 0:
                        line_cursor.movePosition(
                            QTextCursor.MoveOperation.Right,
                            QTextCursor.MoveMode.KeepAnchor,
                            to_remove,
                        )
                        line_cursor.removeSelectedText()
            else:
                if line_text or start_block == end_block:
                    line_cursor.insertText(indent_unit)

            if block == end_block:
                break
            block = block.next()
        cursor.endEditBlock()

        if has_sel:
            new_cursor = self.textCursor()
            new_cursor.setPosition(start_block.position())
            new_cursor.setPosition(
                end_block.position() + len(end_block.text()),
                QTextCursor.MoveMode.KeepAnchor,
            )
            self.setTextCursor(new_cursor)

    def _delete_indentation_step(self, cursor: QTextCursor) -> bool:
        """Remove leading whitespace back to the previous tab stop."""
        if cursor.hasSelection():
            return False

        text = cursor.block().text()
        col = cursor.positionInBlock()
        if col <= 0:
            return False

        leading_len = len(text) - len(text.lstrip(" \t"))
        if col > leading_len:
            return False

        tab_size = max(1, self.doc_meta.tab_size)
        columns: list[int] = []
        column = 0
        for ch in text[:col]:
            if ch == "\t":
                column += tab_size - (column % tab_size)
            else:
                column += 1
            columns.append(column)

        target_column = ((columns[-1] - 1) // tab_size) * tab_size
        index = col - 1
        while index >= 0 and columns[index] > target_column:
            index -= 1
        remove_count = col - (index + 1)
        if remove_count <= 0:
            return False

        cursor.beginEditBlock()
        cursor.movePosition(
            QTextCursor.MoveOperation.Left,
            QTextCursor.MoveMode.KeepAnchor,
            remove_count,
        )
        cursor.removeSelectedText()
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        text = event.text()
        mods = event.modifiers()

        # Ctrl+D -> duplicate current line (or selected lines)
        if key == Qt.Key.Key_D and mods == Qt.KeyboardModifier.ControlModifier:
            self.duplicate_current_line()
            return

        # Shift+Tab -> unindent current line or all selected lines
        if key == Qt.Key.Key_Backtab or (
            key == Qt.Key.Key_Tab and mods == Qt.KeyboardModifier.ShiftModifier
        ):
            self._indent_selected_lines(unindent=True)
            return

        # Tab -> block indent when there is a selection, otherwise insert indent unit
        if key == Qt.Key.Key_Tab and not mods:
            if self.textCursor().hasSelection():
                self._indent_selected_lines(unindent=False)
            else:
                self.insertPlainText(self._indent_unit())
            return

        # Smart Backspace: delete matching empty pair at once (e.g. {}, [], (), "")
        if key == Qt.Key.Key_Backspace and not mods:
            cursor = self.textCursor()
            if not cursor.hasSelection():
                if self._delete_indentation_step(cursor):
                    return
                prev_ch, next_ch = self._char_around_cursor()
                if prev_ch in AUTO_CLOSE_PAIRS and AUTO_CLOSE_PAIRS[prev_ch] == next_ch:
                    cursor.beginEditBlock()
                    cursor.deletePreviousChar()
                    cursor.deleteChar()
                    cursor.endEditBlock()
                    self.setTextCursor(cursor)
                    return

        # Smart Enter: context-aware auto-indentation + empty bracket pair expansion
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not mods:
            cursor = self.textCursor()
            current_line = cursor.block().text()
            col = cursor.positionInBlock()
            line_before = current_line[:col]
            leading_ws = current_line[: len(current_line) - len(current_line.lstrip(" \t"))]
            prev_ch, next_ch = self._char_around_cursor()
            if (
                not cursor.hasSelection()
                and prev_ch in ("{", "[", "(")
                and AUTO_CLOSE_PAIRS[prev_ch] == next_ch
            ):
                indent = self._indent_unit()
                cursor.beginEditBlock()
                cursor.insertText(f"\n{leading_ws}{indent}\n{leading_ws}")
                cursor.movePosition(QTextCursor.MoveOperation.Up)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfLine)
                cursor.endEditBlock()
                self.setTextCursor(cursor)
                return

            extra_indent = (
                self._indent_unit() if self._should_increase_indent(line_before) else ""
            )
            super().keyPressEvent(event)
            new_indent = leading_ws + extra_indent
            if new_indent:
                self.insertPlainText(new_indent)
            return

        # Skip over an already-present closing bracket/quote
        if text and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
            cursor = self.textCursor()
            prev_ch, next_ch = self._char_around_cursor()

            if text in CLOSING_DELIMITERS and not cursor.hasSelection() and next_ch == text:
                cursor.movePosition(QTextCursor.MoveOperation.Right)
                self.setTextCursor(cursor)
                return

            if text in AUTO_CLOSE_PAIRS:
                closing = AUTO_CLOSE_PAIRS[text]

                # Wrap selected text with the pair
                if cursor.hasSelection():
                    selected = cursor.selectedText()
                    cursor.beginEditBlock()
                    cursor.insertText(f"{text}{selected}{closing}")
                    cursor.endEditBlock()
                    self.setTextCursor(cursor)
                    return

                # Quotes: skip over if already before same quote, or don't pair apostrophe in words
                if text in QUOTE_CHARS:
                    if next_ch == text:
                        cursor.movePosition(QTextCursor.MoveOperation.Right)
                        self.setTextCursor(cursor)
                        return
                    if text == "'" and (prev_ch.isalnum() or prev_ch == "_"):
                        super().keyPressEvent(event)
                        return

                # Insert opening + closing pair and place cursor in between
                cursor.beginEditBlock()
                cursor.insertText(f"{text}{closing}")
                cursor.movePosition(QTextCursor.MoveOperation.Left)
                cursor.endEditBlock()
                self.setTextCursor(cursor)
                return

        super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.font_size_delta_requested.emit(1)
            elif delta < 0:
                self.font_size_delta_requested.emit(-1)
            event.accept()
            return
        super().wheelEvent(event)

"""Multi-language syntax highlighter with full support for C, C++, D, C#, JS, HTML, CSS, Java, Python, and Lua."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from prumo.theme import DARK_PALETTE, ThemePalette


# Syntax highlighting builds regex matches for every visible block. Skip it for
# very large documents so opening them stays fast and memory usage bounded.
MAX_SYNTAX_HIGHLIGHT_CHARS = 2_000_000


def _make_format(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(color))
    if bold:
        fmt.setFontWeight(QFont.Weight.Bold)
    if italic:
        fmt.setFontItalic(True)
    return fmt


LANGUAGE_KEYWORDS: dict[str, list[str]] = {
    "C": [
        "auto", "break", "case", "const", "continue", "default", "do", "else",
        "enum", "extern", "for", "goto", "if", "inline", "register", "restrict",
        "return", "sizeof", "static", "struct", "switch", "typedef", "union",
        "volatile", "while", "NULL",
    ],
    "C++": [
        "alignas", "alignof", "and", "asm", "auto", "break", "case", "catch",
        "class", "concept", "const", "consteval", "constexpr", "constinit",
        "const_cast", "continue", "co_await", "co_return", "co_yield", "decltype",
        "default", "delete", "do", "dynamic_cast", "else", "enum", "explicit",
        "export", "extern", "false", "final", "for", "friend", "goto", "if",
        "inline", "mutable", "namespace", "new", "noexcept", "not", "nullptr",
        "operator", "or", "override", "private", "protected", "public", "register",
        "reinterpret_cast", "requires", "return", "sizeof", "static", "static_assert",
        "static_cast", "struct", "switch", "template", "this", "thread_local",
        "throw", "true", "try", "typedef", "typeid", "typename", "union", "using",
        "virtual", "volatile", "while",
    ],
    "D": [
        "abstract", "alias", "align", "asm", "assert", "auto", "body", "break",
        "case", "cast", "catch", "class", "const", "continue", "debug", "default",
        "delegate", "delete", "deprecated", "do", "else", "enum", "export",
        "extern", "false", "final", "finally", "for", "foreach", "foreach_reverse",
        "function", "goto", "if", "immutable", "import", "in", "inout", "interface",
        "invariant", "is", "lazy", "macro", "mixin", "module", "new", "nothrow",
        "null", "out", "override", "package", "pragma", "private", "protected",
        "public", "pure", "ref", "return", "scope", "shared", "static", "struct",
        "super", "switch", "synchronized", "template", "this", "throw", "true",
        "try", "typeid", "typeof", "union", "unittest", "version", "while", "with",
    ],
    "C#": [
        "abstract", "as", "async", "await", "base", "break", "case", "catch",
        "checked", "class", "const", "continue", "default", "delegate", "do",
        "else", "enum", "event", "explicit", "extern", "false", "finally", "fixed",
        "for", "foreach", "get", "goto", "if", "implicit", "in", "init", "interface",
        "internal", "is", "lock", "namespace", "new", "null", "operator", "out",
        "override", "params", "partial", "private", "protected", "public",
        "readonly", "record", "ref", "required", "return", "sealed", "set",
        "sizeof", "stackalloc", "static", "struct", "switch", "this", "throw",
        "true", "try", "typeof", "unchecked", "unsafe", "using", "var", "virtual",
        "volatile", "where", "while", "yield",
    ],
    "Java": [
        "abstract", "assert", "break", "case", "catch", "class", "const",
        "continue", "default", "do", "else", "enum", "extends", "false", "final",
        "finally", "for", "goto", "if", "implements", "import", "instanceof",
        "interface", "native", "new", "null", "package", "permits", "private",
        "protected", "public", "record", "return", "sealed", "static", "strictfp",
        "super", "switch", "synchronized", "this", "throw", "throws", "transient",
        "true", "try", "var", "volatile", "while", "yield",
    ],
    "JavaScript": [
        "async", "await", "break", "case", "catch", "class", "const", "continue",
        "debugger", "default", "delete", "do", "else", "export", "extends",
        "false", "finally", "for", "from", "function", "get", "if", "import",
        "in", "instanceof", "let", "new", "null", "of", "return", "set", "static",
        "super", "switch", "this", "throw", "true", "try", "typeof", "undefined",
        "var", "void", "while", "with", "yield",
    ],
    "TypeScript": [
        "any", "as", "async", "await", "boolean", "break", "case", "catch",
        "class", "const", "continue", "default", "do", "else", "enum", "export",
        "extends", "false", "finally", "for", "from", "function", "if",
        "implements", "import", "in", "interface", "let", "new", "null", "number",
        "of", "private", "protected", "public", "readonly", "return", "static",
        "string", "super", "switch", "this", "throw", "true", "try", "type",
        "typeof", "undefined", "var", "void", "while",
    ],
    "Python": [
        "False", "None", "True", "and", "as", "assert", "async", "await",
        "break", "class", "continue", "def", "del", "elif", "else", "except",
        "finally", "for", "from", "global", "if", "import", "in", "is",
        "lambda", "nonlocal", "not", "or", "pass", "raise", "return", "try",
        "while", "with", "yield", "match", "case",
    ],
    "Lua": [
        "and", "break", "do", "else", "elseif", "end", "false", "for",
        "function", "goto", "if", "in", "local", "nil", "not", "or",
        "repeat", "return", "then", "true", "until", "while",
    ],
    "Rust": [
        "as", "async", "await", "break", "const", "continue", "crate", "else",
        "enum", "extern", "false", "fn", "for", "if", "impl", "in", "let",
        "loop", "match", "mod", "move", "mut", "pub", "ref", "return", "self",
        "Self", "static", "struct", "super", "trait", "true", "type", "unsafe",
        "use", "where", "while",
    ],
    "Go": [
        "break", "case", "chan", "const", "continue", "default", "defer", "else",
        "fallthrough", "for", "func", "go", "goto", "if", "import", "interface",
        "map", "package", "range", "return", "select", "struct", "switch", "type",
        "var", "true", "false", "nil",
    ],
}

LANGUAGE_TYPES: dict[str, list[str]] = {
    "C": [
        "void", "char", "short", "int", "long", "float", "double", "signed",
        "unsigned", "bool", "_Bool", "size_t", "ssize_t", "ptrdiff_t",
        "int8_t", "int16_t", "int32_t", "int64_t", "uint8_t", "uint16_t",
        "uint32_t", "uint64_t", "FILE",
    ],
    "C++": [
        "void", "bool", "char", "char8_t", "char16_t", "char32_t", "wchar_t",
        "short", "int", "long", "float", "double", "signed", "unsigned",
        "size_t", "int8_t", "int16_t", "int32_t", "int64_t", "uint8_t",
        "uint16_t", "uint32_t", "uint64_t", "string", "vector", "map",
        "unordered_map", "set", "unique_ptr", "shared_ptr", "optional", "std",
    ],
    "D": [
        "void", "bool", "byte", "ubyte", "short", "ushort", "int", "uint",
        "long", "ulong", "cent", "ucent", "float", "double", "real", "char",
        "wchar", "dchar", "string", "wstring", "dstring", "size_t", "ptrdiff_t",
    ],
    "C#": [
        "bool", "byte", "sbyte", "char", "decimal", "double", "float", "int",
        "uint", "nint", "nuint", "long", "ulong", "short", "ushort", "object",
        "string", "dynamic", "void", "Task", "List", "Dictionary", "IEnumerable",
    ],
    "Java": [
        "boolean", "byte", "char", "short", "int", "long", "float", "double",
        "void", "String", "Object", "Integer", "Long", "Double", "Boolean",
        "List", "Map", "Set", "ArrayList", "HashMap", "Optional", "System",
    ],
    "Python": [
        "int", "float", "str", "bool", "bytes", "list", "dict", "set", "tuple",
        "object", "type", "self", "cls", "Exception", "Optional", "Any",
    ],
    "Lua": [
        "self", "_G", "_VERSION", "math", "string", "table", "io", "os",
        "coroutine", "debug", "package", "utf8",
    ],
    "JavaScript": [
        "Array", "Object", "String", "Number", "Boolean", "Promise", "Map",
        "Set", "Date", "RegExp", "Error", "JSON", "Math", "console", "window",
        "document",
    ],
}


class CodeSyntaxHighlighter(QSyntaxHighlighter):
    """Multi-language syntax highlighter with single-line and multi-line block comment support."""

    def __init__(
        self,
        document: QTextDocument,
        language: str = "Plain Text",
        palette: ThemePalette = DARK_PALETTE,
    ) -> None:
        super().__init__(document)
        self._palette = palette
        self._language = language
        self._rules: list[tuple[QRegularExpression, QTextCharFormat]] = []
        self._block_comment_start: Optional[QRegularExpression] = None
        self._block_comment_end: Optional[QRegularExpression] = None
        self._comment_fmt = _make_format(self._palette.syntax_comment, italic=False)
        self._build_rules()

    def set_language(self, language: str) -> None:
        if language != self._language:
            self._language = language
            self._build_rules()
            self.rehighlight()

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._comment_fmt = _make_format(self._palette.syntax_comment, italic=False)
        self._build_rules()
        self.rehighlight()

    def _build_rules(self) -> None:
        p = self._palette
        self._rules.clear()
        self._block_comment_start = None
        self._block_comment_end = None

        if self._language == "Plain Text":
            return

        keyword_fmt = _make_format(p.syntax_keyword)
        type_fmt = _make_format(p.syntax_type)
        string_fmt = _make_format(p.syntax_string)
        comment_fmt = self._comment_fmt
        number_fmt = _make_format(p.syntax_number)
        func_fmt = _make_format(p.syntax_function)
        tag_fmt = _make_format(p.syntax_tag)
        attr_fmt = _make_format(p.syntax_attribute)

        if self._language in ("HTML", "XML"):
            self._rules.append((QRegularExpression(r"<!DOCTYPE[^>]*>"), type_fmt))
            self._rules.append((QRegularExpression(r"</?[A-Za-z0-9\-:]+"), tag_fmt))
            self._rules.append((QRegularExpression(r"/?>"), tag_fmt))
            self._rules.append((QRegularExpression(r"\b[A-Za-z0-9\-:]+(?=\s*=)"), attr_fmt))
            self._rules.append((QRegularExpression(r'"[^"]*"'), string_fmt))
            self._rules.append((QRegularExpression(r"'[^']*'"), string_fmt))
            self._block_comment_start = QRegularExpression(r"<!--")
            self._block_comment_end = QRegularExpression(r"-->")
            return

        if self._language == "JSON":
            self._rules.append((QRegularExpression(r'"[^"\\]*(?:\\.[^"\\]*)*"(?=\s*:)'), attr_fmt))
            self._rules.append((QRegularExpression(r':\s*("[^"\\]*(?:\\.[^"\\]*)*")'), string_fmt))
            self._rules.append((QRegularExpression(r"\b(true|false|null)\b"), keyword_fmt))
            self._rules.append((QRegularExpression(r"\b-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b"), number_fmt))
            return

        if self._language in ("CSS", "SCSS"):
            self._rules.append((QRegularExpression(r"@[A-Za-z\-]+"), keyword_fmt))
            self._rules.append((QRegularExpression(r"[.#][A-Za-z0-9_\-]+"), func_fmt))
            self._rules.append((QRegularExpression(r"\b[A-Za-z\-]+(?=\s*:)"), attr_fmt))
            self._rules.append((QRegularExpression(r"#[0-9A-Fa-f]{3,8}\b"), number_fmt))
            self._rules.append((QRegularExpression(r"\b\d+(?:\.\d+)?(?:px|em|rem|%|vh|vw|s|ms|deg|fr)?\b"), number_fmt))
            self._rules.append((QRegularExpression(r'"[^"]*"'), string_fmt))
            self._rules.append((QRegularExpression(r"'[^']*'"), string_fmt))
            self._block_comment_start = QRegularExpression(r"/\*")
            self._block_comment_end = QRegularExpression(r"\*/")
            return

        # Preprocessor directives for C / C++ / C#
        if self._language in ("C", "C++", "C#"):
            self._rules.append((QRegularExpression(r"^\s*#\s*[A-Za-z_][A-Za-z0-9_]*"), tag_fmt))

        # Decorators / Annotations / Attributes (@foo) for Python, Java, D
        if self._language in ("Python", "Java", "D"):
            self._rules.append((QRegularExpression(r"@[A-Za-z_][A-Za-z0-9_.]*"), tag_fmt))

        # Built-in / standard types
        types = LANGUAGE_TYPES.get(self._language, [])
        if types:
            self._rules.append((QRegularExpression(r"\b(" + "|".join(types) + r")\b"), type_fmt))

        # Language keywords
        keywords = LANGUAGE_KEYWORDS.get(self._language, [])
        if keywords:
            self._rules.append((QRegularExpression(r"\b(" + "|".join(keywords) + r")\b"), keyword_fmt))

        # Function calls / definitions
        self._rules.append((QRegularExpression(r"\b[A-Za-z_][A-Za-z0-9_]*(?=\s*\()"), func_fmt))

        # Numbers (hex, binary, floats, ints)
        self._rules.append((QRegularExpression(r"\b0[xX][0-9A-Fa-f_]+\b"), number_fmt))
        self._rules.append((QRegularExpression(r"\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?[fFdDlLuU]*\b"), number_fmt))

        # Strings
        self._rules.append((QRegularExpression(r'"[^"\\]*(?:\\.[^"\\]*)*"'), string_fmt))
        self._rules.append((QRegularExpression(r"'[^'\\]*(?:\\.[^'\\]*)*'"), string_fmt))
        if self._language in ("JavaScript", "TypeScript", "D"):
            self._rules.append((QRegularExpression(r"`[^`\\]*(?:\\.[^`\\]*)*`"), string_fmt))
        if self._language in ("C", "C++"):
            self._rules.append((QRegularExpression(r"<[A-Za-z0-9_./\-]+>"), string_fmt))

        # Comments (single-line + multi-line)
        if self._language in ("Python", "Shell", "YAML", "TOML"):
            self._rules.append((QRegularExpression(r"#[^\n]*"), comment_fmt))
        elif self._language == "Lua":
            self._rules.append((QRegularExpression(r"--(?!\[\[)[^\n]*"), comment_fmt))
            self._block_comment_start = QRegularExpression(r"--\[\[")
            self._block_comment_end = QRegularExpression(r"\]\]")
        else:
            self._rules.append((QRegularExpression(r"//[^\n]*"), comment_fmt))
            self._block_comment_start = QRegularExpression(r"/\*")
            self._block_comment_end = QRegularExpression(r"\*/")

    def highlightBlock(self, text: str) -> None:
        if self.document().characterCount() > MAX_SYNTAX_HIGHLIGHT_CHARS:
            return

        for regex, fmt in self._rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                match = it.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)

        if self._block_comment_start is None or self._block_comment_end is None:
            return

        self.setCurrentBlockState(0)
        start_index = 0
        if self.previousBlockState() != 1:
            start_match = self._block_comment_start.match(text)
            start_index = start_match.capturedStart() if start_match.hasMatch() else -1

        while start_index >= 0:
            end_match = self._block_comment_end.match(text, start_index + 1)
            if end_match.hasMatch():
                end_index = end_match.capturedEnd()
                comment_len = end_index - start_index
            else:
                self.setCurrentBlockState(1)
                comment_len = len(text) - start_index
                end_index = len(text)

            self.setFormat(start_index, comment_len, self._comment_fmt)
            next_match = self._block_comment_start.match(text, end_index)
            start_index = next_match.capturedStart() if next_match.hasMatch() else -1

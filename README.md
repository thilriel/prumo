# Prumo

A lightweight, native cross-platform code editor for **Linux** and **Windows**, built with **Python** and **PySide6**.

## Features

- **Clean, modular UI:** rounded top tabs, right-side **`Project`** panel with fast recursive file search (`Search files...`), color-coded circular file badges, folders-first sorting, and dotfile visibility (`.editorconfig`, `.gitattributes`, `.gitignore`, etc.).
- **Tab management:** right-click a tab to **Close**, **Close Others**, **Close to the Right**, or **Close to the Left**.
- **Code folding:** collapse and expand functions, classes, brace blocks, Python indentation blocks, Lua keyword blocks, and HTML/XML tags. Click gutter chevrons, use the **View** menu, or press `Ctrl+Shift+[` / `Ctrl+Shift+]`; fold/unfold all is also available.
- **Whitespace markers:** selecting text displays spaces and tabs as visible markers inside the selection so trailing or unintended whitespace is easy to spot.
- **Project management:** right-click context menu (create, rename, move, delete), drag-and-drop with drop target highlighting, automatic 1-second refresh, and optional **Git status colors** (ignored, modified, and added).
- **Repository tab colors:** when a folder contains multiple repositories, files from each repository get a distinct tab color and icon tint so tabs are easy to tell apart. Toggle it from **Settings → Repository Tab Colors**.
- **Code editing:**
  - Syntax highlighting for C, C++, D, C#, JavaScript/TypeScript, HTML, CSS, Java, Python, Lua, JSON, and more.
  - Native **`.editorconfig`** and **`.gitattributes`** support, with automatic **encoding** (`UTF-8`, `UTF-8 BOM`, `Latin-1`, `UTF-16`) and **line ending** (`LF`, `CRLF`, `CR`) detection and status bar display.
  - Auto-closing pairs (`{}`, `[]`, `()`, `""`, `''`, `` `` ``), matching delimiter highlight, vertical indent & active scope guides, and toggleable **Rainbow Bracket Pairs (HSL)**.
  - Context-aware auto-indentation (`Enter`), block indent/unindent (`Tab` / `Shift+Tab`), smart backspace in leading indentation (removes to the previous tab stop), line duplication (`Ctrl+D`), and font zoom (`Ctrl+Scroll` / `Ctrl+0`).
  - Large-file safeguards: expensive syntax highlighting, bracket analysis, and rainbow-bracket decorations are skipped above size limits to keep opening big files fast and memory-safe. Rainbow brackets render only visible lines, and bracket analysis is deferred while typing in large files.
  - VS Code–style Find & Replace (`Ctrl+F` / `Ctrl+H`) with *Match Case*, *Whole Word*, and *Regex*.
- **JSON themes:** 11 built-in dark and light themes in `themes/` (**Potatismos** by default), live switching, and hot reload without restarting.

## Project Structure

```text
prumo/
├── assets/          # Application icons (.png and .ico)
├── prumo/           # Application source code
│   ├── core/        # Document model, I/O, Git, EditorConfig, search, settings, syntax, folding
│   ├── theme/       # Palette tokens, JSON theme loader, QSS builder
│   └── ui/          # Decoupled Qt UI widgets
├── scripts/         # Cross-platform PyInstaller build & Linux install scripts
├── themes/          # Editable JSON color themes
├── main.py          # Entry point
├── pyproject.toml
└── requirements.txt
```

## Running from Source

```bash
pip install -r requirements.txt
python3 main.py
```

Open a folder or file directly from the terminal:

```bash
python3 main.py .
python3 main.py file.py
```

## Building & Installing

### Build standalone executable (Linux or Windows)

```bash
pip install pyinstaller
python3 scripts/build.py
```

This creates `dist/prumo` (Linux) or `dist/prumo.exe` (Windows) alongside an editable `dist/themes/` folder.

### Install on Linux

System-wide install to `/opt/prumo` (symlinks `/usr/local/bin/prumo` and registers `/usr/share/applications/prumo.desktop`):

```bash
./scripts/install_linux.sh
```

Or user-local install without `sudo`:

```bash
PRUMO_INSTALL_DIR="$HOME/Apps/prumo" ./scripts/install_linux.sh
```

Once installed, run from any directory:

```bash
prumo .          # open current directory as project
prumo test.txt   # open or create test.txt
```

#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_DIR="${PRUMO_INSTALL_DIR:-/opt/prumo}"

BINARY_SRC="$PROJECT_DIR/dist/prumo"
THEMES_SRC="$PROJECT_DIR/dist/themes"
ICON_SRC="$PROJECT_DIR/assets/prumo-icon.png"

if [[ ! -f "$BINARY_SRC" ]]; then
    echo "Error: executable '$BINARY_SRC' not found."
    echo "Build it first with: python3 scripts/build.py"
    exit 1
fi

if [[ ! -d "$THEMES_SRC" ]]; then
    THEMES_SRC="$PROJECT_DIR/themes"
fi

# Choose system-wide paths (/opt/prumo) or user-local paths when installing under $HOME
if [[ "$INSTALL_DIR" == "$HOME"* ]]; then
    BIN_DIR="$HOME/.local/bin"
    DESKTOP_DIR="$HOME/.local/share/applications"
    SUDO=""
else
    BIN_DIR="/usr/local/bin"
    DESKTOP_DIR="/usr/share/applications"
    SUDO=""
    if [[ $EUID -ne 0 ]]; then
        SUDO="sudo"
    fi
fi

echo "Installing Prumo to $INSTALL_DIR..."
$SUDO mkdir -p "$INSTALL_DIR"
$SUDO cp -f "$BINARY_SRC" "$INSTALL_DIR/prumo"
$SUDO chmod +x "$INSTALL_DIR/prumo"

if [[ -d "$THEMES_SRC" ]]; then
    $SUDO rm -rf "$INSTALL_DIR/themes"
    $SUDO cp -r "$THEMES_SRC" "$INSTALL_DIR/themes"
fi

if [[ -f "$ICON_SRC" ]]; then
    $SUDO cp -f "$ICON_SRC" "$INSTALL_DIR/prumo-icon.png"
fi

# Create symlink in PATH
$SUDO mkdir -p "$BIN_DIR"
$SUDO ln -sf "$INSTALL_DIR/prumo" "$BIN_DIR/prumo"

# Ensure ~/.local/bin is in PATH for user-local installs
if [[ "$BIN_DIR" == "$HOME/.local/bin" && ":$PATH:" != *":$BIN_DIR:"* ]]; then
    SHELL_RC="$HOME/.bashrc"
    if [[ "${SHELL:-}" == *"zsh" ]]; then
        SHELL_RC="$HOME/.zshrc"
    fi
    if ! grep -qs 'export PATH="$HOME/.local/bin:$PATH"' "$SHELL_RC" 2>/dev/null; then
        echo '' >> "$SHELL_RC"
        echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$SHELL_RC"
        echo "Added '$BIN_DIR' to $SHELL_RC (restart your shell or run: source $SHELL_RC)"
    fi
fi

# Register .desktop launcher entry with the Prumo icon
$SUDO mkdir -p "$DESKTOP_DIR"
$SUDO tee "$DESKTOP_DIR/prumo.desktop" >/dev/null <<EOF
[Desktop Entry]
Type=Application
Name=Prumo
Comment=Lightweight cross-platform code editor
Exec=$INSTALL_DIR/prumo %F
Icon=$INSTALL_DIR/prumo-icon.png
Terminal=false
Categories=Development;TextEditor;
EOF

echo ""
echo "Installation complete!"
echo "  Install directory: $INSTALL_DIR"
echo "  CLI command:       $BIN_DIR/prumo"
echo "  Desktop entry:     $DESKTOP_DIR/prumo.desktop"
echo ""
echo "Usage examples:"
echo "  prumo .           # open current directory as project"
echo "  prumo test.txt    # open or create test.txt"

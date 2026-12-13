#!/bin/sh
# One-line installer for PlumbStudio on macOS and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | sh
#
# Uninstall:
#   curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | sh -s -- --uninstall
#
# What it does: downloads the PlumbStudio wheel from GitHub Releases, checks its
# SHA-256 against the release's SHA256SUMS.txt, installs it with the Qt 6 GUI
# extras into its own virtual environment, links `plumbstudio` and
# `plumbstudio-gui` into ~/.local/bin, adds a desktop entry on Linux, and
# checks that the installed version runs. No sudo needed.
#
# Settings (environment variables):
#   PLUMBSTUDIO_VERSION       release to install (default 1.2.0)
#   PLUMBSTUDIO_HOME          install folder (default ~/.local/share/plumbstudio)
#   PLUMBSTUDIO_BIN_DIR       where the launchers go (default ~/.local/bin)
#   PLUMBSTUDIO_PYTHON        Python 3.11+ interpreter to use (default: python3)
#   PLUMBSTUDIO_RELEASE_BASE  URL or local folder holding the release assets

set -eu

REPO="plumbnote/plumbstudio"
VERSION="${PLUMBSTUDIO_VERSION:-1.2.0}"
VERSION="${VERSION#v}"
TAG="v${VERSION}"
RELEASE_BASE="${PLUMBSTUDIO_RELEASE_BASE:-https://github.com/${REPO}/releases/download/${TAG}}"
APP_HOME="${PLUMBSTUDIO_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/plumbstudio}"
BIN_DIR="${PLUMBSTUDIO_BIN_DIR:-$HOME/.local/bin}"
DESKTOP_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/applications/plumbstudio.desktop"
WHEEL="plumbstudio-${VERSION}-py3-none-any.whl"
# Symlinks and the desktop entry need an absolute path.
case "$APP_HOME" in /*) ;; *) APP_HOME="$(pwd)/$APP_HOME" ;; esac
case "$BIN_DIR" in /*) ;; *) BIN_DIR="$(pwd)/$BIN_DIR" ;; esac

say() { printf '==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# Only ever delete a folder this script created: missing, empty, or holding our venvs.
assert_our_home() {
    [ -d "$APP_HOME" ] || return 0
    [ -z "$(ls -A "$APP_HOME")" ] && return 0
    [ -L "$APP_HOME/current" ] && return 0
    die "$APP_HOME exists but is not a PlumbStudio install; refusing to delete it. Set PLUMBSTUDIO_HOME to a dedicated folder."
}

uninstall() {
    assert_our_home
    say "Uninstalling PlumbStudio from ${APP_HOME}"
    for name in plumbstudio plumbstudio-gui; do
        link="${BIN_DIR}/${name}"
        # Only remove launchers that point into our own install folder.
        if [ -L "$link" ]; then
            case "$(readlink "$link")" in
                "${APP_HOME}"/*) rm -f "$link" ;;
            esac
        fi
    done
    rm -f "$DESKTOP_FILE"
    rm -rf "$APP_HOME"
    say "PlumbStudio was removed. Your workspaces and ~/.plumbnote settings were left in place."
}

case "${1:-}" in
    --uninstall) uninstall; exit 0 ;;
    -h|--help)
        echo "Usage: install.sh [--uninstall]"
        echo "Installs PlumbStudio ${VERSION} into ${APP_HOME} with launchers in ${BIN_DIR}."
        echo "Settings: PLUMBSTUDIO_VERSION, PLUMBSTUDIO_HOME, PLUMBSTUDIO_BIN_DIR, PLUMBSTUDIO_PYTHON, PLUMBSTUDIO_RELEASE_BASE"
        exit 0 ;;
    "") ;;
    *) die "unknown option: $1 (use --uninstall or --help)" ;;
esac

# --- Python ------------------------------------------------------------------
PYTHON="${PLUMBSTUDIO_PYTHON:-}"
if [ -z "$PYTHON" ]; then
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
    done
fi
[ -n "$PYTHON" ] || die "Python 3.11 or newer is required. Install it from https://www.python.org/downloads/ or your package manager."
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || die "$("$PYTHON" -V 2>&1) is too old: PlumbStudio needs Python 3.11 or newer."
"$PYTHON" -c 'import venv, ensurepip' 2>/dev/null \
    || die "Python's venv module is missing. On Debian/Ubuntu: sudo apt install python3-venv"

# --- Download and verify -----------------------------------------------------
WORK="$(mktemp -d 2>/dev/null || mktemp -d -t plumbstudio)"
trap 'rm -rf "$WORK"' EXIT INT TERM

fetch() {
    case "$RELEASE_BASE" in
        http://*|https://*)
            if command -v curl >/dev/null 2>&1; then
                curl -fsSL "$RELEASE_BASE/$1" -o "$2"
            elif command -v wget >/dev/null 2>&1; then
                wget -q "$RELEASE_BASE/$1" -O "$2"
            else
                die "curl or wget is required"
            fi ;;
        *)
            [ -f "$RELEASE_BASE/$1" ] || die "release file not found: $RELEASE_BASE/$1"
            cp "$RELEASE_BASE/$1" "$2" ;;
    esac || die "could not download $1 from $RELEASE_BASE"
}

sha256_of() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
    elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
    else "$PYTHON" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
    fi
}

say "Downloading PlumbStudio ${VERSION}"
fetch "$WHEEL" "$WORK/$WHEEL"
fetch "SHA256SUMS.txt" "$WORK/SHA256SUMS.txt"

say "Checking SHA-256"
# Strip CR: the checksum file may be written on Windows with CRLF line endings.
expected="$(awk -v f="$WHEEL" '{ sub(/\r$/, ""); n = $2; sub(/^\*/, "", n); if (n == f) print tolower($1) }' "$WORK/SHA256SUMS.txt" | head -n 1)"
[ -n "$expected" ] || die "SHA256SUMS.txt has no entry for $WHEEL"
actual="$(sha256_of "$WORK/$WHEEL" | tr 'A-F' 'a-f')"
[ "$actual" = "$expected" ] || die "checksum mismatch for $WHEEL (expected $expected, got $actual). Nothing was installed."
printf '    %s  OK\n' "$actual"

# --- Install into a fresh virtual environment, then switch to it --------------
# Each install gets its own venv; "current" is a symlink that is only switched
# once the new one works, so a failed upgrade leaves the old install running.
say "Installing into ${APP_HOME}"
assert_our_home
mkdir -p "$APP_HOME"
NEW_VENV="${APP_HOME}/venv-${VERSION}-$(date +%s)"
"$PYTHON" -m venv "$NEW_VENV"
"$NEW_VENV/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip     || { rm -rf "$NEW_VENV"; die "could not update pip in the new environment. Nothing was changed."; }
"$NEW_VENV/bin/python" -m pip install --quiet --disable-pip-version-check "$WORK/${WHEEL}[gui]"     || { rm -rf "$NEW_VENV"; die "pip could not install PlumbStudio. Nothing was changed."; }

installed="$("$NEW_VENV/bin/plumbstudio" --version 2>&1 || true)"
[ "$installed" = "plumbstudio ${VERSION}" ]     || { rm -rf "$NEW_VENV"; die "installed command reported '${installed}', expected 'plumbstudio ${VERSION}'. Nothing was changed."; }

ln -sfn "$NEW_VENV" "${APP_HOME}/current"
for old in "${APP_HOME}"/venv-*; do
    [ "$old" = "$NEW_VENV" ] || rm -rf "$old"
done

# --- Launchers ----------------------------------------------------------------
mkdir -p "$BIN_DIR"
for name in plumbstudio plumbstudio-gui; do
    ln -sf "${APP_HOME}/current/bin/${name}" "${BIN_DIR}/${name}"
done

if [ "$(uname -s)" = "Linux" ]; then
    mkdir -p "$(dirname "$DESKTOP_FILE")"
    cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=PlumbStudio
Comment=Draft, review and schedule marketing copy
Exec="${APP_HOME}/current/bin/plumbstudio-gui"
Terminal=false
Categories=Office;
EOF
fi

say "Verifying"
"${BIN_DIR}/plumbstudio" --version
SMOKE_WS="$WORK/smoke/workspace.json"
if QT_QPA_PLATFORM=offscreen "${BIN_DIR}/plumbstudio-gui" --smoke-test --workspace "$SMOKE_WS" >"$WORK/smoke.log" 2>&1; then
    echo "    desktop app smoke test passed"
else
    echo "    warning: the desktop app could not start in this environment (see below)." >&2
    tail -n 5 "$WORK/smoke.log" >&2 || true
    echo "    On Linux this usually means missing Qt system libraries, e.g.:" >&2
    echo "      sudo apt install libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 libfontconfig1 libxcb-cursor0" >&2
    echo "    The 'plumbstudio' command line works either way." >&2
fi

echo
echo "PlumbStudio ${VERSION} is installed."
case ":${PATH}:" in
    *":${BIN_DIR}:"*) echo "Start it with:  plumbstudio-gui" ;;
    *)
        echo "Start it with:  ${BIN_DIR}/plumbstudio-gui"
        echo "Tip: add ${BIN_DIR} to your PATH to run 'plumbstudio-gui' from anywhere." ;;
esac

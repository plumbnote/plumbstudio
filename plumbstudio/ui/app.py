"""Qt application entrypoint for PlumbStudio."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

# Absolute imports: PyInstaller runs this file as a top-level script.
from plumbstudio import __version__
from plumbstudio.queue import default_workspace_path
from plumbstudio.settings_sync import load_shared_theme
from plumbstudio.ui.icons import app_icon
from plumbstudio.ui.main_window import PlumbStudioMainWindow
from plumbstudio.ui.theme import apply_theme
from plumbnote_common.design import FONT_UI
from plumbnote_common.qt import load_fonts, watch_system_theme


def resolve_workspace(
    explicit: Optional[str] = None,
    open_campaign: Optional[str] = None,
) -> Path:
    """Pick the workspace file for this launch.

    ``--open-campaign`` accepts either a workspace JSON file or a campaign directory.
    An explicit ``--workspace`` wins over defaults.
    """
    target = open_campaign or explicit
    if target:
        p = Path(target)
        if p.is_dir() or (not p.exists() and p.suffix.lower() != ".json"):
            return p / "workspace.json"
        return p
    path, notice = default_workspace_path()
    if notice:
        print(f"plumbstudio: {notice}", file=sys.stderr)
    return path


def configure_high_dpi() -> None:
    """Configure crisp fractional High-DPI scaling before QApplication creation."""
    if QApplication.instance() is None:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )


def start_theme(app, mode: Optional[str] = None) -> str:
    """Bundled fonts and the theme, before any widget exists (each widget is then styled once).

    Returns the resolved theme. The stylesheet names one font family: a fallback list makes Qt
    scan every installed font, which cost about 0.8 s at startup.
    """
    load_fonts()
    font = QFont(app.font())
    font.setFamily(FONT_UI)  # so nothing resolves the system UI font either
    app.setFont(font)
    return apply_theme(app, mode or load_shared_theme() or "dark")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Launch the desktop app. ``argv`` excludes the program name."""
    argv = list(argv) if argv is not None else sys.argv[1:]
    if argv[:1] in (["mcp"], ["skill"]):
        # The standalone exe has only this entry point: `PlumbStudio.exe mcp` / `skill path` go to the CLI.
        if sys.stderr is None:  # windowed exe without a stderr pipe: keep logs off stdout (JSON-RPC only)
            sys.stderr = open(os.devnull, "w")
        from plumbstudio.cli import main as cli_main

        return cli_main(argv)
    parser = argparse.ArgumentParser(prog="plumbstudio-gui")
    parser.add_argument(
        "--version", action="version", version=f"PlumbStudio {__version__}"
    )
    parser.add_argument("--workspace", help="Path to the workspace JSON file")
    parser.add_argument(
        "--open-campaign",
        help="Open a campaign workspace JSON file or campaign directory on launch",
    )
    parser.add_argument(
        "--import-brief",
        help="Import a product brief JSON file into Brief & Brand on launch",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Initialize main window, process Qt events, and exit cleanly (for packaging verification)",
    )
    args, qt_args = parser.parse_known_args(argv)

    configure_high_dpi()
    app = QApplication.instance() or QApplication(["plumbstudio", *qt_args])
    app.setApplicationName("PlumbStudio")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    theme_mode = load_shared_theme() or "dark"
    start_theme(app, theme_mode)

    def show_uncaught(exc_type, exc, tb):
        # A refused save (e.g. the file changed on disk) must reach the user, not only stderr.
        sys.__excepthook__(exc_type, exc, tb)
        if issubclass(exc_type, (ValueError, OSError)):
            QMessageBox.warning(QApplication.activeWindow(), "PlumbStudio", str(exc))

    sys.excepthook = show_uncaught

    workspace = resolve_workspace(args.workspace, open_campaign=args.open_campaign)
    try:
        window = PlumbStudioMainWindow(workspace_path=str(workspace), theme_mode=theme_mode)
    except Exception as exc:  # unreadable or corrupt workspace files
        # The window never opened, so its File menu is out of reach: say how to get there.
        QMessageBox.critical(
            None,
            "PlumbStudio",
            f"Could not open workspace {workspace}:\n{exc}\n\n"
            "To get going: move that file aside, or start with another workspace "
            "(plumbstudio-gui --workspace <new file>) and use File > Restore workspace there.",
        )
        # Shared exit codes: 2 a damaged or invalid workspace file, 3 it could not be read.
        return 2 if isinstance(exc, ValueError) else 3
    if args.import_brief:
        try:
            window.import_brief_on_launch(args.import_brief)
        except Exception as exc:  # a bad brief file is not a bad workspace
            QMessageBox.warning(window, "Import brief", f"Could not import brief {args.import_brief}:\n{exc}")
    watch_system_theme(app, window.follow_system_theme)
    window.show()
    if not args.smoke_test:
        window.show_first_run_guide()  # once ever; afterwards F1, ? or the sidebar Guide button
        window.start_update_check()  # background thread; off via Help menu or PLUMBSTUDIO_NO_UPDATE_CHECK=1
    if args.smoke_test:
        app.processEvents()
        window.close()
        app.processEvents()
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

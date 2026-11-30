"""Render README / launch screenshots of the real app, without a display.

    python scripts/capture_screenshots.py [--out assets/screenshots]

Loads the built-in sample workspace into a throwaway folder, opens each screen
offscreen and saves a PNG per screen (dark theme) plus a light-theme drafts
view. Nothing in your own workspace or ~/.plumbnote is read or written.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# The offscreen platform ships no fonts; point it at the system fonts.
if "QT_QPA_FONTDIR" not in os.environ:
    for candidate in (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
        Path("/System/Library/Fonts"),
        Path("/usr/share/fonts/truetype"),
        Path("/usr/share/fonts"),
    ):
        if candidate.is_dir():
            os.environ["QT_QPA_FONTDIR"] = str(candidate)
            break
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from plumbstudio.ui.app import configure_high_dpi  # noqa: E402
from plumbstudio.ui.main_window import PlumbStudioMainWindow  # noqa: E402
from plumbstudio.ui.theme import apply_theme  # noqa: E402

SIZE = (1440, 900)


def _settle(app: QApplication) -> None:
    for _ in range(5):
        app.processEvents()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="assets/screenshots")
    args = parser.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    configure_high_dpi()
    app = QApplication.instance() or QApplication(["plumbstudio"])
    apply_theme(app, "dark")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        window = PlumbStudioMainWindow(
            workspace_path=str(tmp_path / "workspace.json"),
            providers_path=tmp_path / "providers.json",
            settings_path=tmp_path / "settings.json",
            ui_state_path=tmp_path / "ui_state.ini",
        )
        window.resize(*SIZE)
        window.apply_theme_mode("dark")
        window.load_sample_workspace("saas-launch")
        window.show()
        _settle(app)

        drafts = window.queue.list_drafts()
        for name, setup in (
            ("01-brief-and-brand", lambda: window.nav_list.setCurrentRow(0)),
            ("02-drafts-and-review", lambda: (
                window.nav_list.setCurrentRow(1),
                window.draft_view.select_draft(drafts[0].draft_id),
                window.draft_view.tabs.setCurrentIndex(0),
            )),
            ("03-ab-variants", lambda: (
                window.nav_list.setCurrentRow(1),
                window.draft_view.select_draft(drafts[0].draft_id),
                window.draft_view.tabs.setCurrentIndex(2),
                window.draft_view.ab_comparator.variant_b_edit.setPlainText(
                    window.draft_view.body_input.toPlainText().split(".")[0]
                    + ". Try it free today."
                ),
            )),
            ("04-schedule-and-checklist", lambda: window.nav_list.setCurrentRow(2)),
        ):
            setup()
            _settle(app)
            path = out / f"{name}.png"
            window.grab().save(str(path))
            print(f"saved {path}")

        window.apply_theme_mode("light")
        window.nav_list.setCurrentRow(1)
        window.draft_view.select_draft(drafts[0].draft_id)
        window.draft_view.tabs.setCurrentIndex(0)
        _settle(app)
        path = out / "05-drafts-light.png"
        window.grab().save(str(path))
        print(f"saved {path}")

        # Leave the throwaway workspace without "unsaved changes" prompts.
        window.draft_view._load_draft(window.queue.get_draft(drafts[0].draft_id))
        window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

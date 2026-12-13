"""Capture every PlumbStudio page as PNG, as rendered by the real widgets. See docs/UI_AUDIT.md.

    python scripts/capture_screens.py <repo_root> <out_dir>

Renders with the real platform plugin (the offscreen one has no system fonts on Windows),
with every window flagged WA_DontShowOnScreen so nothing appears on the desktop, from the checkout at <repo_root>: each page in
dark and light at 1280x800 and 900x600, the guide, and the drafts page of an empty workspace.
Everything lives in a temporary folder (demo workspace, PLUMBNOTE_HOME, settings), so nothing
of the user's is read or written.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

CHILD = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
out, tmp = sys.argv[2], sys.argv[3]
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from plumbstudio.demo import main as demo
from plumbstudio.ui import app as appmod
from plumbstudio.ui.main_window import PlumbStudioMainWindow

demo(os.path.join(tmp, "demo"))
app = QApplication(["capture"])
if hasattr(appmod, "start_theme"):
    appmod.start_theme(app, "dark")
PAGES = ["brief", "drafts", "schedule", "settings"]

def window(workspace, mode):
    w = PlumbStudioMainWindow(workspace_path=workspace, theme_mode=mode,
                              settings_path=os.path.join(tmp, "settings.json"),
                              ui_state_path=os.path.join(tmp, "ui.ini"))
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.apply_theme_mode(mode)
    w.show()
    return w

def grab(widget, name):
    QApplication.processEvents()
    widget.grab().save(os.path.join(out, name + ".png"))

for mode in ("dark", "light"):
    w = window(os.path.join(tmp, "demo", "workspace.json"), mode)
    for size in ((1280, 800), (900, 600)):
        w.resize(*size)
        for row, page in enumerate(PAGES):
            w.nav_list.setCurrentRow(row)
            grab(w, f"{page}-{mode}-{size[0]}x{size[1]}")
    w.resize(1280, 800)
    w._guide = None
    from plumbstudio.ui.guide_dialog import GuideDialog
    guide = w._guide = GuideDialog(w.nav_list.setCurrentRow, w)
    guide.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    guide.show()
    guide.start_tour(1)
    grab(guide, f"guide-{mode}")
    guide.close()
    w.close()
    empty = window(os.path.join(tmp, f"empty-{mode}", "workspace.json"), mode)
    empty.resize(1280, 800)
    empty.nav_list.setCurrentRow(1)
    grab(empty, f"empty-drafts-{mode}")
    empty.nav_list.setCurrentRow(2)
    grab(empty, f"empty-schedule-{mode}")
    empty.close()
'''

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pscapture-") as tmp:
        env = dict(os.environ, PLUMBNOTE_HOME=str(Path(tmp) / "home"),
                   PLUMBSTUDIO_NO_UPDATE_CHECK="1")
        env.pop("PYTHONPATH", None)
        env.pop("QT_QPA_PLATFORM", None)
        script = Path(tmp) / "child.py"
        script.write_text(CHILD)
        subprocess.run([sys.executable, str(script), str(root), str(out), tmp], env=env, check=True)
    print(f"wrote {len(list(out.glob('*.png')))} screenshots to {out}")

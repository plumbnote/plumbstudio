"""Measure PlumbStudio time-to-first-painted-window from source. See docs/PERFORMANCE_AUDIT.md.

    python scripts/measure_startup.py <repo_root> <runs> [<repo_root> ...]

Each root is a checkout of PlumbStudio. With several roots the runs alternate between them
(A, B, A, B, ...), so a warm disk cache or a busy machine affects every side alike.

The child process puts the checkout first on sys.path, patches the main window's show() to
record the moment the first frame has been painted, then quits. It opens a demo workspace in
a temporary folder, with PLUMBNOTE_HOME and QSettings in that folder too, and the update check
off, so nothing of the user's is read or written and nothing goes over the network.
Run 1 of each root follows a deleted __pycache__ and is reported on its own.
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CHILD = r'''
import os, sys, time, json
t_enter = time.time()
sys.path.insert(0, sys.argv[1])
from PySide6.QtCore import QSettings
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, os.environ["PROBE_INI"])
import plumbstudio.ui.app as appmod
from plumbstudio.ui import main_window
t_import = time.time()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
orig_show = main_window.PlumbStudioMainWindow.show
marks = {}
def show(self):
    marks.setdefault("ctor_done", time.time())
    orig_show(self)
    if "painted" not in marks:
        QApplication.processEvents()
        marks["painted"] = time.time()
        print(json.dumps({"enter": t_enter, "import_done": t_import, **marks}), flush=True)
main_window.PlumbStudioMainWindow.show = show
sys.exit(appmod.main(["--workspace", os.environ["PROBE_WORKSPACE"], "--smoke-test"]))
'''


def clear_pyc(root: Path) -> None:
    for d in (root / "plumbstudio").rglob("__pycache__"):
        shutil.rmtree(d, ignore_errors=True)


def run(roots: list, runs: int) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="psprobe-"))
    env = dict(os.environ, PLUMBNOTE_HOME=str(tmp / "home"), PROBE_INI=str(tmp / "ini"),
               PLUMBSTUDIO_NO_UPDATE_CHECK="1", PROBE_WORKSPACE=str(tmp / "demo" / "workspace.json"))
    env.pop("QT_QPA_PLATFORM", None)   # the real platform plugin, not offscreen
    env.pop("PYTHONPATH", None)
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]);"
                    "from plumbstudio.demo import main; main(sys.argv[2])", str(roots[0]), str(tmp / "demo")],
                   env=env, check=True, capture_output=True)
    script = tmp / "child.py"
    script.write_text(CHILD)
    for root in roots:
        clear_pyc(root)
    rows = {str(r): [] for r in roots}
    for _ in range(runs):
        for root in roots:
            t_spawn = time.time()
            p = subprocess.run([sys.executable, str(script), str(root)], env=env, capture_output=True,
                               text=True, timeout=120)
            line = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
            if not line:
                print("child failed:", p.stderr[-2000:], file=sys.stderr)
                continue
            m = json.loads(line[-1])
            rows[str(root)].append({
                "interp_and_imports_ms": (m["import_done"] - t_spawn) * 1000,
                "build_ms": (m["ctor_done"] - m["import_done"]) * 1000,
                "first_paint_ms": (m["painted"] - t_spawn) * 1000,
            })
    shutil.rmtree(tmp, ignore_errors=True)
    return {root: summarise(r) for root, r in rows.items() if r}


def summarise(rows: list) -> dict:
    keys = rows[0].keys()
    rest = rows[1:] or rows
    return {
        "first_run": {k: round(rows[0][k]) for k in keys},
        "warm_median": {k: round(statistics.median(r[k] for r in rest)) for k in keys},
        "warm_min": {k: round(min(r[k] for r in rest)) for k in keys},
        "runs": len(rows),
    }


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    targets = [Path(a).resolve() for a in sys.argv[1:2] + sys.argv[3:]]
    print(json.dumps(run(targets, int(sys.argv[2])), indent=1))

"""Kept so `python demo/run.py [--out DIR] [--open]` still works from a clone; it runs `plumbstudio demo`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from a clone without installing

from plumbstudio.cli import main  # noqa: E402

raise SystemExit(main(["demo", *sys.argv[1:]]))

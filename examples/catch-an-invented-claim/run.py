"""Generate a draft, add a figure the brief does not contain, and watch the report fail.

Run from the repository root:  python examples/catch-an-invented-claim/run.py
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE / "out" / "workspace.json"


def plumbstudio(*args: str) -> subprocess.CompletedProcess:
    command = [sys.executable, "-m", "plumbstudio", "--workspace", str(WORKSPACE), *args]
    print("$ plumbstudio " + " ".join(args[:3]) + (" ..." if len(args) > 3 else ""))
    return subprocess.run(command, capture_output=True, text=True)


if WORKSPACE.exists():
    sys.exit(f"{WORKSPACE.parent} already exists; delete it to run the example again.")
WORKSPACE.parent.mkdir(parents=True)
plumbstudio("generate", str(HERE / "brief.json"), "--channels", "Email").check_returncode()
draft_id = next(iter(json.loads(WORKSPACE.read_text(encoding="utf-8"))["drafts"]))

# A copywriter's second revision adds a claim and a figure that are not in the brief.
body = ("Ledger Lite closes your month in an afternoon. Trusted by 4,000 bookkeepers and 3x faster "
        "than spreadsheets. Start a free trial.")
plumbstudio("revise", draft_id, "--body", body, "--author", "Sam", "--note", "punchier").check_returncode()

result = plumbstudio("report", "--format", "markdown")
print(result.stdout)
print(f"report exit code: {result.returncode} (1 = a check failed)")

refused = plumbstudio("approve", draft_id, "--reviewer", "Ada")
print(f"approve exit code: {refused.returncode} (1 = refused by a rule): {refused.stderr.strip()}")
sys.exit(0 if result.returncode == 1 and refused.returncode == 1 else 1)

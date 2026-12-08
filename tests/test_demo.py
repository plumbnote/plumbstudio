"""The demo must run the real engine end to end, offline, with one command."""

import subprocess
import sys
from pathlib import Path


def _run(*args):
    return subprocess.run([sys.executable, "demo/run.py", *args], capture_output=True, text=True, cwd=".")


def test_demo_runs_the_whole_campaign_and_is_repeatable():
    first, second = _run(), _run()
    assert first.returncode == 0, first.stderr
    out = first.stdout
    assert out == second.stdout  # deterministic: safe to show live
    for marker in (
        "== 1. Product brief ==",
        "--- Email [Awaiting review] ---",
        "--- Blog [Awaiting review] ---",
        "[FAIL] unsupported_claims: Not in the brief: 10,000 crews, trusted by",
        "[PASS] unsupported_claims",
        "Diff v1 -> v3:",
        "Blog: approved v1 by Demo reviewer",
        "Social: 2027-01-11T12:30:00Z [Scheduled]",
        "restored copy matches: True",
        "nothing published",
    ):
        assert marker in out, marker


def test_demo_out_folder_keeps_real_files_and_refuses_a_used_folder(tmp_path):
    target = tmp_path / "demo-out"
    result = _run("--out", str(target))
    assert result.returncode == 0, result.stderr
    names = {p.name for p in target.iterdir()}
    assert {"workspace.json", "schedules.json", "campaign.md", "campaign.html",
            "schedule.ics", "schedule.csv", "backup.zip"} <= names
    assert "BEGIN:VEVENT" in (target / "schedule.ics").read_text(encoding="utf-8")
    assert "does not publish" in (target / "campaign.md").read_text(encoding="utf-8")
    before = (target / "workspace.json").read_bytes()
    assert _run("--out", str(target)).returncode != 0
    assert (target / "workspace.json").read_bytes() == before
    assert not Path("demo/out").exists()

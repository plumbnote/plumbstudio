"""The demo must run the real engine end to end, offline, with one command."""

import importlib.util
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import plumbstudio.scheduler

ROOT = Path(__file__).resolve().parent.parent


def _run(*args):
    return subprocess.run([sys.executable, str(ROOT / "demo" / "run.py"), *args], capture_output=True, text=True, cwd=ROOT)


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
        "nothing published",
    ):
        assert marker in out, marker
    assert re.search(r"Social: \d{4}-\d\d-\d\dT12:30:00Z \[Scheduled\]", out)
    assert "restored copy matches byte for byte: True" in out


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
    assert not (ROOT / "demo" / "out").exists()


def test_demo_still_runs_after_its_old_fixed_dates(tmp_path, monkeypatch, capsys):
    """PST-01: the demo used fixed 2027-01 dates and died once they passed."""
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 2, 1, 12, 0, tzinfo=timezone.utc).astimezone(tz) if tz else datetime(2027, 2, 1, 12, 0)

    spec = importlib.util.spec_from_file_location("demo_run", ROOT / "demo" / "run.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    monkeypatch.setattr(demo, "datetime", Later)
    monkeypatch.setattr(plumbstudio.scheduler, "datetime", Later)
    demo.run(tmp_path)
    assert "Social: 2027-02-15T12:30:00Z [Scheduled]" in capsys.readouterr().out

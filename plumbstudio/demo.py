"""The sample campaign behind ``plumbstudio demo``: brief -> drafts -> review -> approval -> schedule -> export.

It drives the real engine (the same code the app and the CLI use) on a bundled sample
brief. It needs no network, no API key, no account and nothing beyond the Python
standard library. Nothing is published anywhere: PlumbStudio schedules and exports.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .backup import export_workspace_backup, restore_workspace_backup
from .brief_store import store_for_workspace
from .exporter import write_campaign_html, write_campaign_markdown
from .generator import DEFAULT_CHANNELS, generate_drafts
from .importer import load_brief
from .models import status_label
from .queue import open_workspace

BRIEF_PATH = Path(__file__).with_name("demo_brief.json")

# Posting slots as (days after the chosen Monday, "HH:MM" UTC). The Monday is
# relative to today, so the demo never schedules in the past; same output all day.
POST_SLOTS = {
    "Email": (0, "09:00"),
    "Social": (0, "12:30"),
    "LinkedIn": (1, "08:00"),
    "Blog": (2, "10:00"),
}


def post_times(now: datetime | None = None) -> dict:
    """ISO-8601 UTC posting times for each channel, starting on the Monday 8-14 days ahead."""
    today = (now or datetime.now(timezone.utc)).date()
    monday = today + timedelta(days=7 + (7 - today.weekday()))
    return {
        channel: f"{monday + timedelta(days=offset)}T{hhmm}:00Z"
        for channel, (offset, hhmm) in POST_SLOTS.items()
    }


def step(number: int, title: str) -> None:
    print(f"\n== {number}. {title} ==")


def show_checks(revision) -> None:
    for check in revision.checks:
        print(f"   [{'PASS' if check.passed else 'FAIL'}] {check.rule}: {check.detail}")


def run(folder: Path) -> Path:
    workspace = folder / "workspace.json"
    queue, scheduler = open_workspace(str(workspace))
    store = store_for_workspace(workspace)

    step(1, "Product brief")
    brief = load_brief(BRIEF_PATH)
    store.save_brief(brief)
    store.save_brand(brief.brand)
    print(f"   Product:  {brief.product}\n   Audience: {brief.audience}\n   Benefit:  {brief.benefit}")
    print(f"   CTA:      {brief.cta}\n   Facts:    {'; '.join(brief.product_facts)}")
    print(f"   Brand:    voice '{brief.brand.voice}', banned terms {brief.brand.banned_terms}")

    step(2, "Generate channel drafts (offline templates, your words only)")
    drafts = generate_drafts(brief, DEFAULT_CHANNELS)
    queue.enqueue(drafts)
    for draft in drafts:
        revision = draft.latest_revision
        print(f"\n--- {draft.channel} [{status_label(draft.status)}] ---")
        if revision.subject:
            print(f"Subject: {revision.subject}")
        print(revision.body)
    social = next(d for d in drafts if d.channel == "Social")

    step(3, "Review: an invented claim is caught, then fixed")
    queue.request_changes(social.draft_id, "Demo reviewer", "Make it punchier.")
    queue.revise(
        social.draft_id,
        f"{brief.audience}: {brief.benefit} Meet {brief.product}, trusted by 10,000 crews. {brief.cta}",
        author="Demo editor",
        note="Punchier",
        brief=brief,
    )
    print("   v2 by Demo editor adds 'trusted by 10,000 crews' (not in the brief):")
    show_checks(social.latest_revision)
    queue.revise(
        social.draft_id,
        f"{brief.audience}: {brief.benefit} Meet {brief.product}. {brief.cta}",
        author="Demo editor",
        note="Removed the unsupported claim",
        brief=brief,
    )
    print("   v3 removes it:")
    show_checks(social.latest_revision)
    print("\n   Diff v1 -> v3:")
    for line in queue.compute_diff(social.draft_id, 1, 3).splitlines():
        print(f"   {line}")

    step(4, "Approve the campaign")
    for draft in drafts:
        failed = [c.rule for c in draft.latest_revision.checks if not c.passed]
        if failed:
            raise SystemExit(f"{draft.channel} still fails {failed}; refusing to approve")
        queue.approve(draft.draft_id, reviewer="Demo reviewer", note="Approved in demo")
        print(f"   {draft.channel}: approved v{draft.approved_revision} by {draft.approved_by}")

    step(5, "Schedule (a plan, not a publish)")
    times = post_times()
    for draft in drafts:
        record = scheduler.schedule(draft, times[draft.channel])
        print(f"   {draft.channel}: {record.scheduled_for} [{status_label(record.status)}]")
    queue.save()

    step(6, "Export")
    exports = [
        write_campaign_markdown(folder / "campaign.md", queue.list_drafts(), scheduler.list_schedules()),
        write_campaign_html(folder / "campaign.html", queue.list_drafts(), scheduler.list_schedules()),
        scheduler.export_ics(folder / "schedule.ics"),
        scheduler.export_csv(folder / "schedule.csv"),
    ]
    for path in exports:
        print(f"   wrote {path.name}")

    step(7, "Backup and restore round trip")
    backup = folder / "backup.zip"
    originals = {
        "workspace.json": workspace,
        "schedules.json": scheduler.workspace_path,
        "briefs.json": store.briefs_path,
        "brand.json": store.brand_path,
    }
    manifest = export_workspace_backup(folder, backup, file_map=originals)
    with tempfile.TemporaryDirectory() as scratch:
        restored_dir = Path(scratch)
        restored = {name: restored_dir / name for name in originals}
        restore_workspace_backup(backup, restored_dir, file_map=restored)
        # Every file byte for byte, not just the drafts.
        same = all(restored[name].read_bytes() == path.read_bytes() for name, path in originals.items())
    if not same:
        raise SystemExit("restored workspace differs from the original")
    print(f"   backup.zip holds {len(manifest['files'])} files ({', '.join(sorted(manifest['files']))}); "
          f"restored copy matches byte for byte: {same}")

    print(
        f"\nDone: {len(drafts)} drafts approved and scheduled, nothing published "
        "(PlumbStudio has no publishing integration)."
    )
    return workspace


def main(out: Optional[str] = None, open_app: bool = False) -> int:
    """Run the demo in a temp folder, or in ``out`` (which must be new or empty) to keep the files."""
    if not out:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp))
        print("\nNext: plumbstudio demo --out my-demo    # keep the workspace and the exported files")
        return 0

    folder = Path(out)
    if folder.exists() and any(folder.iterdir()):
        raise ValueError(f"{folder} is not empty; choose a new folder so no existing work is touched")
    folder.mkdir(parents=True, exist_ok=True)
    workspace = run(folder)
    print(f"\nFiles are in {folder.resolve()}")
    if open_app:
        return subprocess.call([sys.executable, "-m", "plumbstudio", "--workspace", str(workspace), "gui"])
    print(f"Next: plumbstudio-gui --workspace \"{workspace}\"    # open it in the desktop app")
    return 0

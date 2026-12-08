"""PlumbStudio end-to-end demo: brief -> drafts -> review -> approval -> schedule -> export.

    python demo/run.py                 # run the whole campaign offline, in a temp folder
    python demo/run.py --out my-demo   # keep the workspace and exports in ./my-demo
    python demo/run.py --out my-demo --open   # then open that workspace in the desktop app

This drives the real engine (the same code the app and the CLI use). It needs no
network, no API key and, without --open, nothing beyond the Python standard library.
Nothing is published anywhere: PlumbStudio schedules and exports, it does not post.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))  # run from a clone without installing

from plumbstudio.backup import export_workspace_backup, restore_workspace_backup  # noqa: E402
from plumbstudio.brief_store import store_for_workspace  # noqa: E402
from plumbstudio.exporter import write_campaign_html, write_campaign_markdown  # noqa: E402
from plumbstudio.generator import DEFAULT_CHANNELS, generate_drafts  # noqa: E402
from plumbstudio.importer import load_brief  # noqa: E402
from plumbstudio.models import status_label  # noqa: E402
from plumbstudio.queue import EditorialQueue  # noqa: E402
from plumbstudio.scheduler import LocalSchedulingAdapter  # noqa: E402

# Fixed dates keep the demo output the same on every run.
POST_TIMES = {
    "Email": "2027-01-11T09:00:00Z",
    "Social": "2027-01-11T12:30:00Z",
    "LinkedIn": "2027-01-12T08:00:00Z",
    "Blog": "2027-01-13T10:00:00Z",
}


def step(number: int, title: str) -> None:
    print(f"\n== {number}. {title} ==")


def show_checks(revision) -> None:
    for check in revision.checks:
        print(f"   [{'PASS' if check.passed else 'FAIL'}] {check.rule}: {check.detail}")


def run(folder: Path) -> Path:
    workspace = folder / "workspace.json"
    queue = EditorialQueue(str(workspace))
    scheduler = LocalSchedulingAdapter(str(folder / "schedules.json"))

    step(1, "Product brief")
    brief = load_brief(ROOT / "brief.json")
    store_for_workspace(workspace).save_brief(brief)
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
    for draft in drafts:
        record = scheduler.schedule(draft, POST_TIMES[draft.channel])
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
    file_map = {"briefs.json": store_for_workspace(workspace).briefs_path}
    manifest = export_workspace_backup(folder, backup, file_map=file_map)
    with tempfile.TemporaryDirectory() as scratch:
        restored_dir = Path(scratch)
        restore_workspace_backup(backup, restored_dir, file_map={"briefs.json": restored_dir / "briefs.json"})
        restored = EditorialQueue(str(restored_dir / "workspace.json"))
        same = json.dumps({k: v.to_dict() for k, v in restored.drafts.items()}, sort_keys=True) == json.dumps(
            {k: v.to_dict() for k, v in queue.drafts.items()}, sort_keys=True
        )
    if not same:
        raise SystemExit("restored workspace differs from the original")
    print(f"   backup.zip holds {len(manifest['files'])} files; restored copy matches: {same}")

    print(
        f"\nDone: {len(drafts)} drafts approved and scheduled, nothing published "
        "(PlumbStudio has no publishing integration)."
    )
    return workspace


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="Folder to keep the demo workspace and exports in (must be empty or new)")
    parser.add_argument("--open", action="store_true", help="Open the result in the desktop app (needs --out)")
    args = parser.parse_args(argv)
    if args.open and not args.out:
        parser.error("--open needs --out, so the workspace still exists when the app opens it")

    if not args.out:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp))
        print("Re-run with --out <folder> to keep the workspace and the exported files.")
        return 0

    folder = Path(args.out)
    if folder.exists() and any(folder.iterdir()):
        parser.error(f"{folder} is not empty; choose a new folder so no existing work is touched")
    folder.mkdir(parents=True, exist_ok=True)
    workspace = run(folder)
    print(f"Files are in {folder.resolve()}")
    if args.open:
        return subprocess.call([sys.executable, "-m", "plumbstudio", "--workspace", str(workspace), "gui"])
    print(f"Open it in the app:  plumbstudio-gui --workspace \"{workspace}\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

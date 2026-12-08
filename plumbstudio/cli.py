"""Command-line interface for PlumbStudio."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .importer import load_brief, load_brand_guidelines
from .generator import generate_drafts, DEFAULT_CHANNELS
from .queue import EditorialQueue
from .scheduler import LocalSchedulingAdapter
from .brief_store import store_for_workspace
from .exporter import write_campaign_html, write_campaign_markdown


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plumbstudio",
        description="PlumbStudio - A draft and approval workflow for marketing teams",
        epilog=(
            "PlumbStudio schedules approved copy and exports it; it does not publish to any "
            "channel. 'mark-posted' only records that you posted it yourself."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"plumbstudio {__version__}"
    )
    parser.add_argument(
        "--workspace",
        default=".plumbstudio/workspace.json",
        help="Path to workspace JSON file (default: .plumbstudio/workspace.json)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # generate command
    gen_parser = subparsers.add_parser("generate", help="Generate channel drafts from a brief")
    gen_parser.add_argument("brief_path", help="Path to brief JSON file")
    gen_parser.add_argument("--brand", help="Path to brand guidelines JSON file")
    gen_parser.add_argument(
        "--channels",
        nargs="+",
        choices=DEFAULT_CHANNELS,
        default=["Email", "Social"],
        help="Channels to generate (default: Email Social)",
    )

    # queue command
    queue_parser = subparsers.add_parser("queue", help="List drafts in the editorial queue")
    queue_parser.add_argument("--status", help="Filter by status")
    queue_parser.add_argument("--channel", help="Filter by channel")

    # inspect command
    inspect_parser = subparsers.add_parser("inspect", help="Inspect a draft in detail")
    inspect_parser.add_argument("draft_id", help="Draft ID to inspect")

    # revise command
    revise_parser = subparsers.add_parser("revise", help="Create a new revision for a draft")
    revise_parser.add_argument("draft_id", help="Draft ID to revise")
    revise_parser.add_argument("--body", required=True, help="New body text")
    revise_parser.add_argument("--subject", help="New subject line (for Email)")
    revise_parser.add_argument("--author", required=True, help="Author of the revision")
    revise_parser.add_argument("--note", default="", help="Revision note")

    # request-changes command
    rc_parser = subparsers.add_parser("request-changes", help="Request changes on a draft")
    rc_parser.add_argument("draft_id", help="Draft ID")
    rc_parser.add_argument("--reviewer", required=True, help="Reviewer name")
    rc_parser.add_argument("--note", required=True, help="Change request note")

    # approve command
    approve_parser = subparsers.add_parser("approve", help="Approve a draft")
    approve_parser.add_argument("draft_id", help="Draft ID")
    approve_parser.add_argument("--reviewer", required=True, help="Reviewer name")
    approve_parser.add_argument("--note", default="", help="Approval note")
    approve_parser.add_argument(
        "--force", action="store_true", help="Approve even if a check fails (recorded in the approval note)"
    )

    # schedule command
    sched_parser = subparsers.add_parser("schedule", help="Schedule an approved draft")
    sched_parser.add_argument("draft_id", help="Draft ID to schedule")
    sched_parser.add_argument("--at", required=True, help="ISO-8601 datetime to schedule for")
    sched_parser.add_argument("--allow-past", action="store_true", help="Accept a time that has already passed")

    # mark-posted command ("deliver" is the pre-1.2 name, kept so scripts keep working)
    deliver_parser = subparsers.add_parser(
        "mark-posted",
        aliases=["deliver"],
        help="Record that scheduled copy was posted (nothing is sent)",
    )
    deliver_parser.add_argument("schedule_id", nargs="?", help="Specific schedule ID to mark as posted")
    deliver_parser.add_argument("--all-due", action="store_true", help="Mark every due schedule as posted")
    deliver_parser.add_argument("--as-of", help="ISO-8601 datetime to check due schedules (default: now)")

    # schedules command
    schedules_parser = subparsers.add_parser("schedules", help="List schedules")
    schedules_parser.add_argument("--status", help="Filter by status")
    schedules_parser.add_argument("--channel", help="Filter by channel")

    # export command
    export_parser = subparsers.add_parser("export", help="Export the campaign or its schedule to a file")
    export_parser.add_argument("path", help="Output file: .md, .html, .ics, .csv or .json")

    # gui command
    gui_parser = subparsers.add_parser("gui", help="Launch the PlumbStudio native Qt 6 desktop app")
    gui_parser.add_argument("--open-campaign", help="Open a campaign workspace file or directory")
    gui_parser.add_argument("--import-brief", help="Import a brief JSON file on launch")
    gui_parser.add_argument("--smoke-test", action="store_true", help="Initialize GUI and exit 0")

    return parser


def main(args: Optional[List[str]] = None) -> int:
    parser = create_parser()
    parsed = parser.parse_args(args)

    if parsed.command == "gui":
        return cmd_gui(parsed)

    try:
        return _dispatch(parsed)
    except (ValueError, OSError) as exc:
        # Bad input and unreadable files are user errors, not crashes.
        print(f"plumbstudio: error: {exc}", file=sys.stderr)
        return 2


def _dispatch(parsed: argparse.Namespace) -> int:
    queue = EditorialQueue(parsed.workspace)
    workspace = Path(parsed.workspace)
    # Same layout as the desktop app, so both open each other's workspaces.
    if workspace.name == "workspace.json":
        schedules_path = workspace.with_name("schedules.json")
    else:
        schedules_path = workspace.with_name(f"{workspace.stem}.schedules.json")
    scheduler = LocalSchedulingAdapter(str(schedules_path))

    if parsed.command == "generate":
        return cmd_generate(parsed, queue)
    elif parsed.command == "queue":
        return cmd_queue(parsed, queue)
    elif parsed.command == "inspect":
        return cmd_inspect(parsed, queue)
    elif parsed.command == "revise":
        return cmd_revise(parsed, queue)
    elif parsed.command == "request-changes":
        return cmd_request_changes(parsed, queue)
    elif parsed.command == "approve":
        return cmd_approve(parsed, queue)
    elif parsed.command == "schedule":
        return cmd_schedule(parsed, queue, scheduler)
    elif parsed.command in ("mark-posted", "deliver"):
        return cmd_deliver(parsed, queue, scheduler)
    elif parsed.command == "schedules":
        return cmd_schedules(parsed, scheduler)
    return cmd_export(parsed, queue, scheduler)


def cmd_gui(parsed: argparse.Namespace) -> int:
    """Launch the native desktop app. The Qt import stays inside this command."""
    try:
        from .ui.app import main as gui_main
    except ImportError as exc:
        print(
            'PlumbStudio GUI is unavailable. Install it with: pip install "plumbstudio[gui]"',
            file=sys.stderr,
        )
        print(str(exc), file=sys.stderr)
        return 1
    argv: List[str] = []
    workspace = getattr(parsed, "workspace", None)
    if workspace:
        argv.extend(["--workspace", workspace])
    if getattr(parsed, "open_campaign", None):
        argv.extend(["--open-campaign", parsed.open_campaign])
    if getattr(parsed, "import_brief", None):
        argv.extend(["--import-brief", parsed.import_brief])
    if getattr(parsed, "smoke_test", False):
        argv.append("--smoke-test")
    result = gui_main(argv)
    return int(result) if isinstance(result, int) else 0


def cmd_generate(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    brief = load_brief(parsed.brief_path)

    if parsed.brand:
        brand = load_brand_guidelines(parsed.brand)
        brief.brand = brand

    drafts = generate_drafts(brief, parsed.channels)
    # Saved so later revisions are checked against the same brief.
    store_for_workspace(queue.workspace_path).save_brief(brief)
    queue.enqueue(drafts)

    for draft in drafts:
        revision = draft.latest_revision
        if revision:
            subject_line = f"Subject: {revision.subject}\n" if revision.subject else ""
            print(f"[Awaiting review] {draft.channel}")
            print(f"{subject_line}{revision.body}")

    return 0


def cmd_queue(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    drafts = queue.list_drafts(status=parsed.status, channel=parsed.channel)

    if not drafts:
        print("No drafts found.")
        return 0

    for draft in drafts:
        revision = draft.latest_revision
        if revision:
            subject_line = f"Subject: {revision.subject}\n" if revision.subject else ""
            print(f"[{draft.status}] {draft.channel} ({draft.draft_id})")
            print(f"{subject_line}{revision.body}")
            print()

    return 0


def cmd_inspect(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    draft = queue.get_draft(parsed.draft_id)
    if not draft:
        print(f"Draft {parsed.draft_id} not found.", file=sys.stderr)
        return 1

    print(f"Draft ID: {draft.draft_id}")
    print(f"Brief ID: {draft.brief_id}")
    print(f"Channel: {draft.channel}")
    print(f"Status: {draft.status}")
    print(f"Approved Revision: {draft.approved_revision}")
    print(f"Approved By: {draft.approved_by}")
    print(f"Approved At: {draft.approved_at}")
    print()

    for revision in draft.revisions:
        print(f"--- Revision {revision.version} ---")
        print(f"Author: {revision.author}")
        print(f"Note: {revision.note}")
        print(f"Created: {revision.created_at}")
        if revision.subject:
            print(f"Subject: {revision.subject}")
        print(f"Body: {revision.body}")
        print("Checks:")
        for check in revision.checks:
            status = "PASS" if check.passed else "FAIL"
            print(f"  [{status}] {check.rule}: {check.detail}")
        print()

    if draft.review_notes:
        print("Review Notes:")
        for note in draft.review_notes:
            print(f"  {note.action} by {note.author} (rev {note.revision}): {note.note}")

    return 0


def cmd_revise(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    draft = queue.revise(
        parsed.draft_id,
        body=parsed.body,
        author=parsed.author,
        note=parsed.note,
        subject=parsed.subject,
    )
    print(f"Created revision {draft.latest_revision.version} for draft {draft.draft_id}")
    print(f"Status: {draft.status}")
    return 0


def cmd_request_changes(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    draft = queue.request_changes(parsed.draft_id, parsed.reviewer, parsed.note)
    print(f"Requested changes for draft {draft.draft_id}")
    print(f"Status: {draft.status}")
    return 0


def cmd_approve(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    draft = queue.approve(parsed.draft_id, parsed.reviewer, parsed.note, allow_failed=parsed.force)
    print(f"Approved draft {draft.draft_id} (revision {draft.approved_revision})")
    print(f"Status: {draft.status}")
    return 0


def cmd_schedule(parsed: argparse.Namespace, queue: EditorialQueue, scheduler: LocalSchedulingAdapter) -> int:
    draft = queue.get_draft(parsed.draft_id)
    if not draft:
        print(f"Draft {parsed.draft_id} not found.", file=sys.stderr)
        return 1

    schedule = scheduler.schedule(draft, parsed.at, allow_past=parsed.allow_past)
    queue.save()
    print(f"Scheduled draft {draft.draft_id} as {schedule.schedule_id}")
    print(f"Scheduled for: {schedule.scheduled_for}")
    print(f"Status: {schedule.status}")
    return 0


def cmd_deliver(parsed: argparse.Namespace, queue: EditorialQueue, scheduler: LocalSchedulingAdapter) -> int:
    if parsed.schedule_id:
        schedule = scheduler.schedules.get(parsed.schedule_id)
        if not schedule:
            print(f"Schedule {parsed.schedule_id} not found.", file=sys.stderr)
            return 1
        scheduler.mark_delivered(parsed.schedule_id)
        draft = queue.get_draft(schedule.draft_id)
        if draft:
            draft.status = "delivered"
            queue.save()
        print(f"Marked schedule {parsed.schedule_id} as posted (recorded only; nothing was sent)")
    elif parsed.all_due:
        delivered = scheduler.deliver_due(parsed.as_of)
        if delivered:
            updated = False
            for schedule in delivered:
                draft = queue.get_draft(schedule.draft_id)
                if draft:
                    draft.status = "delivered"
                    updated = True
                print(
                    f"Marked schedule {schedule.schedule_id} as posted "
                    f"(draft {schedule.draft_id}; recorded only, nothing was sent)"
                )
            if updated:
                queue.save()
        else:
            print("No due schedules to mark as posted.")
    else:
        print("Either provide a schedule_id or use --all-due", file=sys.stderr)
        return 1
    return 0


def cmd_schedules(parsed: argparse.Namespace, scheduler: LocalSchedulingAdapter) -> int:
    schedules = scheduler.list_schedules(channel=parsed.channel, status=parsed.status)

    if not schedules:
        print("No schedules found.")
        return 0

    for schedule in schedules:
        print(f"[{schedule.status}] {schedule.channel} - {schedule.schedule_id}")
        print(f"  Draft: {schedule.draft_id}, Revision: {schedule.revision}")
        print(f"  Scheduled for: {schedule.scheduled_for}")
        if schedule.delivered_at:
            print(f"  Marked posted at: {schedule.delivered_at}")
        if schedule.receipt:
            print(f"  Receipt: {schedule.receipt}")
        if schedule.error:
            print(f"  Error: {schedule.error}")
        print()

    return 0

def cmd_export(parsed: argparse.Namespace, queue: EditorialQueue, scheduler: LocalSchedulingAdapter) -> int:
    target = Path(parsed.path)
    writers = {
        ".md": lambda: write_campaign_markdown(target, queue.list_drafts(), scheduler.list_schedules()),
        ".html": lambda: write_campaign_html(target, queue.list_drafts(), scheduler.list_schedules()),
        ".ics": lambda: scheduler.export_ics(target),
        ".csv": lambda: scheduler.export_csv(target),
        ".json": lambda: scheduler.export_json(target),
    }
    writer = writers.get(target.suffix.lower())
    if writer is None:
        raise ValueError(f"Unsupported export type {target.suffix!r}. Use .md, .html, .ics, .csv or .json.")
    if target.resolve() in (queue.workspace_path.resolve(), scheduler.workspace_path.resolve()):
        raise ValueError("Refusing to export over the live workspace file; choose another name.")
    writer()
    print(f"Exported {target}")
    return 0

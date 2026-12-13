"""Command-line interface for PlumbStudio."""

import argparse
import os
import sys
import traceback
from pathlib import Path
from typing import List, Optional

from . import __version__, demo, guide, mcp, report, updater
from ._io import RefusedError, StaleFileError
from .importer import load_brief, load_brand_guidelines
from .generator import generate_drafts, DEFAULT_CHANNELS
from .queue import EditorialQueue, default_workspace_path, open_workspace
from .scheduler import LocalSchedulingAdapter, normalize_utc
from .brief_store import store_for_workspace
from .exporter import write_campaign_html, write_campaign_markdown
from .providers import ai_status


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plumbstudio",
        description=(
            "PlumbStudio: turn a product brief into reviewed Email, Social, LinkedIn and "
            "Blog copy, then approve, schedule and export it. Works offline; no account."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "quickstart (offline, no account, no API key):\n"
            "  plumbstudio demo                                   # a whole sample campaign, in a temp folder\n"
            "  plumbstudio generate brief.json                    # drafts from your own brief\n"
            "  plumbstudio queue                                  # lists drafts and their ids\n"
            "  plumbstudio approve <draft_id> --reviewer Ada\n"
            "  plumbstudio schedule <draft_id> --at 2027-06-01T10:00:00Z\n"
            "  plumbstudio export campaign.md\n"
            "  plumbstudio report --format html --out report.html # checks and status of every draft\n"
            "  plumbstudio guide                                  # step-by-step tours of each screen\n"
            "  plumbstudio ai-status                              # is AI set up? what is missing?\n"
            "  plumbstudio mcp setup                              # use it from Claude, Cursor, VS Code, CLIs\n"
            "\n"
            "PlumbStudio schedules approved copy and exports it; it does not publish to any\n"
            "channel. 'mark-posted' only records that you posted it yourself.\n"
            "\n"
            "exit codes (shared by all Plumb apps): 0 success; 1 refused by a rule (failed\n"
            "check, not approved, already done), stale schedules blocked, or AI not ready;\n"
            "2 usage or bad input; 3 file, I/O or internal error; 130 interrupted."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"plumbstudio {__version__}"
    )
    parser.add_argument(
        "--debug", action="store_true", help="Show the traceback of an error (or set PLUMB_DEBUG=1)"
    )
    parser.add_argument(
        "--workspace",
        help=(
            "Path to workspace JSON file (default: ~/.plumbstudio/workspace.json, or "
            ".plumbstudio/workspace.json in the current folder if one already exists there)"
        ),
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

    # report command
    report_parser = subparsers.add_parser(
        "report",
        help="Report every draft's status and checks as Markdown, JSON, HTML or JUnit XML",
        description=(
            "Report the workspace: each draft's status and the checks on its latest revision, and "
            "every schedule. Without --out it prints to stdout. Exit 0 when every check passes, "
            "1 when a check failed (for CI). Writes nothing else."
        ),
    )
    report_parser.add_argument("--format", choices=report.FORMATS + ("all",), default="markdown",
                               help="Report format (default: markdown); 'all' writes every format into --out")
    report_parser.add_argument("--out", help="Output file (a folder for --format all)")

    # guide command
    guide_parser = subparsers.add_parser(
        "guide", help="Step-by-step tours of PlumbStudio's screens (the same as ? in the app)"
    )
    guide_parser.add_argument("tour", nargs="?", choices=[t.key for t in guide.TOURS],
                              help="Show one tour (default: all)")

    # update-check command
    subparsers.add_parser(
        "update-check",
        help="Ask GitHub whether a newer release is out (one read-only request)",
        description=(
            "One https request to api.github.com for the latest plumbnote/plumbstudio release; "
            "nothing about you or your workspace is sent. Exit 0 up to date, 1 an update is "
            "available, 3 GitHub could not be reached."
        ),
    )

    # ai-status command
    ai_parser = subparsers.add_parser(
        "ai-status",
        help="Check the AI provider setup offline and say what is missing",
        description=(
            "Read PlumbCenter's providers.json and look up the API key the way the app "
            "does (OS keyring, Windows DPAPI file, environment). Nothing is sent over the "
            "network and the key is never shown. Exit 0 ready, 1 not ready, 2 the file "
            "cannot be read."
        ),
    )
    ai_parser.add_argument("--provider", help="Provider id or name to check (default: PlumbStudio's default)")

    # demo command
    demo_parser = subparsers.add_parser(
        "demo",
        help="Run a sample campaign end to end, offline (start here)",
        description=(
            "Run a bundled sample brief through the real engine: drafts, a review that "
            "catches an invented claim, approval, a schedule, exports and a backup check. "
            "Offline, no account, no API key; nothing is published."
        ),
    )
    demo_parser.add_argument("--out", help="Keep the workspace and exports in this new or empty folder")
    demo_parser.add_argument("--open", action="store_true", help="Then open it in the desktop app (needs --out)")

    # mcp command
    mcp_parser = subparsers.add_parser(
        "mcp",
        help="Run the MCP server for Claude, Cursor, VS Code and terminal agents (stdio)",
        description=(
            "Without a subcommand: run a local MCP server on stdin/stdout. Its tools check copy, "
            "write template drafts into a workspace you name, and read the queue; nothing approves, "
            "schedules, exports or calls an AI provider. 'mcp setup' connects it to a client."
        ),
    )
    mcp_sub = mcp_parser.add_subparsers(dest="mcp_command")
    setup_parser = mcp_sub.add_parser(
        "setup",
        help="Connect the MCP server to a client (no --client: list them and change nothing)",
        description=(
            "claude-desktop, cursor and gemini: merge the server into the client's config file "
            "(a .bak copy is kept). claude-code, codex, opencode and vscode: print the command or "
            "snippet to use. --print prints instead of writing."
        ),
    )
    setup_parser.add_argument("--client", choices=mcp.CLIENTS, help="The client to set up")
    setup_parser.add_argument("--print", dest="print_only", action="store_true",
                              help="Print the config instead of writing it")

    # skill command
    skill_parser = subparsers.add_parser("skill", help="Install or locate the Claude skill for PlumbStudio")
    skill_sub = skill_parser.add_subparsers(dest="skill_command", required=True)
    skill_sub.add_parser("install", help="Copy the skill to ~/.claude/skills/plumbstudio/ (Claude Code)")
    skill_sub.add_parser("path", help="Print where the packaged SKILL.md is (to upload it to Claude)")

    # gui command
    gui_parser = subparsers.add_parser("gui", help="Launch the PlumbStudio native Qt 6 desktop app")
    gui_parser.add_argument("--open-campaign", help="Open a campaign workspace file or directory")
    gui_parser.add_argument("--import-brief", help="Import a brief JSON file on launch")
    gui_parser.add_argument("--smoke-test", action="store_true", help="Initialize GUI and exit 0")

    return parser


# Exit codes shared by every Plumb app (README, "Exit codes").
EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_RUNTIME, EXIT_INTERRUPTED = 0, 1, 2, 3, 130


def main(args: Optional[List[str]] = None) -> int:
    parser = create_parser()
    parsed = parser.parse_args(args)  # usage errors exit 2 here
    debug = parsed.debug or os.environ.get("PLUMB_DEBUG", "") not in ("", "0")

    try:
        if parsed.command == "gui":
            return cmd_gui(parsed)
        if parsed.command == "ai-status":  # needs no workspace
            return cmd_ai_status(parsed)
        if parsed.command == "mcp":
            if parsed.mcp_command == "setup":
                return mcp.setup(parsed.client, parsed.print_only)
            mcp.serve(sys.stdin.buffer, sys.stdout.buffer)
            return EXIT_OK
        if parsed.command == "guide":
            tour = guide.find(parsed.tour) if parsed.tour else None
            print(guide.render((tour,) if tour else guide.TOURS), end="")
            return EXIT_OK
        if parsed.command == "update-check":
            return cmd_update_check()
        if parsed.command == "skill":
            print(mcp.skill_install() if parsed.skill_command == "install" else mcp.skill_source())
            return EXIT_OK
        if parsed.command == "demo":  # uses its own folder, never your workspace
            if parsed.open and not parsed.out:
                raise ValueError("--open needs --out, so the workspace still exists when the app opens it")
            return demo.main(parsed.out, parsed.open)
        return _dispatch(parsed)
    except KeyboardInterrupt:
        print("plumbstudio: interrupted", file=sys.stderr)
        return EXIT_INTERRUPTED
    except StaleFileError as exc:  # another program changed the files: not the user's input
        return _fail(exc, EXIT_RUNTIME, debug)
    except RefusedError as exc:  # the rules said no; nothing changed
        return _fail(exc, EXIT_FOUND, debug)
    except ValueError as exc:  # bad input: a file, a date, an id
        return _fail(exc, EXIT_USAGE, debug)
    except OSError as exc:  # reading or writing workspace files failed
        return _fail(exc, EXIT_RUNTIME, debug)
    except Exception as exc:  # a bug: one line, the traceback only on request
        return _fail(f"unexpected internal error: {exc!r} (rerun with --debug for details)", EXIT_RUNTIME, debug)


def _fail(message: object, code: int, debug: bool) -> int:
    if debug:
        traceback.print_exc()
    print(f"plumbstudio: error: {message}", file=sys.stderr)
    return code


def _read_input(loader, path: str, what: str):
    """A missing or unreadable input file is the user's input error (exit 2), not an I/O failure."""
    try:
        return loader(path)
    except OSError as exc:
        raise ValueError(f"cannot read {what} {path}: {exc.strerror or exc}") from exc


def _dispatch(parsed: argparse.Namespace) -> int:
    if not parsed.workspace:
        path, notice = default_workspace_path()
        parsed.workspace = str(path)
        if notice:
            print(f"plumbstudio: {notice}", file=sys.stderr)
    # Same layout as the desktop app, so both open each other's workspaces.
    queue, scheduler = open_workspace(parsed.workspace)

    queue_commands = {
        "generate": cmd_generate, "queue": cmd_queue, "inspect": cmd_inspect, "revise": cmd_revise,
        "request-changes": cmd_request_changes, "approve": cmd_approve,
    }
    if parsed.command in queue_commands:
        return queue_commands[parsed.command](parsed, queue)
    if parsed.command == "schedules":
        return cmd_schedules(parsed, scheduler)
    if parsed.command in ("mark-posted", "deliver"):
        return cmd_deliver(parsed, queue, scheduler)
    if parsed.command == "schedule":
        return cmd_schedule(parsed, queue, scheduler)
    if parsed.command == "report":
        return cmd_report(parsed, queue, scheduler)
    return cmd_export(parsed, queue, scheduler)


def cmd_gui(parsed: argparse.Namespace) -> int:
    """Launch the native desktop app. The Qt import stays inside this command."""
    try:
        from .ui.app import main as gui_main
    except ImportError as exc:
        print(
            f'plumbstudio: error: the desktop app is not installed ({exc}). '
            'Install it with: pip install "plumbstudio[gui]"',
            file=sys.stderr,
        )
        return EXIT_RUNTIME  # a missing dependency
    argv: List[str] = []
    for flag, value in (("--workspace", parsed.workspace), ("--open-campaign", parsed.open_campaign),
                        ("--import-brief", parsed.import_brief)):
        if value:
            argv += [flag, value]
    if parsed.smoke_test:
        argv.append("--smoke-test")
    result = gui_main(argv)
    return int(result) if isinstance(result, int) else 0


def cmd_ai_status(parsed: argparse.Namespace) -> int:
    status = ai_status(parsed.provider)
    print(f"Provider file: {status.config_path}")
    if status.ready:
        model = f" ({status.model})" if status.model else ""
        print(f"Provider: {status.provider}{model} at {status.host}")
        print(f"API key: {status.key_source} (the key is never shown)")
        print(
            "Ready: tick 'Use AI generation' on the Brief & Brand page of the app. "
            "It asks before anything is sent."
        )
        return EXIT_OK
    print(f"Not ready: {status.reason}")
    print(f"Fix: {status.fix}")
    print("Offline templates work without AI: plumbstudio generate brief.json")
    return EXIT_USAGE if status.config_error else EXIT_FOUND


def cmd_generate(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    brief = _read_input(load_brief, parsed.brief_path, "brief file")

    if parsed.brand:
        brand = _read_input(load_brand_guidelines, parsed.brand, "brand file")
        brief.brand = brand

    drafts = generate_drafts(brief, parsed.channels)
    # Saved so later revisions are checked against the same brief.
    store_for_workspace(queue.workspace_path).save_brief(brief)
    queue.enqueue(drafts)

    for draft in drafts:
        _print_draft(draft, "Awaiting review")
        failed = [check.rule for check in draft.latest_revision.checks if not check.passed]
        if failed:
            print(f"Failed checks: {', '.join(failed)} (see: plumbstudio inspect {draft.draft_id})")
        print()

    first = drafts[0].draft_id if drafts else "<draft_id>"
    print(f"Next: plumbstudio inspect {first}, then plumbstudio approve {first} --reviewer <name>")
    return 0


def cmd_queue(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    drafts = queue.list_drafts(status=parsed.status, channel=parsed.channel)

    if not drafts:
        print("No drafts found.")
        return 0

    for draft in drafts:
        _print_draft(draft, draft.status)
        print()
    return 0


def _print_draft(draft, label: str) -> None:
    revision = draft.latest_revision
    if not revision:  # a hand-edited workspace
        return
    subject_line = f"Subject: {revision.subject}\n" if revision.subject else ""
    print(f"[{label}] {draft.channel} ({draft.draft_id})")
    print(f"{subject_line}{revision.body}")


def cmd_inspect(parsed: argparse.Namespace, queue: EditorialQueue) -> int:
    draft = queue.get_draft(parsed.draft_id)
    if not draft:
        raise ValueError(f"Draft {parsed.draft_id} not found")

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
        raise ValueError(f"Draft {parsed.draft_id} not found")

    queue.check_unchanged(scheduler)
    schedule = scheduler.schedule(draft, parsed.at, allow_past=parsed.allow_past)
    queue.save()
    print(f"Scheduled draft {draft.draft_id} as {schedule.schedule_id}")
    print(f"Scheduled for: {schedule.scheduled_for}")
    print(f"Status: {schedule.status}")
    return 0


def cmd_deliver(parsed: argparse.Namespace, queue: EditorialQueue, scheduler: LocalSchedulingAdapter) -> int:
    queue.check_unchanged(scheduler)
    if parsed.schedule_id:
        scheduler.mark_delivered(parsed.schedule_id, drafts=queue.drafts)
        queue.save()
        print(f"Marked schedule {parsed.schedule_id} as posted (recorded only; nothing was sent)")
    elif parsed.all_due:
        if parsed.as_of is not None:
            normalize_utc(parsed.as_of)  # a bad date is refused before anything is written
        # Fail stale schedules first so they can be reported, as the app does.
        blocked = scheduler.cancel_stale(queue.drafts)
        delivered = scheduler.deliver_due(parsed.as_of, drafts=queue.drafts)
        queue.save()
        for schedule in blocked:
            print(
                f"Blocked schedule {schedule.schedule_id} (draft {schedule.draft_id} v{schedule.revision}): "
                "that revision is no longer approved",
                file=sys.stderr,
            )
        for schedule in delivered:
            print(
                f"Marked schedule {schedule.schedule_id} as posted "
                f"(draft {schedule.draft_id}; recorded only, nothing was sent)"
            )
        if not delivered:
            print("No due schedules to mark as posted.")
        if blocked:
            return EXIT_FOUND
    else:
        raise ValueError("Give a schedule_id or use --all-due")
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
    writer()  # every writer also refuses PlumbStudio data files by name and content
    print(f"Exported {target}")
    return 0


def cmd_report(parsed: argparse.Namespace, queue: EditorialQueue, scheduler: LocalSchedulingAdapter) -> int:
    if not queue.workspace_path.is_file():  # a typo must not "pass" CI with an empty report
        raise ValueError(f"No workspace at {queue.workspace_path}; give --workspace or generate drafts first.")
    data = report.build(queue.list_drafts(), scheduler.list_schedules(), str(queue.workspace_path))
    if parsed.out:
        out = Path(parsed.out)
        if out.resolve() in (queue.workspace_path.resolve(), scheduler.workspace_path.resolve()):
            raise ValueError("Refusing to write the report over the live workspace file; choose another name.")
        for path in report.write(data, parsed.format, out):
            print(f"Wrote {path}")
    elif parsed.format == "all":
        raise ValueError("--format all needs --out <folder>")
    else:
        print(report.RENDERERS[parsed.format](data), end="")
    return EXIT_OK if data["passed"] else EXIT_FOUND


def cmd_update_check() -> int:
    try:
        info = updater.check()
    except updater.UpdateCheckError as exc:
        print(f"plumbstudio: error: update check failed: {exc}", file=sys.stderr)
        return EXIT_RUNTIME
    print(info.message)
    return EXIT_FOUND if info.update_available else EXIT_OK

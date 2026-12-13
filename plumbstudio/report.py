"""`plumbstudio report`: the review state of a workspace as JSON, Markdown, HTML or JUnit XML.

One report per workspace: every draft with its status and its latest revision's checks, and every
schedule. A draft "fails" when a check on its latest revision failed, so CI can gate on copy.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List
from xml.sax.saxutils import escape, quoteattr

from . import __version__
from ._io import refuse_data_file, utc_now_iso
from .exporter import _md_inline
from .models import DraftItem, ScheduleRecord, status_label

FORMATS = ("markdown", "json", "html", "junit")
EXTENSIONS = {"markdown": "report.md", "json": "report.json", "html": "report.html", "junit": "junit.xml"}


def build(drafts: Iterable[DraftItem], schedules: Iterable[ScheduleRecord], workspace: str = "") -> Dict[str, Any]:
    """The report as plain data; every format renders this."""
    rows: List[Dict[str, Any]] = []
    for draft in drafts:
        revision = draft.latest_revision
        checks = [c.to_dict() for c in revision.checks] if revision else []
        rows.append({
            "draft_id": draft.draft_id,
            "channel": draft.channel,
            "status": draft.status,
            "revision": revision.version if revision else None,
            "approved_revision": draft.approved_revision,
            "subject": revision.subject if revision else None,
            "body": revision.body if revision else "",
            "checks": checks,
            "failed_checks": [c["rule"] for c in checks if not c["passed"]],
        })
    schedule_rows = [s.to_dict() for s in schedules]
    failing = [r for r in rows if r["failed_checks"]]
    return {
        "tool": "plumbstudio",
        "version": __version__,
        "generated_at": utc_now_iso(),
        "workspace": workspace,
        "passed": not failing,
        "summary": {
            "drafts": len(rows),
            "drafts_with_failed_checks": len(failing),
            "checks": sum(len(r["checks"]) for r in rows),
            "failed_checks": sum(len(r["failed_checks"]) for r in rows),
            "by_status": dict(sorted(Counter(r["status"] for r in rows).items())),
            "schedules": len(schedule_rows),
            "schedules_by_status": dict(sorted(Counter(s["status"] for s in schedule_rows).items())),
        },
        "drafts": rows,
        "schedules": schedule_rows,
    }


def _verdict(report: Dict[str, Any]) -> str:
    s = report["summary"]
    if report["passed"]:
        return f"All {s['checks']} checks passed on {s['drafts']} draft(s)."
    return f"{s['failed_checks']} check(s) failed on {s['drafts_with_failed_checks']} of {s['drafts']} draft(s)."


def to_json(report: Dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def to_markdown(report: Dict[str, Any]) -> str:
    s = report["summary"]
    lines = [f"## PlumbStudio report: {'passed' if report['passed'] else 'failed'}", "", _verdict(report), "",
             "| Draft | Channel | Status | Revision | Failed checks |", "|---|---|---|---|---|"]
    for r in report["drafts"]:
        failed = ", ".join(r["failed_checks"]) or "none"
        lines.append(f"| `{r['draft_id']}` | {_md_inline(r['channel'])} | {status_label(r['status'])} | "
                     f"v{r['revision']} | {_md_inline(failed)} |")
    failures = [(r, c) for r in report["drafts"] for c in r["checks"] if not c["passed"]]
    if failures:
        lines += ["", "### Failed checks", ""]
        lines += [f"- `{r['draft_id']}` {_md_inline(r['channel'])}, **{c['rule']}**: {_md_inline(c['detail'])}"
                  for r, c in failures]
    lines += ["", f"Schedules: {s['schedules']}" + (
        " (" + ", ".join(f"{n} {status_label(k).lower()}" for k, n in s["schedules_by_status"].items()) + ")"
        if s["schedules"] else ""),
        "", f"<sub>PlumbStudio {report['version']}, {report['generated_at']}. Nothing was published.</sub>"]
    return "\n".join(lines) + "\n"


def to_html(report: Dict[str, Any]) -> str:
    e = html.escape
    rows = []
    for r in report["drafts"]:
        checks = "".join(
            f"<li class={'pass' if c['passed'] else 'fail'}>{'PASS' if c['passed'] else 'FAIL'} "
            f"<b>{e(c['rule'])}</b>: {e(c['detail'])}</li>" for c in r["checks"])
        subject = f"<p><b>Subject:</b> {e(r['subject'])}</p>" if r["subject"] else ""
        rows.append(
            f"<section class={'fail' if r['failed_checks'] else 'pass'}><h2>{e(r['channel'])} "
            f"<code>{e(r['draft_id'])}</code> <span>{e(status_label(r['status']))}, v{r['revision']}</span></h2>"
            f"{subject}<pre>{e(r['body'])}</pre><ul>{checks}</ul></section>")
    schedules = "".join(
        f"<tr><td><code>{e(s['schedule_id'])}</code></td><td>{e(s['channel'])}</td><td>{e(s['scheduled_for'])}</td>"
        f"<td>{e(status_label(s['status']))}</td></tr>" for s in report["schedules"])
    schedule_table = (f"<h2>Schedules</h2><table><tr><th>Schedule</th><th>Channel</th><th>When</th><th>Status</th></tr>"
                      f"{schedules}</table>" if schedules else "")
    state = "passed" if report["passed"] else "failed"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PlumbStudio report ({state})</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#1f2937}}
section{{border-left:4px solid #22c55e;padding:.2rem 1rem;margin:1rem 0;background:#f9fafb}}
section.fail{{border-color:#dc2626}}h2 span{{font-weight:400;font-size:.8em;color:#6b7280}}
pre{{white-space:pre-wrap;background:#fff;padding:.5rem;border:1px solid #e5e7eb}}li.fail{{color:#b91c1c}}
li.pass{{color:#15803d}}table{{border-collapse:collapse}}td,th{{border:1px solid #e5e7eb;padding:.3rem .6rem}}</style>
</head><body><h1>PlumbStudio report: {state}</h1><p>{e(_verdict(report))}</p>
<p><small>Workspace {e(report['workspace'])}. PlumbStudio {e(report['version'])}, {e(report['generated_at'])}.
Nothing was published.</small></p>
{''.join(rows)}{schedule_table}</body></html>
"""


def to_junit(report: Dict[str, Any]) -> str:
    """One test suite; one test case per check on each draft's latest revision."""
    s = report["summary"]
    cases = []
    for r in report["drafts"]:
        classname = quoteattr(f"plumbstudio.{r['channel']}.{r['draft_id']}")
        for c in r["checks"]:
            failure = "" if c["passed"] else (
                f"<failure message={quoteattr(c['detail'] or c['rule'])} type=\"{escape(c['rule'])}\"/>")
            cases.append(f"    <testcase classname={classname} name={quoteattr(c['rule'])}>{failure}</testcase>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<testsuites name="plumbstudio" tests="{s["checks"]}" failures="{s["failed_checks"]}">\n'
            f'  <testsuite name="plumbstudio" tests="{s["checks"]}" failures="{s["failed_checks"]}" errors="0" '
            f'timestamp={quoteattr(report["generated_at"])}>\n' + "\n".join(cases) + "\n  </testsuite>\n</testsuites>\n")


RENDERERS = {"json": to_json, "markdown": to_markdown, "html": to_html, "junit": to_junit}


def write(report: Dict[str, Any], fmt: str, out: Path) -> List[Path]:
    """Write one format to ``out`` (a file), or every format into ``out`` (a folder) for ``all``."""
    targets = [(f, out / EXTENSIONS[f]) for f in FORMATS] if fmt == "all" else [(fmt, out)]
    written = []
    for name, path in targets:
        target = refuse_data_file(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(RENDERERS[name](report), encoding="utf-8")
        written.append(target)
    return written

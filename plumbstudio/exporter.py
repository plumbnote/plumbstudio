"""Campaign export helpers for Markdown and self-contained HTML."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Iterable, List, Optional

from ._io import refuse_data_file
from .models import DraftItem, ScheduleRecord, status_label

SCHEDULE_NOTE = (
    "Planned dates only. PlumbStudio does not publish to any channel; "
    "\"Marked posted\" means someone ticked the item off by hand."
)


def _md_inline(value: object) -> str:
    """One line of user text that cannot open a heading, table cell, code span or HTML tag."""
    text = " ".join(str(value).split())
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("`", "'").replace("<", "&lt;")


def _md_quote(body: str) -> str:
    """User copy as a blockquote, so headings or tables inside it stay inside it."""
    return "\n".join(f"> {line}".rstrip() for line in str(body).replace("<", "&lt;").splitlines())


def _export_revision(draft: DraftItem):
    """The revision to hand off: the approved one if any, else the latest (flagged as not approved).

    Returns ``(revision, warning)``; ``warning`` is None for approved copy.
    """
    latest = draft.latest_revision
    approved = next((r for r in draft.revisions if r.version == draft.approved_revision), None)
    if approved is None:
        return latest, "Not approved: do not post this copy."
    if draft.status not in ("approved", "scheduled", "delivered"):
        # Changes were requested after approval: that approval no longer holds.
        return approved, f"Not approved ({status_label(draft.status).lower()}): do not post this copy."
    if latest is not None and latest.version != approved.version:
        return approved, f"Shows approved v{approved.version}; newer v{latest.version} is not approved."
    return approved, None


def export_campaign_markdown(
    drafts: Iterable[DraftItem],
    schedules: Optional[Iterable[ScheduleRecord]] = None,
    title: str = "PlumbStudio Campaign Export",
) -> str:
    """Render drafts, guideline compliance, and schedules as clean Markdown."""
    draft_list: List[DraftItem] = list(drafts)
    schedule_list: List[ScheduleRecord] = list(schedules or [])

    lines: List[str] = [f"# {title}", ""]
    lines.append(
        f"**Drafts:** {len(draft_list)} | **Schedules:** {len(schedule_list)}"
    )
    lines.append("")

    if not draft_list:
        lines.append("_No drafts in workspace._")
        lines.append("")
    else:
        lines.append("## Channel Drafts")
        lines.append("")
        for draft in draft_list:
            rev, warning = _export_revision(draft)
            lines.append(
                f"### {_md_inline(draft.channel)} (`{_md_inline(draft.draft_id)}`) — {status_label(draft.status)}"
            )
            lines.append("")
            if rev is None:
                lines.append("_No revisions yet._")
                lines.append("")
                continue
            if warning:
                lines.append(f"- **{warning}**")
            lines.append(
                f"- **Revision:** v{rev.version} by `{_md_inline(rev.author or 'unknown')}`"
            )
            if draft.approved_revision is not None:
                lines.append(
                    f"- **Approved:** v{draft.approved_revision} by `{_md_inline(draft.approved_by or 'reviewer')}`"
                )
            if rev.subject:
                lines.append(f"- **Subject:** {_md_inline(rev.subject)}")
            lines.append("")
            lines.append(_md_quote(rev.body))
            lines.append("")
            if rev.checks:
                lines.append("**Guideline Checks:**")
                for chk in rev.checks:
                    badge = "PASS" if chk.passed else "FAIL"
                    lines.append(f"- [{badge}] `{_md_inline(chk.rule)}`: {_md_inline(chk.detail)}")
                lines.append("")

    if schedule_list:
        lines.append("## Schedule")
        lines.append("")
        lines.append(f"_{SCHEDULE_NOTE}_")
        lines.append("")
        lines.append("| Schedule ID | Draft | Channel | Rev | Scheduled For | Status | Marked posted at |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for rec in schedule_list:
            lines.append(
                f"| `{_md_inline(rec.schedule_id)}` | `{_md_inline(rec.draft_id)}` | {_md_inline(rec.channel)} "
                f"| v{rec.revision} | {_md_inline(rec.scheduled_for)} | {status_label(rec.status)} "
                f"| {_md_inline(rec.delivered_at or '')} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export_campaign_html(
    drafts: Iterable[DraftItem],
    schedules: Optional[Iterable[ScheduleRecord]] = None,
    title: str = "PlumbStudio Campaign Export",
) -> str:
    """Render drafts, guideline compliance, and schedules as self-contained HTML."""
    draft_list: List[DraftItem] = list(drafts)
    schedule_list: List[ScheduleRecord] = list(schedules or [])
    esc = html.escape

    cards: List[str] = []
    for draft in draft_list:
        rev, warning = _export_revision(draft)
        status_cls = "status-" + "".join(ch for ch in draft.status if ch.isalnum() or ch == "_")
        status_text = esc(status_label(draft.status))
        body_html = "<p><em>No revisions yet.</em></p>"
        meta_html = ""
        checks_html = ""
        if rev is not None:
            meta_parts = [f"v{rev.version} by {esc(rev.author or 'unknown')}"]
            if draft.approved_revision is not None:
                meta_parts.append(
                    f"Approved v{draft.approved_revision} by {esc(draft.approved_by or 'reviewer')}"
                )
            meta_html = f"<div class='meta'>{' · '.join(meta_parts)}</div>"
            if warning:
                meta_html += f"<p class='warning'><strong>{esc(warning)}</strong></p>"
            subject_html = (
                f"<div class='subject'><strong>Subject:</strong> {esc(rev.subject)}</div>"
                if rev.subject
                else ""
            )
            body_html = f"{subject_html}<pre class='copy'>{esc(rev.body)}</pre>"
            if rev.checks:
                items = []
                for chk in rev.checks:
                    cls = "pass" if chk.passed else "fail"
                    badge = "PASS" if chk.passed else "FAIL"
                    items.append(
                        f"<li class='{cls}'><strong>{badge}</strong> "
                        f"<code>{esc(chk.rule)}</code>: {esc(chk.detail)}</li>"
                    )
                checks_html = f"<ul class='checks'>{''.join(items)}</ul>"

        cards.append(
            f"<section class='card'>"
            f"<header><h2>{esc(draft.channel)} <code>{esc(draft.draft_id)}</code></h2>"
            f"<span class='pill {status_cls}'>{status_text}</span></header>"
            f"{meta_html}{body_html}{checks_html}"
            f"</section>"
        )

    schedule_rows = ""
    if schedule_list:
        rows = []
        for rec in schedule_list:
            rows.append(
                "<tr>"
                f"<td><code>{esc(rec.schedule_id)}</code></td>"
                f"<td><code>{esc(rec.draft_id)}</code></td>"
                f"<td>{esc(rec.channel)}</td>"
                f"<td>v{rec.revision}</td>"
                f"<td>{esc(rec.scheduled_for)}</td>"
                f"<td>{esc(status_label(rec.status))}</td>"
                f"<td>{esc(rec.delivered_at or '')}</td>"
                "</tr>"
            )
        schedule_rows = (
            "<h2>Schedule</h2>"
            f"<p class='summary'>{esc(SCHEDULE_NOTE)}</p>"
            "<table><thead><tr>"
            "<th>Schedule ID</th><th>Draft</th><th>Channel</th><th>Rev</th>"
            "<th>Scheduled For</th><th>Status</th><th>Marked posted at</th>"
            "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table>"
        )

    drafts_section = (
        "".join(cards) if cards else "<p><em>No drafts in workspace.</em></p>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(title)}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 2rem auto; max-width: 960px; padding: 0 1rem; color: #1f2937; background: #f9fafb; }}
    h1 {{ margin-bottom: 0.25rem; }}
    .summary {{ color: #4b5563; margin-bottom: 1.5rem; }}
    .card {{ background: #ffffff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 1.25rem; margin-bottom: 1rem; }}
    .card header {{ display: flex; justify-content: space-between; align-items: center; gap: 1rem; }}
    .card h2 {{ margin: 0; font-size: 1.1rem; }}
    .meta {{ color: #6b7280; font-size: 0.9rem; margin: 0.4rem 0 0.75rem; }}
    .subject {{ margin-bottom: 0.5rem; }}
    .warning {{ color: #991b1b; margin: 0 0 0.5rem; }}
    .copy {{ background: #f3f4f6; padding: 0.75rem; border-radius: 6px; white-space: pre-wrap; font-family: inherit; }}
    .pill {{ padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.8rem; font-weight: 600; background: #e5e7eb; }}
    .status-approved, .status-delivered {{ background: #dcfce7; color: #166534; }}
    .status-changes_requested {{ background: #fee2e2; color: #991b1b; }}
    .status-scheduled {{ background: #dbeafe; color: #1e40af; }}
    .checks {{ list-style: none; padding-left: 0; margin: 0.75rem 0 0; font-size: 0.9rem; }}
    .checks li.pass strong {{ color: #15803d; }}
    .checks li.fail strong {{ color: #b91c1c; }}
    table {{ width: 100%; border-collapse: collapse; background: #ffffff; border: 1px solid #e5e7eb; }}
    th, td {{ text-align: left; padding: 0.6rem 0.75rem; border-bottom: 1px solid #e5e7eb; font-size: 0.9rem; }}
    th {{ background: #f3f4f6; }}
  </style>
</head>
<body>
  <h1>{esc(title)}</h1>
  <div class="summary">Drafts: {len(draft_list)} &middot; Schedules: {len(schedule_list)}</div>
  {drafts_section}
  {schedule_rows}
</body>
</html>
"""


def write_campaign_markdown(
    path: str | Path,
    drafts: Iterable[DraftItem],
    schedules: Optional[Iterable[ScheduleRecord]] = None,
    title: str = "PlumbStudio Campaign Export",
) -> Path:
    target = refuse_data_file(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        export_campaign_markdown(drafts, schedules=schedules, title=title),
        encoding="utf-8",
    )
    return target


def write_campaign_html(
    path: str | Path,
    drafts: Iterable[DraftItem],
    schedules: Optional[Iterable[ScheduleRecord]] = None,
    title: str = "PlumbStudio Campaign Export",
) -> Path:
    target = refuse_data_file(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        export_campaign_html(drafts, schedules=schedules, title=title),
        encoding="utf-8",
    )
    return target

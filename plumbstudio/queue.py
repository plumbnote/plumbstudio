"""Editorial queue backed by local JSON workspace."""

import difflib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import Brief, DraftItem, Revision, ReviewNote, GuidelineCheck
from ._io import RefusedError, file_stamp, guard_unchanged, read_json, utc_now_iso, write_json_atomic
from .brief_store import find_saved_brief
from .generator import run_guideline_checks
from .scheduler import LocalSchedulingAdapter, schedules_path_for


DEFAULT_WORKSPACE = ".plumbstudio/workspace.json"


def default_workspace_path() -> Tuple[Path, Optional[str]]:
    """The workspace used when none is given, plus a notice when it is the legacy one.

    New default: ``~/.plumbstudio/workspace.json``, the same for every launch folder
    (and the same file the Windows app already uses). A workspace that already exists
    under the current folder, where versions up to 1.1 kept it, is still used.
    """
    local = Path(DEFAULT_WORKSPACE)
    if local.is_file():
        return local, f"Using the workspace in the current folder: {local.resolve()}"
    return Path.home() / DEFAULT_WORKSPACE, None


class EditorialQueue:
    """Editorial queue for managing draft items through review workflow."""

    def __init__(self, workspace_path: Optional[str] = None):
        self.workspace_path = Path(workspace_path) if workspace_path else default_workspace_path()[0]
        self.workspace_path.parent.mkdir(parents=True, exist_ok=True)
        self.drafts: Dict[str, DraftItem] = {}
        # Set by open_workspace(): a revision then invalidates that draft's open schedules at once.
        self.scheduler: Optional[LocalSchedulingAdapter] = None
        self.load()

    def enqueue(self, drafts: List[DraftItem]) -> None:
        """Add drafts to the queue. An id already in use is refused, never overwritten."""
        for draft in drafts:
            if draft.draft_id in self.drafts and self.drafts[draft.draft_id] is not draft:
                raise ValueError(f"Draft id {draft.draft_id} is already in this workspace")
        for draft in drafts:
            self.drafts[draft.draft_id] = draft
        self.save()

    def list_drafts(self, status: Optional[str] = None, channel: Optional[str] = None) -> List[DraftItem]:
        """List drafts with optional filtering by status and/or channel."""
        result = list(self.drafts.values())
        if status:
            result = [d for d in result if d.status == status]
        if channel:
            result = [d for d in result if d.channel == channel]
        return result

    def remove_drafts(self, draft_ids) -> int:
        """Delete drafts by id and save; returns how many were removed."""
        removed = [did for did in set(draft_ids) if self.drafts.pop(did, None) is not None]
        if removed:
            self.save()
        return len(removed)

    def get_draft(self, draft_id: str) -> Optional[DraftItem]:
        """Get a draft by ID."""
        return self.drafts.get(draft_id)

    def revise(
        self,
        draft_id: str,
        body: str,
        author: str,
        note: str = "",
        subject: Optional[str] = None,
        brief: Optional[Brief] = None,
    ) -> DraftItem:
        """
        Create a new revision for a draft.

        Increments revision number, re-runs guideline checks, resets status to awaiting_review,
        and clears prior approval.
        """
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")
        self.check_unchanged()

        new_version = len(draft.revisions) + 1

        if brief is None:
            brief = find_saved_brief(self.workspace_path, draft.brief_id)
        if brief is not None:
            checks = run_guideline_checks(brief, draft.channel, body, subject)
        else:
            checks = self._checks_without_brief(draft, body, subject)

        revision = Revision(
            version=new_version,
            body=body,
            subject=subject,
            author=author,
            note=note,
            checks=checks,
        )

        draft.revisions.append(revision)
        draft.status = "awaiting_review"
        draft.approved_revision = None
        draft.approved_by = None
        draft.approved_at = None
        # Keep review notes for history

        self.save()
        self._invalidate_schedules()
        return draft

    def _invalidate_schedules(self) -> None:
        if self.scheduler is not None:
            self.scheduler.cancel_stale(self.drafts)

    @staticmethod
    def _checks_without_brief(draft: DraftItem, body: str, subject: Optional[str]) -> List[GuidelineCheck]:
        """Only the length can be checked without the brief; say so instead of passing the rest."""
        max_len = 280 if draft.channel == "Social" else 2000
        length = len(f"{subject or ''} {body}".strip())
        return [
            GuidelineCheck(
                rule="max_length",
                passed=length <= max_len,
                detail=f"Length {length} {'within' if length <= max_len else 'exceeds'} limit of {max_len}",
            ),
            GuidelineCheck(
                rule="brief_reference",
                passed=False,
                detail="Brief not found in this workspace: product, CTA and claim checks could not run",
            ),
        ]

    def request_changes(self, draft_id: str, reviewer: str, note: str) -> DraftItem:
        """Request changes on a draft."""
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")

        self.check_unchanged()
        latest_revision = draft.latest_revision
        revision_num = latest_revision.version if latest_revision else 0

        review_note = ReviewNote(
            author=reviewer,
            action="request_changes",
            note=note,
            revision=revision_num,
        )
        draft.review_notes.append(review_note)
        draft.status = "changes_requested"

        self.save()
        self._invalidate_schedules()
        return draft

    def approve(self, draft_id: str, reviewer: str, note: str = "", allow_failed: bool = False) -> DraftItem:
        """Approve a draft. A revision with a failed check needs ``allow_failed``,
        and that override is written into the approval note."""
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")

        latest_revision = draft.latest_revision
        if not latest_revision:
            raise ValueError(f"Draft {draft_id} has no revisions")

        if draft.approved_revision == latest_revision.version and draft.status in (
            "approved", "scheduled", "delivered"
        ):
            # Approving again would let the same copy be scheduled twice.
            raise RefusedError(
                f"Draft {draft_id} v{latest_revision.version} is already {draft.status}; nothing to approve."
            )
        failed = [check.rule for check in latest_revision.checks if not check.passed]
        if failed and not allow_failed:
            raise RefusedError(
                f"Draft {draft_id} fails {', '.join(failed)}. Fix the copy, or approve it anyway "
                "on purpose (CLI: approve --force)."
            )
        if failed:
            note = f"Approved with failed checks: {', '.join(failed)}. {note}".strip()

        review_note = ReviewNote(
            author=reviewer,
            action="approve",
            note=note,
            revision=latest_revision.version,
        )
        draft.review_notes.append(review_note)
        draft.approved_revision = latest_revision.version
        draft.approved_by = reviewer
        draft.approved_at = utc_now_iso()
        draft.status = "approved"

        self.save()
        return draft

    def compute_diff(self, draft_id: str, from_version: int, to_version: int) -> str:
        """Compute a unified diff between two revisions of a draft."""
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")

        rev_map = {r.version: r for r in draft.revisions}
        if from_version not in rev_map or to_version not in rev_map:
            raise ValueError(f"Revision {from_version} or {to_version} not found for draft {draft_id}")

        r_from = rev_map[from_version]
        r_to = rev_map[to_version]
        from_text = (f"Subject: {r_from.subject}\n" if r_from.subject else "") + r_from.body
        to_text = (f"Subject: {r_to.subject}\n" if r_to.subject else "") + r_to.body
        diff_lines = difflib.unified_diff(
            from_text.splitlines(),
            to_text.splitlines(),
            fromfile=f"v{from_version}",
            tofile=f"v{to_version}",
            lineterm="",
        )
        return "\n".join(diff_lines)

    def check_unchanged(self, scheduler: Optional[LocalSchedulingAdapter] = None) -> None:
        """Raise StaleFileError if the workspace file or its schedule file changed on disk.

        Call before changing both files, so a stale copy is refused before anything is written
        and the two files never disagree.
        """
        guard_unchanged(self.workspace_path, self._stamp)
        scheduler = scheduler or self.scheduler
        if scheduler is not None:
            scheduler.check_unchanged()

    def save(self) -> None:
        """Save queue to workspace file."""
        guard_unchanged(self.workspace_path, self._stamp)
        write_json_atomic(
            self.workspace_path,
            {"drafts": {did: draft.to_dict() for did, draft in self.drafts.items()}},
        )
        self._stamp = file_stamp(self.workspace_path)

    def load(self) -> None:
        """Load queue from workspace file."""
        self._stamp = file_stamp(self.workspace_path)
        if not self.workspace_path.exists():
            self.drafts = {}
            return
        data = read_json(self.workspace_path)
        try:
            self.drafts = {
                did: DraftItem.from_dict(dict(draft_data))
                for did, draft_data in data.get("drafts", {}).items()
            }
        except (AttributeError, TypeError, KeyError) as exc:
            raise ValueError(
                f"{self.workspace_path} is not a PlumbStudio workspace file ({exc})."
            ) from exc


def open_workspace(workspace_path: Optional[str] = None) -> Tuple[EditorialQueue, LocalSchedulingAdapter]:
    """Open a workspace and its schedule file as one pair.

    The CLI, the app and the demo all open workspaces this way, so a revision or a
    change request immediately fails the draft's open schedules in every front end.
    """
    queue = EditorialQueue(workspace_path)
    queue.scheduler = LocalSchedulingAdapter(str(schedules_path_for(queue.workspace_path)))
    return queue, queue.scheduler

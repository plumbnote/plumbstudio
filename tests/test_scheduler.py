"""Tests for the scheduler module."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from plumbstudio.models import Brief
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter
from plumbstudio.generator import generate_drafts


class TestScheduler(unittest.TestCase):
    """Tests for the LocalSchedulingAdapter."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.workspace_path = Path(self.temp_dir) / "workspace.json"
        self.schedules_path = Path(self.temp_dir) / "schedules.json"
        self.queue = EditorialQueue(str(self.workspace_path))
        self.scheduler = LocalSchedulingAdapter(str(self.schedules_path))

        self.brief = Brief(
            brief_id="test-brief-1",
            product="Test Product",
            benefit="Test benefit",
            cta="Buy now",
            audience="Users",
        )

    def tearDown(self):
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_approved_draft(self, channel="Email"):
        """Helper to create an approved draft."""
        drafts = generate_drafts(self.brief, channels=[channel])
        self.queue.enqueue(drafts)
        draft_id = drafts[0].draft_id
        self.queue.approve(draft_id, "reviewer1")
        return self.queue.get_draft(draft_id)

    def test_reject_unapproved_draft(self):
        """Test that scheduling an unapproved draft raises ValueError."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)
        draft_id = drafts[0].draft_id
        draft = self.queue.get_draft(draft_id)

        # Draft is in awaiting_review status, not approved
        with self.assertRaises(ValueError) as cm:
            self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        self.assertIn("not approved", str(cm.exception))

    def test_reject_draft_with_no_approved_revision(self):
        """Test that scheduling a draft with no approved_revision raises ValueError."""
        # Create draft, approve it, but then simulate a case where approved_revision is None
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)
        draft_id = drafts[0].draft_id

        # Manually set status to approved but not set approved_revision
        draft = self.queue.get_draft(draft_id)
        draft.status = "approved"
        draft.approved_revision = None
        self.queue.save()

        with self.assertRaises(ValueError) as cm:
            self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        self.assertIn("no approved revision", str(cm.exception).lower())

    def test_reject_draft_latest_revision_not_approved(self):
        """Test that scheduling fails when latest revision != approved revision."""
        draft = self._create_approved_draft("Email")
        draft_id = draft.draft_id

        # Revise after approval - this clears approval
        self.queue.revise(draft_id, "New body", "copywriter1", "Updated")

        # Now draft is back to awaiting_review, but let's simulate approved with wrong revision
        draft = self.queue.get_draft(draft_id)
        draft.status = "approved"
        draft.approved_revision = 1  # But latest is version 2
        self.queue.save()

        with self.assertRaises(ValueError) as cm:
            self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        self.assertIn("does not match approved revision", str(cm.exception))

    def test_schedule_approved_draft(self):
        """Test scheduling an approved draft succeeds."""
        draft = self._create_approved_draft("Email")
        draft_id = draft.draft_id

        scheduled_for = "2099-12-01T10:00:00Z"
        schedule = self.scheduler.schedule(draft, scheduled_for)

        self.assertEqual(schedule.draft_id, draft_id)
        self.assertEqual(schedule.channel, "Email")
        self.assertEqual(schedule.revision, 1)
        self.assertEqual(schedule.scheduled_for, scheduled_for)
        self.assertEqual(schedule.status, "scheduled")
        self.assertEqual(schedule.adapter, "local")

        # Draft status should be updated
        draft = self.queue.get_draft(draft_id)
        self.assertEqual(draft.status, "scheduled")

    def test_schedule_persists(self):
        """Test that schedules persist across reloads."""
        draft = self._create_approved_draft("Email")
        schedule = self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        schedule_id = schedule.schedule_id

        # Reload scheduler
        new_scheduler = LocalSchedulingAdapter(str(self.schedules_path))
        loaded = new_scheduler.schedules.get(schedule_id)

        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.schedule_id, schedule_id)
        self.assertEqual(loaded.draft_id, draft.draft_id)

    def test_mark_delivered(self):
        """Test marking a schedule as delivered."""
        draft = self._create_approved_draft("Email")
        schedule = self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        schedule_id = schedule.schedule_id

        delivered = self.scheduler.mark_delivered(schedule_id, drafts=self.queue.drafts, receipt="receipt-123")

        self.assertEqual(delivered.status, "delivered")
        self.assertIsNotNone(delivered.delivered_at)
        self.assertEqual(delivered.receipt, "receipt-123")

    def test_mark_failed(self):
        """Test marking a schedule as failed."""
        draft = self._create_approved_draft("Email")
        schedule = self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        schedule_id = schedule.schedule_id

        failed = self.scheduler.mark_failed(schedule_id, "Connection timeout")

        self.assertEqual(failed.status, "failed")
        self.assertEqual(failed.error, "Connection timeout")

    def test_deliver_due(self):
        """Test delivering due schedules."""
        draft = self._create_approved_draft("Email")

        # Schedule one in the past (due)
        past = (datetime.utcnow() - timedelta(hours=1)).isoformat() + "Z"
        schedule1 = self.scheduler.schedule(draft, past, allow_past=True)

        # Schedule one in the future (not due)
        future = (datetime.utcnow() + timedelta(hours=1)).isoformat() + "Z"
        draft2 = self._create_approved_draft("Social")
        schedule2 = self.scheduler.schedule(draft2, future)

        # Deliver due
        delivered = self.scheduler.deliver_due(drafts=self.queue.drafts)

        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].schedule_id, schedule1.schedule_id)
        self.assertEqual(delivered[0].status, "delivered")

        # schedule2 should still be scheduled
        schedule2_check = self.scheduler.schedules[schedule2.schedule_id]
        self.assertEqual(schedule2_check.status, "scheduled")

    def test_deliver_due_with_as_of(self):
        """Test delivering due schedules with custom as_of time."""
        draft = self._create_approved_draft("Email")

        # Schedule for a specific future time
        future = (datetime.utcnow() + timedelta(hours=2)).isoformat() + "Z"
        schedule = self.scheduler.schedule(draft, future)

        # Deliver as of 3 hours from now (should be due)
        as_of = (datetime.utcnow() + timedelta(hours=3)).isoformat() + "Z"
        delivered = self.scheduler.deliver_due(as_of=as_of, drafts=self.queue.drafts)

        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].status, "delivered")

    def test_deliver_specific_schedule(self):
        """Test delivering a specific schedule by ID."""
        draft = self._create_approved_draft("Email")
        schedule = self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        schedule_id = schedule.schedule_id

        # This is not directly tested in scheduler - it's done via CLI
        # But we can test mark_delivered directly
        delivered = self.scheduler.mark_delivered(schedule_id, drafts=self.queue.drafts)
        self.assertEqual(delivered.status, "delivered")

    def test_list_schedules_filter_by_channel(self):
        """Test listing schedules filtered by channel."""
        draft1 = self._create_approved_draft("Email")
        draft2 = self._create_approved_draft("Social")

        self.scheduler.schedule(draft1, "2099-12-01T10:00:00Z")
        self.scheduler.schedule(draft2, "2099-12-01T11:00:00Z")

        email_schedules = self.scheduler.list_schedules(channel="Email")
        social_schedules = self.scheduler.list_schedules(channel="Social")

        self.assertEqual(len(email_schedules), 1)
        self.assertEqual(email_schedules[0].channel, "Email")
        self.assertEqual(len(social_schedules), 1)
        self.assertEqual(social_schedules[0].channel, "Social")

    def test_list_schedules_filter_by_status(self):
        """Test listing schedules filtered by status."""
        draft = self._create_approved_draft("Email")
        schedule = self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")

        scheduled = self.scheduler.list_schedules(status="scheduled")
        self.assertEqual(len(scheduled), 1)

        self.scheduler.mark_delivered(schedule.schedule_id, drafts=self.queue.drafts)
        delivered = self.scheduler.list_schedules(status="delivered")
        self.assertEqual(len(delivered), 1)

    def test_schedule_updates_draft_status(self):
        """Test that scheduling updates the draft status to scheduled."""
        draft = self._create_approved_draft("Email")
        draft_id = draft.draft_id

        self.assertEqual(draft.status, "approved")

        self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")

        draft = self.queue.get_draft(draft_id)
        self.assertEqual(draft.status, "scheduled")


if __name__ == "__main__":
    unittest.main()
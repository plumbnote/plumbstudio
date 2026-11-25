"""Tests for the editorial queue."""

import tempfile
import unittest
from pathlib import Path

from plumbstudio.models import Brief, DraftItem, Revision
from plumbstudio.queue import EditorialQueue
from plumbstudio.generator import generate_drafts


class TestEditorialQueue(unittest.TestCase):
    """Tests for the EditorialQueue class."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.workspace_path = Path(self.temp_dir) / "workspace.json"
        self.queue = EditorialQueue(str(self.workspace_path))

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

    def test_enqueue_and_list(self):
        """Test enqueueing drafts and listing them."""
        drafts = generate_drafts(self.brief, channels=["Email", "Social"])
        self.queue.enqueue(drafts)

        all_drafts = self.queue.list_drafts()
        self.assertEqual(len(all_drafts), 2)

        email_drafts = self.queue.list_drafts(channel="Email")
        self.assertEqual(len(email_drafts), 1)

        social_drafts = self.queue.list_drafts(channel="Social")
        self.assertEqual(len(social_drafts), 1)

        awaiting = self.queue.list_drafts(status="awaiting_review")
        self.assertEqual(len(awaiting), 2)

    def test_persistence_across_reloads(self):
        """Test that drafts persist across queue reloads."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id

        # Create new queue instance with same workspace
        new_queue = EditorialQueue(str(self.workspace_path))
        loaded_draft = new_queue.get_draft(draft_id)

        self.assertIsNotNone(loaded_draft)
        self.assertEqual(loaded_draft.draft_id, draft_id)
        self.assertEqual(loaded_draft.channel, "Email")
        self.assertEqual(loaded_draft.status, "awaiting_review")

    def test_get_draft(self):
        """Test getting a specific draft by ID."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id
        draft = self.queue.get_draft(draft_id)

        self.assertIsNotNone(draft)
        self.assertEqual(draft.draft_id, draft_id)

        # Non-existent draft
        self.assertIsNone(self.queue.get_draft("non-existent"))

    def test_revise_creates_new_revision(self):
        """Test that revise creates a new revision."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id
        original_revision_count = len(drafts[0].revisions)

        revised = self.queue.revise(
            draft_id,
            body="New body text",
            author="copywriter1",
            note="Updated copy",
            subject="New Subject",
        )

        self.assertEqual(len(revised.revisions), original_revision_count + 1)
        self.assertEqual(revised.latest_revision.version, 2)
        self.assertEqual(revised.latest_revision.body, "New body text")
        self.assertEqual(revised.latest_revision.subject, "New Subject")
        self.assertEqual(revised.latest_revision.author, "copywriter1")
        self.assertEqual(revised.latest_revision.note, "Updated copy")

    def test_revise_resets_status_to_awaiting_review(self):
        """Test that revise resets status to awaiting_review."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id

        # Approve first
        self.queue.approve(draft_id, "reviewer1")
        draft = self.queue.get_draft(draft_id)
        self.assertEqual(draft.status, "approved")

        # Then revise
        self.queue.revise(draft_id, "New body", "copywriter1")
        draft = self.queue.get_draft(draft_id)
        self.assertEqual(draft.status, "awaiting_review")

    def test_revise_clears_approval(self):
        """Test that revise clears prior approval."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id

        # Approve
        self.queue.approve(draft_id, "reviewer1")
        draft = self.queue.get_draft(draft_id)
        self.assertIsNotNone(draft.approved_revision)
        self.assertEqual(draft.approved_by, "reviewer1")

        # Revise
        self.queue.revise(draft_id, "New body", "copywriter1")
        draft = self.queue.get_draft(draft_id)
        self.assertIsNone(draft.approved_revision)
        self.assertIsNone(draft.approved_by)
        self.assertIsNone(draft.approved_at)

    def test_revise_runs_guideline_checks(self):
        """Test that revise runs guideline checks on new revision."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id
        revised = self.queue.revise(draft_id, "New body", "copywriter1")

        self.assertGreater(len(revised.latest_revision.checks), 0)
        check_rules = {c.rule for c in revised.latest_revision.checks}
        self.assertIn("max_length", check_rules)

    def test_request_changes(self):
        """Test requesting changes on a draft."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id
        draft = self.queue.request_changes(draft_id, "reviewer1", "Please fix the tone")

        self.assertEqual(draft.status, "changes_requested")
        self.assertEqual(len(draft.review_notes), 1)
        self.assertEqual(draft.review_notes[0].action, "request_changes")
        self.assertEqual(draft.review_notes[0].author, "reviewer1")
        self.assertEqual(draft.review_notes[0].note, "Please fix the tone")

    def test_approve_draft(self):
        """Test approving a draft."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id
        draft = self.queue.approve(draft_id, "reviewer1", "Looks good")

        self.assertEqual(draft.status, "approved")
        self.assertEqual(draft.approved_revision, 1)
        self.assertEqual(draft.approved_by, "reviewer1")
        self.assertIsNotNone(draft.approved_at)

        # Check review note
        self.assertEqual(len(draft.review_notes), 1)
        self.assertEqual(draft.review_notes[0].action, "approve")
        self.assertEqual(draft.review_notes[0].author, "reviewer1")

    def test_approve_then_revise_clears_approval(self):
        """Test that revising after approval clears the approval."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id

        # Approve
        self.queue.approve(draft_id, "reviewer1")
        draft = self.queue.get_draft(draft_id)
        self.assertEqual(draft.status, "approved")
        self.assertEqual(draft.approved_revision, 1)

        # Revise
        self.queue.revise(draft_id, "Updated body", "copywriter1", "Fixed tone")
        draft = self.queue.get_draft(draft_id)
        self.assertEqual(draft.status, "awaiting_review")
        self.assertIsNone(draft.approved_revision)
        self.assertIsNone(draft.approved_by)

        # But review notes should persist
        self.assertEqual(len(draft.review_notes), 1)
        self.assertEqual(draft.review_notes[0].action, "approve")

    def test_per_channel_approval(self):
        """Test that each channel can be approved independently."""
        drafts = generate_drafts(self.brief, channels=["Email", "Social"])
        self.queue.enqueue(drafts)

        email_id = next(d.draft_id for d in drafts if d.channel == "Email")
        social_id = next(d.draft_id for d in drafts if d.channel == "Social")

        # Approve only Email
        self.queue.approve(email_id, "reviewer1")

        email_draft = self.queue.get_draft(email_id)
        social_draft = self.queue.get_draft(social_id)

        self.assertEqual(email_draft.status, "approved")
        self.assertEqual(social_draft.status, "awaiting_review")

    def test_revision_history_preserved(self):
        """Test that revision history is preserved across operations."""
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)

        draft_id = drafts[0].draft_id

        # Multiple revisions
        self.queue.revise(draft_id, "Revision 2", "author1", "First revision")
        self.queue.revise(draft_id, "Revision 3", "author2", "Second revision")

        draft = self.queue.get_draft(draft_id)
        self.assertEqual(len(draft.revisions), 3)
        self.assertEqual(draft.revisions[0].version, 1)
        self.assertEqual(draft.revisions[1].version, 2)
        self.assertEqual(draft.revisions[2].version, 3)
        self.assertEqual(draft.revisions[1].body, "Revision 2")
        self.assertEqual(draft.revisions[2].body, "Revision 3")

    def test_revise_nonexistent_draft_raises(self):
        """Test that revising a non-existent draft raises ValueError."""
        with self.assertRaises(ValueError):
            self.queue.revise("non-existent", "body", "author")

    def test_request_changes_nonexistent_raises(self):
        """Test that requesting changes on non-existent draft raises ValueError."""
        with self.assertRaises(ValueError):
            self.queue.request_changes("non-existent", "reviewer", "note")

    def test_approve_nonexistent_raises(self):
        """Test that approving non-existent draft raises ValueError."""
        with self.assertRaises(ValueError):
            self.queue.approve("non-existent", "reviewer")


if __name__ == "__main__":
    unittest.main()
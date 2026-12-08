"""End-to-end CLI workflow tests."""

import tempfile
import subprocess
import sys
import unittest
from pathlib import Path


class TestCLI(unittest.TestCase):
    """End-to-end tests for the CLI."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.workspace = Path(self.temp_dir) / "workspace.json"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def run_cli(self, args: list, input_data: str = None) -> subprocess.CompletedProcess:
        """Run the CLI with given arguments."""
        cmd = [
            sys.executable, "-m", "plumbstudio",
            "--workspace", str(self.workspace),
        ] + args
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            input=input_data,
        )

    def test_generate_command(self):
        """Test the generate command."""
        result = self.run_cli(["generate", "demo/fixture.json"])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("[Awaiting review] Email", result.stdout)
        self.assertIn("[Awaiting review] Social", result.stdout)
        self.assertIn("Field Notes Kit", result.stdout)

    def test_generate_with_brand(self):
        """Test generate with brand guidelines."""
        # Create a brand file
        brand_file = Path(self.temp_dir) / "brand.json"
        brand_file.write_text('{"voice": "Professional", "banned_terms": ["spam"]}')

        result = self.run_cli(["generate", "demo/fixture.json", "--brand", str(brand_file)])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")

    def test_generate_custom_channels(self):
        """Test generate with custom channels."""
        result = self.run_cli(["generate", "demo/fixture.json", "--channels", "Email", "LinkedIn", "Blog"])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("[Awaiting review] Email", result.stdout)
        self.assertIn("[Awaiting review] LinkedIn", result.stdout)
        self.assertIn("[Awaiting review] Blog", result.stdout)
        self.assertNotIn("Social", result.stdout)

    def test_queue_command(self):
        """Test the queue command."""
        # First generate some drafts
        self.run_cli(["generate", "demo/fixture.json"])

        # Then list queue
        result = self.run_cli(["queue"])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("awaiting_review", result.stdout)
        self.assertIn("Email", result.stdout)
        self.assertIn("Social", result.stdout)

    def test_queue_filter_status(self):
        """Test queue with status filter."""
        self.run_cli(["generate", "demo/fixture.json"])

        result = self.run_cli(["queue", "--status", "awaiting_review"])

        self.assertEqual(result.returncode, 0)
        self.assertIn("awaiting_review", result.stdout)

    def test_queue_filter_channel(self):
        """Test queue with channel filter."""
        self.run_cli(["generate", "demo/fixture.json"])

        result = self.run_cli(["queue", "--channel", "Email"])

        self.assertEqual(result.returncode, 0)
        self.assertIn("Email", result.stdout)
        self.assertNotIn("Social", result.stdout)

    def test_inspect_command(self):
        """Test the inspect command."""
        # Generate drafts
        gen_result = self.run_cli(["generate", "demo/fixture.json"])
        self.assertEqual(gen_result.returncode, 0)

        # Get draft ID from queue
        queue_result = self.run_cli(["queue"])
        # Parse draft ID from output (it's in the format [status] channel (draft_id))
        # For simplicity, just check inspect works
        lines = queue_result.stdout.strip().split('\n')
        # Find a line with draft_id
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Inspect the draft
        result = self.run_cli(["inspect", draft_id])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("Draft ID:", result.stdout)
        self.assertIn("Channel:", result.stdout)
        self.assertIn("Status:", result.stdout)
        self.assertIn("Revision 1", result.stdout)
        self.assertIn("Checks:", result.stdout)

    def test_revise_command(self):
        """Test the revise command."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Revise
        result = self.run_cli([
            "revise", draft_id,
            "--body", "Updated copy for the product.",
            "--author", "copywriter1",
            "--note", "Updated tone",
        ])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("Created revision 2", result.stdout)
        self.assertIn("awaiting_review", result.stdout)

    def test_request_changes_command(self):
        """Test the request-changes command."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Request changes
        result = self.run_cli([
            "request-changes", draft_id,
            "--reviewer", "reviewer1",
            "--note", "Please make it more professional",
        ])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("Requested changes", result.stdout)
        self.assertIn("changes_requested", result.stdout)

    def test_approve_command(self):
        """Test the approve command."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Approve
        result = self.run_cli([
            "approve", draft_id,
            "--reviewer", "reviewer1",
            "--note", "Approved",
        ])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("Approved draft", result.stdout)
        self.assertIn("approved", result.stdout)

    def test_schedule_command(self):
        """Test the schedule command."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Approve first
        self.run_cli(["approve", draft_id, "--reviewer", "reviewer1"])

        # Schedule
        result = self.run_cli([
            "schedule", draft_id,
            "--at", "2099-12-01T10:00:00Z",
        ])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("Scheduled draft", result.stdout)
        self.assertIn("scheduled", result.stdout)

    def test_schedule_unapproved_fails(self):
        """Test that scheduling unapproved draft fails."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Try to schedule without approval
        result = self.run_cli([
            "schedule", draft_id,
            "--at", "2099-12-01T10:00:00Z",
        ])

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not approved", result.stderr.lower())

    def test_deliver_command(self):
        """Test the deliver command."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Approve and schedule in the past
        self.run_cli(["approve", draft_id, "--reviewer", "reviewer1"])
        self.run_cli(["schedule", draft_id, "--at", "2020-01-01T10:00:00Z", "--allow-past"])

        # Get schedule ID
        sched_result = self.run_cli(["schedules"])
        lines = sched_result.stdout.strip().split('\n')
        schedule_id = None
        for line in lines:
            if line.strip().startswith('[') and ' - ' in line:
                # Format: [status] channel - schedule_id
                parts = line.split(' - ')
                if len(parts) > 1:
                    schedule_id = parts[1].strip()
                    break

        self.assertIsNotNone(schedule_id)

        # Deliver specific schedule
        result = self.run_cli(["deliver", schedule_id])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("as posted", result.stdout)

    def test_deliver_all_due(self):
        """Test deliver --all-due."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Approve and schedule in the past
        self.run_cli(["approve", draft_id, "--reviewer", "reviewer1"])
        self.run_cli(["schedule", draft_id, "--at", "2020-01-01T10:00:00Z", "--allow-past"])

        # Deliver all due
        result = self.run_cli(["deliver", "--all-due"])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("as posted", result.stdout)

    def test_schedules_command(self):
        """Test the schedules command."""
        self.run_cli(["generate", "demo/fixture.json"])

        # Get draft ID
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_id = None
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_id = line[start:end]
                break

        self.assertIsNotNone(draft_id)

        # Approve and schedule
        self.run_cli(["approve", draft_id, "--reviewer", "reviewer1"])
        self.run_cli(["schedule", draft_id, "--at", "2099-12-01T10:00:00Z"])

        # List schedules
        result = self.run_cli(["schedules"])

        self.assertEqual(result.returncode, 0, f"stderr: {result.stderr}")
        self.assertIn("scheduled", result.stdout)
        self.assertIn("Draft:", result.stdout)

    def test_full_workflow(self):
        """Test complete workflow: generate -> approve -> schedule -> deliver."""
        # Generate
        result = self.run_cli(["generate", "demo/fixture.json"])
        self.assertEqual(result.returncode, 0)

        # Get draft IDs for both channels
        queue_result = self.run_cli(["queue"])
        lines = queue_result.stdout.strip().split('\n')
        draft_ids = []
        for line in lines:
            if '(' in line and ')' in line:
                start = line.index('(') + 1
                end = line.index(')')
                draft_ids.append(line[start:end])

        self.assertEqual(len(draft_ids), 2)

        # Approve both
        for draft_id in draft_ids:
            result = self.run_cli(["approve", draft_id, "--reviewer", "reviewer1"])
            self.assertEqual(result.returncode, 0)

        # Schedule both
        for draft_id in draft_ids:
            result = self.run_cli(["schedule", draft_id, "--at", "2099-12-01T10:00:00Z"])
            self.assertEqual(result.returncode, 0)

        # Deliver all due as of after scheduled time
        result = self.run_cli(["deliver", "--all-due", "--as-of", "2099-12-02T00:00:00Z"])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.count("as posted"), 2)

        # Verify queue reflects delivered status
        delivered_queue = self.run_cli(["queue", "--status", "delivered"])
        self.assertEqual(delivered_queue.returncode, 0)
        self.assertIn("[delivered] Email", delivered_queue.stdout)
        self.assertIn("[delivered] Social", delivered_queue.stdout)


if __name__ == "__main__":
    unittest.main()
"""Test that the demo still produces the exact expected output."""

import subprocess
import sys
import unittest


class TestDemo(unittest.TestCase):
    """Test the demo script output matches README.md exactly."""

    def test_demo_output(self):
        """Run demo/run.py and verify output matches documented output."""
        result = subprocess.run(
            [sys.executable, "demo/run.py"],
            capture_output=True,
            text=True,
            cwd=".",
        )

        self.assertEqual(result.returncode, 0, f"Demo failed: {result.stderr}")

        # Expected output from README.md
        expected = """[Awaiting review] Email
Meet Field Notes Kit. Capture site observations in one pocket notebook. Preview the field guide.
[Awaiting review] Social
Field teams: Capture site observations in one pocket notebook. Discover Field Notes Kit.
"""

        self.assertEqual(result.stdout, expected)


if __name__ == "__main__":
    unittest.main()
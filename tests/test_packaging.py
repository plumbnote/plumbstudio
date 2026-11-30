"""Packaging and smoke tests for PlumbStudio Windows executable artifacts."""

from __future__ import annotations

import os
import struct
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGING_DIR = REPO_ROOT / "packaging"


class TestPackagingArtifacts(unittest.TestCase):
    def test_build_script_present_and_configured(self):
        script = PACKAGING_DIR / "build.ps1"
        self.assertTrue(script.exists(), "packaging/build.ps1 must exist")
        content = script.read_text(encoding="utf-8")
        self.assertIn("--onedir", content)
        self.assertIn("--windowed", content)
        self.assertIn("plumbstudio.ico", content)
        self.assertIn("version_info.txt", content)
        self.assertIn("--smoke-test", content)

    def test_ico_icon_valid_multi_size(self):
        ico_path = PACKAGING_DIR / "plumbstudio.ico"
        self.assertTrue(ico_path.exists(), "packaging/plumbstudio.ico must exist")
        raw = ico_path.read_bytes()
        self.assertGreater(len(raw), 100)
        # ICO header: reserved(2)=0, type(2)=1, count(2)>=1
        reserved, icon_type, count = struct.unpack("<HHH", raw[:6])
        self.assertEqual(reserved, 0)
        self.assertEqual(icon_type, 1)
        self.assertGreaterEqual(count, 4, "ICO should contain multiple icon sizes")

    def test_version_info_file_valid(self):
        ver_path = PACKAGING_DIR / "version_info.txt"
        self.assertTrue(ver_path.exists(), "packaging/version_info.txt must exist")
        text = ver_path.read_text(encoding="utf-8")
        self.assertIn("VSVersionInfo", text)
        import plumbstudio

        parts = [int(p) for p in plumbstudio.__version__.split(".")] + [0]
        tuple_text = "(" + ", ".join(str(p) for p in parts[:4]) + ")"
        dotted = ".".join(str(p) for p in parts[:4])
        self.assertIn(f"filevers={tuple_text}", text)
        self.assertIn(f"prodvers={tuple_text}", text)
        self.assertIn(f"u'{dotted}'", text)
        self.assertIn("PlumbStudio.exe", text)
        self.assertIn("Plumbnote", text)

    def test_app_smoke_test_flag_exits_cleanly(self):
        try:
            import PySide6  # noqa: F401
        except ImportError:
            self.skipTest("PySide6 not installed")

        from plumbstudio.ui.app import main as gui_main

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace.json"
            exit_code = gui_main(["--smoke-test", "--workspace", str(ws)])
            self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()


def test_version_is_consistent_across_release_files():
    """pyproject.toml, plumbstudio.__version__ and the installers must agree."""
    import re

    import plumbstudio

    root = Path(__file__).resolve().parents[1]
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE)
    assert match and match.group(1) == plumbstudio.__version__
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{plumbstudio.__version__}]" in changelog
    for installer in ("install.ps1", "install.sh"):
        text = (root / installer).read_text(encoding="utf-8")
        assert plumbstudio.__version__ in text, installer

"""packaging/build_msix.py: the Store manifest and logos (CI's release job runs the real makeappx)."""

import importlib.util
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import plumbstudio

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_msix", REPO / "packaging" / "build_msix.py")
build_msix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_msix)

NS = {"m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
      "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
      "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"}


class TestManifest(unittest.TestCase):
    def parse(self, env):
        return ET.fromstring(build_msix.render_manifest(build_msix.app_version(), env).encode("utf-8"))

    def test_defaults_when_repo_variables_are_unset_or_empty(self):
        root = self.parse({"MSIX_IDENTITY_NAME": "", "MSIX_PUBLISHER": ""})
        identity = root.find("m:Identity", NS)
        self.assertEqual(identity.get("Name"), "Plumbnote.PlumbStudio")
        self.assertEqual(identity.get("Publisher"), "CN=Plumbnote")
        self.assertEqual(identity.get("Version"), f"{plumbstudio.__version__}.0")
        self.assertEqual(root.find("m:Properties/m:PublisherDisplayName", NS).text, "Plumbnote")

    def test_partner_center_values_are_used_and_escaped(self):
        root = self.parse({"MSIX_IDENTITY_NAME": "12345Plumbnote.PlumbStudio",
                           "MSIX_PUBLISHER": 'CN=ABC-123, O="Plumb & Co"',
                           "MSIX_PUBLISHER_DISPLAY_NAME": "Plumb <Note>"})
        identity = root.find("m:Identity", NS)
        self.assertEqual(identity.get("Name"), "12345Plumbnote.PlumbStudio")
        self.assertEqual(identity.get("Publisher"), 'CN=ABC-123, O="Plumb & Co"')
        self.assertEqual(root.find("m:Properties/m:PublisherDisplayName", NS).text, "Plumb <Note>")

    def test_full_trust_desktop_app(self):
        root = self.parse({})
        app = root.find("m:Applications/m:Application", NS)
        self.assertEqual(app.get("EntryPoint"), "Windows.FullTrustApplication")
        self.assertEqual(app.get("Executable"), "PlumbStudio.exe")
        self.assertEqual(root.find("m:Capabilities/rescap:Capability", NS).get("Name"), "runFullTrust")
        visuals = app.find("uap:VisualElements", NS)
        named = {visuals.get("Square44x44Logo"), visuals.get("Square150x150Logo"), root.find("m:Properties/m:Logo", NS).text}
        self.assertEqual(named, {f"Assets\\{name}" for name in build_msix.LOGOS})
        self.assertNotIn("{{", build_msix.render_manifest("1.2.0", {}))

    def test_missing_build_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build_msix.main(["--dist", tmp, "--out", tmp]), 2)


class TestLogos(unittest.TestCase):
    def test_logos_from_the_app_icon(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is a build-time tool only")
        with tempfile.TemporaryDirectory() as tmp:
            build_msix.write_logos(Path(tmp))
            for name, size in build_msix.LOGOS.items():
                with Image.open(Path(tmp) / name) as logo:
                    self.assertEqual(logo.size, (size, size))


if __name__ == "__main__":
    unittest.main()

"""Wrap the PyInstaller folder (dist/PlumbStudio) into an unsigned .msix for Microsoft Store submission.

The Microsoft Store signs the package after certification; an unsigned .msix cannot be installed
directly, so it is a workflow artifact, never a release asset. Identity values come from the
MSIX_IDENTITY_NAME, MSIX_PUBLISHER and MSIX_PUBLISHER_DISPLAY_NAME environment variables (repository
variables in release.yml); see docs/MICROSOFT_STORE.md. Needs Pillow (build time only) and makeappx.exe
from the Windows SDK.

    python packaging/build_msix.py [--dist dist/PlumbStudio] [--out release-msix]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Mapping, Optional
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).with_name("msix") / "AppxManifest.xml"
ICON = Path(__file__).with_name("plumbstudio.ico")
LOGOS = {"StoreLogo.png": 50, "Square44x44Logo.png": 44, "Square150x150Logo.png": 150}
DEFAULTS = {
    "MSIX_IDENTITY_NAME": "Plumbnote.PlumbStudio",
    "MSIX_PUBLISHER": "CN=Plumbnote",
    "MSIX_PUBLISHER_DISPLAY_NAME": "Plumbnote",
}


def app_version() -> str:
    text = (ROOT / "plumbstudio" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'^__version__ = "([^"]+)"', text, re.M).group(1)


def render_manifest(version: str, env: Mapping[str, str] = os.environ) -> str:
    """The manifest for ``version`` (MSIX wants four parts: 1.2.0 -> 1.2.0.0)."""
    values = {key: env.get(key) or default for key, default in DEFAULTS.items()}  # unset repo variables arrive empty
    fields = {
        "NAME": values["MSIX_IDENTITY_NAME"],
        "PUBLISHER": values["MSIX_PUBLISHER"],
        "PUBLISHER_DISPLAY_NAME": values["MSIX_PUBLISHER_DISPLAY_NAME"],
        "VERSION": f"{version}.0",
    }
    text = TEMPLATE.read_text(encoding="utf-8")
    for key, value in fields.items():
        text = text.replace("{{%s}}" % key, escape(value, {'"': "&quot;"}))
    return text


def write_logos(assets: Path, icon: Path = ICON) -> None:
    from PIL import Image  # build-time only, not a runtime dependency

    assets.mkdir(parents=True, exist_ok=True)
    with Image.open(icon) as image:
        image.size = max(image.ico.sizes())  # largest frame of the .ico
        source = image.convert("RGBA")
    for name, size in LOGOS.items():
        source.resize((size, size), Image.LANCZOS).save(assets / name)


def find_makeappx() -> Optional[str]:
    found = shutil.which("makeappx")
    if found:
        return found
    kits = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits" / "10" / "bin"
    candidates = sorted(kits.glob("10.*/x64/makeappx.exe"), key=lambda p: [int(n) for n in p.parent.parent.name.split(".")])
    return str(candidates[-1]) if candidates else None


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, default=ROOT / "dist" / "PlumbStudio")
    parser.add_argument("--out", type=Path, default=ROOT / "release-msix")
    args = parser.parse_args(argv)
    if not (args.dist / "PlumbStudio.exe").is_file():
        print(f"build_msix: error: {args.dist / 'PlumbStudio.exe'} not found; run packaging/build.ps1 first", file=sys.stderr)
        return 2
    makeappx = find_makeappx()
    if not makeappx:
        print("build_msix: error: makeappx.exe not found; install the Windows SDK", file=sys.stderr)
        return 3
    version = app_version()
    args.out.mkdir(parents=True, exist_ok=True)
    package = args.out / f"PlumbStudio-v{version}-x64.msix"
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / "PlumbStudio"
        shutil.copytree(args.dist, staging)
        (staging / "AppxManifest.xml").write_text(render_manifest(version), encoding="utf-8")
        write_logos(staging / "Assets")
        result = subprocess.run([makeappx, "pack", "/o", "/d", str(staging), "/p", str(package)])
    if result.returncode != 0:
        print(f"build_msix: error: makeappx failed with exit code {result.returncode}", file=sys.stderr)
        return 3
    print(f"Unsigned MSIX for Store submission: {package}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

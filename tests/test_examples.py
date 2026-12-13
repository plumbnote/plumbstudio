"""Every example in examples/ runs as its README says, offline, from a copy of the repository layout."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = REPO / "examples"


def _commands(readme: Path):
    """The first fenced sh block of a README: the exact commands it tells you to run."""
    block = re.search(r"```sh\n(.*?)```", readme.read_text(encoding="utf-8"), re.S).group(1)
    return [line.split("#")[0].strip() for line in block.splitlines() if line.strip()]


@pytest.fixture
def root(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "examples", ignore=shutil.ignore_patterns("out"))
    return tmp_path


def _run(command: str, cwd: Path):
    words = command.split()
    if words[0] == "plumbstudio":
        words = [sys.executable, "-m", "plumbstudio", *words[1:]]
    elif words[0] == "python":
        words[0] = sys.executable
    env = {**__import__("os").environ, "PYTHONPATH": str(REPO)}
    return subprocess.run(words, cwd=cwd, capture_output=True, text=True, timeout=120, env=env)


def test_every_example_folder_has_a_readme_with_commands():
    folders = [p for p in EXAMPLES.iterdir() if p.is_dir()]
    assert len(folders) >= 4
    for folder in folders:
        assert _commands(folder / "README.md"), folder


def test_first_campaign(root):
    first, second = (_run(c, root) for c in _commands(EXAMPLES / "first-campaign" / "README.md"))
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stdout + second.stderr
    report = json.loads((root / "examples/first-campaign/out/report/report.json").read_text(encoding="utf-8"))
    assert report["passed"] and report["summary"]["drafts"] == 4


def test_brand_rules(root):
    generate, report = (_run(c, root) for c in _commands(EXAMPLES / "brand-rules" / "README.md"))
    assert generate.returncode == 0 and "Failed checks: banned_terms" in generate.stdout
    assert report.returncode == 1 and "revolutionary" in report.stdout


@pytest.mark.parametrize("name", ["catch-an-invented-claim", "mcp-client"])
def test_script_examples(root, name):
    (command,) = _commands(EXAMPLES / name / "README.md")[:1]
    result = _run(command, root)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "unsupported_claims" in result.stdout

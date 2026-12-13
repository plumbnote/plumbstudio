"""PlumbCheck parity: reports, the guide (CLI and the ? key), the update check, plugin and server.json."""

from __future__ import annotations

import contextlib
import io
import json
import os
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import pytest

from plumbstudio import __version__, cli, guide, report, updater
from plumbstudio.demo import run as run_demo

REPO = Path(__file__).resolve().parent.parent


def _cli(*args: str):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(args))
    return code, out.getvalue(), err.getvalue()


@pytest.fixture(scope="module")
def demo_workspace(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("demo") / "ws"
    with contextlib.redirect_stdout(io.StringIO()):
        run_demo(folder)
    return folder / "workspace.json"


# -- report ---------------------------------------------------------------------------------------


def test_report_every_format_from_the_demo(demo_workspace, tmp_path):
    code, out, _ = _cli("--workspace", str(demo_workspace), "report", "--format", "all", "--out", str(tmp_path))
    assert code == 0, out
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert data["passed"] and data["summary"]["drafts"] == 4
    assert data["summary"]["schedules_by_status"] == {"scheduled": 4}
    suite = ET.parse(tmp_path / "junit.xml").getroot()
    assert suite.get("tests") == str(data["summary"]["checks"]) and suite.get("failures") == "0"
    assert "PlumbStudio report: passed" in (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in (tmp_path / "report.html").read_text(encoding="utf-8")


def test_report_fails_on_a_failed_check_and_escapes_copy(tmp_path):
    ws = tmp_path / "workspace.json"
    brief = REPO / "plumbstudio" / "demo_brief.json"
    assert _cli("--workspace", str(ws), "generate", str(brief), "--channels", "Email")[0] == 0
    draft_id = next(iter(json.loads(ws.read_text(encoding="utf-8"))["drafts"]))
    body = "<script>x</script> | Trusted by 10,000 crews. Field Notes Kit. Preview the field guide."
    assert _cli("--workspace", str(ws), "revise", draft_id, "--body", body, "--author", "a")[0] == 0

    code, out, _ = _cli("--workspace", str(ws), "report", "--format", "json")
    data = json.loads(out)
    assert code == 1 and not data["passed"]
    assert data["drafts"][0]["failed_checks"] == ["unsupported_claims"]
    html_text = report.to_html(data)
    assert "<script>x" not in html_text and "&lt;script&gt;" in html_text
    assert "<script>" not in report.to_markdown(data)
    suite = ET.fromstring(report.to_junit(data))
    failures = suite.findall(".//failure")
    assert len(failures) == 1 and failures[0].get("type") == "unsupported_claims"


def test_report_refuses_to_overwrite_the_workspace_and_needs_out_for_all(demo_workspace):
    assert _cli("--workspace", str(demo_workspace), "report", "--format", "json", "--out", str(demo_workspace))[0] == 2
    assert _cli("--workspace", str(demo_workspace), "report", "--format", "all")[0] == 2
    missing = demo_workspace.parent / "missing" / "workspace.json"
    code, _, err = _cli("--workspace", str(missing), "report")
    assert code == 2 and "No workspace" in err


# -- guide ----------------------------------------------------------------------------------------


def test_guide_cli_matches_the_tours():
    code, out, _ = _cli("guide")
    assert code == 0
    for tour in guide.TOURS:
        assert f"## {tour.title}" in out
        for step in tour.steps:
            assert step.title in out
    code, out, _ = _cli("guide", "schedule")
    assert code == 0 and "Schedule" in out and "Drafts & Review" not in out


def test_every_cli_command_in_the_guide_exists():
    commands = set(cli.create_parser()._subparsers._group_actions[0].choices)
    for tour in guide.TOURS:
        for step in tour.steps:
            if step.cli.startswith("plumbstudio "):
                assert step.cli.split()[1] in commands, step.cli


# -- update check ---------------------------------------------------------------------------------


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_update_check_sends_only_a_plain_get(monkeypatch):
    seen = {}

    def fake_open(self, request, timeout=None):
        seen.update(url=request.full_url, headers=dict(request.header_items()), data=request.data,
                    method=request.get_method(), timeout=timeout)
        return _Response(json.dumps({"tag_name": "v9.0.0", "html_url": "https://github.com/x"}).encode())

    monkeypatch.setattr("urllib.request.OpenerDirector.open", fake_open)
    info = updater.check("1.2.0")
    assert info.update_available and info.latest == "9.0.0" and "9.0.0" in info.message
    assert seen["url"] == "https://api.github.com/repos/plumbnote/plumbstudio/releases/latest"
    assert seen["method"] == "GET" and seen["data"] is None and seen["timeout"] == 5.0
    assert {k.lower() for k in seen["headers"]} == {"accept", "user-agent"}


def test_update_check_versions_offline_and_no_release(monkeypatch):
    assert updater.is_newer("v1.10.0", "1.9.9") and not updater.is_newer("1.2.0", "1.2.0")
    assert not updater.check("1.2.0", fetch=lambda: ("1.2.0", "u")).update_available
    assert updater.check("1.2.0", fetch=lambda: (None, "u")).latest is None

    def offline(self, request, timeout=None):
        raise urllib.error.URLError("no network")

    monkeypatch.setattr("urllib.request.OpenerDirector.open", offline)
    with pytest.raises(updater.UpdateCheckError):
        updater.check()
    assert _cli("update-check")[0] == 3


def test_update_check_env_switch(monkeypatch):
    monkeypatch.setenv(updater.ENV_OFF, "1")
    assert updater.disabled_by_env()
    monkeypatch.setenv(updater.ENV_OFF, "0")
    assert not updater.disabled_by_env()


def test_redirect_to_another_host_is_refused():
    handler = updater._SameHostRedirect()
    with pytest.raises(updater.UpdateCheckError):
        handler.redirect_request(None, None, 302, "", {}, "https://evil.example/x")


# -- packaging: server.json, plugin, README marker -------------------------------------------------


def test_server_json_matches_the_package():
    server = json.loads((REPO / "server.json").read_text(encoding="utf-8"))
    assert server["name"] == "io.github.plumbnote/plumbstudio"
    assert server["version"] == __version__
    assert len(server["description"]) <= 100  # the MCP Registry rejects longer descriptions
    (package,) = server["packages"]
    assert (package["registryType"], package["identifier"], package["version"]) == ("pypi", "plumbstudio", __version__)
    assert package["packageArguments"] == [{"type": "positional", "value": "mcp"}]
    assert "mcp-name: io.github.plumbnote/plumbstudio" in (REPO / "README.md").read_text(encoding="utf-8")


def test_plugin_wraps_the_packaged_skill():
    plugin = REPO / "plugins" / "plumbstudio"
    manifest = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "plumbstudio" and manifest["version"] == __version__
    servers = json.loads((plugin / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert servers["plumbstudio"]["args"][-1] == "mcp"
    packaged = (REPO / "plumbstudio" / "skill" / "SKILL.md").read_text(encoding="utf-8")
    assert (plugin / "skills" / "plumbstudio" / "SKILL.md").read_text(encoding="utf-8") == packaged
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    (entry,) = market["plugins"]
    assert entry["name"] == "plumbstudio" and entry["version"] == __version__ and (REPO / entry["source"]).resolve() == plugin.resolve()


def test_no_old_username_anywhere():
    old = "stepan" + "4002"
    for path in REPO.rglob("*"):
        if path.is_file() and ".git" not in path.parts and path.suffix in {".md", ".py", ".json", ".yml", ".html", ".toml"}:
            assert old not in path.read_text(encoding="utf-8", errors="ignore"), path


# -- GUI: the ? key and the background update check -----------------------------------------------


def test_guide_dialog_and_update_check_in_the_window(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    monkeypatch.delenv(updater.ENV_OFF, raising=False)
    window = PlumbStudioMainWindow(workspace_path=str(tmp_path / "workspace.json"),
                                   settings_path=tmp_path / "settings.json", ui_state_path=tmp_path / "ui.ini")
    try:
        guide_action = window.findChild(type(window.update_check_action), "guideAction")
        assert "?" in [s.toString() for s in guide_action.shortcuts()]
        dialog = window.open_guide()
        dialog.start_tour(2)  # Schedule
        assert window.nav_list.currentRow() == guide.TOURS[2].page
        assert dialog.step_title.text() == guide.TOURS[2].steps[0].title
        dialog.go(1)
        assert dialog.step_title.text() == guide.TOURS[2].steps[1].title and dialog.back_btn.isEnabled()
        for _ in guide.TOURS[2].steps:
            dialog.go(1)  # past the last step: the next tour starts
        assert dialog.tour_index == 3 and window.nav_list.currentRow() == guide.TOURS[3].page
        dialog.close()

        messages = []
        window.update_checked.disconnect()
        window.update_checked.connect(messages.append)
        found = updater.UpdateInfo("1.2.0", "9.0.0", "https://example.test", True)
        window.start_update_check(check=lambda: found).join(5)
        app.processEvents()
        assert messages and "9.0.0" in messages[0]

        window.update_check_action.setChecked(False)  # the setting turns the startup check off
        assert window.start_update_check(check=lambda: found) is None
        window.update_check_action.setChecked(True)
        monkeypatch.setenv(updater.ENV_OFF, "1")  # and so does the environment variable
        assert window.start_update_check(check=lambda: found) is None
    finally:
        window.close()


# -- the GitHub Action's pull request comment ------------------------------------------------------


def _load_action_comment():
    import importlib.util

    spec = importlib.util.spec_from_file_location("action_comment", REPO / "scripts" / "action_comment.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_action_comment_posts_then_updates_its_own_comment():
    comments = [{"id": 1, "body": "someone else"}]
    calls = []

    def request(method, url, token, body=None):
        calls.append((method, url, body))
        if method == "GET":
            return 200, list(comments)
        if method == "POST":
            comments.append({"id": 2, "body": body["body"]})
            return 201, {}
        comments[-1]["body"] = body["body"]
        return 200, {}

    module = _load_action_comment()
    first = module.upsert_comment("t", "o/r", 7, "report v1", "plumbstudio-report", request=request)
    second = module.upsert_comment("t", "o/r", 7, "report v2", "plumbstudio-report", request=request)
    assert first == {"ok": True, "status": 201, "updated": False}
    assert second["updated"] and calls[-1][0] == "PATCH" and calls[-1][1].endswith("/issues/comments/2")
    assert comments[-1]["body"].startswith(module.marker("plumbstudio-report")) and "report v2" in comments[-1]["body"]
    assert len(comments) == 2


def test_action_comment_never_fails_the_job(tmp_path, monkeypatch, capsys):
    module = _load_action_comment()
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 3}}), encoding="utf-8")
    (tmp_path / "report.md").write_text("hi", encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(module, "upsert_comment", lambda *a, **k: {"ok": False, "status": 403})
    assert module.main([str(tmp_path / "report.md")]) == 0
    assert "HTTP 403" in capsys.readouterr().out
    event.write_text("{}", encoding="utf-8")
    assert module.main([str(tmp_path / "report.md")]) == 0


def test_action_yml_runs_the_report():
    action = (REPO / "action.yml").read_text(encoding="utf-8")
    for needle in ("report --format all", "GITHUB_STEP_SUMMARY", "scripts/action_comment.py", "default: plumbstudio\n"):
        assert needle in action


# -- the docs website -----------------------------------------------------------------------------


def test_site_builds_with_working_internal_links(tmp_path):
    pytest.importorskip("markdown")
    import importlib.util
    import re

    spec = importlib.util.spec_from_file_location("build_site", REPO / "scripts" / "build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pages = module.build(tmp_path / "site")
    assert "index.html" in pages and "blog/index.html" in pages and "BENCHMARK.html" in pages
    assert any(p.startswith("blog/2026-12-13") for p in pages)
    for page in pages:
        text = (tmp_path / "site" / page).read_text(encoding="utf-8")
        for href in re.findall(r'(?:href|src)="([^"#]+)', text):
            if not re.match(r"^[a-z]+:", href):
                assert (tmp_path / "site" / page).parent.joinpath(href).resolve().exists(), (page, href)


def test_benchmark_page_comes_from_a_recorded_run():
    data = json.loads((REPO / "docs" / "benchmark" / "results.json").read_text(encoding="utf-8"))
    page = (REPO / "docs" / "BENCHMARK.md").read_text(encoding="utf-8")
    for name, result in data["results"].items():
        assert f"| {name} | {result['median_ms']:.2f} ms |" in page
    assert data["machine"]["cpu"] in page

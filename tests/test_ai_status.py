"""AI setup is checked offline and the app says exactly what is missing (pass 2).

No test here reaches a network: ``_urlopen`` is replaced by a function that fails
the test, and the keyring and DPAPI lookups are faked.
"""

from __future__ import annotations

import json
import sys

import pytest

from plumbstudio import providers
from plumbstudio.cli import create_parser, main as cli_main
from plumbstudio.generator import DEFAULT_CHANNELS

from test_mvp_hardening import _brief_file

SECRET = "sk-status-sentinel-never-shown"


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    """No network, no real keyring, no real ~/.plumbnote."""

    def no_network(*_a, **_k):
        raise AssertionError("ai-status must not contact a provider")

    class NoKeyring:
        @staticmethod
        def get_password(_service, _name):
            return None

    monkeypatch.setattr(providers, "_urlopen", no_network)
    monkeypatch.setitem(sys.modules, "keyring", NoKeyring)
    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path))
    for name in ("GROQ_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def _config(tmp_path, providers_block, defaults=None):
    path = tmp_path / "providers.json"
    path.write_text(json.dumps({"version": 1, "providers": providers_block, "defaults": defaults or {}}), encoding="utf-8")
    return path


GROQ = {"enabled": True, "type": "groq", "secret": "keyring"}


# -- core ------------------------------------------------------------------


def test_missing_file_says_where_it_looked_and_how_to_fix(tmp_path):
    status = providers.ai_status()
    assert not status.ready and not status.config_error
    assert str(tmp_path / "providers.json") in status.reason
    assert "PlumbCenter" in status.fix and "PLUMBNOTE_HOME" in status.fix


def test_unreadable_file_is_a_config_error_not_no_provider(tmp_path):
    (tmp_path / "providers.json").write_text("{not json", encoding="utf-8")
    status = providers.ai_status()
    assert status.config_error and "not valid JSON" in status.reason


def test_no_enabled_provider_and_unknown_name(tmp_path):
    _config(tmp_path, {"groq": {**GROQ, "enabled": False}})
    assert "no enabled AI provider" in providers.ai_status().reason
    assert "disabled" in providers.ai_status("groq").reason
    assert "no AI provider named 'nope'" in providers.ai_status("nope").reason


def test_missing_key_names_the_keyring_account_and_env_variable(tmp_path):
    _config(tmp_path, {"groq": GROQ})
    status = providers.ai_status()
    assert status.reason == "no API key found for groq" and status.provider == "groq"
    assert "account 'groq'" in status.fix and "GROQ_API_KEY" in status.fix


def test_ready_reports_the_key_source_never_the_key(tmp_path, monkeypatch):
    _config(tmp_path, {"groq": GROQ})
    monkeypatch.setattr(providers, "_keyring_get", lambda _s, _u: SECRET)
    status = providers.ai_status()
    assert status.ready and status.key_source == "OS keyring" and status.host == "api.groq.com"
    assert SECRET not in repr(status)

    monkeypatch.setattr(providers, "_keyring_get", lambda _s, _u: None)
    monkeypatch.setenv("GROQ_API_KEY", SECRET)
    assert providers.ai_status().key_source == "environment variable GROQ_API_KEY"


def test_generation_falls_back_with_the_same_reason(tmp_path):
    (tmp_path / "providers.json").write_text("{not json", encoding="utf-8")
    from plumbstudio.models import Brief
    from test_mvp_hardening import BRIEF

    failures = {}
    providers.generate_channel_copy_ai(Brief.from_dict(dict(BRIEF)), "Email", failures=failures)
    assert "cannot be read" in failures["Email"]  # was "no AI provider is set up"


# -- CLI -------------------------------------------------------------------


def test_cli_ai_status_exit_codes(tmp_path, monkeypatch, capsys):
    assert cli_main(["ai-status"]) == 1
    out = capsys.readouterr().out
    assert "Not ready: no AI provider is set up" in out and "Fix: " in out
    assert "Offline templates work without AI" in out

    _config(tmp_path, {"groq": GROQ})
    monkeypatch.setenv("GROQ_API_KEY", SECRET)
    assert cli_main(["ai-status"]) == 0
    out = capsys.readouterr().out
    assert "Provider: groq" in out and "environment variable GROQ_API_KEY" in out and SECRET not in out

    (tmp_path / "providers.json").write_text("[", encoding="utf-8")
    assert cli_main(["ai-status"]) == 2


def test_cli_ai_status_needs_no_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    cli_main(["ai-status"])
    assert not (tmp_path / ".plumbstudio").exists()


def test_generate_prints_draft_ids_and_the_next_step(tmp_path, capsys):
    assert cli_main(["--workspace", str(tmp_path / "ws.json"), "generate", _brief_file(tmp_path)]) == 0
    out = capsys.readouterr().out
    ids = list(json.loads((tmp_path / "ws.json").read_text(encoding="utf-8"))["drafts"])
    for draft_id in ids:
        assert f"({draft_id})" in out
    assert f"Next: plumbstudio inspect {ids[0]}" in out


def test_help_has_a_quickstart_and_the_exit_codes():
    text = create_parser().format_help()
    assert "quickstart (offline, no account, no API key)" in text and "plumbstudio demo " in text
    assert "plumbstudio ai-status" in text and "130 interrupted" in text


# -- desktop app -----------------------------------------------------------


@pytest.fixture
def brief_view(tmp_path, monkeypatch):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    QApplication.instance() or QApplication([])
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda _p, title, *a, **k: asked.append(title) or QMessageBox.No)
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, title, *a, **k: asked.append(title))
    win = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    view = win.brief_view
    view.asked = asked
    yield view
    win.draft_view._loaded = win.draft_view._editor_text()
    win.close()


def test_app_names_what_is_missing_and_still_generates_offline(brief_view, tmp_path):
    view = brief_view
    view.ai_toggle.setChecked(True)
    hint = view.provider_hint.text()
    assert hint.startswith("AI not ready: no AI provider is set up") and str(tmp_path) in hint
    assert "local templates are used" in hint

    view.product_input.setText("Field Notes Kit")
    view.audience_input.setText("Field teams")
    view.benefit_input.setText("Capture site observations in one pocket notebook.")
    view.cta_input.setText("Preview the field guide.")
    view._channel_checks[DEFAULT_CHANNELS[0]].setChecked(True)
    view.generate_btn.click()
    assert "Send brief to AI provider?" not in view.asked  # nothing to send, so no consent prompt
    assert "AI unavailable for" in view.last_notice and "does not exist" in view.last_notice
    assert view._queue.list_drafts()


def test_app_hint_names_a_missing_key(brief_view, tmp_path):
    _config(tmp_path, {"groq": GROQ}, defaults={"plumbstudio": "groq"})
    brief_view.refresh_providers()
    brief_view.ai_toggle.setChecked(True)
    assert "no API key found for groq" in brief_view.provider_hint.text()
    assert "GROQ_API_KEY" in brief_view.provider_hint.text()

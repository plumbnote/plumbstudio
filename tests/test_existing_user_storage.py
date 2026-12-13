"""An existing user's ~/.plumbnote still loads after the move to plumbnote-common.

The storage contract must not change: settings.json merge-writes, keyring service
"plumbnote" with account "<id>", and the DPAPI fallback file secrets/<id>.bin.
"""

from __future__ import annotations

import json
import sys
import types

import pytest

from plumbstudio import providers, settings_sync


@pytest.fixture
def existing_home(tmp_path, monkeypatch):
    """A PLUMBNOTE_HOME written by an earlier release (and by PlumbCenter)."""
    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path))
    (tmp_path / "settings.json").write_text(json.dumps({
        "version": 1,
        "theme": "Light",
        "plumbcenter": {"window": [10, 20, 800, 600]},
    }), encoding="utf-8")
    (tmp_path / "providers.json").write_text(json.dumps({
        "version": 1,
        "providers": {
            "openai": {"enabled": True, "type": "openai", "secret": "keyring"},
            "groq": {"enabled": True, "type": "groq", "secret": "dpapi"},
        },
        "defaults": {"plumbstudio": "openai"},
    }), encoding="utf-8")
    return tmp_path


def _fake_keyring(monkeypatch, store):
    module = types.SimpleNamespace(get_password=lambda service, account: store.get((service, account)))
    monkeypatch.setitem(sys.modules, "keyring", module)


def test_paths_are_unchanged(existing_home):
    assert settings_sync.default_settings_path() == existing_home / "settings.json"
    assert providers.default_providers_path() == existing_home / "providers.json"


def test_existing_settings_load_and_a_save_keeps_every_other_key(existing_home):
    assert settings_sync.load_shared_theme() == "light"
    settings_sync.save_shared_theme("dark")
    saved = json.loads((existing_home / "settings.json").read_text(encoding="utf-8"))
    assert saved == {"version": 1, "theme": "dark", "plumbcenter": {"window": [10, 20, 800, 600]}}


def test_a_key_in_the_keyring_under_service_plumbnote_account_id_still_loads(existing_home, monkeypatch):
    _fake_keyring(monkeypatch, {("plumbnote", "openai"): "sk-existing"})
    config = existing_home / "providers.json"
    provider = providers.get_provider("openai", str(config))
    assert providers._find_api_key(provider, config) == ("sk-existing", "OS keyring")


def test_a_key_in_the_dpapi_file_secrets_id_bin_still_loads(existing_home, monkeypatch):
    _fake_keyring(monkeypatch, {})
    (existing_home / "secrets").mkdir()
    (existing_home / "secrets" / "groq.bin").write_bytes(b"blob")
    monkeypatch.setattr(providers, "_unprotect_dpapi", lambda blob: "gsk-existing" if blob == b"blob" else None)
    config = existing_home / "providers.json"
    provider = providers.get_provider("groq", str(config))
    assert providers._find_api_key(provider, config) == ("gsk-existing", "Windows DPAPI")


@pytest.mark.skipif(sys.platform != "win32", reason="real DPAPI needs Windows")
def test_a_real_dpapi_blob_written_for_this_user_still_decrypts(existing_home, monkeypatch):
    from plumbnote_common.secrets import dpapi_protect

    _fake_keyring(monkeypatch, {})
    (existing_home / "secrets").mkdir()
    (existing_home / "secrets" / "groq.bin").write_bytes(dpapi_protect(b"gsk-real"))
    config = existing_home / "providers.json"
    provider = providers.get_provider("groq", str(config))
    assert providers._find_api_key(provider, config)[0] == "gsk-real"

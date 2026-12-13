"""Tests for shared provider config, key resolution, and template fallback."""

import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from plumbstudio.generator import _generate_channel_copy, generate_drafts
from plumbstudio.models import Brief
from plumbstudio.providers import (
    KEYRING_SERVICE,
    PLUMBCENTER,
    generate_channel_copy_ai,
    get_provider,
    list_providers,
    load_providers,
)


SENTINEL = "sk-test-sentinel-do-not-log"
JSON_SENTINEL = "sk-json-sentinel-do-not-keep"
ENV_SENTINEL = "gsk-env-sentinel-do-not-log"
DPAPI_SENTINEL = "dpapi-sentinel-do-not-log"


def _brief() -> Brief:
    return Brief(
        brief_id="brief-1",
        product="Field Notes Kit",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
    )


def _write_config(directory: Path, payload: dict) -> Path:
    path = directory / "providers.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class _FakeKeyring:
    def __init__(self, value):
        self.value = value
        self.calls = []

    def get_password(self, service, username):
        self.calls.append((service, username))
        return self.value


class _Response:
    def __init__(self, payload):
        self._raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")

    def read(self, _limit=-1):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TestProviders(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.root = Path(self.temp_dir)
        self.brief = _brief()

    def tearDown(self):
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _config(self, providers, defaults=None):
        return _write_config(
            self.root,
            {"version": 1, "providers": providers, "defaults": defaults or {}},
        )

    def test_missing_file_returns_empty_config(self):
        missing = self.root / "missing.json"
        loaded = load_providers(str(missing))
        self.assertEqual(loaded["providers"], {})
        self.assertEqual(list_providers(str(missing)), [])
        self.assertIsNone(get_provider(path=str(missing)))

    def test_malformed_json_does_not_raise(self):
        path = self.root / "providers.json"
        path.write_text("{not json", encoding="utf-8")
        self.assertEqual(load_providers(str(path))["providers"], {})
        body, subject = generate_channel_copy_ai(self.brief, "Email", path=str(path))
        expected_body, expected_subject = _generate_channel_copy(self.brief, "Email")
        self.assertEqual(body, expected_body)
        self.assertEqual(subject, expected_subject)

    def test_parse_providers_and_ignore_json_secrets(self):
        path = self._config(
            {
                "openai": {
                    "enabled": True,
                    "type": "openai",
                    "base_url": "https://api.openai.com/v1",
                    "default_model": "gpt-4.1-mini",
                    "secret": "keyring",
                    "api_key": JSON_SENTINEL,
                },
                "groq": {
                    "enabled": False,
                    "type": "groq",
                    "base_url": "https://api.groq.com/openai/v1",
                    "default_model": "llama-3.3-70b-versatile",
                    "secret": "keyring",
                },
                "gemini": {
                    "enabled": True,
                    "type": "google/gemini",
                    "default_model": "gemini-2.5-flash",
                },
            },
            defaults={"plumbstudio": "openai"},
        )

        loaded = load_providers(str(path))
        encoded = json.dumps(loaded)
        self.assertNotIn(JSON_SENTINEL, encoded)
        self.assertEqual(loaded["defaults"]["plumbstudio"], "openai")
        self.assertEqual(loaded["providers"]["openai"]["default_model"], "gpt-4.1-mini")
        self.assertEqual(loaded["providers"]["gemini"]["type"], "gemini")
        self.assertEqual(list_providers(str(path)), ["openai", "gemini"])

        default = get_provider(path=str(path))
        self.assertEqual(default.id, "openai")
        self.assertNotIn(JSON_SENTINEL, repr(default))

        groq = get_provider("groq", path=str(path))
        self.assertEqual(groq.type, "groq")
        self.assertFalse(groq.enabled)

        via_center = get_provider(PLUMBCENTER, path=str(path))
        self.assertEqual(via_center.id, "openai")

    def test_no_active_provider_uses_template(self):
        path = self._config(
            {
                "openai": {"enabled": False, "type": "openai", "secret": "keyring"},
            }
        )
        body, subject = generate_channel_copy_ai(self.brief, "Social", path=str(path))
        expected_body, expected_subject = _generate_channel_copy(self.brief, "Social")
        self.assertEqual(body, expected_body)
        self.assertEqual(subject, expected_subject)

    def test_missing_key_uses_template(self):
        path = self._config(
            {"openai": {"enabled": True, "type": "openai", "secret": "keyring"}},
            defaults={"plumbstudio": "openai"},
        )
        fake = _FakeKeyring(None)
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
                os.environ.pop("OPENAI_API_KEY", None)
                body, subject = generate_channel_copy_ai(self.brief, "Email", path=str(path))
        expected_body, expected_subject = _generate_channel_copy(self.brief, "Email")
        self.assertEqual(body, expected_body)
        self.assertEqual(subject, expected_subject)
        self.assertEqual(fake.calls[0], (KEYRING_SERVICE, "openai"))

    def test_keyring_and_http_success_redacts_secret(self):
        path = self._config(
            {
                "openai": {
                    "enabled": True,
                    "type": "openai",
                    "base_url": "https://api.openai.com/v1",
                    "default_model": "gpt-4.1-mini",
                    "secret": "keyring",
                    "api_key": JSON_SENTINEL,
                }
            },
            defaults={"plumbstudio": "openai"},
        )
        captured = {}

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            captured["body"] = request.data.decode("utf-8")
            content = json.dumps(
                {
                    "subject": "AI Subject",
                    "body": f"AI copy {SENTINEL} for Field Notes Kit. Preview the field guide.",
                }
            )
            return _Response(
                {"choices": [{"message": {"content": content}}]}
            )

        fake = _FakeKeyring(SENTINEL)
        stdout = io.StringIO()
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout):
                    body, subject = generate_channel_copy_ai(
                        self.brief, "Email", path=str(path)
                    )

        self.assertEqual(subject, "AI Subject")
        self.assertIn("Field Notes Kit", body)
        self.assertNotIn(SENTINEL, body)
        self.assertIn("[redacted]", body)
        self.assertNotIn(SENTINEL, captured["url"])
        self.assertNotIn(SENTINEL, captured["body"])
        self.assertEqual(captured["headers"]["authorization"], f"Bearer {SENTINEL}")
        self.assertNotIn(SENTINEL, stdout.getvalue())
        self.assertNotIn(JSON_SENTINEL, json.dumps(load_providers(str(path))))
        self.assertNotIn(SENTINEL, json.dumps(load_providers(str(path))))

    def test_http_error_uses_template(self):
        path = self._config(
            {"groq": {"enabled": True, "type": "groq", "secret": "keyring"}},
            defaults={"plumbstudio": "groq"},
        )

        def fake_urlopen(request, timeout):
            raise urllib.error.HTTPError(
                request.full_url,
                401,
                "unauthorized",
                hdrs=None,
                fp=io.BytesIO(SENTINEL.encode("utf-8")),
            )

        fake = _FakeKeyring(SENTINEL)
        stdout = io.StringIO()
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout):
                    body, subject = generate_channel_copy_ai(self.brief, "Email", path=str(path))
        expected_body, expected_subject = _generate_channel_copy(self.brief, "Email")
        self.assertEqual(body, expected_body)
        self.assertEqual(subject, expected_subject)
        self.assertNotIn(SENTINEL, stdout.getvalue())

    def test_env_fallback_when_keyring_empty(self):
        path = self._config(
            {
                "groq": {
                    "enabled": True,
                    "type": "groq",
                    "base_url": "https://api.groq.com/openai/v1",
                    "default_model": "llama-3.3-70b-versatile",
                    "secret": "keyring",
                }
            }
        )
        captured = {}

        def fake_urlopen(request, timeout):
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            return _Response(
                {"choices": [{"message": {"content": '{"subject": null, "body": "Groq copy Field Notes Kit. Preview the field guide."}'}}]}
            )

        fake = _FakeKeyring(None)
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch.dict(os.environ, {"GROQ_API_KEY": ENV_SENTINEL}):
                with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                    body, subject = generate_channel_copy_ai(
                        self.brief, "Social", provider="groq", path=str(path)
                    )
        self.assertIn("Groq copy", body)
        self.assertIsNone(subject)
        self.assertEqual(captured["headers"]["authorization"], f"Bearer {ENV_SENTINEL}")

    def test_dpapi_blob_is_decrypted_and_not_stored(self):
        encoded = base64.b64encode(b"opaque-blob").decode("ascii")
        path = self._config(
            {
                "openai": {
                    "enabled": True,
                    "type": "openai",
                    "secret": f"dpapi:{encoded}",
                    "base_url": "https://api.openai.com/v1",
                    "default_model": "gpt-4.1-mini",
                }
            }
        )
        captured = {}

        def fake_urlopen(request, timeout):
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            return _Response(
                {"choices": [{"message": {"content": '{"subject": "S", "body": "DPAPI Field Notes Kit. Preview the field guide."}'}}]}
            )

        def fake_unprotect(blob):
            self.assertEqual(blob, b"opaque-blob")
            return DPAPI_SENTINEL

        with patch("plumbstudio.providers._unprotect_dpapi", side_effect=fake_unprotect):
            with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                body, subject = generate_channel_copy_ai(self.brief, "Email", path=str(path))

        self.assertEqual(subject, "S")
        self.assertIn("DPAPI", body)
        self.assertEqual(captured["headers"]["authorization"], f"Bearer {DPAPI_SENTINEL}")
        self.assertNotIn(DPAPI_SENTINEL, json.dumps(load_providers(str(path))))
        self.assertEqual(load_providers(str(path))["providers"]["openai"]["secret"], "dpapi")

    def test_gemini_sends_key_in_header_not_url(self):
        path = self._config(
            {
                "gemini": {
                    "enabled": True,
                    "type": "gemini",
                    "base_url": "https://generativelanguage.googleapis.com/v1beta",
                    "default_model": "gemini-2.5-flash",
                    "secret": "keyring",
                }
            }
        )
        captured = {}

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            return _Response(
                {
                    "candidates": [
                        {"content": {"parts": [{"text": '{"subject": null, "body": "Gemini Field Notes Kit. Preview the field guide."}'}]}}
                    ]
                }
            )

        fake = _FakeKeyring(SENTINEL)
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                body, _subject = generate_channel_copy_ai(
                    self.brief, "LinkedIn", provider="gemini", path=str(path)
                )
        self.assertIn("Gemini", body)
        self.assertIn(":generateContent", captured["url"])
        self.assertNotIn(SENTINEL, captured["url"])
        self.assertEqual(captured["headers"]["x-goog-api-key"], SENTINEL)

    def test_anthropic_uses_api_key_header(self):
        path = self._config(
            {"anthropic": {"enabled": True, "type": "anthropic", "secret": "keyring"}}
        )
        captured = {}

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            return _Response(
                {"content": [{"type": "text", "text": '{"subject": "Hello", "body": "Anthropic Field Notes Kit. Preview the field guide."}'}]}
            )

        fake = _FakeKeyring(SENTINEL)
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                body, subject = generate_channel_copy_ai(
                    self.brief, "Blog", provider="anthropic", path=str(path)
                )
        self.assertEqual(subject, "Hello")
        self.assertIn("Anthropic", body)
        self.assertTrue(captured["url"].endswith("/v1/messages"))
        self.assertEqual(captured["headers"]["x-api-key"], SENTINEL)
        self.assertEqual(captured["headers"]["anthropic-version"], "2023-06-01")

    def test_ollama_works_without_a_key(self):
        path = self._config(
            {
                "ollama": {
                    "enabled": True,
                    "type": "ollama",
                    "base_url": "http://127.0.0.1:11434",
                    "default_model": "llama3.2",
                    "secret": "none",
                }
            }
        )
        captured = {}

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            return _Response({"message": {"content": '{"subject": null, "body": "Local Field Notes Kit. Preview the field guide."}'}})

        with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
            body, subject = generate_channel_copy_ai(
                self.brief, "Social", provider="ollama", path=str(path)
            )
        self.assertIn("Local", body)
        self.assertIsNone(subject)
        self.assertTrue(captured["url"].endswith("/api/chat"))
        self.assertNotIn("authorization", captured["headers"])

    def test_generate_drafts_use_ai_falls_back_without_config(self):
        missing = str(self.root / "absent.json")
        local = generate_drafts(self.brief, channels=["Email"])
        assisted = generate_drafts(
            self.brief,
            channels=["Email"],
            use_ai=True,
            providers_path=missing,
        )
        self.assertEqual(local[0].latest_revision.body, assisted[0].latest_revision.body)
        self.assertEqual(local[0].latest_revision.subject, assisted[0].latest_revision.subject)
        self.assertTrue(assisted[0].latest_revision.checks)

    def test_network_urlerror_uses_template(self):
        path = self._config(
            {"kilo": {"enabled": True, "type": "kilo", "secret": "keyring"}}
        )

        urls = []

        def fake_urlopen(request, _timeout):
            urls.append(request.full_url)
            raise urllib.error.URLError("offline")

        fake = _FakeKeyring(SENTINEL)
        with patch.dict(sys.modules, {"keyring": fake}):
            with patch("plumbstudio.providers._urlopen", side_effect=fake_urlopen):
                body, subject = generate_channel_copy_ai(
                    self.brief, "Email", provider="kilo", path=str(path)
                )
        expected_body, expected_subject = _generate_channel_copy(self.brief, "Email")
        self.assertEqual((body, subject), (expected_body, expected_subject))
        # Same gateway as PlumbCenter's catalog.
        self.assertEqual(urls, ["https://api.kilo.ai/api/gateway/chat/completions"])


if __name__ == "__main__":
    unittest.main()

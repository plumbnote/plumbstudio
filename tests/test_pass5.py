"""Pass 5 regressions: Anthropic output budget, PLUMB_DEBUG values."""

from __future__ import annotations

import json

import pytest

from plumbstudio import cli, providers
from plumbstudio.models import BrandGuidelines, Brief


def _anthropic_max_tokens(channel, limits):
    provider = providers.Provider(
        id="anthropic", type="anthropic", name="Anthropic", enabled=True,
        base_url="https://api.anthropic.com", default_model="claude-sonnet-4-20250514",
    )
    brief = Brief(product="P", benefit="B", cta="Go", audience="A",
                  brand=BrandGuidelines(channel_max_lengths=limits))
    request = providers._build_request(provider, brief, channel, "sk-test")  # built, never sent
    return json.loads(request.data)["max_tokens"]


def test_anthropic_max_tokens_follows_the_channel_limit():
    long_blog = _anthropic_max_tokens("Blog", {"Blog": 20000})
    short_social = _anthropic_max_tokens("Social", {"Social": 280})
    assert long_blog > 4096  # a 20,000-character post plus JSON must not be cut off
    assert short_social < long_blog
    assert short_social >= 1024


@pytest.mark.parametrize("value, shown", [("1", True), ("yes", True), ("0", False), ("", False)])
def test_plumb_debug_is_on_for_any_value_but_empty_or_zero(tmp_path, monkeypatch, capsys, value, shown):
    monkeypatch.setattr(cli, "cmd_queue", lambda *_a: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setenv("PLUMB_DEBUG", value)
    assert cli.main(["--workspace", str(tmp_path / "workspace.json"), "queue"]) == 3
    assert ("Traceback" in capsys.readouterr().err) is shown

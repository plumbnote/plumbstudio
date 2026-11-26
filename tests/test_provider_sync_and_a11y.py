"""Headless Qt 6 tests for live PlumbCenter provider sync, fallback, and accessibility/High-DPI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest import mock

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from plumbstudio.ui.app import configure_high_dpi
from plumbstudio.ui.main_window import PlumbStudioMainWindow
from plumbstudio.ui.settings_view import SettingsWidget


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        configure_high_dpi()
        app = QApplication([])
    yield app


def test_settings_missing_providers_shows_fallback(tmp_path, qapp):
    providers_file = tmp_path / "providers.json"
    widget = SettingsWidget(providers_path=providers_file)
    assert widget.providers_table.rowCount() == 0
    assert "fallback" in widget.sync_status_label.text().lower()
    assert "Local template fallback" in widget.preferred_provider_combo.currentText()


def test_settings_live_reload_and_secret_redaction(tmp_path, qapp):
    providers_file = tmp_path / "providers.json"
    workspace = tmp_path / "workspace.json"
    window = PlumbStudioMainWindow(
        workspace_path=str(workspace), providers_path=providers_file
    )

    assert window.settings_view.providers_table.rowCount() == 0

    # Write a PlumbCenter providers.json and trigger reload
    providers_file.write_text(
        json.dumps(
            {
                "version": 1,
                "defaults": {"plumbstudio": "groq-free"},
                "providers": {
                    "groq-free": {
                        "type": "groq",
                        "name": "Groq Free",
                        "default_model": "llama-3.3-70b-versatile",
                        "key_env": "TEST_SECRET_GROQ_KEY",
                        "enabled": True,
                    },
                    "local-ollama": {
                        "type": "ollama",
                        "name": "Local Ollama",
                        "default_model": "llama3.2",
                        "enabled": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    secret_token = "gsk_super_secret_should_never_render"
    with mock.patch.dict(os.environ, {"TEST_SECRET_GROQ_KEY": secret_token}, clear=False):
        count = window.settings_view.reload_providers()

    assert count == 2
    assert window.settings_view.providers_table.rowCount() == 2
    assert "Synced" in window.settings_view.sync_status_label.text()

    # Verify secrets are NEVER displayed in the UI table
    rendered_cells = [
        window.settings_view.providers_table.item(r, c).text()
        for r in range(2)
        for c in range(5)
    ]
    assert all(secret_token not in cell for cell in rendered_cells)
    assert any("Configured" in cell for cell in rendered_cells)
    assert "Local (no key needed)" in rendered_cells

    # Verify BriefWorkspaceWidget synced the provider list and preferred selection
    assert window.brief_view.provider_combo.findData("groq-free") >= 0
    assert window.brief_view.provider_combo.findData("local-ollama") >= 0

    window.settings_view.preferred_provider_combo.setCurrentIndex(
        window.settings_view.preferred_provider_combo.findData("local-ollama")
    )
    assert window.brief_view.provider_combo.currentData() == "local-ollama"

    window.settings_view.ai_default_checkbox.setChecked(True)
    assert window.brief_view.ai_toggle.isChecked()


def test_settings_theme_sync_and_accessibility_names(tmp_path, qapp):
    providers_file = tmp_path / "providers.json"
    workspace = tmp_path / "workspace.json"
    window = PlumbStudioMainWindow(
        workspace_path=str(workspace), providers_path=providers_file
    )

    # Navigate to Settings (4th item)
    window.nav_list.setCurrentRow(3)
    assert window.stack.currentIndex() == 3
    assert not window.nav_list.item(3).icon().isNull()

    # Switch theme from Settings
    window.settings_view.theme_combo.setCurrentIndex(
        window.settings_view.theme_combo.findData("light")
    )
    assert window.theme_mode == "light"

    # Accessibility metadata present across key widgets
    assert window.accessibleName() == "PlumbStudio Main Window"
    assert window.nav_list.accessibleName() == "Primary navigation"
    assert window.settings_view.accessibleName() == "Settings and AI Providers"
    assert window.settings_view.providers_table.accessibleName()
    assert window.brief_view.product_input.accessibleName() == "Product name"
    assert window.brief_view.generate_btn.accessibleName() == "Generate channel drafts"

# Changelog

All notable changes to PlumbStudio will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-11-26

### Added
- **Native Qt 6 Desktop Application (`PySide6-Essentials`)**:
  - Modern Dark and Light QSS themes (`Ctrl+T`), left sidebar navigation (`Ctrl+1`–`Ctrl+4`), High-DPI `PassThrough` scale factor rounding, keyboard shortcuts, screen-reader accessible labels, native file dialogs, and vector icons.
  - **Brief & Brand Workspace (`Ctrl+1`)**: Visual product brief editor, brand voice & editorial guidelines manager, JSON import/export, channel selection (`Email`, `Social`, `LinkedIn`, `Blog`), and optional AI-assisted draft generation (`Ctrl+Return`) with automatic local template fallback.
  - **Multi-Channel Draft Composer & Editorial Queue (`Ctrl+2`)**: Filtered queue view, side-by-side channel editing, revision history with unified diff viewer, live guideline compliance checklist, unsaved-edit protection, and one-click **Approve** / **Request Changes** actions.
  - **Schedule & Delivery Board (`Ctrl+3`)**: Approved-draft scheduler, visual calendar view with day filtering, due-delivery runner, superseded-revision protection, delivery status history, and CSV/JSON export.
  - **Settings & Live PlumbCenter Providers (`Ctrl+4`)**: Dedicated Settings view (`plumbstudio/ui/settings_view.py`) with live `QFileSystemWatcher` monitoring `~/.plumbnote/providers.json`, provider status table (zero raw secret exposure), preferred provider & AI default sync, and theme controls.
- **Shared PlumbCenter AI Provider Support (`plumbstudio/providers.py`)**:
  - Reads `~/.plumbnote/providers.json` (OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, Z.ai, Ollama, Kilo) with OS keyring / Windows DPAPI / environment variable secret resolution and automatic fallback to deterministic local templates.
- **Core Persistence & Export**:
  - `BriefStore` for local brief and brand guideline persistence.
  - `EditorialQueue.compute_diff()` for revision diffs.
  - `LocalSchedulingAdapter.export_csv()` and `export_json()` for delivery history exports.
- **Windows Packaging, CI & Release Readiness**:
  - `plumbstudio-gui` desktop entrypoint, `plumbstudio gui` CLI subcommand, and `--smoke-test` startup verification flag.
  - Windows PyInstaller one-dir executable build script (`packaging/build.ps1`), multi-size Windows icon (`packaging/plumbstudio.ico`), and Windows `VSVersionInfo` resource (`packaging/version_info.txt`) with automated post-build `--smoke-test`.
  - GitHub Actions CI workflow (`.github/workflows/ci.yml`) running on `ubuntu-latest` and `windows-latest` (`demo/run.py`, `unittest`, and `QT_QPA_PLATFORM=offscreen pytest` — 126 automated tests).
  - Release checklist (`docs/RELEASE_CHECKLIST.md`) and MIT License (`LICENSE`).

### Preserved
- Standalone preview (`python demo/run.py` and `demo/fixture.json`) remains 100% intact and backwards compatible.
- All CLI workflows (`plumbstudio generate`, `queue`, `inspect`, `revise`, `request-changes`, `approve`, `schedule`, `deliver`, `schedules`) remain backwards compatible.

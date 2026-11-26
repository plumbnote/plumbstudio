# Changelog

All notable changes to PlumbStudio will be documented in this file.

## [1.0.0] - 2026-11-25

### Added
- **Native Qt 6 Desktop Application (`PySide6-Essentials`)**:
  - Modern Dark and Light QSS themes with one-click switching, left sidebar navigation, native file dialogs, and application icon.
  - **Brief & Brand Workspace**: Visual product brief editor, brand voice & editorial guidelines manager, JSON import/export, channel selection (`Email`, `Social`, `LinkedIn`, `Blog`), and optional AI-assisted draft generation.
  - **Multi-Channel Draft Composer & Editorial Queue**: Filtered queue view, side-by-side channel editing, revision history with unified diff viewer, live guideline compliance checklist, and one-click Approve / Request Changes actions.
  - **Schedule & Delivery Board**: Approved-draft scheduler, visual calendar view, due-delivery runner, delivery status history, and CSV/JSON export.
- **Shared PlumbCenter AI Provider Support (`plumbstudio/providers.py`)**:
  - Reads `~/.plumbnote/providers.json` (OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, Z.ai, Ollama, Kilo) with OS keyring / Windows DPAPI / environment variable secret resolution and automatic local template fallback.
- **Core Persistence & Export**:
  - `BriefStore` for local brief and brand guideline persistence.
  - `EditorialQueue.compute_diff()` for revision diffs.
  - `LocalSchedulingAdapter.export_csv()` and `export_json()` for delivery history exports.
- **Packaging, CI & Testing**:
  - `plumbstudio-gui` desktop entrypoint and `plumbstudio gui` CLI subcommand.
  - Windows PyInstaller packaging script (`build.ps1`).
  - GitHub Actions CI workflow (`.github/workflows/ci.yml`) running demo, core unittest, and headless Qt 6 offscreen tests (`QT_QPA_PLATFORM=offscreen pytest`).
  - MIT License (`LICENSE`).

### Preserved
- Standalone preview (`python demo/run.py` and `demo/fixture.json`) remains 100% intact and backwards compatible.
- All CLI workflows (`plumbstudio generate`, `queue`, `inspect`, `revise`, `request-changes`, `approve`, `schedule`, `deliver`, `schedules`) remain backwards compatible.

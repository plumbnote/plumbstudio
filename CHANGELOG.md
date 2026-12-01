# Changelog

All notable changes to PlumbStudio will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-11-30

The first feature release after 1.0: faster onboarding, safer review, and a one-line install.

### Added
- **One-line install**: `install.ps1` (Windows: downloads the release build, checks its SHA-256 and adds a Start Menu shortcut) and `install.sh` (macOS/Linux: an isolated virtual environment plus `plumbstudio` / `plumbstudio-gui` launchers). Both have an `--uninstall` option.
- **Onboarding**: three starter brief templates (Field Notes Kit, SaaS Feature Launch, Seasonal Retail Campaign), a one-click sample workspace, and empty-state quick actions.
- **Command Palette** (`Ctrl+K`) with every action reachable from the keyboard. Window and splitter layout is remembered between sessions.
- **Undo/Redo** (`Ctrl+Z` / `Ctrl+Y`) for brief edits, draft edits, bulk actions and one-click fixes.
- **A/B copy variants**: compare two versions side by side, score them on readability, CTA, product mention and channel length, and promote the winner into the editor.
- **Link & UTM hygiene**: flags `http://` links, missing `utm_source` / `utm_medium` / `utm_campaign`, channel length overruns and stray whitespace, then fixes them in one click.
- **Campaign readiness scorecard** and channel coverage summary.
- **Bulk actions**: approve, schedule/reschedule and export several drafts at once.
- **Scheduling**: reschedule from the board and export the calendar as `.ics` (RFC 5545).
- **Brand voice & channel presets** with JSON import/export.
- **Readability stats**: word-count delta, reading time and Flesch Reading Ease, live in the composer.
- **Global search** (`Ctrl+F`) across drafts, starter templates and presets, with tag filters.
- **Pre-publish review checklist** on the Schedule board, customizable and saved per workspace.
- **Workspace backup & restore** (`Ctrl+Shift+B` / `Ctrl+Shift+R`) as a `.zip` with SHA-256 manifest validation. Restore asks before discarding unsaved edits, returns the workspace exactly to the backed-up state, and puts everything back if the backup can't be loaded.
- **Campaign export** to Markdown and self-contained HTML.
- **Live sync with PlumbCenter**: providers and theme follow `~/.plumbnote/providers.json` and `~/.plumbnote/settings.json`.
- **CLI to GUI bridge**: `plumbstudio-gui --open-campaign` and `--import-brief`.
- `plumbstudio --version` (and `plumbstudio-gui --version` on macOS/Linux, where the GUI command has a console).
- Release workflow publishes `SHA256SUMS.txt` next to the Windows build.

### Fixed
- The A/B Variants tab now resets when you switch drafts, so copy written for one draft can't be promoted into another.
- One-click UTM fixes keep repeated query parameters (`?tag=a&tag=b`) and leave fully tagged links unchanged.
- Backups include workspaces saved under any file name, not only `workspace.json`.
- Sample workspaces now save their brief, so A/B scoring and link hygiene check against the real CTA, product and channel limits (before, any copy scored "CTA ✓").
- Backups now include the brief store (`briefs.json`, `brand.json`) for every workspace location.
- Button labels containing "&" ("Compare & Score", "Go to Brief & Brand") no longer render as keyboard mnemonics.
- A damaged `checklist.json` no longer stops the app from starting.
- Undo/Redo history is cleared when you open or restore a workspace, so undoing can't write the previous workspace's drafts over the new one.
- Clicking a search result for a draft hidden by the Drafts filters now clears the filters and opens it, instead of leaving the old draft in the editor. The tag filter offers every status (Scheduled, Delivered, Changes requested).
- `plumbstudio.scheduler` no longer fails to import on Python 3.9 (a `str | Path` annotation needed postponed evaluation).

### Changed
- Minimum Python is now 3.9 (3.8 is end-of-life and not supported by current PySide6).
- The version number comes from one place (`plumbstudio.__version__`). A test keeps `pyproject.toml`, the Windows version resource, the changelog and the installers in sync.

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

[1.1.0]: https://github.com/stepan4002/plumbstudio/releases/tag/v1.1.0

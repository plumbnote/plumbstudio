# PlumbStudio

![PlumbStudio — Take one brief through review](assets/logo.png)

![content-operations](https://img.shields.io/badge/content--operations-D5A8F4?style=flat-square) ![marketing-automation](https://img.shields.io/badge/marketing--automation-D5A8F4?style=flat-square) ![editorial-workflow](https://img.shields.io/badge/editorial--workflow-D5A8F4?style=flat-square) ![version-1.0.0](https://img.shields.io/badge/version-1.0.0-6366F1?style=flat-square)

**A native desktop draft, editorial review, and scheduling workflow for marketing teams.** Turn a product brief into channel-specific drafts, inspect guideline compliance and revision diffs in a local review queue, and schedule approved revisions—all from a native Qt 6 desktop app or CLI.

## See it run

![Animated terminal output from the included PlumbStudio demo](assets/preview.gif)

From the repository root, run the preview with Python 3.8 or newer. It uses the standard library and a local fixture.

```sh
python demo/run.py
```

<details>
<summary>Read the demo output</summary>

```text
[Awaiting review] Email
Meet Field Notes Kit. Capture site observations in one pocket notebook. Preview the field guide.
[Awaiting review] Social
Field teams: Capture site observations in one pocket notebook. Discover Field Notes Kit.
```

</details>

## Explore the fixture

Read a product brief → Compose two channel drafts → Queue drafts for review.

Edit the audience or benefit and rerun the brief. The two templates use those fields differently. Both drafts stay local and carry an awaiting-review label.

[Edit the sample input](demo/fixture.json) · [Inspect the demo source](demo/run.py)

## Native Desktop App (v1.0.0)

PlumbStudio 1.0.0 ships as a native Qt 6 desktop application (`PySide6-Essentials`) with dark/light themes, High-DPI scaling, keyboard navigation, accessible labels, and native file dialogs:

1. **Brief & Brand Workspace (`Ctrl+1`)** — Visual product brief editor and brand voice/guidelines manager with JSON import/export, channel selection (`Email`, `Social`, `LinkedIn`, `Blog`), and optional AI-assisted draft generation (`Ctrl+Return`) with automatic local template fallback.
2. **Multi-Channel Draft Composer & Editorial Queue (`Ctrl+2`)** — Side-by-side channel drafts, inline revision editing, unified diff viewer across revisions, live guideline compliance checklist, and one-click **Approve** / **Request Changes** actions.
3. **Schedule & Delivery Board (`Ctrl+3`)** — Calendar and schedule table for approved drafts, due-delivery runner, delivery status history, and CSV/JSON export.
4. **Settings & Providers (`Ctrl+4`)** — Live `~/.plumbnote/providers.json` monitor (auto-reloads via `QFileSystemWatcher`), provider status table (zero raw secret exposure), preferred provider & AI default controls, and Dark/Light theme switcher (`Ctrl+T`).

### Install & Launch

```sh
# Install with native Qt 6 desktop dependencies
pip install -e ".[gui]"

# Launch the native desktop app
plumbstudio-gui
# or:
plumbstudio gui
# or:
python -m plumbstudio.ui.app
```

To open a specific workspace file on launch:

```sh
plumbstudio-gui --workspace path/to/workspace.json
```

### AI Providers (PlumbCenter Contract)

When AI-assisted generation is enabled, PlumbStudio reads `~/.plumbnote/providers.json` (supporting OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, Z.ai, Ollama, and Kilo) and resolves secrets via OS keyring, Windows DPAPI, or environment variables. API keys are never logged or displayed in the UI. If no provider is configured, a key is missing, or the network is unavailable, PlumbStudio falls back cleanly to deterministic local templates.

### Windows Standalone Executable

Build and automatically smoke-test the standalone Windows one-dir native desktop executable (`dist\PlumbStudio\PlumbStudio.exe`) with embedded multi-size icon and version metadata:

```powershell
.\packaging\build.ps1 -Clean
```

Pass `-SkipSmokeTest` to skip the post-build offscreen `--smoke-test` check.

## CLI Usage

```sh
# Generate drafts from a brief (and optional brand guidelines)
plumbstudio generate demo/fixture.json [--brand brand.json] [--channels Email Social LinkedIn Blog]

# List drafts in the editorial queue
plumbstudio queue [--status awaiting_review|approved|...] [--channel Email|Social|...]

# Inspect a draft with full revision history and guideline checks
plumbstudio inspect <draft_id>

# Create a new revision (resets status to awaiting_review, clears approval)
plumbstudio revise <draft_id> --body "New copy" --author "copywriter" [--subject "Subject"] [--note "..."]

# Request changes or approve a draft
plumbstudio request-changes <draft_id> --reviewer "reviewer" --note "Please fix..."
plumbstudio approve <draft_id> --reviewer "reviewer" [--note "LGTM"]

# Schedule an approved draft and run due deliveries
plumbstudio schedule <draft_id> --at "2026-12-01T10:00:00Z"
plumbstudio deliver [<schedule_id>] [--all-due] [--as-of "2026-12-01T12:00:00Z"]
plumbstudio schedules [--status scheduled|delivered|failed] [--channel Email|Social|...]
```

All workspace state is stored locally in `.plumbstudio/` (override with `--workspace path/to/workspace.json`).

## Testing

```sh
# Verify standalone demo
python demo/run.py

# Run core + headless Qt 6 desktop + packaging tests
QT_QPA_PLATFORM=offscreen python -m pytest -v
```

On Windows PowerShell:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -v
```

## Release Documentation

- [Release Checklist (1.0.0)](docs/RELEASE_CHECKLIST.md)
- [Changelog](CHANGELOG.md)
- [MIT License](LICENSE)

## Roadmap

The standalone preview remains intact, and all 1.0.0 milestones are implemented:

- [x] **Brief and brand inputs** — Visual editor, brand guidelines manager, and live PlumbCenter AI provider sync with local fallback.
- [x] **Editorial workspace** — Side-by-side multi-channel composer, revision diffs, guideline checklist, and per-channel approval.
- [x] **Scheduling adapters** — Calendar & delivery board, due-delivery runner, and CSV/JSON delivery history export.
- [x] **Desktop packaging & release readiness** — Windows PyInstaller one-dir `.exe` build, multi-size icon, version info, automated smoke test, and cross-platform CI.

Licensed under the [MIT License](LICENSE). Built by [Plumbnote](https://plumbnote.com).

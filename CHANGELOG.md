# Changelog

All notable changes to PlumbStudio will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.3.2] - 2026-12-13

### Fixed
- Sample drafts loaded by an earlier release (the "Field Notes Kit" demo) no longer show under new brands or count towards their readiness. Clear demo data now recognises them by the demo's generated copy and by the 1.1.0 sample approver (`sample-lead`), not only by the 1.2.0+ sample approval.
- Drafts made before brands belong to "My brand" (the brand carried over from `brand.json`) when the workspace has it, instead of showing under every brand. Without "My brand" they still show under every brand, so nothing is hidden.

## [1.3.1] - 2026-12-13

### Added
- Brand profiles: company name, website, products, tone, editorial guidelines, banned terms and default channels. Pick the brand in the sidebar; new briefs and drafts belong to it, and Drafts and Schedule show only its work. A new or empty workspace offers "Create your brand" first. Stored in `.plumbstudio/brands.json`; an existing `brand.json` carries over as "My brand", and drafts made before brands still show under every brand.
- The sample campaign loads into its own "Demo" brand, labelled in the sidebar and with a banner, and File > Clear demo data removes it (including sample data loaded by earlier releases). It no longer mixes with your own campaigns.
- A Guide button in the sidebar, and the guide opens once on first launch.

### Changed
- F1, `?` and the Guide button open the tour of the screen you are on and no longer switch to Brief & Brand.
- Save revision sits with the copy, apart from the Review group (Your name, Note, Request changes, Approve), and is enabled only once the copy has changed.

## [1.3.0] - 2026-12-13

### Upgrade notes
- New core dependency: `plumbnote-common>=0.2.1,<0.3` (from PyPI). The `gui` extra adds `plumbnote-common[qt]`. Your keys, `providers.json` and `settings.json` stay where they are.
- The GitHub Action needs PlumbStudio 1.3.0 or later (`report` is new); pin it with `uses: plumbnote/plumbstudio@v1.3.0`.

### Added
- `plumbstudio report --format markdown|json|html|junit|all [--out PATH]`: every draft's status and checks, and every schedule; exits 1 when a check failed, so CI can gate on it.
- A GitHub Action (`action.yml`): installs PlumbStudio from PyPI, generates drafts from a brief or reads a workspace, writes the report to the job summary and as an artifact, can comment on the pull request, and fails on a failed check. Offline; never calls an AI provider.
- The MCP server now also offers resources (guide, checks, workflow, brief and brand JSON Schemas, an example brief), three prompts (`draft_campaign`, `review_copy`, `write_brief`), `instructions` in its `initialize` reply, and a `get_reference` tool for clients that only support tools.
- A Claude Code plugin (`plugins/plumbstudio`, marketplace in `.claude-plugin/`): `/plugin install plumbstudio --marketplace plumbnote/plumbstudio`.
- `server.json` and a publish job for the MCP Registry (`io.github.plumbnote/plumbstudio`).
- In-app guide: press `?` (or F1, Help > Guide and tours) for guided tours that switch to each screen; `plumbstudio guide` prints the same steps.
- Update check: the desktop app asks GitHub for the latest release on a background thread at startup and says when a newer one is out. Turn it off under Help or with `PLUMBSTUDIO_NO_UPDATE_CHECK=1`; `plumbstudio update-check` checks on demand.
- Docs: quickstart, connecting agents, troubleshooting, workflow guides, privacy, benchmark, a docs website and blog; runnable `examples/`; SUPPORT, ROADMAP, CODE_OF_CONDUCT, CODEOWNERS, issue forms and a PR template.
- A System theme that follows the OS live, next to Dark and Light (saved as `"system"` in the shared `settings.json`).

### Changed
- The desktop app uses the shared Plumbnote design system (`plumbnote-common[qt]`, a new dependency of the `gui` extra): bundled Inter and JetBrains Mono, Lucide icons, the shared spacing, type scale, buttons, badges, empty states, banners and spinner, and an accent taken from the app's lilac tile. See `docs/UI_AUDIT.md`.
- The shared Plumbnote home, `settings.json` and AI-key lookup now come from `plumbnote-common` (`>=0.2.1,<0.3`, now a core dependency), not from copies inside PlumbStudio. Storage is unchanged: keyring service `plumbnote`, account `<id>`, DPAPI fallback `secrets/<id>.bin`. Keys saved by PlumbCenter before 1.2.0 (keyring account `provider.<id>`) are read too.
- Narrow windows (900x600) no longer scroll sideways: side-by-side groups stack below a page width of about 820 px.
- Faster startup: one bundled font family instead of a system fallback list, and the theme is applied before the window is built. See `docs/PERFORMANCE_AUDIT.md`.
- Button labels are in sentence case.

### Fixed
- A saved Light theme now applies at startup. Before, the app always started with the dark stylesheet.

## [1.2.0] - 2026-12-13

### Upgrade notes
- **Python 3.11 or newer** is required (3.9 and 3.10 are end-of-life).
- **Exit codes** follow the table shared by all Plumb apps (README, "Exit codes"): `1` a rule refused the action (was `2`), `2` usage or bad input such as an unknown draft or schedule (was `1`), `3` a file could not be written, the workspace changed on disk or an internal error, `130` Ctrl-C. Errors are one line; `--debug` or `PLUMB_DEBUG` adds the traceback.
- Without `--workspace`, the CLI and the app use `~/.plumbstudio/workspace.json`. An existing `.plumbstudio/workspace.json` in the current folder is still used, with a notice.
- `deliver` is now `mark-posted` (the old name still works); PlumbStudio has never published anything and now says so everywhere.
- The default Kilo address is `https://api.kilo.ai/api/gateway`, the same as PlumbCenter. A `base_url` in `providers.json` still wins.

### Added
- `plumbstudio demo`: the first thing to run. A bundled sample brief goes through drafts, review, approval, schedule, export and backup on the real engine, offline, in about a second.
- Use PlumbStudio from Claude, Cursor, VS Code, Codex, Gemini CLI and OpenCode: `plumbstudio mcp` is a local MCP server (check copy, generate template drafts, list the queue, show a draft; nothing approves, schedules, exports or calls an AI provider), `plumbstudio mcp setup --client ...` connects a client, and `plumbstudio skill install|path` ships a Claude skill. The Windows app runs the same server as `PlumbStudio.exe mcp`.
- **Grounding check** on every revision: figures, claim phrases and quotes that the brief does not contain are flagged.
- **Approval gate**: a revision with a failed check cannot be approved without an explicit, recorded override (`approve --force`, "Approve anyway"); unapproved copy can never be marked posted.
- **Consent before AI**: the app names the provider host and the brief fields it will send and waits for a yes. `plumbstudio ai-status` says offline whether AI is ready and, if not, what is missing.
- `plumbstudio export` (`.md`, `.html`, `.ics`, `.csv`, `.json`), a quickstart in `--help`, and next-step hints after `generate`.
- One-line installers that verify the release's `SHA256SUMS.txt`, a PyPI publishing workflow (trusted publishing), and an unsigned MSIX build for Microsoft Store submission.

### Changed
- Offline templates write punctuated, channel-shaped copy; one primary action per screen; pages scroll on small windows; sample data is labelled as sample data.

### Fixed
- Saving never overwrites changes another program (the CLI, a second window) made meanwhile; it refuses and says how to reload. Files are written atomically.
- Scheduling, rescheduling, undo/redo and bulk actions can no longer leave a draft and its schedule disagreeing or record the same copy as posted twice.
- Damaged workspace, schedule, preset or backup files give a clear error instead of a traceback or an emptied workspace; restore keeps a copy of what it replaces.
- Many smaller fixes to the claim and banned-term checks, AI fallback notices, Anthropic reply length, `.ics` line endings and key lookup (PlumbCenter's `secrets/<id>.bin` first).

### Security
- Exports treat workspace text as untrusted: CSV formulas are neutralised, iCalendar text is escaped, Markdown export quotes draft copy.
- A provider redirect that changes scheme, host or port is refused, so an API key is never sent elsewhere.
- Vulnerabilities are reported through GitHub private vulnerability reporting (SECURITY.md).

## [1.1.0] - 2026-12-01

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

[1.3.2]: https://github.com/plumbnote/plumbstudio/releases/tag/v1.3.2
[1.3.1]: https://github.com/plumbnote/plumbstudio/releases/tag/v1.3.1
[1.3.0]: https://github.com/plumbnote/plumbstudio/releases/tag/v1.3.0
[1.2.0]: https://github.com/plumbnote/plumbstudio/releases/tag/v1.2.0
[1.1.0]: https://github.com/plumbnote/plumbstudio/releases/tag/v1.1.0

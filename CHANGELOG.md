# Changelog

All notable changes to PlumbStudio will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Prepared for the next release; not tagged or published yet.

### Upgrade notes (breaking)
- Exit codes follow the table shared by all Plumb apps (README, "Exit codes"): `1` a rule refused the action (failed check without `--force`, already approved, not approved, already scheduled, revision no longer approved; was `2`), `2` usage or bad input (a draft or schedule that is not found, `mark-posted` without a schedule id or `--all-due`; were `1`), `3` a file could not be written, the workspace changed on disk, `plumbstudio gui` without the `gui` extra, or an internal error (were `2` or a traceback), `130` Ctrl-C. `mark-posted --all-due` exits `1` when it blocked schedules whose revision is no longer approved. `plumbstudio-gui` exits `2`/`3` instead of `1` when the workspace cannot be opened. Errors are one line; `--debug` or `PLUMB_DEBUG=1` adds the traceback.

### Added
- `plumbstudio mcp`: a local MCP server (stdio JSON-RPC, standard library only) with four tools: `check_copy` (writes nothing), `generate_drafts` (built-in templates only, writes only into the workspace folder given), `list_queue` and `show_draft` (read-only). Nothing approves, schedules, marks posted, exports or calls an AI provider.
- `plumbstudio mcp setup [--client claude-desktop|cursor|claude-code|vscode|codex|gemini|opencode] [--print]`: writes the server into Claude Desktop, Cursor or Gemini CLI config (other servers kept, `.bak` copy, refuses invalid JSON with exit 2), or prints the command/snippet for Claude Code, VS Code, Codex and OpenCode.
- `plumbstudio skill install` copies the packaged Claude skill to `~/.claude/skills/plumbstudio/`; `plumbstudio skill path` prints where it is.
- `plumbstudio ai-status [--provider NAME]` checks the AI setup offline: which `providers.json` it read, the provider and host, and where the key was found (never the key), or what is missing and how to fix it. Exit 0 ready, 1 not ready, 2 the file cannot be read. Nothing is sent.
- `plumbstudio --help` has a short offline quickstart.
- `plumbstudio generate` prints each draft's id, any failed checks, and the next command to run.
- **Grounding check** (`unsupported_claims`) on every revision: figures (number plus unit), a fixed list of claim phrases and quoted passages that the brief does not contain are flagged, whether the copy came from a template, an AI provider or a person. It is lexical and does not catch paraphrased claims.
- **Approval gate**: a revision with a failed check cannot be approved from the CLI, the API or the app without an explicit override (`approve --force`, "Approve anyway"), and the override is written into the approval note.
- Restore keeps a `plumbstudio-before-restore-*.zip` copy of the files it replaces and asks before replacing a workspace that has drafts.
- **Consent before AI**: the app names the provider host and the brief fields it will send, and waits for a yes, before the first request to a provider in a session.
- `plumbstudio export <file>` for `.md`, `.html`, `.ics`, `.csv` and `.json`.
- `plumbstudio mark-posted` (the old `deliver` name still works).
- `plumbstudio demo [--out DIR] [--open]`: the first thing to run. It takes a bundled sample brief through drafts → review → approval → schedule → export → backup/restore on the real engine, offline, in about a second, then says what to do next. It works from an install, not just a clone (`python demo/run.py` still works from a clone).
- `dev` extra (`pip install -e ".[gui,dev]"`).

### Changed
- **Scheduling is no longer described as delivery.** PlumbStudio has never published anything; the Schedule screen, statuses, exports and CLI now say "marked posted" and state that nothing is sent. The stored status key stays `delivered` so existing workspaces keep working.
- Offline templates write punctuated, channel-shaped copy from the brief (bulleted facts in Email, LinkedIn and Blog; Social stays inside its limit) and no longer print the brand voice as a `[label]` in the text.
- One primary action per screen; buttons that have nothing to act on are disabled; failed checks are listed first.
- Sample data is attributed to "Sample data (not a real reviewer)" and is not merged into a workspace that already has drafts without asking. The "SaaS Feature Launch" starter no longer ships an invented compliance claim.
- Bulk approve skips drafts with a failed check and says so.
- Links, badges and installers point at `github.com/plumbnote/plumbstudio`.
- Without `--workspace`, the CLI and the app use `~/.plumbstudio/workspace.json` instead of a folder relative to where they were started. An existing `.plumbstudio/workspace.json` in the current folder is still used, with a notice.
- The pre-publish checklist calls its items "key" rather than "required": it is a reminder and does not block scheduling or marking posted.
- Pages scroll instead of forcing a 1200-pixel minimum window; the Subject and Body editors have accessible names; schedule rows show the draft's first words.
- `packaging/build.ps1` builds with the repo's `.venv` (or `-Python`), and the Windows installer always registers its uninstall entry, verifies a downloaded `install.ps1` against `SHA256SUMS.txt` and refuses an `http://` release base.

### Fixed
- Pressing Generate after editing a loaded brief updates that brief in `briefs.json` instead of adding a copy with a new id.
- Anthropic requests size `max_tokens` from the channel's character limit, so a long Blog limit is not cut off at a fixed budget.
- `PLUMB_DEBUG` shows tracebacks when set to any value except empty or `0`, like the other Plumb apps.
- Rescheduling a failed schedule could revive it next to a newer open schedule of the same revision, so the same copy could be marked posted twice; it is now refused.
- `mark-posted --all-due --as-of <bad date>` wrote stale schedules as failed before rejecting the date; the date is now checked first.
- Undo or redo of a bulk step after another program changed the schedule file could write one file and not the other; the step is now dropped and neither file is written. A bulk schedule stopped by such a change keeps an undo step for the drafts it already scheduled and says how many.
- Exporting the campaign (or selected drafts) over a workspace data file showed an internal error instead of "Export failed".
- `PLUMBNOTE_HOME=~/...` is expanded for `providers.json` too, so `ai-status` and AI generation find PlumbCenter's file.
- An API key echoed by a model with JSON escapes is now redacted as well.
- The claim check no longer flags everyday "in half an hour" or "half the team" ("cuts costs in half" and "half the cost" still need the brief), and banned terms also catch simple word forms ("guarantee" catches "guaranteed").
- With **Use AI generation** ticked but AI not set up, the app now says what is missing (no `providers.json` at the path it used, an unreadable file, no enabled provider, or no key, naming the keyring account and environment variable) instead of always "No providers found in ~/.plumbnote/providers.json", and generates from the templates without a consent prompt. A damaged `providers.json` is reported as such rather than as "no AI provider is set up".
- A Windows DPAPI key file is now read as `secrets/<id>.bin` (PlumbCenter's name) first and only then as the legacy `secrets/<id>.dpapi`, so a leftover old file can no longer supply a key that has since been replaced.
- Undo or redo of a bulk approve or bulk schedule no longer rolls back drafts, revisions or schedules changed after that step; the step is dropped and the status bar says so.
- Markdown and HTML exports mark a draft sent back with "request changes" as not approved, even though it was approved before.
- Rescheduling a schedule after its revision was approved again marks the draft scheduled again (it stayed "approved").
- Shared `settings.json`: a `~` in `PLUMBNOTE_HOME` is expanded, and a new file gets PlumbCenter's `"version": 1` key.
- **Changed on disk by another program.** If the workspace or schedule file was changed by the CLI or a second window since this one opened it, PlumbStudio now refuses the save ("changed by another program") instead of overwriting it, and nothing is written, in either file. Copy any text you were typing, reload (F5, or run the CLI command again) and redo the change. Revising, requesting changes, scheduling and marking posted check both files before they change anything, so a refusal never leaves a draft and its schedule disagreeing; bulk schedule reports the refusal instead of counting it as skipped; drafts generated while the file changed are added after a reload instead of being lost.
- Export refused to overwrite workspace data only for lower-case file names; `Workspace.JSON` and the like are now protected too.
- `.ics` export was written with `CR CR LF` line ends on Windows and with unfolded long lines; it is now written as bytes and folded at 75 octets.
- A backup without `workspace.json` could be "restored" and empty the workspace; it is now rejected.
- A schedule time in the past is refused unless allowed on purpose (`schedule --allow-past`).
- A damaged `presets.json` is copied to `presets.json.damaged` and reported instead of being silently replaced.
- Saves retry a briefly locked file instead of falling back to a non-atomic write.
- An invalid `--at` time was accepted and later crashed `deliver`; times are now validated and stored as UTC.
- A damaged workspace or schedule file produced a traceback in the CLI; it now prints an actionable error and exits 2. Damaged presets no longer stop the app from opening.
- With a custom `--workspace` name the CLI wrote schedules into the workspace file itself.
- `python -m plumbstudio` always exited 0.
- CLI `revise` reported skipped checks as PASS; it now checks against the saved brief.
- Workspace, schedule, preset and checklist files are written atomically.
- **Approval gate in the core** (CLI and app alike): revising or sending back a scheduled draft fails its schedule at once; marking posted, "mark due as posted" and rescheduling refuse a schedule whose revision is no longer approved, so unapproved copy can never be recorded as posted. Re-approving a draft that is already scheduled is refused, so the same copy cannot be scheduled twice. Bulk Schedule in the app asks for the time and skips drafts that are not approved at their current revision.
- Markdown and HTML campaign exports show the approved revision and flag copy that is not approved ("do not post").
- Exports (CLI and app) refuse to overwrite workspace data files such as `schedules.json` or `workspace.json`.
- The demo scheduled fixed January 2027 dates and would have failed once they passed; it now schedules the week after next. Its backup check compares every restored file byte for byte.
- Brief and brand JSON with a wrong field type (a list given as text, a number for the product, an unknown field) is a clear error instead of a traceback or drafts made of single letters.
- Banned terms are matched as whole words, case-insensitively, in the subject as well as the body.
- Spelled-out figures ("fifty percent"), "in half" and "doubles your" need support in the brief like digits do.
- The shared `settings.json` follows `PLUMBNOTE_HOME`, is merged rather than replaced, and is left alone if it cannot be read.
- AI fallback notices say why (no key, HTTP status, network error, unusable reply). A non-JSON page (proxy or captive portal) or a plain-text reply is no longer used as copy. Anthropic replies get room for a full Blog post.
- A damaged workspace at startup explains how to reach Restore; a bad `--import-brief` file is reported as such.

### Security
- CSV export neutralises formula cells (also behind leading whitespace); iCalendar export escapes CR/LF and control characters; Markdown export contains user text (quoted copy, escaped pipes, backticks and `<`).
- Provider redirects must keep scheme, host and port, so an API key is never sent to another port or over plain `http://`.
- DPAPI key files are found by PlumbCenter's file-name rule, which also stops a provider id from reading files outside the secrets folder. A DPAPI file is tried even when `providers.json` says the key is in the keyring.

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

[1.1.0]: https://github.com/plumbnote/plumbstudio/releases/tag/v1.1.0

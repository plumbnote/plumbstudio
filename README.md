# PlumbStudio

**Turn one product brief into consistent, reviewed copy for Email, Social, LinkedIn and Blog, then approve, schedule and export it. A free, open-source desktop app for marketers and founders that keeps every draft on your own machine.**

[![Version 1.1.0](https://img.shields.io/badge/version-1.1.0-6366F1?style=flat-square)](CHANGELOG.md)
[![MIT License](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)
![Windows · macOS · Linux](https://img.shields.io/badge/platform-Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-D5A8F4?style=flat-square)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square)
[![CI](https://github.com/plumbnote/plumbstudio/actions/workflows/ci.yml/badge.svg)](https://github.com/plumbnote/plumbstudio/actions/workflows/ci.yml)

![PlumbStudio drafts and review screen](assets/screenshots/02-drafts-and-review.png)

## Install

**Windows** (PowerShell, no admin rights needed):

```powershell
irm https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.ps1 | iex
```

**macOS / Linux** (needs Python 3.9+):

```sh
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | sh
```

Both installers download a pinned release from [GitHub Releases](https://github.com/plumbnote/plumbstudio/releases), check its SHA-256 against the release's `SHA256SUMS.txt`, and refuse to install if it doesn't match. Windows gets the standalone app with a Start Menu shortcut. macOS and Linux get an isolated environment with `plumbstudio` and `plumbstudio-gui` commands. Read [install.ps1](install.ps1) or [install.sh](install.sh) before running them if you like.

<details>
<summary>Uninstall, pick a version, or install with pip</summary>

```powershell
# Windows: uninstall (or use Settings → Apps)
$env:PLUMBSTUDIO_UNINSTALL = "1"; irm https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.ps1 | iex
```

```sh
# macOS / Linux: uninstall
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | sh -s -- --uninstall

# a specific version
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | PLUMBSTUDIO_VERSION=1.1.0 sh
```

Uninstalling leaves your workspaces and `~/.plumbnote` settings in place.

From source, with pip:

```sh
git clone https://github.com/plumbnote/plumbstudio && cd plumbstudio
pip install ".[gui]"
plumbstudio-gui
```

</details>

## Why PlumbStudio

- **Review is part of the tool.** Every draft has revisions, diffs, guideline checks and an explicit approve / request-changes step before it can be scheduled.
- **Copy stays grounded in your brief.** The offline templates only arrange your own words. Every revision, whoever wrote it, gets a word-level check: figures (a number with its unit, so "20 users" in the brief does not cover "20% faster"), a fixed list of claim phrases (certifications, awards, rankings, guarantees, "trusted by", named analysts and press) and quoted passages are flagged unless the brief contains them. It is a safety net for a reviewer, not a fact-checker: it cannot spot a claim that is paraphrased or uses none of those words. A draft with a failed check cannot be approved unless the reviewer overrides it on purpose, and the override is recorded in the approval note.
- **Local first.** Briefs, drafts and schedules are plain JSON files in your workspace folder. No account, no server, no telemetry.
- **AI is optional and asks first.** Bring your own OpenAI, Anthropic, Gemini, OpenRouter, Groq, Z.ai, Ollama or Kilo key through PlumbCenter, or stay offline with the built-in templates. Before a brief is sent, the app shows which fields go to which host and waits for your yes. Keys stay in your OS keyring and are never shown or logged.

### What it does not do

PlumbStudio **schedules** and **exports**; it does not **publish**. There is no integration that posts to email, social networks or a CMS. You export the calendar (`.ics`) and the copy (Markdown, HTML, CSV, JSON), post it yourself, then mark the item as posted so the plan stays accurate.

## What you can do

| | |
|---|---|
| ![Brief and brand](assets/screenshots/01-brief-and-brand.png) | **Brief & brand** (`Ctrl+1`)<br>Write the product brief once: audience, benefit, call to action, product facts. Set brand voice, banned terms and per-channel length limits, save them as reusable presets, or start from a template or a sample workspace. |
| ![Drafts and review](assets/screenshots/02-drafts-and-review.png) | **Drafts & review** (`Ctrl+2`)<br>Generate Email, Social, LinkedIn and Blog drafts, edit them side by side, see revision diffs, readability and a live compliance checklist. Approve, request changes, or act on many drafts at once. Everything is undoable (`Ctrl+Z`). |
| ![A/B variants](assets/screenshots/03-ab-variants.png) | **A/B variants & link hygiene**<br>Score two versions on readability, CTA, product mention and length, then promote the winner. One click upgrades `http://` links, adds missing UTM tags and trims to the channel limit. |
| ![Schedule and checklist](assets/screenshots/04-schedule-and-checklist.png) | **Schedule** (`Ctrl+3`)<br>Plan when each approved revision goes out, run a pre-publish checklist, reschedule, mark items as posted once you have published them, and export to `.ics`, CSV or JSON. |

Also included: global search (`Ctrl+F`), a command palette (`Ctrl+K`), campaign export to Markdown or HTML, workspace backup and restore as a checksummed `.zip` (`Ctrl+Shift+B` / `Ctrl+Shift+R`), dark and light themes (`Ctrl+T`), and live sync of AI providers and theme with [PlumbCenter](https://github.com/plumbnote/plumbcenter).

## Try it in 30 seconds

No install, no network, no API key: from a clone, one command runs a whole campaign through the real engine using only the Python standard library.

```sh
python demo/run.py
```

It loads [demo/brief.json](demo/brief.json), generates Email, Social, LinkedIn and Blog drafts, shows a reviewer catching an invented claim, approves the campaign, schedules it, exports it and proves a backup restores:

```text
== 3. Review: an invented claim is caught, then fixed ==
   v2 by Demo editor adds 'trusted by 10,000 crews' (not in the brief):
   [FAIL] unsupported_claims: Not in the brief: 10,000 crews, trusted by. Add the fact to the brief or remove it from the copy
   v3 removes it:
   [PASS] unsupported_claims: No figures or claims beyond the brief
...
Done: 4 drafts approved and scheduled, nothing published (PlumbStudio has no publishing integration).
```

Keep the files and open them in the app:

```sh
python demo/run.py --out my-demo          # workspace + campaign.md, campaign.html, schedule.ics, schedule.csv, backup.zip
python demo/run.py --out my-demo --open   # same, then opens the workspace in the desktop app (needs the gui extra)
```

Edit [demo/brief.json](demo/brief.json) and run it again. In the app, **Brief & Brand → Load Sample Workspace** adds a clearly labelled sample campaign to explore.

## Command line

Everything the app does is also scriptable:

```sh
plumbstudio generate brief.json [--brand brand.json] [--channels Email Social LinkedIn Blog]
plumbstudio queue [--status awaiting_review|approved|...] [--channel Email|Social|...]
plumbstudio inspect <draft_id>
plumbstudio revise <draft_id> --body "New copy" --author "copywriter" [--subject "..."] [--note "..."]
plumbstudio request-changes <draft_id> --reviewer "reviewer" --note "Please fix..."
plumbstudio approve <draft_id> --reviewer "reviewer" [--note "LGTM"]
plumbstudio approve <draft_id> --reviewer "Ada"    # refuses a failed check; --force overrides and records it
plumbstudio schedule <draft_id> --at "2027-06-01T10:00:00Z"   # a past time needs --allow-past
plumbstudio mark-posted [<schedule_id>] [--all-due] [--as-of "2026-12-01T12:00:00Z"]
plumbstudio schedules [--status scheduled|delivered|failed] [--channel Email|Social|...]
plumbstudio export campaign.md        # or .html, .ics, .csv, .json

plumbstudio-gui --workspace path/to/workspace.json   # open a workspace
plumbstudio-gui --import-brief brief.json            # start from a brief
```

Workspace data lives in `.plumbstudio/` unless you pass `--workspace`. `mark-posted` only records that you posted the copy yourself; nothing is sent. The stored status key for that is `delivered` (kept so existing workspaces and scripts still work, as is the old `deliver` command name).

## AI providers

AI generation is off by default. With **Use AI generation** ticked, PlumbStudio reads `~/.plumbnote/providers.json`, the shared file [PlumbCenter](https://github.com/plumbnote/plumbcenter) manages, and resolves keys from the OS keyring, Windows DPAPI or environment variables. Before the first request to a provider in a session it asks for your consent and lists what is sent: the product brief, product facts, audience notes, brand voice, editorial guidelines and banned terms. The request tells the model to use only those facts, and the result goes through the same grounding check as any other revision. If no provider is set up, a key is missing or you're offline, that channel uses the local template and the draft is labelled accordingly.

## Configuration

PlumbStudio needs no configuration to run. These environment variables are optional:

| Variable | What it does |
| --- | --- |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `ZAI_API_KEY`, `KILO_API_KEY`, `OLLAMA_API_KEY` | API key for that AI provider, used when the key isn't in the OS keyring |
| `PLUMBNOTE_HOME` | Folder holding `providers.json` and shared settings (default `~/.plumbnote`) |
| `PLUMBSTUDIO_VERSION`, `PLUMBSTUDIO_HOME`, `PLUMBSTUDIO_BIN_DIR`, `PLUMBSTUDIO_PYTHON`, `PLUMBSTUDIO_INSTALL_DIR`, `PLUMBSTUDIO_RELEASE_BASE` | Installer settings; see the comments at the top of [install.sh](install.sh) and [install.ps1](install.ps1) |

PlumbStudio doesn't read `.env` files. Set these in your shell, or store keys in the OS keyring through PlumbCenter.

## Project structure

```text
plumbstudio/          core library and CLI: models, draft generation, review queue, scheduler,
                      hygiene and readability checks, backups, search, AI providers
plumbstudio/ui/       the PySide6 desktop app (main window, views, theme, undo)
tests/                pytest suite, including offscreen Qt GUI tests
demo/                 an end-to-end demo of the real engine that runs without the GUI
packaging/            PyInstaller build script, icon and Windows version info
scripts/              screenshot generator for this README
install.ps1, install.sh   the one-line installers
```

## Contributing

Issues and pull requests are welcome. Read the [contributing guide](CONTRIBUTING.md) first; report security problems privately as described in [SECURITY.md](SECURITY.md).

## Development

```sh
pip install -e ".[gui,dev]"
QT_QPA_PLATFORM=offscreen python -m pytest      # core, CLI and offscreen Qt GUI tests
python scripts/capture_screenshots.py           # regenerate the README screenshots
```

On Windows PowerShell set `$env:QT_QPA_PLATFORM = "offscreen"` first. Build the standalone Windows app (with a post-build smoke test) with `.\packaging\build.ps1 -Clean`.

Releases are cut by pushing a `v*` tag. The [release workflow](.github/workflows/release.yml) builds the Windows app, wheel and sdist, writes `SHA256SUMS.txt`, runs both installers against those files on Windows, Ubuntu and macOS, and only then publishes the GitHub Release. See the [release checklist](docs/RELEASE_CHECKLIST.md), [changelog](CHANGELOG.md), [contributing guide](CONTRIBUTING.md) and [security policy](SECURITY.md).

## More from Plumbnote

- **[PlumbCheck](https://github.com/plumbnote/plumbcheck)**: unit tests for what your AI agent *does*: tool calls, approvals and prompt injection, replayed from fixtures in CI.
- All projects: [github.com/plumbnote](https://github.com/plumbnote) · [plumbnote.com](https://plumbnote.com)

## License

[MIT](LICENSE). Built by [Plumbnote](https://plumbnote.com).

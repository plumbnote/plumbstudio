# PlumbStudio

<!-- mcp-name: io.github.plumbnote/plumbstudio -->

![PlumbStudio](assets/logo.png)

![PlumbStudio drafts and review screen](docs/design/after/drafts-dark-1280x800.png)

**Turn one product brief into reviewed Email, Social, LinkedIn and Blog copy, then approve, schedule and export it, with every draft kept on your own machine.**

**[Docs website](https://plumbnote.github.io/plumbstudio/)** · [Quickstart](docs/QUICKSTART.md) · [Connect your agent](docs/CONNECT_YOUR_AGENT.md) · [Claude Code plugin](#claude-code-plugin) · [GitHub Action](#github-action) · [Examples](examples/) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Blog](docs/blog/)

[![Version 1.3.1](https://img.shields.io/badge/version-1.3.1-6366F1?style=flat-square)](CHANGELOG.md)
[![MIT License](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)
![Windows · macOS · Linux](https://img.shields.io/badge/platform-Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-D5A8F4?style=flat-square)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square)
[![CI](https://github.com/plumbnote/plumbstudio/actions/workflows/ci.yml/badge.svg)](https://github.com/plumbnote/plumbstudio/actions/workflows/ci.yml)

## Install

**Windows** (PowerShell, no admin rights):

```powershell
irm https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.ps1 | iex
```

**macOS / Linux** (Python 3.11+):

```sh
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | sh
```

**Any OS, latest `main`** (Python 3.11+ and [pipx](https://pipx.pypa.io)):

```sh
pipx install "plumbstudio[gui] @ git+https://github.com/plumbnote/plumbstudio"
```

The two one-line installers install the release **v1.3.1** and refuse a download whose SHA-256 does not match the release's `SHA256SUMS.txt`. The `pipx` line builds the latest code on `main` instead (no release checksum). See [more install options](#more-install-options).

## First run

```sh
plumbstudio demo
```

No account, no API key, no config, no network; it takes about a second. It runs a bundled sample brief through the real engine in a temporary folder: drafts for four channels, a reviewer catching an invented claim, approval, a schedule, exports and a backup check. Part of what it prints:

```text
== 3. Review: an invented claim is caught, then fixed ==
   v2 by Demo editor adds 'trusted by 10,000 crews' (not in the brief):
   [FAIL] unsupported_claims: Not in the brief: 10,000 crews, trusted by. Remove it from the copy, or add the fact to the brief and generate new drafts
...
Done: 4 drafts approved and scheduled, nothing published (PlumbStudio has no publishing integration).

Next: plumbstudio demo --out my-demo    # keep the workspace and the exported files
```

## Use it from Claude, Cursor, VS Code or your terminal agent

`plumbstudio mcp` is a local MCP server (stdio, no network, no extra install). Connect it once:

```sh
plumbstudio mcp setup --client claude-desktop   # writes Claude Desktop's config (keeps a .bak); restart it
plumbstudio mcp setup --client cursor           # writes ~/.cursor/mcp.json
plumbstudio mcp setup --client vscode           # prints the .vscode/mcp.json snippet
plumbstudio mcp setup --client claude-code      # Claude Code: prints the `claude mcp add` command to run
plumbstudio mcp setup --client codex            # Codex: prints the `codex mcp add` command to run
plumbstudio mcp setup --client gemini           # Gemini CLI: writes ~/.gemini/settings.json
plumbstudio mcp setup --client opencode         # OpenCode: prints the `opencode mcp add` command to run
plumbstudio skill install                       # the PlumbStudio skill for Claude Code
```

Step by step for every client, and what the server can and cannot do: [docs/CONNECT_YOUR_AGENT.md](docs/CONNECT_YOUR_AGENT.md).

### Claude Code plugin

The plugin bundles the MCP server and the skill. In Claude Code (2.1.275 or later), one step:

```text
/plugin install plumbstudio --marketplace plumbnote/plumbstudio
```

Or from a terminal: `claude plugin marketplace add plumbnote/plumbstudio`, then `claude plugin install plumbstudio@plumbstudio`. It starts the server with `uvx plumbstudio mcp`, so [uv](https://docs.astral.sh/uv/) must be installed. The plugin is in [plugins/plumbstudio](plugins/plumbstudio).

`plumbstudio mcp setup` alone lists every client and changes nothing; `--print` shows a config instead of writing it. For Claude.ai or Claude Desktop, zip the folder holding the `SKILL.md` that `plumbstudio skill path` prints, and upload it as a skill. The Windows app from the one-line installer has no `plumbstudio` command; it runs the same server as `PlumbStudio.exe mcp` (in a client config: `"command": "%LOCALAPPDATA%\\Programs\\PlumbStudio\\PlumbStudio.exe", "args": ["mcp"]`, with the path written out).

Tools:

- `check_copy`: checks copy for claims not in the brief, banned terms, length and CTA/product mentions; writes nothing.
- `generate_drafts`: writes template drafts (never an AI provider) into the workspace folder you name, awaiting review.
- `list_queue`: the drafts in a workspace, with id, channel, status and text.
- `show_draft`: one draft's revisions, check results and review notes.
- `get_reference`: the brief and brand JSON Schemas, an example brief, what each check does, and the step-by-step guide.

The server also offers the same reference as resources (`plumbstudio://docs/guide`, `docs/checks`, `docs/workflow`, `schema/brief`, `schema/brand`, `examples/brief`), three prompts (`draft_campaign`, `review_copy`, `write_brief`) and `instructions` in its `initialize` reply. Each release from 1.3.0 is published to the MCP Registry as `io.github.plumbnote/plumbstudio` ([server.json](server.json)).

There is no tool to approve, schedule, mark posted or export: a person does that in PlumbStudio. ChatGPT and Grok only connect to MCP servers on the internet, which PlumbStudio does not offer, and there is no official Grok terminal agent to set up.

## Next steps

- Keep the sample and open it in the app: `plumbstudio demo --out my-demo --open`.
- Use your own brief: copy [plumbstudio/demo_brief.json](plumbstudio/demo_brief.json), edit it, then run `plumbstudio generate brief.json` and `plumbstudio queue`. See [Command line](#command-line).
- Open the desktop app: `plumbstudio-gui` (Windows: the PlumbStudio Start Menu entry).
- Take the guided tours: press `?` in the app (Help > Guide and tours), or run `plumbstudio guide`.
- Try the [examples](examples/): one brief to four channels, an invented claim caught, brand rules, an MCP client.
- Optional AI: `plumbstudio ai-status` says whether a provider is set up and what is missing. See [AI providers](#ai-providers).

## Why PlumbStudio

- **Review is part of the tool.** Every draft has revisions, diffs, guideline checks and an explicit approve / request-changes step before it can be scheduled. Editing a scheduled draft cancels its schedule until the new revision is approved, and only approved copy can be marked posted or exported as ready to post. PlumbStudio is a single-user local tool: it records who approved what, but it does not stop an author approving their own revision.
- **Copy stays grounded in your brief.** The offline templates only arrange your own words. Every revision, whoever wrote it, gets a word-level check: figures (a number with its unit, so "20 users" in the brief does not cover "20% faster"), a fixed list of claim phrases (certifications, awards, rankings, guarantees, "trusted by", named analysts and press) and quoted passages are flagged unless the brief contains them. It is a safety net for a reviewer, not a fact-checker: it cannot spot a claim that is paraphrased or uses none of those words. A draft with a failed check cannot be approved unless the reviewer overrides it on purpose, and the override is recorded in the approval note.
- **Local first.** Briefs, drafts and schedules are plain JSON files in your workspace folder. No account, no server, no telemetry. The desktop app asks GitHub whether a newer release is out when it starts (turn it off under Help, or set `PLUMBSTUDIO_NO_UPDATE_CHECK=1`); [docs/PRIVACY.md](docs/PRIVACY.md) lists every network request.
- **AI is optional and asks first.** Bring your own OpenAI, Anthropic, Gemini, OpenRouter, Groq, Z.ai, Ollama or Kilo key through PlumbCenter, or stay offline with the built-in templates. Before a brief is sent, the app shows which fields go to which host and waits for your yes. Keys stay in your OS keyring and are never shown or logged.

### What it does not do

PlumbStudio **schedules** and **exports**; it does not **publish**. There is no integration that posts to email, social networks or a CMS. You export the copy (Markdown or HTML) and the plan (`.ics` calendar, or CSV/JSON with schedule ids, times and status; no copy), post it yourself, then mark the item as posted so the plan stays accurate.

## What you can do

| | |
|---|---|
| ![Brief and brand](docs/design/after/brief-dark-1280x800.png) | **Brief & brand** (`Ctrl+1`)<br>Write the product brief once: audience, benefit, call to action, product facts. Set brand voice, banned terms and per-channel length limits, save them as reusable presets, or start from a template or a sample workspace. |
| ![Drafts and review](docs/design/after/drafts-dark-1280x800.png) | **Drafts & review** (`Ctrl+2`)<br>Generate Email, Social, LinkedIn and Blog drafts, edit them side by side, see revision diffs, readability and a live compliance checklist. Approve, request changes, or act on many drafts at once. Everything is undoable (`Ctrl+Z`). |
| ![A/B variants](assets/screenshots/03-ab-variants.png) | **A/B variants & link hygiene**<br>Score two versions on readability, CTA, product mention and length, then promote the winner. One click upgrades `http://` links, adds missing UTM tags and trims to the channel limit. |
| ![Schedule](docs/design/after/schedule-dark-1280x800.png) | **Schedule** (`Ctrl+3`)<br>Plan when each approved revision goes out, run a pre-publish checklist, reschedule, mark items as posted once you have published them, and export to `.ics`, CSV or JSON. |
| ![Settings](docs/design/after/settings-dark-1280x800.png) | **Settings** (`Ctrl+4`)<br>See the AI providers PlumbCenter set up in `~/.plumbnote/providers.json`, pick a preferred provider, choose whether AI generation is on by default, and pick the Dark, Light or System theme. |

Also included: global search (`Ctrl+F`), a command palette (`Ctrl+K`), campaign export to Markdown or HTML, workspace backup and restore as a checksummed `.zip` (`Ctrl+Shift+B` / `Ctrl+Shift+R`), guided tours (`?` or `F1`), an update check you can turn off (Help menu), dark, light and system themes (`Ctrl+T` toggles dark and light) in the shared Plumbnote design (see the [UI audit](docs/UI_AUDIT.md)), and live sync of AI providers and theme with [PlumbCenter](https://github.com/plumbnote/plumbcenter).

## More install options

Both installers download a pinned release (v1.2.0 by default) from [GitHub Releases](https://github.com/plumbnote/plumbstudio/releases), check its SHA-256 against the release's `SHA256SUMS.txt`, and refuse to install if it doesn't match. The checksum file comes from the same release, so it proves the download is intact, not who made it; on macOS and Linux the wheel's dependencies (PySide6, keyring) come from PyPI unpinned. Windows gets the standalone app with a Start Menu shortcut. macOS and Linux get an isolated environment with `plumbstudio` and `plumbstudio-gui` commands. Read [install.ps1](install.ps1) or [install.sh](install.sh) before running them if you like.

```powershell
# Windows: uninstall (or use Settings → Apps)
$env:PLUMBSTUDIO_UNINSTALL = "1"; irm https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.ps1 | iex
```

```sh
# macOS / Linux: uninstall
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | sh -s -- --uninstall

# a specific version
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.sh | PLUMBSTUDIO_VERSION=1.3.1 sh
```

Uninstalling leaves your workspaces and `~/.plumbnote` settings in place.

From source, with pip:

```sh
git clone https://github.com/plumbnote/plumbstudio && cd plumbstudio
pip install ".[gui]"
plumbstudio-gui
```

## Command line

The core workflow (generate, review, approve, schedule, mark posted, export) is scriptable. AI generation, rescheduling, backup and restore, presets, A/B scoring, link hygiene, search and the checklist are in the app only. `generate` makes Email and Social drafts unless you pass `--channels`.

```sh
plumbstudio demo [--out my-demo] [--open]   # the sample campaign, see First run
plumbstudio generate brief.json [--brand brand.json] [--channels Email Social LinkedIn Blog]
plumbstudio queue [--status awaiting_review|approved|...] [--channel Email|Social|...]
plumbstudio inspect <draft_id>
plumbstudio revise <draft_id> --body "New copy" --author "copywriter" [--subject "..."] [--note "..."]
plumbstudio request-changes <draft_id> --reviewer "reviewer" --note "Please fix..."
plumbstudio approve <draft_id> --reviewer "reviewer" [--note "LGTM"]
plumbstudio approve <draft_id> --reviewer "Ada"    # refuses a failed check; --force overrides and records it
plumbstudio schedule <draft_id> --at "2027-06-01T10:00:00Z"   # a past time needs --allow-past
plumbstudio mark-posted [<schedule_id>] [--all-due] [--as-of "2026-12-01T12:00:00Z"]   # 1.1.0 called it deliver (still works)
plumbstudio schedules [--status scheduled|delivered|failed] [--channel Email|Social|...]
plumbstudio export campaign.md        # or .html, .ics, .csv, .json
plumbstudio report [--format markdown|json|html|junit|all] [--out PATH]   # every draft's checks; exit 1 if one failed
plumbstudio guide [brief|review|schedule|settings]   # step-by-step tours, the same as ? in the app
plumbstudio update-check                  # is a newer release out? (one GitHub API request)
plumbstudio ai-status [--provider groq]   # is AI set up, and if not, what is missing
plumbstudio mcp                           # MCP server on stdio; `mcp setup` connects a client
plumbstudio skill install|path            # the Claude skill

plumbstudio-gui --workspace path/to/workspace.json   # open a workspace
plumbstudio-gui --import-brief brief.json            # start from a brief
```

### Exit codes

The same table in every Plumb app:

| Code | Meaning |
|---|---|
| 0 | Success; nothing wrong found |
| 1 | Ran fine, and the result is negative: a problem/finding/alert/regression was found, a check failed, or a gated call was denied |
| 2 | Usage, configuration or input error (bad flags, bad config file, unreadable/invalid/empty input) |
| 3 | Runtime/environment error the user did not cause directly (network, I/O, missing dependency or tool, unexpected internal error) |
| 130 | Interrupted (Ctrl-C) |

In PlumbStudio (1.2.0 changed some codes; see the changelog):

- **0**: the command did what it says.
- **1**: a rule refused the action and nothing changed: `approve` of a revision with a failed check (without `--force`) or one already approved, `schedule` of a draft that is not approved or already scheduled, `mark-posted` of a revision that is no longer approved. `mark-posted --all-due` also exits 1 when it blocked such schedules, and `ai-status` when AI is not ready.
- **2**: bad flags, a brief or brand file that is missing, not JSON or has wrong fields, an invalid date, an unknown draft or schedule id, a damaged workspace file, an export to an unsupported type or over a data file, a `providers.json` that `ai-status` cannot read.
- **3**: a workspace file could not be written, or another program changed it since it was read; `plumbstudio gui` without the `gui` extra; an unexpected internal error.

Errors are one line on stderr, `plumbstudio: error: ...`. Add `--debug` (before the command) or set `PLUMB_DEBUG=1` to also print the traceback. `plumbstudio-gui` exits 2 if the workspace file is damaged and 3 if it cannot be read.

Without `--workspace`, the CLI and the app use `~/.plumbstudio/workspace.json` *(1.1.0 used `.plumbstudio/` in the current folder)*. A `.plumbstudio/workspace.json` that already exists in the current folder is still used, and a notice says so. If another program (the CLI, a second window) changed `workspace.json` or `schedules.json` after the app opened it, saving is refused with "changed by another program" so neither copy is lost: copy any text you were typing, reload with F5 (or run the CLI command again) and redo the change. `mark-posted` only records that you posted the copy yourself; nothing is sent. The stored status key for that is `delivered` (kept so existing workspaces and scripts still work, as is the old `deliver` command name).

### Reports

`plumbstudio report` writes the review state of a workspace (every draft's status, the checks on its latest revision, and every schedule) as Markdown, JSON, self-contained HTML or JUnit XML; `--format all --out reports/` writes all four. It exits 1 when a check failed, so CI can gate on it. See [docs/REPORTS_AND_CI.md](docs/REPORTS_AND_CI.md).

### GitHub Action

[action.yml](action.yml) installs PlumbStudio from PyPI, generates drafts from a brief (or reads a workspace you commit), writes the report to the job summary, uploads it, optionally comments on the pull request, and fails the job when a check failed. It never calls an AI provider.

```yaml
permissions:
  contents: read
  pull-requests: write          # for the comment
steps:
  - uses: actions/checkout@v4
  - uses: plumbnote/plumbstudio@v1.3.1   # or a commit SHA; the Action is new in 1.3.0
    with:
      brief: briefs/launch.json
```

Every input and output: [docs/REPORTS_AND_CI.md](docs/REPORTS_AND_CI.md). This repository runs it on every pull request: [.github/workflows/action.yml](.github/workflows/action.yml).

## AI providers

AI generation is off by default. With **Use AI generation** ticked, PlumbStudio reads `~/.plumbnote/providers.json`, the shared file [PlumbCenter](https://github.com/plumbnote/plumbcenter) manages, and resolves keys from the OS keyring, Windows DPAPI or environment variables. Before the first request to a provider in a session it asks for your consent and lists what is sent: the product brief, product facts, audience notes, brand voice, editorial guidelines and banned terms. The request tells the model to use only those facts, and the result goes through the same grounding check as any other revision. If no provider is set up, a key is missing, the provider returns an error or you're offline, that channel uses the local template, the draft is labelled accordingly and the notice says why (for example "HTTP 401").

To see whether AI is ready without sending anything, run `plumbstudio ai-status`. It reads `providers.json`, looks the key up the same way the app does, and prints the provider, its host and where the key was found (never the key), or exactly what is missing and how to fix it (exit 0 ready, 1 not ready, 2 unreadable file). The app shows the same reason under **Use AI generation**, and when AI is not ready it generates from the templates without asking to send anything.

## Configuration

PlumbStudio needs no configuration to run. These environment variables are optional:

| Variable | What it does |
| --- | --- |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `ZAI_API_KEY`, `KILO_API_KEY`, `OLLAMA_API_KEY` | API key for that AI provider, used when the key isn't in the OS keyring |
| `PLUMBSTUDIO_NO_UPDATE_CHECK` | Set to `1` to turn off the desktop app's check for a newer release (also under Help) |
| `PLUMBNOTE_HOME` | Folder holding `providers.json` and the shared `settings.json` (default `~/.plumbnote`) |
| `PLUMBSTUDIO_VERSION`, `PLUMBSTUDIO_HOME`, `PLUMBSTUDIO_BIN_DIR`, `PLUMBSTUDIO_PYTHON`, `PLUMBSTUDIO_INSTALL_DIR`, `PLUMBSTUDIO_RELEASE_BASE` | Installer settings; see the comments at the top of [install.sh](install.sh) and [install.ps1](install.ps1) |

PlumbStudio doesn't read `.env` files. Set these in your shell, or store keys in the OS keyring through PlumbCenter.

## Project structure

```text
plumbstudio/          core library and CLI: models, draft generation, review queue, scheduler,
                      hygiene and readability checks, backups, search, AI providers
plumbstudio/ui/       the PySide6 desktop app (main window, views, theme, undo)
tests/                pytest suite, including offscreen Qt GUI tests
plumbstudio/demo.py   `plumbstudio demo`: the sample campaign, end to end, without the GUI
demo/                 `python demo/run.py` (the same demo from a clone) and a test fixture
docs/                 guides, privacy, benchmark and the blog; the docs website is built from it
examples/             runnable examples, each with a README and the command to run
plugins/plumbstudio/  the Claude Code plugin (MCP server + skill); .claude-plugin/ is its marketplace
action.yml            the GitHub Action; scripts/action_comment.py posts its PR comment
server.json           the MCP Registry listing
packaging/            PyInstaller build script, icon and Windows version info
scripts/              README screenshots, benchmark.py, build_site.py (docs website)
install.ps1, install.sh   the one-line installers
```

## Contributing

Issues and pull requests are welcome. Read the [contributing guide](CONTRIBUTING.md) and [code of conduct](CODE_OF_CONDUCT.md) first; report security problems privately as described in [SECURITY.md](SECURITY.md). Help: [SUPPORT.md](SUPPORT.md). Plans: [ROADMAP.md](ROADMAP.md).

## Development

```sh
pip install -e ".[gui,dev]"
QT_QPA_PLATFORM=offscreen python -m pytest      # core, CLI and offscreen Qt GUI tests
python scripts/capture_screenshots.py           # regenerate the README screenshots
```

On Windows PowerShell set `$env:QT_QPA_PLATFORM = "offscreen"` first. Build the standalone Windows app (with a post-build smoke test) with `.\packaging\build.ps1 -Clean`.

Releases are cut by pushing a `v*` tag. The [release workflow](.github/workflows/release.yml) builds the Windows app, wheel and sdist, writes `SHA256SUMS.txt`, runs both installers against those files on Windows, Ubuntu and macOS, and only then publishes the GitHub Release. See the [release checklist](docs/RELEASE_CHECKLIST.md), [changelog](CHANGELOG.md), [contributing guide](CONTRIBUTING.md) and [security policy](SECURITY.md).

## More from Plumbnote

- **[PlumbDoctor](https://github.com/plumbnote/plumbdoctor)**: finds the first broken handoff in a failed automation run and proves the fix.
- **[PlumbScout](https://github.com/plumbnote/plumbscout)**: watches a supplier's price list and tells you what changed.
- **[PlumbGate](https://github.com/plumbnote/plumbgate)**: allows, denies or holds an AI agent's tool call for human approval, with a tamper-evident log.
- **[PlumbCode](https://github.com/plumbnote/plumbcode)**: when one AI coding CLI hits its limit, hands the task to the next in the same working tree.
- **[PlumbCenter](https://github.com/plumbnote/plumbcenter)**: one window and one CLI to install, run and update every Plumbnote app.
- **[PlumbBridge](https://github.com/plumbnote/plumbbridge)**: turns an OpenAPI description into tools an AI agent can call, as a local MCP server.
- **[PlumbCheck](https://github.com/plumbnote/plumbcheck)**: unit tests for what your AI agent *does*: tool calls, approvals and prompt injection, replayed from fixtures in CI.
- All projects: [github.com/plumbnote](https://github.com/plumbnote) · [plumbnote.com](https://plumbnote.com)

## License

[MIT](LICENSE). Built by [Plumbnote](https://plumbnote.com).

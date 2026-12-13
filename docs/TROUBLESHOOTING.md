# Troubleshooting

Errors from the CLI are one line on stderr that starts with `plumbstudio: error:`. Each section below starts with the message or symptom you see.

## "... was changed by another program since PlumbStudio opened it"

Another program changed `workspace.json` or `schedules.json` after PlumbStudio read it. That can be the CLI, a second app window, or a sync tool. PlumbStudio refuses to save so that neither copy is lost.

- **In the app:** copy any text you were typing, press `F5` (**File > Reload from disk**), and redo the change.
- **In the CLI:** run the command again. It reads the file fresh.

The CLI exits 3 in this case.

## "... is damaged and cannot be read"

`workspace.json` (or another workspace file) is not valid JSON.

- **CLI:** exits 2. Restore a backup, or move the file aside to start fresh.
- **App:** `plumbstudio-gui` shows the error and exits 2 when the file is damaged, and 3 when it cannot be read. The window never opens, so start the app with another workspace and restore from there:

  ```sh
  plumbstudio-gui --workspace new-folder/workspace.json
  ```

  Then use **File > Restore workspace (.zip)** (`Ctrl+Shift+R`) and pick a backup. Backups are made in the app with **File > Backup workspace (.zip)** (`Ctrl+Shift+B`).

## `ai-status` says "Not ready"

```sh
plumbstudio ai-status
plumbstudio ai-status --provider groq
```

`ai-status` reads `~/.plumbnote/providers.json` (or `$PLUMBNOTE_HOME/providers.json`) and looks up the key the way the app does. It sends nothing and never shows the key. It prints the reason and a `Fix:` line. Exit codes: 0 ready, 1 not ready, 2 the file cannot be read.

Common reasons:

- No provider is set up: the file does not exist. Add a provider and its key in [PlumbCenter](https://github.com/plumbnote/plumbcenter), or set `PLUMBNOTE_HOME` to the folder that holds `providers.json`.
- The file is not valid JSON: fix or delete it, then save the provider again in PlumbCenter.
- The key is missing: store it through PlumbCenter, or set the provider's environment variable (for example `GROQ_API_KEY`).

You do not need AI. `plumbstudio generate brief.json` uses the offline templates.

## AI drafts came back as templates

When **Use AI generation** is ticked but the provider is not set up, a key is missing, the provider returns an error or you are offline, that channel uses the local template instead. Only drafts the provider wrote are credited to it, and the notice says why the others fell back, for example `HTTP 401` (the key was refused). Run `plumbstudio ai-status` to check the setup.

## The Windows app has no `plumbstudio` command

The one-line Windows installer installs the desktop app only. Run the CLI through the app's executable:

```powershell
& "$env:LOCALAPPDATA\Programs\PlumbStudio\PlumbStudio.exe" mcp
```

The executable accepts `mcp` and `skill` commands. For the full CLI on Windows, install with pipx:

```sh
pipx install "plumbstudio[gui] @ git+https://github.com/plumbnote/plumbstudio"
```

See [Connect your agent](CONNECT_YOUR_AGENT.md#windows-app) for the client config.

## `plumbstudio gui` says "the desktop app is not installed"

PySide6 is missing. The command exits 3. Install the `gui` extra:

```sh
pip install "plumbstudio[gui]"
```

## `approve` is refused: "Draft ... fails unsupported_claims"

A check failed on the latest revision. `approve` exits 1 and changes nothing. Either:

- fix the copy with `plumbstudio revise <draft_id> --body "..." --author "..."` and approve the new revision, or
- approve on purpose with `--force`. The approval note then records the override, for example `Approved with failed checks: unsupported_claims.`

`approve` also exits 1 when that revision is already approved.

## `schedule` is refused

- **"Draft ... is not approved (status: ...)"**, exit 1: only approved drafts can be scheduled. A draft that is already scheduled has status `scheduled` and is refused too.
- **"... is in the past, so it would be due immediately"**, exit 2: choose a future time, or add `--allow-past` on purpose.
- An invalid date or unknown draft id exits 2.

Times are ISO-8601, for example `2027-06-01T10:00:00Z`.

## A schedule shows "failed": "the scheduled revision is no longer approved"

You edited a draft after it was scheduled. The new revision needs approval, so the old schedule is cancelled. Approve the new revision and schedule it again. `mark-posted --all-due` exits 1 when it blocked such a schedule.

## `unsupported_claims` flags a true statement

The check flags figures with units, claim phrases (certified, award-winning, "trusted by" and others) and quoted passages that the brief does not contain. If the statement is true, add it to the brief's `product_facts` and generate new drafts. See [checks.md](../plumbstudio/reference/checks.md).

## Update check

The app checks GitHub for a newer release on startup. It makes one read-only request to `api.github.com` and sends nothing about you or your workspace.

- Turn it off in the app: untick **Help > Check for updates on startup**.
- Or set `PLUMBSTUDIO_NO_UPDATE_CHECK=1`.
- **Help > Check for updates now** checks once.

From the command line:

```sh
plumbstudio update-check
```

Exit 0 up to date, 1 a newer release is available, 3 GitHub could not be reached (for example when offline).

## Exit codes

The same table in every Plumb app:

| Code | Meaning |
|---|---|
| 0 | Success; nothing wrong found |
| 1 | Ran fine, and the result is negative: a check failed, or a rule refused the action |
| 2 | Usage, configuration or input error (bad flags, bad file, invalid date, unknown id) |
| 3 | Runtime or environment error (file could not be written, another program changed it, missing dependency, internal error) |
| 130 | Interrupted (Ctrl-C) |

In PlumbStudio:

- **1**: `approve` of a revision with a failed check (without `--force`) or one already approved; `schedule` of a draft that is not approved or already scheduled; `mark-posted` of a revision that is no longer approved; `mark-posted --all-due` when it blocked a schedule; `ai-status` when AI is not ready; `report` when a check failed; `update-check` when an update is available.
- **2**: bad flags; a brief or brand file that is missing, not JSON or has unknown fields; an invalid or past date (without `--allow-past`); an unknown draft or schedule id; a damaged workspace file; an export to an unsupported type or over a data file; a `providers.json` that cannot be read.
- **3**: a workspace file could not be written, or another program changed it; `plumbstudio gui` without the `gui` extra; `update-check` could not reach GitHub; an unexpected internal error.

## Getting more detail

Add `--debug` before the command, or set `PLUMB_DEBUG=1`, to print the full traceback:

```sh
plumbstudio --debug queue
PLUMB_DEBUG=1 plumbstudio queue
```

## "Using the workspace in the current folder: ..."

Version 1.1.0 kept the workspace in `.plumbstudio/workspace.json` in the current folder. Newer versions use `~/.plumbstudio/workspace.json`. If a `.plumbstudio/workspace.json` already exists in the current folder, it is still used and this notice says so. To use a specific workspace, pass `--workspace` before the command.

## Where files live

| Path | What |
|---|---|
| `~/.plumbstudio/workspace.json` | The default workspace: drafts, revisions, checks, review notes |
| `schedules.json` next to `workspace.json` | The schedules |
| `.plumbstudio/briefs.json` next to `workspace.json` | The saved briefs, so later revisions are checked against the same brief |
| `presets.json`, `checklist.json` next to `workspace.json` | App presets and the pre-publish checklist |
| `~/.plumbnote/providers.json` | AI provider settings, shared with PlumbCenter (or `$PLUMBNOTE_HOME`) |
| `~/.plumbnote/` | Shared Plumbnote settings |

API keys are not stored in these files. They live in the OS keyring, a Windows DPAPI file or environment variables. Uninstalling PlumbStudio leaves your workspaces and `~/.plumbnote` in place.

Still stuck? Open an issue at https://github.com/plumbnote/plumbstudio/issues.

# Quickstart

This guide takes you from install to a first campaign that is approved, scheduled and exported. Everything runs offline. You need no account and no API key.

PlumbStudio does not publish anything. It schedules and exports approved copy. You post it yourself.

## 1. Install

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

The Windows installer gives you the desktop app (`PlumbStudio.exe`) with a Start Menu entry, but no `plumbstudio` command. For the command line on Windows, use the `pipx` line. See [Troubleshooting](TROUBLESHOOTING.md#the-windows-app-has-no-plumbstudio-command).

Check it works:

```sh
plumbstudio --version
```

## 2. Run the demo

```sh
plumbstudio demo
```

The demo runs a sample brief through the real engine in a temporary folder. It makes drafts for four channels, shows a reviewer catching an invented claim, approves, schedules, exports and checks a backup. Your own workspace is not touched.

To keep the result and look at it:

```sh
plumbstudio demo --out my-demo          # my-demo must be new or empty
plumbstudio demo --out my-demo --open   # also open it in the desktop app
```

## 3. Write your own brief

Copy [plumbstudio/demo_brief.json](../plumbstudio/demo_brief.json) or [examples/first-campaign/brief.json](../examples/first-campaign/brief.json) and edit it. `product`, `benefit`, `cta` and `audience` are required. Put every fact the copy may state in `product_facts`. See [Briefs and drafts](BRIEFS_AND_DRAFTS.md).

## 4. Generate drafts

```sh
plumbstudio generate brief.json --channels Email Social LinkedIn Blog
```

Without `--channels` you get Email and Social. Each draft prints with its id, for example `[Awaiting review] Email (147a2d55)`. A line `Failed checks: ...` means a check failed on that draft.

All commands use `~/.plumbstudio/workspace.json` unless you pass `--workspace` before the command:

```sh
plumbstudio --workspace campaigns/spring/workspace.json generate brief.json
```

## 5. List and inspect

```sh
plumbstudio queue                          # every draft, with id, status and text
plumbstudio queue --status awaiting_review --channel Email
plumbstudio inspect 147a2d55               # every revision, its checks and review notes
```

`inspect` shows each check as `[PASS]` or `[FAIL]` with the reason.

## 6. Review and approve

Fix copy with a new revision, then approve:

```sh
plumbstudio revise 147a2d55 --body "New copy" --author "Sam" --note "Shorter"
plumbstudio approve 147a2d55 --reviewer "Ada" --note "LGTM"
```

`approve` refuses a draft whose latest revision failed a check (exit 1). Fix the copy, or override on purpose with `--force`; the override is written into the approval note. To send a draft back:

```sh
plumbstudio request-changes 147a2d55 --reviewer "Ada" --note "Remove the rating claim"
```

More in [Review and schedule](REVIEW_AND_SCHEDULE.md).

## 7. Schedule

```sh
plumbstudio schedule 147a2d55 --at "2027-06-01T10:00:00Z"
plumbstudio schedules
```

Only approved drafts can be scheduled. A time in the past is refused unless you add `--allow-past`.

## 8. Export

```sh
plumbstudio export campaign.md     # the copy, also .html
plumbstudio export campaign.ics    # the plan as a calendar, also .csv or .json
```

Post the copy yourself. Then record it:

```sh
plumbstudio mark-posted <schedule_id>
plumbstudio mark-posted --all-due     # every schedule whose time has passed
```

Nothing is sent. `mark-posted` only records that you posted it.

## 9. Report

```sh
plumbstudio report                              # Markdown to the terminal
plumbstudio report --format html --out report.html
```

The report lists each draft's status and checks, and every schedule. It exits 0 when every check passed and 1 when one failed. See [Reports and CI](REPORTS_AND_CI.md).

## 10. Open the desktop app

```sh
plumbstudio-gui
plumbstudio-gui --workspace my-demo/workspace.json
plumbstudio-gui --import-brief brief.json
```

On Windows, use the PlumbStudio Start Menu entry. The CLI and the app read and write the same workspace files.

## Help

- `plumbstudio guide` prints step-by-step tours of each screen. `plumbstudio guide review` prints one tour (`brief`, `review`, `schedule` or `settings`).
- In the app, press `?` or `F1`, or open **Help > Guide and tours**. Each tour switches to the screen it describes.
- `plumbstudio --help` and `plumbstudio <command> --help` list every flag.
- Something went wrong: [Troubleshooting](TROUBLESHOOTING.md).
- Use it from an AI agent: [Connect your agent](CONNECT_YOUR_AGENT.md).

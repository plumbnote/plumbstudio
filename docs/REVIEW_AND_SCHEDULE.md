# Review and schedule

Every draft goes through review before it can be scheduled. PlumbStudio records who wrote and who approved each revision. It is a single-user local tool, so it does not stop an author approving their own revision.

**PlumbStudio never publishes.** It has no integration that posts to email, social networks or a CMS. You export the copy, post it yourself, and then mark it as posted.

Commands below use the default workspace. Add `--workspace path/to/workspace.json` before the command to use another one.

## Draft statuses

| Status | Meaning |
|---|---|
| `awaiting_review` | A new draft or a new revision, waiting for a reviewer |
| `changes_requested` | A reviewer sent it back |
| `approved` | A reviewer approved the latest revision |
| `scheduled` | The approved revision has a schedule |
| `delivered` | Marked as posted (shown as "Marked posted") |

`plumbstudio queue --status <status>` filters by status.

## The review loop

1. **Read it.**

   ```sh
   plumbstudio inspect <draft_id>
   ```

   This shows every revision with its author, note, text and `[PASS]`/`[FAIL]` checks, plus the review notes.

2. **Send it back** if it needs work:

   ```sh
   plumbstudio request-changes <draft_id> --reviewer "Ada" --note "Remove the rating claim"
   ```

3. **Revise it.** Each revision is kept, and the checks run again:

   ```sh
   plumbstudio revise <draft_id> --body "New copy" --author "Sam" [--subject "New subject"] [--note "Why"]
   ```

   A new revision puts the draft back to `awaiting_review`.

4. **Approve it:**

   ```sh
   plumbstudio approve <draft_id> --reviewer "Ada" [--note "LGTM"]
   ```

   `approve` refuses a revision with a failed check, and one that is already approved. It exits 1 and changes nothing.

### Overriding a failed check

```sh
plumbstudio approve <draft_id> --reviewer "Ada" --force
```

`--force` approves even when a check failed. The approval note records it, for example `Approved with failed checks: unsupported_claims.` `inspect` and `report` still show the failed check.

### In the app

**Drafts & Review** (`Ctrl+2`) does the same: Edit and Save Revision, Approve, Request Changes, and Bulk Approve for every selected draft whose checks pass. It also shows revision diffs, channels side by side, A/B variants and readability. `Ctrl+Z` undoes any of it. See `plumbstudio guide review`.

## Scheduling

```sh
plumbstudio schedule <draft_id> --at "2027-06-01T10:00:00Z"
```

- Only an approved draft can be scheduled. A draft that is not approved, or already scheduled, is refused with exit 1.
- The time is ISO-8601. A time in the past is refused (exit 2) unless you add `--allow-past`.
- If you revise a draft after it is scheduled, its schedule is cancelled: it shows as `failed` with "Not posted: the scheduled revision is no longer approved." Approve the new revision and schedule it again.

List schedules:

```sh
plumbstudio schedules [--status scheduled|delivered|failed] [--channel Email|Social|LinkedIn|Blog]
```

Rescheduling and the pre-publish checklist are in the app only: **Schedule** (`Ctrl+3`).

## Marking as posted

After you post the copy yourself, record it:

```sh
plumbstudio mark-posted <schedule_id>
plumbstudio mark-posted --all-due                              # every schedule whose time has passed
plumbstudio mark-posted --all-due --as-of "2027-06-03T00:00:00Z"   # due as of this time
```

Nothing is sent. The stored status is `delivered`, and `schedules` shows "Marked posted at". `mark-posted` refuses a schedule whose revision is no longer approved. `mark-posted --all-due` exits 1 if it blocked such a schedule. 1.1.0 called this command `deliver`, and that name still works.

## Exports

```sh
plumbstudio export <file>
```

The file extension picks the format:

| Extension | Contains |
|---|---|
| `.md` | The campaign as Markdown: each draft's copy, approval and checks, and the schedules |
| `.html` | The same campaign as HTML |
| `.ics` | The schedule as a calendar |
| `.csv` | The schedule: schedule id, draft id, channel, revision, time, status, posted time, receipt, error. No copy. |
| `.json` | The same schedule data as JSON. No copy. |

Any other extension exits 2. PlumbStudio refuses to export over its own data files (`workspace.json`, `schedules.json`, `briefs.json` and others).

In the app: **File > Export campaign as Markdown** (`Ctrl+Shift+M`) or **as HTML** (`Ctrl+Shift+H`), and **Export JSON**, **Export CSV** and **Export .ics** on the Schedule page.

For a status report of checks and schedules, see [Reports and CI](REPORTS_AND_CI.md).

## Backups (app only)

- **File > Backup workspace (.zip)** (`Ctrl+Shift+B`) saves the workspace files into a checksummed `.zip`.
- **File > Restore workspace (.zip)** (`Ctrl+Shift+R`) restores one over the open workspace.

There is no CLI command for backups. `plumbstudio demo` checks a backup as part of its run.

See also: [Quickstart](QUICKSTART.md), [Troubleshooting](TROUBLESHOOTING.md).

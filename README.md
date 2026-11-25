# PlumbStudio

![PlumbStudio — Take one brief through review](assets/logo.png)

![content-operations](https://img.shields.io/badge/content--operations-D5A8F4?style=flat-square) ![marketing-automation](https://img.shields.io/badge/marketing--automation-D5A8F4?style=flat-square) ![editorial-workflow](https://img.shields.io/badge/editorial--workflow-D5A8F4?style=flat-square)

**A draft and approval workflow for marketing teams.** Turn a product brief into two channel-specific drafts. A local review queue shows a copywriter what to check before either draft can be scheduled.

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

## MVP Usage

### Install

```sh
pip install -e .
```

This installs the `plumbstudio` console script.

### Commands

```sh
# Generate drafts from a brief (and optional brand guidelines)
plumbstudio generate demo/fixture.json [--brand brand.json] [--channels Email Social LinkedIn Blog]

# List drafts in the editorial queue
plumbstudio queue [--status awaiting_review|approved|...] [--channel Email|Social|...]

# Inspect a draft with full revision history and guideline checks
plumbstudio inspect <draft_id>

# Create a new revision (resets status to awaiting_review, clears approval)
plumbstudio revise <draft_id> --body "New copy" --author "copywriter" [--subject "Subject"] [--note "..."]

# Request changes on a draft
plumbstudio request-changes <draft_id> --reviewer "reviewer" --note "Please fix..."

# Approve a draft (records approved revision, sets status=approved)
plumbstudio approve <draft_id> --reviewer "reviewer" [--note "LGTM"]

# Schedule an approved draft (only approved drafts with latest=approved revision)
plumbstudio schedule <draft_id> --at "2026-12-01T10:00:00Z"

# Deliver due schedules or a specific schedule
plumbstudio deliver [<schedule_id>] [--all-due] [--as-of "2026-12-01T12:00:00Z"]

# List schedules
plumbstudio schedules [--status scheduled|delivered|failed] [--channel Email|Social|...]
```

### Workspace

All state is stored in a local JSON workspace (default `.plumbstudio/workspace.json` for drafts, `.plumbstudio/schedules.json` for schedules). Override with `--workspace /path/to/workspace.json`.

### Testing

```sh
# Run demo (must match README output exactly)
python demo/run.py

# Run all tests with unittest
python -m unittest discover -s tests -v

# Run all tests with pytest
python -m pytest -v
```

## Roadmap

The standalone preview remains intact, and the core MVP milestones below are now implemented.

- [x] **Brief and brand inputs** — Import product facts, audience notes and editorial guidelines.
- [x] **Editorial workspace** — Track revisions and capture approval for each channel.
- [x] **Scheduling adapters** — Schedule approved revisions and record delivery status.

Built by [Plumbnote](https://plumbnote.com).
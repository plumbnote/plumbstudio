---
name: plumbstudio
description: Use when the user wants marketing copy (Email, Social, LinkedIn, Blog) drafted from a product brief, or wants copy checked for claims the brief does not support, banned terms or channel length, or asks what is waiting for review in their PlumbStudio workspace.
---

# PlumbStudio

PlumbStudio turns a product brief into Email, Social, LinkedIn and Blog drafts, checks every draft
(claims and figures not in the brief, banned terms, channel length, CTA and product mentions), and keeps
them in a local review queue where a person approves, schedules and exports them. Everything stays on
the user's machine.

## MCP tools (server: `plumbstudio mcp`)

- `check_copy` (text, channel, optional subject and brief_path): run the review checks on any copy.
  Writes nothing. Use it before showing the user copy you wrote, and fix every FAIL it reports.
- `generate_drafts` (workspace folder, plus brief_path or product/benefit/cta/audience, optional
  product_facts, audience_notes, brand_path, channels): writes template drafts into that workspace's
  review queue. Built-in templates only, never an AI provider. Ask the user which folder to use.
- `list_queue` (workspace, optional status/channel): drafts with their id, channel, status and text.
- `show_draft` (workspace, draft_id): every revision, its check results and the review notes.
- `get_reference` (topic): the brief and brand JSON Schemas, an example brief, what each check does and
  the step-by-step guide. The same text is in the `plumbstudio://` resources.

## The same from the command line

```sh
plumbstudio demo                                   # a sample campaign, offline, in a temp folder
plumbstudio --workspace ws/workspace.json generate brief.json --channels Email Social
plumbstudio --workspace ws/workspace.json queue --status awaiting_review
plumbstudio --workspace ws/workspace.json inspect <draft_id>
plumbstudio --workspace ws/workspace.json report --format markdown   # exit 1 if a check failed
```

A brief is JSON with `product`, `benefit`, `cta`, `audience` (required) and optional `product_facts`
(a list of facts the copy may state) and `audience_notes`.

## Rules for the agent

- Never approve, request changes, schedule, mark posted or export on the user's behalf. A person
  reviews and approves drafts in PlumbStudio; the MCP server has no tool for it on purpose.
- Never add a figure, award, certification, customer name or quote that is not in the brief. If
  `check_copy` reports `unsupported_claims`, remove the claim or ask the user to add the fact to the brief.
- Only write into a workspace folder the user named. `generate_drafts` adds drafts; it never deletes.
- PlumbStudio does not publish anything to any channel; do not tell the user it did.

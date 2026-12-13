# Roadmap

What PlumbStudio is working towards, and what it will not do. Nothing here has a date; open an
issue to argue for or against an item.

## Shipped (1.2.0 and the next release)

- Brief to Email, Social, LinkedIn and Blog drafts, offline templates or your own AI provider.
- Review with revisions, diffs, checks (unsupported claims, banned terms, length, CTA, product),
  approval, schedule, mark-posted, exports (.md, .html, .ics, .csv, .json), backups.
- A local MCP server with tools, resources and prompts; a Claude Code plugin; a skill.
- `plumbstudio report` in Markdown, JSON, HTML and JUnit XML, and a GitHub Action that gates CI on it.
- `plumbstudio guide` and the `?` guide in the app; an update check you can turn off.

## Next

- `plumbstudio check <file>`: run the checks on copy files in a repository (today: the
  `check_copy` MCP tool, or a workspace through `report`).
- A brief editor that previews which product facts each draft uses.
- More templates per channel, and per-channel tone presets.

## Later

- Team review with more than one approver (today PlumbStudio is single-user and records who approved).
- Import briefs from Markdown front matter.

## Not planned

- **Publishing** to email services, social networks or a CMS. PlumbStudio schedules and exports;
  you post. This keeps it offline-first and keeps every account credential out of it.
- Telemetry or analytics of any kind.
- A hosted or cloud version.

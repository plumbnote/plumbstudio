# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 1.x | Yes |

## Secret & Local Data Handling

- PlumbStudio stores workspaces, briefs, drafts, and schedules locally in `.plumbstudio/`.
- When optional AI-assisted generation is enabled via the shared PlumbCenter contract (`~/.plumbnote/providers.json`), API keys are resolved from the OS keyring, Windows DPAPI, or environment variables—never written into workspace JSON files, logs, or UI tables.
- Network requests are only made when the user enables AI generation with a configured provider and confirms the consent dialog, which names the host and the brief fields that will be sent; otherwise PlumbStudio runs offline using local templates. Provider URLs must be HTTPS (or HTTP on localhost) and cross-host redirects are refused.
- PlumbStudio has no publishing integration: scheduling records a plan locally and nothing is posted to any channel.
- Exports treat workspace content as untrusted: CSV cells that a spreadsheet would run as a formula are quoted, iCalendar text is escaped and stripped of control characters, Markdown export quotes draft copy and escapes table and HTML characters, and HTML export escapes everything.
- Backup restore only reads an allowlist of file names from the archive, verifies SHA-256 checksums and a size cap first, never extracts paths from the archive, rejects an archive without `workspace.json`, saves the files it is about to replace as `plumbstudio-before-restore-*.zip`, and rolls back if the restored workspace does not load.

## Reporting a Vulnerability

Please do not open a public issue for security vulnerabilities. Report security concerns privately through [GitHub private vulnerability reporting](https://github.com/plumbnote/plumbstudio/security/advisories/new) on this repository, or by email to `hello@plumbnote.com` with "Security" in the subject. We aim to acknowledge reports within 48 hours and provide a fix timeline promptly.

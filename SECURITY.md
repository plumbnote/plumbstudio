# Security Policy

## Supported Versions

Only the latest release gets security fixes.

## Secret & Local Data Handling

- PlumbStudio stores workspaces, briefs, drafts, and schedules locally, by default in `~/.plumbstudio/` (1.1.0 and earlier: `.plumbstudio/` in the current folder, still used when present). Exports refuse to overwrite these data files.
- When optional AI-assisted generation is enabled via the shared PlumbCenter contract (`providers.json` in `PLUMBNOTE_HOME`, default `~/.plumbnote`), API keys are resolved from the OS keyring, Windows DPAPI, or environment variables—never written into workspace JSON files, logs, or UI tables.
- Network requests are only made when the user enables AI generation with a configured provider and confirms the consent dialog, which names the host and the brief fields that will be sent; otherwise PlumbStudio runs offline using local templates. Provider URLs must be HTTPS (or HTTP on localhost) and a redirect that changes scheme, host or port is refused. DPAPI secret files are looked up with PlumbCenter's file-name rule, so a provider id cannot point outside the secrets folder.
- PlumbStudio has no publishing integration: scheduling records a plan locally and nothing is posted to any channel.
- Exports treat workspace content as untrusted: CSV cells that a spreadsheet would run as a formula are quoted, iCalendar text is escaped and stripped of control characters, Markdown export quotes draft copy and escapes table and HTML characters, and HTML export escapes everything.
- Backup restore only reads an allowlist of file names from the archive, verifies SHA-256 checksums and a size cap first, never extracts paths from the archive, rejects an archive without `workspace.json`, saves the files it is about to replace as `plumbstudio-before-restore-*.zip`, and rolls back if the restored workspace does not load.

## Reporting a Vulnerability

Report it privately through GitHub private vulnerability reporting: <https://github.com/plumbnote/plumbstudio/security/advisories/new>. Please do not open a public issue. Include reproduction steps, the affected version and any suggested mitigation. You get a first reply within 7 days.

# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 1.x | Yes |

## Secret & Local Data Handling

- PlumbStudio stores workspaces, briefs, drafts, and schedules locally in `.plumbstudio/`.
- When optional AI-assisted generation is enabled via the shared PlumbCenter contract (`~/.plumbnote/providers.json`), API keys are resolved from the OS keyring, Windows DPAPI, or environment variables—never written into workspace JSON files, logs, or UI tables.
- Network requests are only made when the user explicitly enables AI generation with a configured provider; otherwise PlumbStudio runs 100% offline using local templates.

## Reporting a Vulnerability

Please do not open a public issue for security vulnerabilities. Report security concerns privately through [GitHub private vulnerability reporting](https://github.com/stepan4002/plumbstudio/security/advisories/new) on this repository, or by email to `hello@plumbnote.com` with "Security" in the subject. We aim to acknowledge reports within 48 hours and provide a fix timeline promptly.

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

Please do not open a public issue for security vulnerabilities. Report security concerns privately via GitHub Security Advisories on this repository or by contacting `security@plumbnote.com`. We aim to acknowledge reports within 48 hours and provide a fix timeline promptly.

# Privacy: what PlumbStudio does on the network

PlumbStudio has **no telemetry**: no analytics, crash reporting, usage counters or account. Your
briefs, drafts, schedules and settings are plain files on your machine and are never uploaded by
PlumbStudio. This page lists every network request the app and its commands can make. If you
find one that is not listed, that is a bug: please report it.

| When | To | What is sent | How to avoid it |
|---|---|---|---|
| The app starts (desktop app only) | `api.github.com` (`GET /repos/plumbnote/plumbstudio/releases/latest`) | Nothing but the request itself: no token, cookie, query string or body; headers `Accept` and `User-Agent: plumbstudio-update-check`. GitHub sees your IP address, as with any request. | Help > Check for updates on startup (off), or set `PLUMBSTUDIO_NO_UPDATE_CHECK=1`. |
| You run `plumbstudio update-check` or Help > Check for updates now | the same | the same | Don't run it. |
| You tick **Use AI generation**, generate, and say yes in the consent dialog | the AI provider you set up in PlumbCenter (for example `api.openai.com`, `api.anthropic.com`, or `127.0.0.1:11434` for Ollama) | The brief's product, benefit, CTA, audience, product facts, audience notes, brand voice, editorial guidelines and banned terms, with your API key in the request header. | Leave **Use AI generation** off (the default). The offline templates send nothing. |
| You run an installer (`install.ps1`, `install.sh`) | `github.com` release downloads; on macOS and Linux also `pypi.org` for PySide6 and keyring | Ordinary download requests. | Install from a local wheel with pip. |
| You install with `uvx`, pip or the Claude Code plugin | `pypi.org` | Ordinary package download requests, made by uv or pip. | Install from a local wheel. |

Nothing else uses the network:

- `plumbstudio demo`, `generate`, `queue`, `inspect`, `revise`, `approve`, `request-changes`,
  `schedule`, `mark-posted`, `schedules`, `export`, `report`, `guide`, `ai-status`, `skill` and
  `mcp setup` work offline. `ai-status` reads the provider file and looks a key up locally; it
  never calls the provider.
- The MCP server (`plumbstudio mcp`) talks only over stdin and stdout. Its tools never call an AI
  provider and never open a network connection.
- Link hygiene (`Fix Links / UTM / Length`) rewrites URLs in your copy as text; it does not visit them.
- The GitHub Action installs PlumbStudio from PyPI on the runner and, if you let it, posts one
  comment on your pull request through the GitHub API with the workflow's token. The update
  check is turned off inside the Action.

API keys stay in your OS keyring (or Windows DPAPI, or environment variables); PlumbStudio never
writes them into its own files, logs or reports.

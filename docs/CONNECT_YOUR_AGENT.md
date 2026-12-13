# Connect your agent

`plumbstudio mcp` is a local MCP server. It talks JSON-RPC over stdin and stdout. It opens no network connection and needs no extra install. An agent can use it to check copy, write template drafts and read the review queue. It cannot approve, schedule, export or publish.

## Set up a client

`plumbstudio mcp setup` with no options lists the clients and changes nothing:

```sh
plumbstudio mcp setup
```

Then pick one:

| Client | Command | What it does |
|---|---|---|
| Claude Desktop | `plumbstudio mcp setup --client claude-desktop` | Merges the server into `claude_desktop_config.json` and keeps a `.bak` copy. Restart Claude Desktop. |
| Cursor | `plumbstudio mcp setup --client cursor` | Merges the server into `~/.cursor/mcp.json` (keeps a `.bak`). |
| Gemini CLI | `plumbstudio mcp setup --client gemini` | Merges the server into `~/.gemini/settings.json` (keeps a `.bak`). |
| Claude Code | `plumbstudio mcp setup --client claude-code` | Prints a `claude mcp add --scope user plumbstudio -- ...` command to run. |
| Codex | `plumbstudio mcp setup --client codex` | Prints a `codex mcp add plumbstudio -- ...` command to run. |
| OpenCode | `plumbstudio mcp setup --client opencode` | Prints an `opencode mcp add plumbstudio -- ...` command to run. |
| VS Code | `plumbstudio mcp setup --client vscode` | Prints a snippet for `.vscode/mcp.json` (or your user `mcp.json`). |

Add `--print` to see the config instead of writing it. This changes no file:

```sh
plumbstudio mcp setup --client claude-desktop --print
```

The config uses the full path of the Python that runs PlumbStudio, with the arguments `-m plumbstudio mcp`. Clients start servers without your shell's `PATH`, so the full path matters.

If a config file is not valid JSON, setup stops and tells you to fix or move it. If the server is already there, nothing changes.

### Windows app

The Windows app from the one-line installer has no `plumbstudio` command. It runs the same server as `PlumbStudio.exe mcp`. In a client config, write the path out in full:

```json
{
  "mcpServers": {
    "plumbstudio": {
      "command": "C:\\Users\\you\\AppData\\Local\\Programs\\PlumbStudio\\PlumbStudio.exe",
      "args": ["mcp"]
    }
  }
}
```

## Claude Code plugin

The repository is also a Claude Code plugin marketplace. The plugin adds the MCP server and the PlumbStudio skill in one step.

Inside Claude Code (version 2.1.275 or later):

```text
/plugin install plumbstudio --marketplace plumbnote/plumbstudio
```

Or from a terminal:

```sh
claude plugin marketplace add plumbnote/plumbstudio
claude plugin install plumbstudio@plumbstudio
```

The plugin starts the server with `uvx plumbstudio mcp`, so you need [uv](https://docs.astral.sh/uv/) installed. `uvx` fetches `plumbstudio` from PyPI. The plugin lives in [plugins/plumbstudio/](../plugins/plumbstudio/), and the marketplace in [.claude-plugin/marketplace.json](../.claude-plugin/marketplace.json). Its skill is the same file as [plumbstudio/skill/SKILL.md](../plumbstudio/skill/SKILL.md).

## The skill without the plugin

```sh
plumbstudio skill install   # copies SKILL.md to ~/.claude/skills/plumbstudio/ for Claude Code
plumbstudio skill path      # prints where the packaged SKILL.md is
```

For Claude.ai or Claude Desktop, zip the folder that holds the `SKILL.md` printed by `skill path`, and upload it as a skill.

## What the server offers

### Tools

| Tool | Writes files? | What it does |
|---|---|---|
| `check_copy` | No | Runs PlumbStudio's checks on a piece of copy for one channel: claims and figures not in the brief, banned terms, length, and CTA/product/audience mentions. Arguments: `text`, `channel`, optional `subject` and `brief_path`. Without `brief_path` only length and claims are checked, and every figure or claim phrase is reported as unsupported. |
| `generate_drafts` | Yes | Makes drafts with the built-in templates (never an AI provider) and adds them to the review queue. Give `workspace` (a folder that already exists, or a workspace `.json` file) and either `brief_path` or the fields `product`, `benefit`, `cta`, `audience` (plus optional `product_facts`, `audience_notes`). Optional `brand_path` and `channels` (default Email and Social). It writes only `workspace.json` and `.plumbstudio/briefs.json` in that folder. Drafts start as awaiting review. |
| `list_queue` | No | Lists the drafts in a workspace with id, channel, status and text. Optional `status` and `channel` filters. |
| `show_draft` | No | Shows one draft: every revision, its check results, status and review notes. Needs `workspace` and `draft_id`. |
| `get_reference` | No | Returns reference text for clients that only support tools. `topic` is one of `guide`, `checks`, `workflow`, `brief-schema`, `brand-schema`, `example-brief`. |

A bad argument or a missing file comes back as a tool error. Nothing is changed in that case.

### Resources

| URI | Content |
|---|---|
| `plumbstudio://docs/guide` | The guided tours of each screen (Markdown) |
| `plumbstudio://docs/checks` | What each check does ([source](../plumbstudio/reference/checks.md)) |
| `plumbstudio://docs/workflow` | How an agent should use PlumbStudio (the skill) |
| `plumbstudio://schema/brief` | Brief JSON Schema ([source](../plumbstudio/reference/brief.schema.json)) |
| `plumbstudio://schema/brand` | Brand guidelines JSON Schema ([source](../plumbstudio/reference/brand.schema.json)) |
| `plumbstudio://examples/brief` | A complete example brief (the demo's) |

### Prompts

| Prompt | Arguments | What it asks the agent to do |
|---|---|---|
| `draft_campaign` | `brief_path`, `workspace` | Generate drafts for all four channels, list them, show the ones with failed checks, and say what a reviewer should fix. |
| `review_copy` | `text`, `channel`, optional `brief_path` | Check the copy, explain each failed check, propose a fixed version that only states facts from the brief, and check it again. |
| `write_brief` | `description` | Turn a product description into a valid brief JSON file. |

### Instructions

The server's `initialize` reply includes an `instructions` field. It tells the agent what PlumbStudio does, where the brief schema is, the usual flow (`check_copy`, then `generate_drafts`, then `list_queue` and `show_draft`), and that a person approves, schedules and exports in PlumbStudio.

## What it cannot do

- There is no tool to approve, request changes, schedule, mark posted or export. A person does that in the app or with the CLI.
- It never calls an AI provider. `generate_drafts` uses the templates only.
- It never publishes anything. PlumbStudio has no publishing integration.
- ChatGPT and Grok only connect to MCP servers on the internet. PlumbStudio only offers a local stdio server, so they cannot use it. There is no official Grok terminal agent to set up.

## Try it without a client

[examples/mcp-client/](../examples/mcp-client/) has a small Python client. It starts `plumbstudio mcp`, prints the server's resources and prompts, and runs `check_copy` on a post with an invented claim:

```sh
python examples/mcp-client/client.py
```

Run it from the repository root. It writes nothing and exits 0 when the claim is caught.

See also: [Briefs and drafts](BRIEFS_AND_DRAFTS.md), [Troubleshooting](TROUBLESHOOTING.md).

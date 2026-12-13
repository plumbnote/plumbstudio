# Examples

Each folder is one runnable example with its own README and the exact command to run, from the
repository root. All of them run offline with the built-in templates: no account, no API key, no
AI provider. They write only into their own `out/` folder (ignored by git).

| Example | Shows | Run |
|---|---|---|
| [first-campaign](first-campaign/) | One brief to four channels, then a report in every format | two `plumbstudio` commands |
| [catch-an-invented-claim](catch-an-invented-claim/) | A revision adds a figure the brief lacks; report and approval refuse it | `python examples/catch-an-invented-claim/run.py` |
| [brand-rules](brand-rules/) | A separate brand file with banned terms and a length limit | two `plumbstudio` commands |
| [mcp-client](mcp-client/) | What an agent sees over MCP: instructions, resources, prompts, `check_copy` | `python examples/mcp-client/client.py` |

`tests/test_examples.py` runs every example on each CI run.

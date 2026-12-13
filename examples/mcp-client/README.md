# MCP client: what an agent sees

[`client.py`](client.py) starts `plumbstudio mcp` and speaks JSON-RPC to it over stdin/stdout,
the way Claude, Cursor or VS Code do: `initialize` (with the server's `instructions`), the list
of `plumbstudio://` resources and prompts, then a `check_copy` call on a Social post that calls the
tour "the #1 rated paddle on the coast", which the brief never says.

Run from the repository root (offline; nothing is written):

```sh
python examples/mcp-client/client.py
```

It prints the server's name, resources and prompts, then the check results with
`[FAIL] unsupported_claims`, and exits 0 when that claim was caught. To connect a real client
instead, see [docs/CONNECT_YOUR_AGENT.md](../../docs/CONNECT_YOUR_AGENT.md).

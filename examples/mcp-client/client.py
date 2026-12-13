"""Talk to `plumbstudio mcp` over stdio the way an agent does: initialize, read a resource, call tools.

Run from the repository root:  python examples/mcp-client/client.py
Offline; writes nothing (check_copy only reads).
"""

import json
import subprocess
import sys
from pathlib import Path

BRIEF = Path(__file__).resolve().parents[1] / "first-campaign" / "brief.json"
messages = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "resources/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "prompts/list"},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "check_copy", "arguments": {
        "channel": "Social", "brief_path": str(BRIEF),
        "text": "Tidewater Kayak Tours: the #1 rated paddle on the coast. Book a morning tour."}}},
]
server = subprocess.run([sys.executable, "-m", "plumbstudio", "mcp"], capture_output=True, text=True, timeout=60,
                        input="\n".join(json.dumps(m) for m in messages) + "\n")
answers = {a["id"]: a["result"] for a in map(json.loads, server.stdout.splitlines())}

print("Server:", answers[1]["serverInfo"]["name"], answers[1]["serverInfo"]["version"])
print("Instructions:", answers[1]["instructions"][:100] + "...")
print("Resources:", ", ".join(r["uri"] for r in answers[2]["resources"]))
print("Prompts:", ", ".join(p["name"] for p in answers[3]["prompts"]))
print("check_copy says:\n" + answers[4]["content"][0]["text"])
sys.exit(0 if "unsupported_claims" in answers[4]["content"][0]["text"] else 1)

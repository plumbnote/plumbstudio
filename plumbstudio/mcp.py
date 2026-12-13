"""`plumbstudio mcp`: a local MCP server (stdio, JSON-RPC 2.0), its client setup, and the packaged skill.

Standard library only. The tools check copy, write template drafts into a workspace the caller names,
and read the review queue. Nothing here approves, schedules, marks posted, exports or calls an AI provider:
a person reviews and approves in PlumbStudio.
"""

import argparse
import io
import json
import os
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional

from . import __version__, guide
from ._io import write_json_atomic
from .brief_store import find_saved_brief, store_for_workspace
from .generator import DEFAULT_CHANNELS, generate_drafts, run_guideline_checks
from .importer import load_brand_guidelines, load_brief
from .models import Brief
from .queue import open_workspace

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")  # the first is the default
APP, MODULE = "plumbstudio", "plumbstudio"

_STR = {"type": "string"}
_WORKSPACE = {"type": "string", "description": "A workspace folder (its workspace.json is used) or a workspace .json file"}
_CHANNEL = {"type": "string", "enum": DEFAULT_CHANNELS}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "check_copy",
        "description": (
            "Check marketing copy the way PlumbStudio's review does, without writing anything: claims and figures "
            "not grounded in the brief, banned terms, the channel's length limit, and CTA/product/audience mentions. "
            "Without brief_path only length and claims are checked, and every figure or claim phrase is reported "
            "as unsupported because nothing grounds it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The copy (body) to check"},
                "channel": _CHANNEL,
                "subject": {"type": "string", "description": "Optional subject or title, checked with the body"},
                "brief_path": {"type": "string", "description": "Optional brief JSON file to ground claims against"},
            },
            "required": ["text", "channel"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_drafts",
        "description": (
            "WRITES FILES: create channel drafts from a brief with PlumbStudio's built-in templates (no AI provider "
            "is ever called) and add them to the review queue. Writes only inside the given workspace folder "
            "(workspace.json and .plumbstudio/briefs.json). The folder must already exist. Give brief_path, or "
            "product, benefit, cta and audience. Drafts start as awaiting_review; a person approves them in "
            "PlumbStudio."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": _WORKSPACE,
                "brief_path": {"type": "string", "description": "A brief JSON file (instead of the fields below)"},
                "product": _STR,
                "benefit": _STR,
                "cta": {"type": "string", "description": "Call to action, e.g. 'Book a demo.'"},
                "audience": _STR,
                "product_facts": {"type": "array", "items": _STR, "description": "Facts the copy may state"},
                "audience_notes": _STR,
                "brand_path": {"type": "string", "description": "Optional brand guidelines JSON (banned terms, limits)"},
                "channels": {"type": "array", "items": _CHANNEL, "description": "Default: Email and Social"},
            },
            "required": ["workspace"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_queue",
        "description": "List the drafts in a PlumbStudio workspace with their id, channel, status and text. Read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": _WORKSPACE,
                "status": {"type": "string", "description": "e.g. awaiting_review, changes_requested, approved"},
                "channel": _CHANNEL,
            },
            "required": ["workspace"],
            "additionalProperties": False,
        },
    },
    {
        "name": "show_draft",
        "description": "Show one draft: every revision's text, its check results, status and review notes. Read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {"workspace": _WORKSPACE, "draft_id": _STR},
            "required": ["workspace", "draft_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_reference",
        "description": (
            "Read PlumbStudio reference material as text: the same content as the plumbstudio:// resources, "
            "for clients that only support tools. Topics: guide (step-by-step tours), checks (what each check "
            "does), workflow (how an agent should use PlumbStudio), brief-schema and brand-schema (JSON Schema), "
            "example-brief (a complete brief). Read-only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"topic": {"type": "string", "enum": None}},
            "required": ["topic"],
            "additionalProperties": False,
        },
    },
]
_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in TOOLS}

INSTRUCTIONS = (
    "PlumbStudio turns a product brief into Email, Social, LinkedIn and Blog drafts and checks every revision "
    "against the brief: claims and figures not in the brief, banned terms, length, CTA and product mentions. "
    "Briefs are JSON (read plumbstudio://schema/brief, or get_reference with topic brief-schema; an example "
    "is plumbstudio://examples/brief). Typical flow: check_copy on any copy you write; generate_drafts into a "
    "workspace folder the user names; list_queue and show_draft to read the results. Nothing here approves, "
    "schedules, exports, publishes or calls an AI provider: a person does that in PlumbStudio."
)

_REFERENCE_DIR = Path(__file__).with_name("reference")
# uri -> (topic for get_reference, title, mimeType, loader)
RESOURCES: Dict[str, Any] = {
    "plumbstudio://docs/guide": ("guide", "Guided tours of PlumbStudio's screens", "text/markdown",
                                  lambda: guide.render()),
    "plumbstudio://docs/checks": ("checks", "What each PlumbStudio check does", "text/markdown",
                                   lambda: (_REFERENCE_DIR / "checks.md").read_text(encoding="utf-8")),
    "plumbstudio://docs/workflow": ("workflow", "Using PlumbStudio from an agent", "text/markdown",
                                     lambda: skill_source().read_text(encoding="utf-8")),
    "plumbstudio://schema/brief": ("brief-schema", "Brief JSON Schema", "application/schema+json",
                                    lambda: (_REFERENCE_DIR / "brief.schema.json").read_text(encoding="utf-8")),
    "plumbstudio://schema/brand": ("brand-schema", "Brand guidelines JSON Schema", "application/schema+json",
                                    lambda: (_REFERENCE_DIR / "brand.schema.json").read_text(encoding="utf-8")),
    "plumbstudio://examples/brief": ("example-brief", "Example brief (the demo's)", "application/json",
                                      lambda: Path(__file__).with_name("demo_brief.json").read_text(encoding="utf-8")),
}
_TOPICS = {topic: uri for uri, (topic, *_rest) in RESOURCES.items()}
_SCHEMAS["get_reference"]["properties"]["topic"]["enum"] = list(_TOPICS)

PROMPTS: List[Dict[str, Any]] = [
    {
        "name": "draft_campaign",
        "title": "Draft a campaign from a brief",
        "description": "Generate template drafts from a brief into a workspace and summarise what needs a reviewer.",
        "arguments": [
            {"name": "brief_path", "description": "A brief JSON file", "required": True},
            {"name": "workspace", "description": "An existing folder for the workspace", "required": True},
        ],
    },
    {
        "name": "review_copy",
        "title": "Check copy against a brief",
        "description": "Run PlumbStudio's checks on a piece of copy and suggest fixes that stay within the brief.",
        "arguments": [
            {"name": "text", "description": "The copy to check", "required": True},
            {"name": "channel", "description": "Email, Social, LinkedIn or Blog", "required": True},
            {"name": "brief_path", "description": "Optional brief JSON file to ground claims", "required": False},
        ],
    },
    {
        "name": "write_brief",
        "title": "Write a brief",
        "description": "Turn a product description into a valid PlumbStudio brief JSON file.",
        "arguments": [{"name": "description", "description": "What the product is and who it is for",
                       "required": True}],
    },
]


def prompt_text(name: str, args: Dict[str, str]) -> str:
    """The user message a prompt expands to. Raises ValueError for an unknown prompt or a missing argument."""
    spec = next((p for p in PROMPTS if p["name"] == name), None)
    if spec is None:
        raise ValueError(f"Unknown prompt: {name!r}")
    for argument in spec["arguments"]:
        if argument["required"] and not str(args.get(argument["name"]) or "").strip():
            raise ValueError(f"Prompt {name} needs the argument {argument['name']!r}")
    if name == "draft_campaign":
        return (f"Use PlumbStudio's generate_drafts tool with brief_path {args['brief_path']!r} and workspace "
                f"{args['workspace']!r} for all four channels (Email, Social, LinkedIn, Blog). Then call "
                "list_queue, and show_draft for every draft with a failed check. Summarise each draft's channel, "
                "id and any failed checks with the reason given, and say what a reviewer should fix. Do not "
                "claim anything was approved, scheduled or published: a person does that in PlumbStudio.")
    if name == "review_copy":
        brief = f" and brief_path {args['brief_path']!r}" if args.get("brief_path") else " (no brief: say that " \
            "nothing grounds its figures or claims)"
        return (f"Call PlumbStudio's check_copy tool on this {args['channel']} copy{brief}. For each failed "
                "check, explain it and propose a corrected version that only states facts from the brief "
                "(read plumbstudio://docs/checks or get_reference topic checks if a rule is unclear). Then run "
                f"check_copy again on your version.\n\nCopy:\n{args['text']}")
    return ("Write a PlumbStudio brief as JSON for the product described below. Follow the schema in "
            "plumbstudio://schema/brief (or get_reference topic brief-schema) and the example in "
            "plumbstudio://examples/brief. product, benefit, cta and audience are required. Put every fact the "
            "copy may state, with its figures, in product_facts; do not invent facts the description does not "
            f"give. Show the JSON and ask where to save it.\n\nDescription:\n{args['description']}")


def check(value: Any, schema: Dict[str, Any], where: str = "arguments") -> Optional[str]:
    """Why ``value`` does not fit ``schema`` (the subset the tools above use), or None."""
    kinds = {"object": dict, "array": list, "string": str}
    if not isinstance(value, kinds[schema["type"]]):
        return f"{where} must be of type {schema['type']}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{where} must be one of {', '.join(schema['enum'])}"
    if isinstance(value, dict):
        for key in schema["required"]:
            if key not in value:
                return f"{where} is missing required {key!r}"
        for key, item in value.items():
            if key not in schema["properties"]:
                return f"{where} has unknown {key!r}"
            problem = check(item, schema["properties"][key], f"{where}.{key}")
            if problem:
                return problem
    if isinstance(value, list):
        for index, item in enumerate(value):
            problem = check(item, schema["items"], f"{where}[{index}]")
            if problem:
                return problem
    return None


def _existing_file(path: str, what: str) -> Path:
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise ValueError(f"{what} not found: {resolved}")
    return resolved


def _workspace_file(path: str, must_exist: bool) -> Path:
    """A folder means its workspace.json (as in the app); the folder itself must exist."""
    resolved = Path(path).expanduser().resolve()
    target = resolved if resolved.suffix.lower() == ".json" and not resolved.is_dir() else resolved / "workspace.json"
    if not target.parent.is_dir():
        raise ValueError(f"workspace folder not found: {target.parent}")
    if must_exist and not target.is_file():
        raise ValueError(f"no PlumbStudio workspace at {target} (create one with generate_drafts)")
    return target


def _check_copy(args: Dict[str, Any]) -> str:
    if "brief_path" in args:
        brief = load_brief(_existing_file(args["brief_path"], "brief file"))
        note = ""
    else:
        brief = Brief()
        note = "No brief given: only length and claims were checked, and nothing grounds a figure or claim.\n"
    checks = run_guideline_checks(brief, args["channel"], args["text"], args.get("subject"))
    if "brief_path" not in args:
        checks = [c for c in checks if c.rule in ("max_length", "unsupported_claims")]
    failed = [c.rule for c in checks if not c.passed]
    lines = [f"[{'PASS' if c.passed else 'FAIL'}] {c.rule}: {c.detail}" for c in checks]
    verdict = f"{len(failed)} check(s) failed: {', '.join(failed)}" if failed else "All checks passed"
    return note + "\n".join(lines) + f"\n{verdict}. Nothing was written."


def _generate(args: Dict[str, Any]) -> str:
    workspace = _workspace_file(args["workspace"], must_exist=False)
    fields = {k: args[k] for k in ("product", "benefit", "cta", "audience", "product_facts", "audience_notes")
              if k in args}
    if "brief_path" in args and fields:
        raise ValueError("give brief_path or the brief fields, not both")
    brief = load_brief(_existing_file(args["brief_path"], "brief file") if "brief_path" in args else fields)
    if "brand_path" in args:
        brief.brand = load_brand_guidelines(_existing_file(args["brand_path"], "brand file"))
    drafts = generate_drafts(brief, args.get("channels") or None)  # templates only: use_ai stays False
    queue, _ = open_workspace(str(workspace))
    store_for_workspace(workspace).save_brief(brief)  # later revisions are checked against the same brief
    queue.enqueue(drafts)
    lines = [f"Wrote {len(drafts)} draft(s) to {workspace} (templates, no AI). They await human review:"]
    for draft in drafts:
        failed = [c.rule for c in draft.latest_revision.checks if not c.passed]
        lines.append(f"- {draft.draft_id} {draft.channel}" + (f" (failed: {', '.join(failed)})" if failed else ""))
    lines.append("A person reviews and approves them in PlumbStudio (app, or: plumbstudio --workspace "
                 f"\"{workspace}\" approve <draft_id> --reviewer <name>).")
    return "\n".join(lines)


def _cli_output(command: str, workspace: Path, **options: Any) -> str:
    """Run a read-only CLI command on the workspace and return what it printed."""
    from . import cli

    queue, _ = open_workspace(str(workspace))
    buffer = io.StringIO()
    with redirect_stdout(buffer):  # safe: the server answers one message at a time
        getattr(cli, command)(argparse.Namespace(**options), queue)
    return buffer.getvalue().rstrip()


def _list_queue(args: Dict[str, Any]) -> str:
    workspace = _workspace_file(args["workspace"], must_exist=True)
    return _cli_output("cmd_queue", workspace, status=args.get("status"), channel=args.get("channel"))


def _show_draft(args: Dict[str, Any]) -> str:
    workspace = _workspace_file(args["workspace"], must_exist=True)
    return _cli_output("cmd_inspect", workspace, draft_id=args["draft_id"])


def _get_reference(args: Dict[str, Any]) -> str:
    return RESOURCES[_TOPICS[args["topic"]]][3]()


_HANDLERS = {"check_copy": _check_copy, "generate_drafts": _generate, "list_queue": _list_queue,
             "show_draft": _show_draft, "get_reference": _get_reference}


def call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Run one tool; any failure becomes an isError result, never an exception."""
    problem = check(arguments, _SCHEMAS[name])
    if problem:
        return _result(f"Rejected, nothing was done: {problem}", True)
    try:
        return _result(_HANDLERS[name](arguments), False)
    except (ValueError, OSError) as exc:  # bad input, a missing or damaged file, a stale workspace
        return _result(f"{name} failed: {exc}", True)
    except Exception as exc:  # a bug must not end the agent's session
        print(f"{APP}: internal error in {name}: {exc!r}", file=sys.stderr)
        return _result(f"{name} failed: unexpected internal error ({type(exc).__name__})", True)


def handle(message: Any) -> Optional[Dict[str, Any]]:
    """Answer one JSON-RPC message; notifications and client responses get no answer."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and "method" not in message and ("result" in message or "error" in message):
            return None
        return _error(None, -32600, "Invalid request")
    if "id" not in message:
        return None  # notifications/initialized, notifications/cancelled, ...
    ident, method, params = message["id"], message["method"], message.get("params") or {}
    if not isinstance(params, dict):
        return _error(ident, -32602, "params must be an object")
    if method == "initialize":
        wanted = params.get("protocolVersion")
        return _ok(ident, {"protocolVersion": wanted if wanted in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                           "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                           "serverInfo": {"name": APP, "title": "PlumbStudio", "version": __version__},
                           "instructions": INSTRUCTIONS})
    if method == "ping":
        return _ok(ident, {})
    if method == "tools/list":
        return _ok(ident, {"tools": TOOLS})
    if method == "resources/list":
        return _ok(ident, {"resources": [{"uri": uri, "name": topic, "title": title, "mimeType": mime}
                                         for uri, (topic, title, mime, _load) in RESOURCES.items()]})
    if method == "resources/templates/list":
        return _ok(ident, {"resourceTemplates": []})
    if method == "resources/read":
        uri = params.get("uri")
        if uri not in RESOURCES:
            return _error(ident, -32002, f"Resource not found: {uri!r}")
        return _ok(ident, {"contents": [{"uri": uri, "mimeType": RESOURCES[uri][2], "text": RESOURCES[uri][3]()}]})
    if method == "prompts/list":
        return _ok(ident, {"prompts": PROMPTS})
    if method == "prompts/get":
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(ident, -32602, "arguments must be an object")
        try:
            text = prompt_text(str(params.get("name")), {k: str(v) for k, v in arguments.items()})
        except ValueError as exc:
            return _error(ident, -32602, str(exc))
        spec = next(p for p in PROMPTS if p["name"] == params.get("name"))
        return _ok(ident, {"description": spec["description"],
                           "messages": [{"role": "user", "content": {"type": "text", "text": text}}]})
    if method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if name not in _HANDLERS:
            return _error(ident, -32602, f"Unknown tool: {name!r}")
        return _ok(ident, call_tool(name, arguments))
    return _error(ident, -32601, f"Method not found: {method}")


def serve(stdin: BinaryIO, stdout: BinaryIO) -> None:
    """Newline-delimited JSON-RPC until stdin closes. Only JSON-RPC goes to stdout."""
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            answer: Optional[Dict[str, Any]] = _error(None, -32700, "Parse error")
        else:
            answer = handle(message)
        if answer is not None:
            stdout.write(json.dumps(answer).encode("ascii") + b"\n")
            stdout.flush()


def _result(text: str, is_error: bool) -> Dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _ok(ident: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def _error(ident: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


# ---- mcp setup ---------------------------------------------------------------------------------------------

WRITTEN_CLIENTS = ("claude-desktop", "cursor", "gemini")
CLIENTS = ("claude-desktop", "cursor", "claude-code", "vscode", "codex", "gemini", "opencode")
_NAMES = {"claude-desktop": "Claude Desktop", "cursor": "Cursor", "claude-code": "Claude Code", "vscode": "VS Code",
          "codex": "Codex", "gemini": "Gemini CLI", "opencode": "OpenCode"}


def _args() -> List[str]:
    # The standalone exe runs `PlumbStudio.exe mcp`; an install runs `python -m plumbstudio mcp`.
    return ["mcp"] if getattr(sys, "frozen", False) else ["-m", MODULE, "mcp"]


def server_entry() -> Dict[str, Any]:
    # Absolute path: clients start servers without the shell's PATH.
    return {"command": sys.executable, "args": _args()}


def config_path(client: str) -> Path:
    home = Path.home()
    if client == "cursor":
        return home / ".cursor" / "mcp.json"
    if client == "gemini":
        return home / ".gemini" / "settings.json"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return home / ".config" / "Claude" / "claude_desktop_config.json"


def _command_line(prefix: str) -> str:
    python = f'"{sys.executable}"' if " " in sys.executable else sys.executable
    return f"{prefix} {APP} -- {python} {' '.join(_args())}"


def _printed(client: str) -> str:
    if client == "claude-code":
        return _command_line("claude mcp add --scope user")
    if client == "codex":
        return _command_line("codex mcp add")
    if client == "opencode":
        return _command_line("opencode mcp add")
    if client == "vscode":
        return json.dumps({"servers": {APP: {"type": "stdio", **server_entry()}}}, indent=2)
    return json.dumps({"mcpServers": {APP: server_entry()}}, indent=2)


def write_config(path: Path) -> str:
    """Merge our server into ``mcpServers`` of ``path``; keep everything else, back up first, write atomically."""
    data: Dict[str, Any] = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError(f"{path} is not valid JSON ({exc}); fix or move it, then run this again") from exc
        if not isinstance(data, dict) or not isinstance(data.setdefault("mcpServers", {}), dict):
            raise ValueError(f"{path} has no 'mcpServers' object; fix it, then run this again")
        if data["mcpServers"].get(APP) == server_entry():
            return f"{path} already has the {APP} server; nothing changed"
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    data.setdefault("mcpServers", {})[APP] = server_entry()
    write_json_atomic(path, data)
    return f"Wrote the {APP} server to {path}"


def setup(client: Optional[str], print_only: bool) -> int:
    if client is None:
        print(f"Connect {APP} to an MCP client with: {APP} mcp setup --client <client> [--print]\n")
        for name in CLIENTS:
            action = (f"writes {config_path(name)}" if name in WRITTEN_CLIENTS
                      else "prints the .vscode/mcp.json snippet" if name == "vscode" else "prints the command to run")
            print(f"  {name:<16}{_NAMES[name]}: {action}")
        print("\nNothing was changed.")
        return 0
    if client not in WRITTEN_CLIENTS or print_only:
        if client == "vscode":
            print("Add this to .vscode/mcp.json in your project (or your user mcp.json):")
        elif client in WRITTEN_CLIENTS:
            print(f"Merge this into {config_path(client)}:")
        else:
            print(f"Run this once (it registers {APP} with {_NAMES[client]}):")
        print(_printed(client))
        return 0
    print(write_config(config_path(client)))
    print(f"Restart {_NAMES[client]} to load it.")
    return 0


# ---- skill ---------------------------------------------------------------------------------------------------

def skill_source() -> Path:
    return Path(__file__).with_name("skill") / "SKILL.md"


def skill_install() -> str:
    target = Path.home() / ".claude" / "skills" / APP / "SKILL.md"
    text = skill_source().read_text(encoding="utf-8")
    if target.is_file():
        if target.read_text(encoding="utf-8") == text:
            return f"{target} is already up to date"
        shutil.copy2(target, target.with_name("SKILL.md.bak"))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name("SKILL.md.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(target)
    return f"Installed the {APP} skill to {target}. Claude Code loads it in new sessions."

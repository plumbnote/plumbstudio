"""`plumbstudio mcp`, `mcp setup` and `skill`: a real stdio round-trip, client setup, the packaged skill."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from plumbstudio import mcp

REPO = Path(__file__).resolve().parent.parent
BRIEF = REPO / "demo" / "fixture.json"


def _rpc(ident, method, params=None):
    message = {"jsonrpc": "2.0", "id": ident, "method": method}
    if params is not None:
        message["params"] = params
    return json.dumps(message)


def _call(ident, name, arguments):
    return _rpc(ident, "tools/call", {"name": name, "arguments": arguments})


class TestServerRoundTrip(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def serve(self, lines):
        result = subprocess.run(
            [sys.executable, "-m", "plumbstudio", "mcp"], input="\n".join(lines) + "\n",
            capture_output=True, text=True, timeout=60, cwd=str(self.tmp),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return {answer.get("id"): answer for answer in map(json.loads, result.stdout.splitlines())}

    def test_round_trip(self):
        ws = self.tmp / "ws"
        ws.mkdir()
        answers = self.serve([
            _rpc(1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            _rpc(2, "tools/list"),
            _call(3, "generate_drafts", {"workspace": str(ws), "brief_path": str(BRIEF), "channels": ["Email"]}),
            _call(4, "list_queue", {"workspace": str(ws)}),
            _call(5, "show_draft", {"workspace": str(ws), "draft_id": "nope"}),
            _call(6, "check_copy", {"text": "Hi", "channel": "Email", "extra": 1}),
            "{not json",
            _rpc(7, "resources/list"),
            _rpc(8, "ping"),
        ])
        init = answers[1]["result"]
        self.assertEqual(init["protocolVersion"], "2024-11-05")
        self.assertEqual(init["capabilities"], {"tools": {}, "resources": {}, "prompts": {}})
        self.assertEqual(init["serverInfo"]["name"], "plumbstudio")

        tools = answers[2]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["check_copy", "generate_drafts", "list_queue", "show_draft", "get_reference"])
        for tool in tools:
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
            self.assertTrue(tool["inputSchema"]["required"])
        names = " ".join(t["name"] for t in tools)
        for forbidden in ("approve", "schedule", "post", "export"):
            self.assertNotIn(forbidden, names)

        generated = answers[3]["result"]
        self.assertFalse(generated["isError"], generated)
        self.assertIn("no AI", generated["content"][0]["text"])
        saved = json.loads((ws / "workspace.json").read_text(encoding="utf-8"))
        (draft_id, draft), = saved["drafts"].items()
        self.assertEqual((draft["channel"], draft["status"]), ("Email", "awaiting_review"))
        self.assertTrue((ws / ".plumbstudio" / "briefs.json").is_file())

        listed = answers[4]["result"]
        self.assertFalse(listed["isError"])
        self.assertIn(f"[awaiting_review] Email ({draft_id})", listed["content"][0]["text"])

        self.assertTrue(answers[5]["result"]["isError"])
        self.assertIn("not found", answers[5]["result"]["content"][0]["text"])
        self.assertTrue(answers[6]["result"]["isError"])
        self.assertIn("unknown 'extra'", answers[6]["result"]["content"][0]["text"])
        self.assertEqual(answers[None]["error"]["code"], -32700)
        self.assertEqual(len(answers[7]["result"]["resources"]), len(mcp.RESOURCES))
        self.assertEqual(answers[8]["result"], {})

    def test_unknown_protocol_version_gets_the_default(self):
        answers = self.serve([_rpc(1, "initialize", {"protocolVersion": "1999-01-01"})])
        self.assertEqual(answers[1]["result"]["protocolVersion"], "2025-06-18")


class TestResourcesAndPrompts(unittest.TestCase):
    """Resources, prompts, instructions and get_reference, over real stdio."""

    setUp, serve = TestServerRoundTrip.setUp, TestServerRoundTrip.serve

    def test_resources_prompts_and_reference_over_stdio(self):
        uris = list(mcp.RESOURCES)
        lines = [_rpc(1, "initialize", {"protocolVersion": "2025-06-18"}), _rpc(2, "resources/list"),
                 _rpc(3, "prompts/list"), _rpc(4, "resources/read", {"uri": "plumbstudio://nope"}),
                 _rpc(5, "prompts/get", {"name": "draft_campaign", "arguments": {"brief_path": "b.json"}}),
                 _rpc(6, "prompts/get", {"name": "write_brief", "arguments": {"description": "A pocket notebook"}}),
                 _call(7, "get_reference", {"topic": "nope"})]
        lines += [_rpc(100 + i, "resources/read", {"uri": uri}) for i, uri in enumerate(uris)]
        lines += [_call(200 + i, "get_reference", {"topic": mcp.RESOURCES[uri][0]}) for i, uri in enumerate(uris)]
        answers = self.serve(lines)
        self.assertIn("check_copy", answers[1]["result"]["instructions"])
        self.assertEqual([r["uri"] for r in answers[2]["result"]["resources"]], uris)
        self.assertEqual([p["name"] for p in answers[3]["result"]["prompts"]],
                         ["draft_campaign", "review_copy", "write_brief"])
        self.assertEqual(answers[4]["error"]["code"], -32002)
        self.assertIn("'workspace'", answers[5]["error"]["message"])
        message = answers[6]["result"]["messages"][0]
        self.assertEqual(message["role"], "user")
        self.assertIn("A pocket notebook", message["content"]["text"])
        self.assertTrue(answers[7]["result"]["isError"])
        for i, uri in enumerate(uris):
            (content,) = answers[100 + i]["result"]["contents"]
            self.assertEqual(content["uri"], uri)
            self.assertTrue(content["text"].strip())
            if content["mimeType"].endswith("json"):
                json.loads(content["text"])
            reference = answers[200 + i]["result"]
            self.assertFalse(reference["isError"])
            self.assertEqual(reference["content"][0]["text"], content["text"])

    def test_brief_schema_matches_the_importer(self):
        from plumbstudio.importer import _BRAND_TYPES, _BRIEF_TYPES, REQUIRED_BRIEF_FIELDS

        brief = json.loads(mcp.RESOURCES["plumbstudio://schema/brief"][3]())
        brand = json.loads(mcp.RESOURCES["plumbstudio://schema/brand"][3]())
        self.assertEqual(set(brief["properties"]), set(_BRIEF_TYPES))
        self.assertEqual(brief["required"], REQUIRED_BRIEF_FIELDS)
        self.assertEqual(set(brand["properties"]), set(_BRAND_TYPES))

    def test_prompts_need_their_required_arguments(self):
        for prompt in mcp.PROMPTS:
            args = {a["name"]: "x" for a in prompt["arguments"]}
            self.assertTrue(mcp.prompt_text(prompt["name"], args))
            for argument in prompt["arguments"]:
                if argument["required"]:
                    with self.assertRaises(ValueError):
                        mcp.prompt_text(prompt["name"], {**args, argument["name"]: ""})


class TestTools(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def text(self, name, arguments, is_error=False):
        result = mcp.call_tool(name, arguments)
        self.assertEqual(result["isError"], is_error, result)
        return result["content"][0]["text"]

    def test_check_copy_with_a_brief_grounds_claims(self):
        brief = self.tmp / "brief.json"
        brief.write_text(json.dumps({**json.loads(BRIEF.read_text(encoding="utf-8")),
                                     "product_facts": ["Used by 40 crews"],
                                     "brand": {"banned_terms": ["cheap"]}}), encoding="utf-8")
        ok = self.text("check_copy", {"text": "Field teams: Field Notes Kit is used by 40 crews. Preview the field guide.",
                                      "channel": "Social", "brief_path": str(brief)})
        self.assertIn("[PASS] unsupported_claims", ok)
        self.assertIn("All checks passed", ok)
        bad = self.text("check_copy", {"text": "A cheap, award-winning kit. " + "x" * 300,
                                       "channel": "Social", "brief_path": str(brief)})
        for rule in ("banned_terms", "max_length", "unsupported_claims", "required_cta", "required_product"):
            self.assertIn(f"[FAIL] {rule}", bad)

    def test_check_copy_missing_brief_is_an_error(self):
        self.assertIn("not found", self.text("check_copy", {"text": "x", "channel": "Email",
                                                            "brief_path": str(self.tmp / "no.json")}, True))

    def test_generate_needs_an_existing_folder_and_a_whole_brief(self):
        self.assertIn("folder not found", self.text("generate_drafts", {"workspace": str(self.tmp / "missing"),
                                                                        "brief_path": str(BRIEF)}, True))
        self.assertIn("Missing required brief fields", self.text(
            "generate_drafts", {"workspace": str(self.tmp), "product": "Kit"}, True))
        self.assertFalse((self.tmp / "workspace.json").exists())

    def test_generate_never_uses_ai(self):
        from unittest import mock

        with mock.patch("plumbstudio.providers.generate_channel_copy_ai", side_effect=AssertionError("AI called")):
            self.text("generate_drafts", {"workspace": str(self.tmp), "product": "Kit", "benefit": "Neat.",
                                          "cta": "Buy.", "audience": "Teams"})

    def test_reads_need_an_existing_workspace(self):
        self.assertIn("no PlumbStudio workspace", self.text("list_queue", {"workspace": str(self.tmp)}, True))


class TestSetup(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home),
                    "APPDATA": str(self.home / "AppData" / "Roaming")}

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "plumbstudio", *args], capture_output=True, text=True,
                              env=self.env, timeout=60)

    def config(self, client):
        if client == "cursor":
            return self.home / ".cursor" / "mcp.json"
        if client == "gemini":
            return self.home / ".gemini" / "settings.json"
        if sys.platform == "win32":
            return self.home / "AppData" / "Roaming" / "Claude" / "claude_desktop_config.json"
        if sys.platform == "darwin":
            return self.home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
        return self.home / ".config" / "Claude" / "claude_desktop_config.json"

    def test_fresh_file_then_idempotent(self):
        for client in mcp.WRITTEN_CLIENTS:
            result = self.run_cli("mcp", "setup", "--client", client)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Restart", result.stdout)
            path = self.config(client)
            first = path.read_text(encoding="utf-8")
            entry = json.loads(first)["mcpServers"]["plumbstudio"]
            self.assertEqual(entry, {"command": sys.executable, "args": ["-m", "plumbstudio", "mcp"]})
            self.assertEqual(self.run_cli("mcp", "setup", "--client", client).returncode, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), first)

    def test_merge_keeps_other_servers_and_backs_up(self):
        path = self.config("cursor")
        path.parent.mkdir(parents=True)
        original = json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}})
        path.write_text(original, encoding="utf-8")
        self.assertEqual(self.run_cli("mcp", "setup", "--client", "cursor").returncode, 0)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["theme"], "dark")
        self.assertEqual(set(data["mcpServers"]), {"other", "plumbstudio"})
        self.assertEqual(path.with_name("mcp.json.bak").read_text(encoding="utf-8"), original)

    def test_invalid_json_is_refused_with_exit_2(self):
        for content in ("{broken", '{"mcpServers": []}'):
            path = self.config("gemini")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            result = self.run_cli("mcp", "setup", "--client", "gemini")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("plumbstudio: error:", result.stderr)
            self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_printed_clients_and_print_flag_write_nothing(self):
        expected = {"claude-code": "claude mcp add --scope user plumbstudio -- ", "codex": "codex mcp add plumbstudio -- ",
                    "opencode": "opencode mcp add plumbstudio -- ", "vscode": '"type": "stdio"',
                    "cursor": '"mcpServers"'}
        for client, text in expected.items():
            args = ["mcp", "setup", "--client", client] + (["--print"] if client == "cursor" else [])
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(text, result.stdout)
        listing = self.run_cli("mcp", "setup")
        for client in mcp.CLIENTS:
            self.assertIn(client, listing.stdout)
        self.assertEqual([p for p in self.home.rglob("*") if p.is_file()], [])

    def test_skill_install_and_path(self):
        path = self.run_cli("skill", "path")
        self.assertEqual(Path(path.stdout.strip()), mcp.skill_source())
        self.assertEqual(self.run_cli("skill", "install").returncode, 0)
        target = self.home / ".claude" / "skills" / "plumbstudio" / "SKILL.md"
        self.assertEqual(target.read_text(encoding="utf-8"), mcp.skill_source().read_text(encoding="utf-8"))
        target.write_text("old", encoding="utf-8")
        self.assertEqual(self.run_cli("skill", "install").returncode, 0)
        self.assertEqual(target.with_name("SKILL.md.bak").read_text(encoding="utf-8"), "old")


class TestStandaloneExe(unittest.TestCase):
    """The PyInstaller exe starts at plumbstudio.ui.app; `PlumbStudio.exe mcp` and `skill path` must work there."""

    def test_frozen_entry_runs_the_exe_itself(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(mcp.server_entry(), {"command": sys.executable, "args": ["mcp"]})
            self.assertTrue(mcp._printed("codex").endswith(" mcp"))
            self.assertNotIn("-m plumbstudio", mcp._printed("codex"))

    def test_gui_entry_hands_mcp_and_skill_to_the_cli(self):
        try:
            from plumbstudio.ui import app
        except ImportError:
            self.skipTest("PySide6 not installed")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(app.main(["skill", "path"]), 0)
        self.assertEqual(Path(out.getvalue().strip()), mcp.skill_source())
        stdin = io.TextIOWrapper(io.BytesIO((_rpc(1, "ping") + "\n").encode()))
        stdout = io.TextIOWrapper(io.BytesIO())
        with mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(stdout):
            self.assertEqual(app.main(["mcp"]), 0)
        stdout.flush()
        self.assertEqual(json.loads(stdout.buffer.getvalue())["result"], {})


class TestSkillFile(unittest.TestCase):
    def test_frontmatter_and_length(self):
        text = mcp.skill_source().read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front, body = text[4:].split("\n---\n", 1)
        fields = dict(line.split(": ", 1) for line in front.splitlines())
        self.assertEqual(set(fields), {"name", "description"})
        self.assertEqual(fields["name"], "plumbstudio")
        self.assertGreater(len(fields["description"]), 40)
        self.assertLessEqual(len(body.strip().splitlines()), 80)
        for tool in mcp.TOOLS:
            self.assertIn(f"`{tool['name']}`", body)

    def test_packaged_as_package_data(self):
        pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"skill/SKILL.md"', pyproject)


if __name__ == "__main__":
    unittest.main()

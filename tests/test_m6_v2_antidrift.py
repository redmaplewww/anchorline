"""V2.0 Batch 1 anti-drift contract tests (TC-01..TC-09), fully isolated from host state."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline.audit import _extract_python_ast_info, audit_project_changes  # noqa: E402
from anchorline.corner_hud_parity import boundary_hits, forbidden_dependency_hits  # noqa: E402
from anchorline.corner_hud_shields import build_gate_shield, build_ref_shield, build_usage_shield  # noqa: E402
from anchorline.corner_hud_tracks import (  # noqa: E402
    read_session_tracks,
    record_session_focus,
    write_json_atomic,
    session_tracks_path,
)
from anchorline.extractor import extract_source_content  # noqa: E402
from anchorline.schema import validate_baseline_state  # noqa: E402
from anchorline.store import (  # noqa: E402
    BaselineError,
    BaselineLockError,
    compute_target_code_sha256,
    decide_pending_amendment,
    init_project_baseline,
    load_baseline,
    lock_supreme_baseline,
    propose_baseline_amendment,
    record_verification_evidence,
    set_current_focus,
    upsert_batch,
    upsert_entity,
)
from anchorline.zcode_hooks_install import (  # noqa: E402
    HOOK_SCRIPT_NAME,
    install as install_zcode_hooks,
    zcode_doctor,
)

ENV_KEYS = (
    "ANCHORLINE_DATA_DIR",
    "ANCHORLINE_ZCODE_CLI_DIR",
    "ANCHORLINE_ZCODE_V2_DIR",
    "ANCHORLINE_ZCODE_LEVELDB_DIR",
    "ANCHORLINE_ZCODE_DB",
    "ANCHORLINE_ZCODE_PLUGIN_DIR",
    "ANCHORLINE_DISABLE_HUD",
    "ANCHORLINE_NO_BROWSER",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN",
    "ANTIGRAVITY_CONVERSATION_ID",
    "ZCODE_PROJECT_DIR",
)


class AntiDriftBase(unittest.TestCase):
    """Every test owns a temp workspace plus redirected plugin/ZCode data dirs."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self._prev_env = {key: os.environ.get(key) for key in ENV_KEYS}
        self.data_dir = self.tmp_path / "plugin_data"
        self.cli_dir = self.tmp_path / "zcode_cli"
        self.plugin_dir = self.tmp_path / "plugin"
        self.db_path = self.tmp_path / "zcode.sqlite"
        os.environ.update(
            {
                "ANCHORLINE_DATA_DIR": str(self.data_dir),
                "ANCHORLINE_ZCODE_CLI_DIR": str(self.cli_dir),
                "ANCHORLINE_ZCODE_V2_DIR": str(self.tmp_path / "zcode_v2"),
                "ANCHORLINE_ZCODE_LEVELDB_DIR": str(self.tmp_path / "zcode_ldb"),
                "ANCHORLINE_ZCODE_DB": str(self.db_path),
                "ANCHORLINE_ZCODE_PLUGIN_DIR": str(self.plugin_dir),
                "ANCHORLINE_DISABLE_HUD": "1",
                "ANCHORLINE_NO_BROWSER": "1",
            }
        )
        for key in ("ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_CONVERSATION_ID", "ZCODE_PROJECT_DIR"):
            os.environ.pop(key, None)

    def tearDown(self) -> None:
        for key, value in self._prev_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    # -- fixture builders -------------------------------------------------
    def make_repo(self, name: str = "Proj") -> Path:
        root = self.tmp_path / name
        (root / "src").mkdir(parents=True)
        (root / "pkg").mkdir(parents=True)
        (root / "prompts").mkdir(parents=True)
        (root / "tests").mkdir(parents=True)
        (root / "src" / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
        (root / "src" / "b.py").write_text("def b():\n    return 2\n", encoding="utf-8")
        (root / "src" / "wf.py").write_text("def run_flow():\n    return 'flow'\n", encoding="utf-8")
        (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (root / "pkg" / "mod.py").write_text("def mod():\n    return 3\n", encoding="utf-8")
        (root / "pkg" / "cli.py").write_text("def cli():\n    return 4\n", encoding="utf-8")
        (root / "prompts" / "p.txt").write_text("MUST_KEEP: alpha\n", encoding="utf-8")
        (root / "tests" / "test_a.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        return root

    def seed_baseline(self, root: Path, *, with_two_fns: bool = False) -> None:
        init_project_baseline(root, "AntiDriftDemo")
        payload: dict[str, Any] = {
            "product_nodes": [
                {
                    "id": "PRD-001",
                    "title": "Focus Product",
                    "usage_logic": [
                        {
                            "step": 1,
                            "user_action": "edit focused module",
                            "system_response": "contract enforced",
                            "exit_state": "done",
                        }
                    ],
                    "public_entrypoints": ["mcp:my_tool"],
                    "non_goals": ["no silent contract change"],
                    "invariants": ["prd-invariant-alpha"],
                    "anti_regression_cases": [
                        {"scenario": "prd case", "forbidden_behavior": "prd forbidden"}
                    ],
                    "test_anchors": ["pytest tests/test_a.py"],
                    "locked": True,
                }
            ],
            "function_nodes": [
                {
                    "id": "FN-001",
                    "title": "Focus Function",
                    "inputs": ["request"],
                    "outputs": ["response"],
                    "state_transitions": ["idle -> done"],
                    "failure_recovery": ["rollback transaction"],
                    "product_ids": ["PRD-001"],
                    "code_ids": ["CD-001"],
                    "workflow_ids": ["WF-001"],
                    "prompt_ids": ["PRM-001"],
                    "invariants": ["fn-invariant-beta"],
                    "anti_regression_cases": [
                        {"scenario": "fn case", "forbidden_behavior": "fn forbidden"}
                    ],
                    "test_anchors": ["pytest tests/test_a.py::test_ok"],
                    "locked": True,
                }
            ],
            "code_nodes": [
                {
                    "id": "CD-001",
                    "title": "Focused Module",
                    "owned_paths": ["src/a.py"],
                    "test_paths": ["tests/test_a.py"],
                    "forbidden_dependencies": ["CD-002"],
                    "function_ids": ["FN-001"],
                    "status": "implemented",
                },
                {
                    "id": "CD-002",
                    "title": "Other Module",
                    "owned_paths": ["src/b.py"],
                    "test_paths": ["tests/test_a.py"],
                    "function_ids": [],
                    "status": "implemented",
                },
            ],
            "workflows": [
                {
                    "id": "WF-001",
                    "title": "Focused Workflow",
                    "trigger": "run_flow",
                    "steps": [
                        {
                            "seq": 1,
                            "id": "S1",
                            "actor": "system",
                            "action": "run flow",
                            "guard": "input present",
                            "on_fail": "abort",
                        }
                    ],
                    "invariants": ["wf-invariant-gamma"],
                    "anti_regression_cases": [
                        {"scenario": "wf case", "forbidden_behavior": "wf forbidden"}
                    ],
                    "source_anchor": {"path": "src/wf.py", "symbol": "run_flow"},
                    "canonical_source_excerpt": "def run_flow():\n    return 'flow'",
                    "locked": True,
                }
            ],
            "prompts": [
                {
                    "id": "PRM-001",
                    "title": "Focused Prompt",
                    "canonical_text": "MUST_KEEP: alpha",
                    "must_keep_invariants": ["alpha"],
                    "must_never_patterns": ["forbidden-beta"],
                    "output_contract": "return JSON with alpha",
                    "source_binding": {"path": "prompts/p.txt"},
                    "locked": True,
                }
            ],
        }
        if with_two_fns:
            payload["function_nodes"].append(
                {
                    "id": "FN-002",
                    "title": "Other Function",
                    "product_ids": ["PRD-001"],
                    "code_ids": ["CD-002"],
                    "invariants": ["fn-invariant-delta"],
                    "anti_regression_cases": [
                        {"scenario": "fn2 case", "forbidden_behavior": "fn2 forbidden"}
                    ],
                    "test_anchors": ["pytest tests/test_a.py"],
                    "locked": True,
                }
            )
        upsert_batch(root, payload)

    def set_focus_a(self, root: Path) -> None:
        set_current_focus(
            root,
            active_node_ids=["FN-001"],
            active_summary="work on focused module",
            editing_scope_paths=["src/a.py"],
            immediate_next=["run tests"],
        )

    def set_focus_b(self, root: Path) -> None:
        set_current_focus(
            root,
            active_node_ids=["FN-002"],
            active_summary="work on other module",
            editing_scope_paths=["src/b.py"],
            immediate_next=["run tests"],
        )

    # -- subprocess helpers ----------------------------------------------
    def run_zcode_hook(self, event: str, payload: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "hooks" / "anchorline_zcode_hook.py"), event],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            env=env,
            timeout=120,
        )

    def make_zcode_db(self, rows: list[tuple[str, str, str, str]]) -> None:
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                "create table session (id text primary key, parent_id text, title text, "
                "directory text, time_updated text, time_deleted text)"
            )
            connection.executemany(
                "insert into session values (?, ?, ?, ?, ?, ?)",
                [(sid, parent, title, directory, "1", None) for sid, parent, title, directory in rows],
            )
            connection.commit()
        finally:
            connection.close()


class TestSchemaAndLockFortress(AntiDriftBase):
    def test_tc01_blade_fields_wf_status_and_lock_protection(self) -> None:
        root = self.make_repo()
        self.seed_baseline(root)
        state = load_baseline(root)
        self.assertEqual(state["workflows"][0]["status"], "verified")
        self.assertEqual(state["prompts"][0]["status"], "verified")
        self.assertEqual(state["product_nodes"][0]["invariants"], ["prd-invariant-alpha"])
        self.assertEqual(state["function_nodes"][0]["anti_regression_cases"][0]["scenario"], "fn case")
        self.assertTrue(state["product_nodes"][0]["test_anchors"])

        bad = load_baseline(root)
        bad["product_nodes"][0]["invariants"] = "not-a-list"
        bad["function_nodes"][0]["anti_regression_cases"] = [{"scenario": "x"}]
        errors, _ = validate_baseline_state(bad)
        self.assertTrue(any("invariants 必须是字符串数组" in err for err in errors), errors)
        self.assertTrue(any("forbidden_behavior" in err for err in errors), errors)

        lock_supreme_baseline(root, locked_by="tester", baseline_version="v2.0")
        locked = load_baseline(root)
        self.assertEqual(locked["meta"]["baseline_lock"]["fingerprint_version"], 2)
        with self.assertRaises(BaselineLockError):
            upsert_entity(
                root,
                "product_nodes",
                {"id": "PRD-001", "invariants": ["silently changed"]},
            )
        with self.assertRaises(BaselineLockError):
            upsert_entity(
                root,
                "workflows",
                {"id": "WF-001", "source_anchor": {"path": "src/b.py"}},
            )
        with self.assertRaises(BaselineLockError):
            upsert_entity(
                root,
                "code_nodes",
                {"id": "CD-001", "owned_paths": ["src/b.py"]},
            )

        _, pending = propose_baseline_amendment(
            root,
            collection="workflows",
            target_id="WF-001",
            proposed_patch={
                "source_anchor": {"path": "src/wf.py", "symbol": "run_flow"},
                "canonical_source_excerpt": "def run_flow():\n    return 'approved'",
            },
            reason="approve canonical excerpt refresh",
            usage_logic_impact="no user-visible flow change",
        )
        _, decided = decide_pending_amendment(
            root, pending["id"], action="approve", comment="approved", decided_by="owner"
        )
        self.assertEqual(decided["status"], "approved")
        final = load_baseline(root)
        self.assertEqual(final["meta"]["baseline_lock"]["fingerprint_version"], 2)
        history = final["workflows"][0]["history"][-1]
        self.assertIn("source_anchor", history)
        self.assertIn("canonical_source_excerpt", history)

    def test_tc02_forbid_wildcard_focus_scope(self) -> None:
        root = self.make_repo()
        self.seed_baseline(root)
        with self.assertRaises(BaselineError) as ctx:
            set_current_focus(
                root,
                active_node_ids=["CD-001"],
                active_summary="wildcard",
                editing_scope_paths=["**"],
            )
        self.assertIn("全仓通配符", str(ctx.exception))
        with self.assertRaises(BaselineError):
            set_current_focus(
                root,
                active_node_ids=["CD-001"],
                active_summary="star",
                editing_scope_paths=["*"],
            )
        derived = set_current_focus(
            root, active_node_ids=["CD-001"], active_summary="derive my paths"
        )
        self.assertEqual(derived["current_focus"]["editing_scope_paths"], ["src/a.py", "tests/test_a.py"])
        allowed = set_current_focus(
            root,
            active_node_ids=["CD-001"],
            active_summary="explicit repo wide",
            editing_scope_paths=["**"],
            allow_repo_wide=True,
        )
        self.assertEqual(allowed["current_focus"]["editing_scope_paths"], ["**"])

        with self.assertRaises(BaselineError):
            record_session_focus(root, "sess_wild", {"active_node_ids": ["CD-001"], "editing_scope_paths": ["**"]})
        record_session_focus(
            root, "sess_wild", {"active_node_ids": ["CD-001"], "editing_scope_paths": ["**"]},
            allow_repo_wide=True,
        )
        stored = read_session_tracks(root)["sessions"]["sess_wild"]["focus"]["editing_scope_paths"]
        self.assertEqual(stored, ["**"])


class TestAgyHookV2(AntiDriftBase):
    def test_tc03_focused_subgraph_briefing_and_focus_watermark(self) -> None:
        import hooks.anchorline_hook as agy_hook

        root = self.make_repo()
        self.seed_baseline(root, with_two_fns=True)
        self.set_focus_a(root)
        record_session_focus(root, "conv_abc", load_baseline(root)["current_focus"])

        state = load_baseline(root)
        section = agy_hook.build_focused_contract_briefing(state)
        for needle in (
            "prd-invariant-alpha",
            "fn-invariant-beta",
            "wf-invariant-gamma",
            "must_keep_invariants",
            "anti_regression_cases",
            "forbidden_dependencies",
            "pytest tests/test_a.py::test_ok",
            "usage_logic",
            "当前焦点耦合硬契约全文",
        ):
            self.assertIn(needle, section)

        start = agy_hook.handle_session_start({"cwd": str(root), "conversationId": "conv_abc"}, "antigravity")
        start_text = start["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("当前焦点耦合硬契约全文", start_text)
        self.assertIn("fn-invariant-beta", start_text)

        # Focus switch at the same baseline revision still forces an incremental contract injection.
        self.set_focus_b(root)
        record_session_focus(root, "conv_abc", load_baseline(root)["current_focus"])
        pre = agy_hook.handle_pre_invocation({"cwd": str(root), "conversationId": "conv_abc"}, "antigravity")
        pre_text = pre["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("fn-invariant-delta", pre_text)
        self.assertIn("当前焦点耦合硬契约全文", pre_text)
        again = agy_hook.handle_pre_invocation({"cwd": str(root), "conversationId": "conv_abc"}, "antigravity")
        self.assertEqual(again, {})

    def test_tc04_readonly_tool_bypass_root_cid_and_repeat_warning(self) -> None:
        import hooks.anchorline_hook as agy_hook

        root = self.make_repo()
        self.seed_baseline(root)
        self.set_focus_a(root)
        record_session_focus(root, "sess_child", load_baseline(root)["current_focus"])
        self.make_zcode_db([("sess_root", "", "Root Session", str(root)), ("sess_child", "sess_root", "Child", str(root))])

        result = agy_hook.handle_pre_tool_use(
            {
                "cwd": str(root),
                "sessionId": "sess_child",
                "tool_name": "Read",
                "args": {"path": str(root / "prompts" / "p.txt")},
            },
            "zcode",
        )
        self.assertEqual(result, {"decision": "allow"})
        self.assertFalse((root / ".anchorline" / "runtime_warnings.json").is_file())

        agy_hook.handle_pre_tool_use(
            {
                "cwd": str(root),
                "sessionId": "sess_child",
                "tool_name": "Write",
                "args": {"path": str(root / "src" / "b.py")},
            },
            "zcode",
        )
        warnings = json.loads((root / ".anchorline" / "runtime_warnings.json").read_text(encoding="utf-8"))
        self.assertEqual(len(warnings["entries"]), 1)
        self.assertEqual(warnings["entries"][0]["conversation_id"], "sess_root")
        self.assertFalse(warnings["entries"][0]["pushed"])

        post = agy_hook.handle_post_invocation(
            {"cwd": str(root), "sessionId": "sess_child"}, "zcode"
        )
        self.assertIn("src/b.py", json.dumps(post, ensure_ascii=False))
        workspace = json.loads((self.data_dir / "active_workspace.json").read_text(encoding="utf-8"))
        agy_record = workspace.get("hosts", {}).get("antigravity", {})
        self.assertEqual(agy_record.get("active_session_id"), "sess_root")
        warnings = json.loads((root / ".anchorline" / "runtime_warnings.json").read_text(encoding="utf-8"))
        self.assertTrue(warnings["entries"][0]["pushed"])

        agy_hook.handle_pre_tool_use(
            {
                "cwd": str(root),
                "sessionId": "sess_child",
                "tool_name": "Write",
                "args": {"path": str(root / "src" / "b.py")},
            },
            "zcode",
        )
        warnings = json.loads((root / ".anchorline" / "runtime_warnings.json").read_text(encoding="utf-8"))
        self.assertEqual(len(warnings["entries"]), 1)
        self.assertFalse(warnings["entries"][0]["pushed"], "repeat violation must re-enter the queue")


class TestZcodeClosedLoop(AntiDriftBase):
    def test_tc05_zcode_contract_injection_and_stop_block(self) -> None:
        root = self.make_repo("ZProj")
        self.seed_baseline(root)
        lock_supreme_baseline(root, baseline_version="v2.0")
        self.set_focus_a(root)
        record_session_focus(root, "sess_z", load_baseline(root)["current_focus"])

        prompt = "UNIQUE-RAW-PROMPT-" + "X" * 60
        payload = {"session_id": "sess_z", "cwd": str(root), "prompt": prompt}
        first = self.run_zcode_hook("user-prompt-submit", payload)
        self.assertEqual(first.returncode, 0, first.stderr)
        first_out = json.loads(first.stdout)
        context = first_out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("fn-invariant-beta", context)
        self.assertIn("当前焦点耦合硬契约全文", context)
        self.assertEqual(first_out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")

        for path in root.rglob("*"):
            if path.is_file():
                try:
                    self.assertNotIn(prompt, path.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    continue
        self.assertTrue((self.data_dir / "zcode_briefing_cache.json").is_file())

        second = self.run_zcode_hook("user-prompt-submit", payload)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(json.loads(second.stdout), {})

        (root / "src" / "b.py").write_text("def b():\n    return 999\n", encoding="utf-8")
        stopped = self.run_zcode_hook("stop", {"session_id": "sess_z", "cwd": str(root)})
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        stop_out = json.loads(stopped.stdout)
        self.assertEqual(stop_out.get("decision"), "block", stop_out)
        self.assertIn("PATH-03", stop_out.get("reason", ""))
        self.assertIn("src/b.py", stop_out.get("reason", ""))

    def test_tc06_installer_overwrites_stale_hook_and_doctor_hash(self) -> None:
        target = self.plugin_dir / "hooks" / HOOK_SCRIPT_NAME
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# stale hook\n", encoding="utf-8")

        report = zcode_doctor(self.tmp_path)
        self.assertFalse(report["hook_script_fresh"])
        self.assertIn("hook_script", report)

        installed = install_zcode_hooks(scope="user", root=self.tmp_path, plugin_installed=True)
        self.assertTrue(installed["hook_script_synced"])
        self.assertEqual(
            target.read_bytes(),
            (REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME).read_bytes(),
        )
        report_after = zcode_doctor(self.tmp_path)
        self.assertTrue(report_after["hook_script_fresh"])
        self.assertTrue((self.cli_dir / "config.json").is_file())


class TestDeepAuditGates(AntiDriftBase):
    def test_tc07_nested_symbol_relative_import_and_mcp_entrypoints(self) -> None:
        root = self.make_repo("DeepProj")
        (root / "nested.py").write_text(
            "class Outer:\n"
            "    class Inner:\n"
            "        def run(self):\n"
            "            return 1\n"
            "if True:\n"
            "    def conditional_helper():\n"
            "        return 2\n",
            encoding="utf-8",
        )
        self.assertEqual(
            extract_source_content(root, {"path": "nested.py", "symbol": "Outer.Inner.run"})["status"],
            "OK",
        )
        self.assertEqual(
            extract_source_content(root, {"path": "nested.py", "symbol": "conditional_helper"})["status"],
            "OK",
        )

        mcp_source = (
            "TOOLS_SCHEMA = [\n"
            "    {'name': 'my_tool', 'description': 'x'},\n"
            "    {'name': 'other_tool', 'description': 'y'},\n"
            "]\n"
        )
        (root / "pkg" / "mcp_server.py").write_text(mcp_source, encoding="utf-8")
        (root / "pkg" / "mod.py").write_text("from . import cli\n\ndef mod():\n    return cli.cli()\n", encoding="utf-8")
        init_project_baseline(root, "DeepAudit")
        upsert_batch(
            root,
            {
                "product_nodes": [
                    {
                        "id": "PRD-001",
                        "title": "P",
                        "public_entrypoints": ["mcp:my_tool"],
                        "locked": True,
                    }
                ],
                "function_nodes": [
                    {
                        "id": "FN-001",
                        "title": "F",
                        "product_ids": ["PRD-001"],
                        "code_ids": ["CD-001", "CD-002"],
                        "workflow_ids": ["WF-001"],
                        "locked": True,
                    }
                ],
                "code_nodes": [
                    {
                        "id": "CD-001",
                        "title": "Package Mod",
                        "owned_paths": ["pkg/mod.py"],
                        "forbidden_dependencies": ["CD-002"],
                        "function_ids": ["FN-001"],
                    },
                    {
                        "id": "CD-002",
                        "title": "Package CLI",
                        "owned_paths": ["pkg/cli.py"],
                        "function_ids": ["FN-001"],
                    },
                    {
                        "id": "CD-003",
                        "title": "MCP Surface",
                        "owned_paths": ["pkg/mcp_server.py"],
                        "function_ids": ["FN-001"],
                    },
                ],
                "workflows": [
                    {
                        "id": "WF-001",
                        "title": "W",
                        "steps": [],
                        "source_anchor": {"path": "src/wf.py", "symbol": "run_flow"},
                        "locked": True,
                    }
                ],
            },
        )
        lock_supreme_baseline(root, baseline_version="v2.0")

        subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.com"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "Tester"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "commit", "-m", "seed"], check=True, capture_output=True)

        (root / "pkg" / "mcp_server.py").write_text(
            "TOOLS_SCHEMA = [\n    {'name': 'other_tool', 'description': 'y'},\n]\n",
            encoding="utf-8",
        )
        (root / "pkg" / "mod.py").write_text(
            "from . import cli\nfrom . import cli as cli_alias\n\ndef mod():\n    return cli.cli() + cli_alias.cli()\n",
            encoding="utf-8",
        )
        (root / "src" / "wf.py").write_text("def broken(:\n    return\n", encoding="utf-8")

        audit = audit_project_changes(root, diff_scope="working")
        gates = {gate["id"]: gate for gate in audit["gate_results"]}
        self.assertEqual(gates["PATH-04"]["status"], "FAIL", gates["PATH-04"])
        self.assertIn("CD-002", gates["PATH-04"]["detail"])
        self.assertEqual(gates["PATH-05"]["status"], "FAIL", gates["PATH-05"])
        self.assertIn("mcp:my_tool", json.dumps(audit["usage_logic_details"], ensure_ascii=False))
        self.assertEqual(gates["PATH-01"]["status"], "FAIL", gates["PATH-01"])
        self.assertIn("SYNTAX_ERROR", gates["PATH-01"]["detail"])

    def test_tc08_per_session_focus_isolation_and_strict_stop(self) -> None:
        root = self.make_repo("SessionProj")
        self.seed_baseline(root, with_two_fns=True)
        record_session_focus(
            root,
            "sess_a",
            {
                "active_node_ids": ["FN-001"],
                "active_summary": "session A",
                "editing_scope_paths": ["src/a.py"],
            },
        )
        self.set_focus_b(root)
        record_session_focus(root, "sess_b", load_baseline(root)["current_focus"])
        tracks = read_session_tracks(root)
        tracks["sessions"]["sess_a"].setdefault("changed_files", {})["src/a.py"] = {
            "path": "src/a.py",
            "status": "M",
            "additions": 1,
            "deletions": 0,
            "updated_at": "2026-12-07T00:00:00+00:00",
            "sha": "deadbeef",
        }
        write_json_atomic(session_tracks_path(root), tracks)

        global_audit = audit_project_changes(root, explicit_files=["src/a.py"])
        global_gates = {gate["id"]: gate for gate in global_audit["gate_results"]}
        self.assertNotIn("src/a.py", global_audit["out_of_focus_files"])
        self.assertEqual(global_gates["PATH-03"]["status"], "PASS", global_gates["PATH-03"])

        soft = audit_project_changes(root, explicit_files=["src/a.py"], session_id="sess_b", strict_focus=False)
        soft_gate = {gate["id"]: gate for gate in soft["gate_results"]}["PATH-03"]
        self.assertEqual(soft_gate["status"], "WARN", soft_gate)
        self.assertEqual(soft["path_compliance_verdict"], "WARN_NEEDS_SYNC")

        strict = audit_project_changes(root, explicit_files=["src/a.py"], session_id="sess_b", strict_focus=True)
        strict_gate = {gate["id"]: gate for gate in strict["gate_results"]}["PATH-03"]
        self.assertEqual(strict_gate["status"], "FAIL", strict_gate)
        self.assertEqual(strict["path_compliance_verdict"], "NON_COMPLIANT_DRIFT_BLOCKED")


class TestStaleEvidenceAndShields(AntiDriftBase):
    def test_tc09_code_edit_marks_evidence_stale_and_hud_parity(self) -> None:
        root = self.make_repo("EvidenceProj")
        self.seed_baseline(root)
        state = load_baseline(root)
        # Mark the FN verified with function evidence and give the CD a code evidence record.
        state["function_nodes"][0]["status"] = "verified"
        state["code_nodes"][0]["status"] = "verified"
        state["code_nodes"][0]["test_anchors"] = ["pytest tests/test_a.py"]
        from anchorline.store import save_baseline

        save_baseline(root, state)
        _, evd_fn = record_verification_evidence(
            root, track="function", target_ids=["FN-001"], command_or_method="pytest", result_summary="fn pass"
        )
        _, evd_cd = record_verification_evidence(
            root, track="code", target_ids=["CD-001"], command_or_method="pytest", result_summary="code pass"
        )
        self.assertTrue(evd_fn.get("code_tree_sha256"))
        self.assertTrue(evd_cd.get("code_tree_sha256"))
        self.assertEqual(
            compute_target_code_sha256(root, load_baseline(root), ["CD-001"]),
            evd_cd["code_tree_sha256"],
        )

        (root / "src" / "a.py").write_text("def a():\n    return 999\n", encoding="utf-8")
        stale_audit = audit_project_changes(root, explicit_files=["src/a.py"])
        stale_ids = {item["id"] for item in stale_audit["stale_verified_nodes"]}
        self.assertIn("CD-001", stale_ids)
        self.assertIn("FN-001", stale_ids)
        fn_entry = next(item for item in stale_audit["stale_verified_nodes"] if item["id"] == "FN-001")
        self.assertIn("pytest tests/test_a.py::test_ok", fn_entry["test_anchors"])
        self.assertLess(stale_audit["honest_verified_pct"], 100.0)
        path7 = {gate["id"]: gate for gate in stale_audit["gate_results"]}["PATH-07"]
        self.assertEqual(path7["status"], "WARN", path7)
        self.assertIn("待重验", path7["detail"])

        record_verification_evidence(
            root, track="function", target_ids=["FN-001"], command_or_method="pytest", result_summary="fn re-pass"
        )
        record_verification_evidence(
            root, track="code", target_ids=["CD-001"], command_or_method="pytest", result_summary="code re-pass"
        )
        fresh_audit = audit_project_changes(root, explicit_files=["src/a.py"])
        self.assertEqual(fresh_audit["stale_verified_nodes"], [])
        self.assertEqual(fresh_audit["honest_verified_pct"], 100.0)
        path7_fresh = {gate["id"]: gate for gate in fresh_audit["gate_results"]}["PATH-07"]
        self.assertEqual(path7_fresh["status"], "PASS", path7_fresh)

        state = load_baseline(root)
        state["boundaries"] = [
            {
                "id": "BND-001",
                "title": "No Evil",
                "rule": "no EVIL_TOKEN",
                "forbidden_patterns": ["EVIL_TOKEN"],
                "locked": True,
            }
        ]
        state["code_nodes"][0]["forbidden_dependencies"] = ["CD-002"]
        (root / "tests" / "test_a.py").write_text("EVIL_TOKEN = 1\n", encoding="utf-8")
        (root / "src" / "a.py").write_text("EVIL_TOKEN = 1\nfrom src.b import b\n", encoding="utf-8")
        self.assertEqual(boundary_hits(root, {"tests/test_a.py"}, state), [])
        self.assertTrue(boundary_hits(root, {"src/a.py"}, state))

        coupling = forbidden_dependency_hits(root, {"src/a.py"}, state)
        self.assertTrue(any("CD-002" in issue for issue in coupling), coupling)
        ref = build_ref_shield({"src/a.py"}, {"prompts": [], "workflows": []})
        ref["drifted_items"] = [{"id": "WF-001", "diagnosis": "drifted"}]
        usage = build_usage_shield(state, {"src/a.py"}, {"product_ids": []}, [], ref=ref)
        self.assertEqual(usage["status"], "WARN")
        gates = build_gate_shield(
            {"src/a.py"},
            {"active_node_ids": ["FN-001"], "editing_scope_paths": ["src/a.py"]},
            {"src/a.py": ["CD-001"]},
            usage,
            ref,
            [],
            None,
            state=state,
            root=root,
        )
        self.assertEqual({gate["id"]: gate for gate in gates["gates"]}["PATH-04"]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()

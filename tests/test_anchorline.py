"""Comprehensive Tri-Track Test Suite for AnchorLine (Schema, Lock, SVG, Docs, Audit, Vault, Hooks, CLI, MCP)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline.audit import audit_project_changes, inspect_references_and_forensics  # noqa: E402
from anchorline.cli import install_plugin_bundle, main as cli_main  # noqa: E402
from anchorline.diagrams import render_flowchart_svg, render_mindmap_svg, validate_svg_document  # noqa: E402
from anchorline.docs_gen import check_artifacts_freshness  # noqa: E402
from anchorline.schema import compute_progress_and_direction, validate_baseline_state  # noqa: E402
from anchorline.store import (  # noqa: E402
    BaselineError,
    BaselineLockError,
    amend_locked_baseline,
    import_readonly_external_sources,
    init_project_baseline,
    load_baseline,
    lock_supreme_baseline,
    record_verification_evidence,
    set_current_focus,
    upsert_batch,
    upsert_entity,
)
from anchorline.workbench import render_all_project_artifacts  # noqa: E402


def _seed_sample_project(root: Path) -> None:
    """Create a realistic mini Python repo with Git, prompt file, and locked 3D baseline."""
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "prompts").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)

    (root / "src" / "domain.py").write_text(
        "def run_checkout(cart_id):\n    return {'cart_id': cart_id, 'ok': True}\n",
        encoding="utf-8",
    )
    (root / "src" / "ui_adapter.py").write_text(
        "from src.domain import run_checkout\n\ndef render_view(cid):\n    return run_checkout(cid)\n",
        encoding="utf-8",
    )
    prompt_txt = (
        "You are the Checkout Guard.\n"
        "MUST_KEEP: verify_stock_before_charge\n"
        "MUST_KEEP: emit_structured_receipt\n"
    )
    (root / "prompts" / "checkout_system.txt").write_text(prompt_txt, encoding="utf-8")
    (root / "tests" / "test_checkout.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    init_project_baseline(
        root,
        project_name="SampleCommerce",
        one_liner="Deterministic checkout pipeline",
        vision="Zero silent drift on checkout usage logic and system prompt",
    )
    upsert_batch(
        root,
        {
            "boundaries": [
                {
                    "id": "BND-001",
                    "title": "No Raw Eval",
                    "category": "security",
                    "rule": "Never call eval( in checkout code",
                    "rationale": "Prevent arbitrary execution",
                    "forbidden_patterns": ["eval("],
                    "locked": True,
                }
            ],
            "milestones": [
                {
                    "id": "MS-01",
                    "title": "Core Checkout",
                    "order": 1,
                    "goal": "Ship verified checkout",
                    "exit_criteria": "All 3 tracks verified",
                    "target_date": "2026-12-15",
                    "status": "in_progress",
                }
            ],
            "product_nodes": [
                {
                    "id": "PRD-001",
                    "title": "One-Step Checkout",
                    "milestone_id": "MS-01",
                    "actor": "Buyer",
                    "user_goal": "Complete order safely",
                    "entry_surface": "Checkout Button",
                    "usage_logic": [
                        {
                            "step": 1,
                            "user_action": "Submit cart_id",
                            "system_response": "Verify stock & return structured receipt",
                            "exit_state": "Order confirmed",
                        }
                    ],
                    "public_entrypoints": ["def run_checkout(cart_id)"],
                    "non_goals": ["No crypto payment"],
                    "acceptance_criteria": ["Returns structured receipt"],
                    "status": "implemented",
                    "locked": True,
                }
            ],
            "workflows": [
                {
                    "id": "WF-001",
                    "title": "Checkout Execution Flow",
                    "trigger": "run_checkout called",
                    "design_rationale": "Stock must be checked prior to capture",
                    "invariants": ["Stock check precedes charge"],
                    "source_anchor": {"path": "src/domain.py", "marker": "def run_checkout"},
                    "steps": [
                        {
                            "seq": 1,
                            "id": "S1",
                            "actor": "domain",
                            "action": "Validate cart and charge",
                            "guard": "cart_id non-empty",
                            "on_fail": "Abort order",
                            "prompt_id": "PRM-001",
                            "code_anchor": "src/domain.py",
                        }
                    ],
                    "locked": True,
                }
            ],
            "prompts": [
                {
                    "id": "PRM-001",
                    "title": "Checkout Guard System Prompt",
                    "role": "system",
                    "design_rationale": "Guarantee stock verification before charging user",
                    "canonical_text": prompt_txt,
                    "must_keep_invariants": ["verify_stock_before_charge", "emit_structured_receipt"],
                    "must_never_patterns": ["skip_stock_check"],
                    "source_binding": {"path": "prompts/checkout_system.txt"},
                    "locked": True,
                }
            ],
            "code_nodes": [
                {
                    "id": "CD-001",
                    "title": "Checkout Domain",
                    "milestone_id": "MS-01",
                    "layer": "domain",
                    "owned_paths": ["src/domain.py"],
                    "entrypoints": ["run_checkout"],
                    "allowed_dependencies": [],
                    "forbidden_dependencies": ["CD-002"],
                    "test_paths": ["tests/test_checkout.py"],
                    "status": "implemented",
                },
                {
                    "id": "CD-002",
                    "title": "Checkout UI Adapter",
                    "milestone_id": "MS-01",
                    "layer": "ui",
                    "owned_paths": ["src/ui_adapter.py", "prompts/**"],
                    "entrypoints": ["render_view"],
                    "allowed_dependencies": ["CD-001"],
                    "forbidden_dependencies": [],
                    "test_paths": ["tests/test_checkout.py"],
                    "status": "implemented",
                },
            ],
            "function_nodes": [
                {
                    "id": "FN-001",
                    "title": "Order Settlement Engine",
                    "milestone_id": "MS-01",
                    "summary": "Executes deterministic checkout workflow",
                    "inputs": ["cart_id"],
                    "outputs": ["receipt dict"],
                    "state_transitions": ["pending -> confirmed"],
                    "failure_recovery": ["Rollback reservation"],
                    "product_ids": ["PRD-001"],
                    "workflow_ids": ["WF-001"],
                    "prompt_ids": ["PRM-001"],
                    "code_ids": ["CD-001", "CD-002"],
                    "status": "implemented",
                    "locked": True,
                }
            ],
        },
    )
    lock_supreme_baseline(root, locked_by="owner", baseline_version="v1.0")
    set_current_focus(
        root,
        active_node_ids=["PRD-001", "FN-001", "CD-001"],
        active_summary="Refine checkout domain internals",
        immediate_next=["Run tri-track verification"],
        upcoming_milestone_id="MS-01",
    )
    render_all_project_artifacts(root)


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True)


class AnchorLineTestSuite(unittest.TestCase):
    def setUp(self) -> None:
        # Hard isolation red line: never touch the real ~/.anchorline-hub registry.
        self._data_dir = tempfile.TemporaryDirectory()
        self._prev_data_dir = os.environ.get("ANCHORLINE_DATA_DIR")
        os.environ["ANCHORLINE_DATA_DIR"] = self._data_dir.name

    def tearDown(self) -> None:
        if self._prev_data_dir is None:
            os.environ.pop("ANCHORLINE_DATA_DIR", None)
        else:
            os.environ["ANCHORLINE_DATA_DIR"] = self._prev_data_dir
        self._data_dir.cleanup()

    def test_01_schema_cycle_and_honest_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_sample_project(root)
            st = load_baseline(root)
            metrics = compute_progress_and_direction(st)
            # Implemented without EVD-* must stay at 75% (0% verified)
            self.assertEqual(metrics["overall_pct"], 75.0)
            self.assertEqual(metrics["overall_verified_pct"], 0.0)

            # Record real evidence across all 3 tracks -> reaches 100% verified
            record_verification_evidence(root, track="code", target_ids=["CD-001", "CD-002"], command_or_method="pytest", result_summary="all pass")
            record_verification_evidence(root, track="function", target_ids=["FN-001"], command_or_method="cli e2e", result_summary="settlement ok")
            record_verification_evidence(root, track="product", target_ids=["PRD-001"], command_or_method="playwright", result_summary="ui verified")
            st2 = load_baseline(root)
            m2 = compute_progress_and_direction(st2)
            self.assertEqual(m2["overall_pct"], 100.0)
            self.assertEqual(m2["overall_verified_pct"], 100.0)

            # Cycle detection rejects circular depends_on
            st2["product_nodes"].append(
                {
                    "id": "PRD-002",
                    "title": "Cycle Node",
                    "usage_logic": [{"step": 1, "user_action": "a", "system_response": "b", "exit_state": "c"}],
                    "status": "planned",
                    "depends_on": ["PRD-001"],
                }
            )
            st2["product_nodes"][0]["depends_on"] = ["PRD-002"]
            errs, _ = validate_baseline_state(st2)
            self.assertTrue(any("循环依赖" in e for e in errs))

    def test_02_baseline_lock_guard_and_controlled_amendment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_sample_project(root)

            # Silent mutation of locked PRD usage_logic MUST raise BaselineLockError
            with self.assertRaises(BaselineLockError):
                upsert_entity(
                    root,
                    "product_nodes",
                    {
                        "id": "PRD-001",
                        "usage_logic": [{"step": 1, "user_action": "SILENT_DRIFT", "system_response": "x", "exit_state": "y"}],
                    },
                )

            # Silent mutation of locked system prompt MUST raise BaselineLockError
            with self.assertRaises(BaselineLockError):
                upsert_entity(
                    root,
                    "prompts",
                    {"id": "PRM-001", "canonical_text": "Tampered prompt"},
                )

            # Controlled amendment archives v1 history and bumps baseline version v1.0 -> v1.1
            new_prm = "You are Checkout Guard v2.\nMUST_KEEP: verify_stock_before_charge\nMUST_KEEP: emit_structured_receipt\nAdded tax Breakdown.\n"
            (root / "prompts" / "checkout_system.txt").write_text(new_prm, encoding="utf-8")
            saved, amd = amend_locked_baseline(
                root,
                collection="prompts",
                target_id="PRM-001",
                patch={"canonical_text": new_prm},
                reason="Add tax breakdown instruction requested by user",
                usage_logic_impact="Receipt includes tax line item; checkout steps unchanged",
            )
            self.assertEqual(amd["id"], "AMD-001")
            self.assertEqual(saved["meta"]["baseline_version"], "v1.1")
            prm_node = saved["prompts"][0]
            self.assertEqual(prm_node["version"], 2)
            self.assertEqual(len(prm_node["history"]), 1)
            self.assertEqual(prm_node["history"][0]["version"], 1)

    def test_03_svg_geometry_and_tamper_freshness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_sample_project(root)
            st = load_baseline(root)

            fc_svg = render_flowchart_svg(st)
            mm_svg = render_mindmap_svg(st)
            self.assertEqual(validate_svg_document(fc_svg), (True, []))
            self.assertEqual(validate_svg_document(mm_svg), (True, []))

            fresh_before = check_artifacts_freshness(root, st)
            self.assertTrue(fresh_before["all_fresh"])
            self.assertTrue(fresh_before["index_consistent"])

            # Hand-editing a generated doc must be caught as "edited"
            doc1 = root / ".anchorline" / "docs" / "01-PRODUCT-USAGE-LOGIC.md"
            doc1.write_text(doc1.read_text(encoding="utf-8") + "\n<!-- manual tamper -->\n", encoding="utf-8")
            fresh_after = check_artifacts_freshness(root, st)
            self.assertFalse(fresh_after["all_fresh"])
            self.assertEqual(fresh_after["docs"]["01-PRODUCT-USAGE-LOGIC.md"], "edited")

    def test_04_git_change_audit_coupling_drift_and_forensics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_sample_project(root)
            _git(root, "init")
            _git(root, "config", "user.email", "test@example.com")
            _git(root, "config", "user.name", "Tester")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "Initial locked baseline")

            # 1) Compliant internal optimization -> PRESERVED & COMPLIANT (8/8 PASS)
            (root / "src" / "domain.py").write_text(
                "def _helper(cid):\n    return cid.strip()\n\ndef run_checkout(cart_id):\n    return {'cart_id': _helper(cart_id), 'ok': True}\n",
                encoding="utf-8",
            )
            render_all_project_artifacts(root)
            aud_ok = audit_project_changes(root, diff_scope="working")
            self.assertEqual(aud_ok["usage_logic_verdict"], "PRESERVED")
            self.assertEqual(aud_ok["path_compliance_verdict"], "COMPLIANT")
            self.assertEqual(aud_ok["gate_counts"]["fail"], 0)
            self.assertIn("CD-001", aud_ok["impacted_nodes"]["code_ids"])
            self.assertIn("PRD-001", aud_ok["impacted_nodes"]["product_ids"])

            # 2) Reverse forbidden dependency (domain importing ui_adapter CD-002) + breaking public signature -> BLOCKED
            (root / "src" / "domain.py").write_text(
                "from src.ui_adapter import render_view\n\ndef run_checkout_renamed(cart_id, currency):\n    return render_view(cart_id)\n",
                encoding="utf-8",
            )
            aud_bad = audit_project_changes(root, diff_scope="working")
            self.assertEqual(aud_bad["usage_logic_verdict"], "UNAPPROVED_USAGE_DRIFT")
            self.assertEqual(aud_bad["path_compliance_verdict"], "NON_COMPLIANT_DRIFT_BLOCKED")
            self.assertTrue(len(aud_bad["forbidden_coupling_hits"]) > 0)

            # 3) Live system prompt drift caught by Reference Forensics Vault
            (root / "prompts" / "checkout_system.txt").write_text(
                "You are the Checkout Guard.\nskip_stock_check enabled!\n",
                encoding="utf-8",
            )
            ref = inspect_references_and_forensics(root, query="PRM-001")
            self.assertGreaterEqual(ref["drift_count"], 1)
            self.assertEqual(ref["prompts"][0]["live_status"], "LIVE_DRIFT_DETECTED")
            self.assertIn("-MUST_KEEP: verify_stock_before_charge", ref["prompts"][0]["unified_diff"])
            self.assertEqual(cli_main(["--root", str(root), "ref", "PRM-001"]), 0)

    def test_05_readonly_p2a_bridge_zero_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p2a_dir = root / ".project-to-act" / "docs" / "project-manager"
            p2a_dir.mkdir(parents=True)
            p2a_file = p2a_dir / "state.json"
            original_payload = json.dumps(
                {
                    "project": {"name": "P2ADemo", "goal": "Bridge verification"},
                    "milestones": [{"title": "M1 Alpha", "summary": "First cut", "status": "planned"}],
                    "requirements": [
                        {
                            "title": "User Login Flow",
                            "status": "confirmed",
                            "trigger": "Submit credentials",
                            "behavior": "Issue session token",
                            "outcome": "Dashboard loaded",
                            "code_mapping": [{"path": "app/auth.py", "module": "AuthModule", "entrypoint": "login"}],
                        }
                    ],
                },
                indent=2,
            )
            p2a_file.write_text(original_payload, encoding="utf-8")
            before_bytes = p2a_file.read_bytes()

            res = import_readonly_external_sources(root)
            self.assertEqual(res["imported_counts"]["milestones"], 1)
            self.assertEqual(res["imported_counts"]["product_nodes"], 1)
            self.assertEqual(res["imported_counts"]["code_nodes"], 1)
            # Strictly verify zero mutation to .project-to-act
            self.assertEqual(p2a_file.read_bytes(), before_bytes)

    def test_06_lifecycle_hooks_and_anti_loop(self) -> None:
        hook_script = REPO_ROOT / "hooks" / "anchorline_hook.py"
        with tempfile.TemporaryDirectory() as empty_ws:
            # Uninitialized workspace -> silent {} on session-start, allow on stop
            p1 = subprocess.run(
                [sys.executable, str(hook_script), "session-start", "--host", "antigravity"],
                input=json.dumps({"cwd": empty_ws}).encode("utf-8"),
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(p1.stdout.decode("utf-8")), {})

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_sample_project(root)
            _git(root, "init")
            _git(root, "config", "user.email", "test@example.com")
            _git(root, "config", "user.name", "Tester")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            # SessionStart injects Supreme Baseline briefing
            ps = subprocess.run(
                [sys.executable, str(hook_script), "session-start", "--host", "antigravity"],
                input=json.dumps({"cwd": str(root)}).encode("utf-8"),
                capture_output=True,
                check=True,
            )
            ps_out = json.loads(ps.stdout.decode("utf-8"))
            self.assertIn("injectSteps", ps_out)
            self.assertIn("SampleCommerce", ps_out["injectSteps"][0]["systemMessage"]["systemMessage"])

            # Introduce drift -> Stop hook returns decision="continue" on first pass, but "allow" if continuationActive=True
            (root / "prompts" / "checkout_system.txt").write_text("tampered prompt", encoding="utf-8")
            st_block = subprocess.run(
                [sys.executable, str(hook_script), "stop", "--host", "antigravity"],
                input=json.dumps({"cwd": str(root), "continuationActive": False, "terminationReason": "NO_TOOL_CALL"}).encode("utf-8"),
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(st_block.stdout.decode("utf-8"))["decision"], "continue")

            st_noloop = subprocess.run(
                [sys.executable, str(hook_script), "stop", "--host", "antigravity"],
                input=json.dumps({"cwd": str(root), "continuationActive": True, "terminationReason": "NO_TOOL_CALL"}).encode("utf-8"),
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(st_noloop.stdout.decode("utf-8"))["decision"], "allow")

    def test_07_mcp_stdio_server_and_multiagent_installer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_sample_project(root)

            mcp_launcher = REPO_ROOT / "scripts" / "run_mcp.py"
            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "ui://anchorline/capsule.html"}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "open_workbench", "arguments": {"project_root": str(root)}}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "baseline_lookup_reference", "arguments": {"project_root": str(root), "query": "PRM-001"}}},
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "baseline_audit_change", "arguments": {"project_root": str(root)}}},
            ]
            stdin_bytes = ("\n".join(json.dumps(r) for r in requests) + "\n").encode("utf-8")
            proc = subprocess.run(
                [sys.executable, str(mcp_launcher)],
                input=stdin_bytes,
                capture_output=True,
                check=True,
                timeout=15,
            )
            lines = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
            self.assertEqual(len(lines), 6)  # notification produces no response
            self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "anchorline")
            tools = lines[1]["result"]["tools"]
            self.assertGreaterEqual(len(tools), 12)
            open_wb_tool = next(t for t in tools if t["name"] == "open_workbench")
            self.assertEqual(open_wb_tool["_meta"]["ui"]["resourceUri"], "ui://anchorline/capsule.html")

            ui_contents = lines[2]["result"]["contents"][0]
            self.assertEqual(ui_contents["mimeType"], "text/html;profile=mcp-app")
            self.assertIn("<!DOCTYPE html>", ui_contents["text"])

            wb_call = lines[3]["result"]
            self.assertFalse(wb_call["isError"])
            self.assertTrue(wb_call["structuredContent"]["initialized"])
            self.assertEqual(wb_call["structuredContent"]["state"]["meta"]["project_name"], "SampleCommerce")

            self.assertFalse(lines[4]["result"]["isError"])
            self.assertFalse(lines[5]["result"]["isError"])

            # Verify CLI roundtrip & clean Antigravity-only installer to isolated temp directory
            rc = cli_main(["--root", str(root), "status"])
            self.assertEqual(rc, 0)
            for target_name in ("antigravity", "skills"):
                dest_dir = root / "installed" / target_name
                inst = install_plugin_bundle(target_name, str(dest_dir))
                self.assertIn(target_name, inst["installed"])


if __name__ == "__main__":
    unittest.main()

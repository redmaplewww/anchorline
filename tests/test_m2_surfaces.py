"""Milestone 2 surface tests: Capsule UI, local Web Hub, five-view console, MCP V2, self baseline."""

from __future__ import annotations

import json
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline.capsule_ui import build_capsule_bundle, render_capsule_html  # noqa: E402
from anchorline.diagrams import (  # noqa: E402
    FLOWCHART_FILE,
    FLOWCHART_MMD_FILE,
    MINDMAP_FILE,
    MINDMAP_MMD_FILE,
)
from anchorline.store import (  # noqa: E402
    init_project_baseline,
    load_baseline,
    lock_supreme_baseline,
    propose_baseline_amendment,
    register_project_in_hub,
    set_current_focus,
    upsert_annotation,
    upsert_batch,
)
from anchorline.web_hub import create_hub_server  # noqa: E402
from anchorline.web_hub_ui import render_hub_html  # noqa: E402
from anchorline.workbench import render_all_project_artifacts, render_workbench_html  # noqa: E402

PROMPT_TEXT = (
    "You are the Checkout Guard.\n"
    "MUST_KEEP: verify_stock_before_charge\n"
    "MUST_KEEP: emit_structured_receipt\n"
)


def _seed_project(root: Path, name: str = "SampleCommerce") -> None:
    """Create a locked, rendered mini project used by the Web/MCP surface tests."""
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "prompts").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "src" / "domain.py").write_text(
        "def run_checkout(cart_id):\n    return {'cart_id': cart_id, 'ok': True}\n",
        encoding="utf-8",
    )
    (root / "prompts" / "checkout_system.txt").write_text(PROMPT_TEXT, encoding="utf-8")
    (root / "tests" / "test_checkout.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    init_project_baseline(root, project_name=name, one_liner="Deterministic checkout", vision="No silent drift")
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
                    "exit_criteria": "All tracks verified",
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
                            "system_response": "Verify stock and return receipt",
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
                    "anti_regression_cases": [
                        {
                            "id": "ARC-WF1",
                            "scenario": "Charge before stock check",
                            "forbidden_behavior": "Capture payment without stock reservation",
                            "expected_guard": "Workflow guard aborts order",
                        }
                    ],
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
                    "title": "Checkout Guard Prompt",
                    "role": "system",
                    "design_rationale": "Guarantee stock verification before charging",
                    "canonical_text": PROMPT_TEXT,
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
                    "forbidden_dependencies": [],
                    "test_paths": ["tests/test_checkout.py"],
                    "status": "implemented",
                }
            ],
            "function_nodes": [
                {
                    "id": "FN-001",
                    "title": "Order Settlement",
                    "milestone_id": "MS-01",
                    "summary": "Executes deterministic checkout",
                    "inputs": ["cart_id"],
                    "outputs": ["receipt dict"],
                    "state_transitions": ["pending -> confirmed"],
                    "failure_recovery": ["Rollback reservation"],
                    "product_ids": ["PRD-001"],
                    "workflow_ids": ["WF-001"],
                    "prompt_ids": ["PRM-001"],
                    "code_ids": ["CD-001"],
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


def _http_json(
    base: str,
    path: str,
    *,
    method: str = "GET",
    token: str | None = None,
    body: dict | None = None,
    origin: str | None = None,
) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token is not None:
        req.add_header("X-AnchorLine-Token", token)
    if origin is not None:
        req.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return exc.code, payload


class _HubMixin:
    def _start_hub(self):
        server = create_hub_server(port=0)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        self.addCleanup(self._stop_hub, server, thread)
        return server, f"http://127.0.0.1:{server.server_port}", server.csrf_token

    @staticmethod
    def _stop_hub(server, thread) -> None:
        try:
            server.shutdown()
        finally:
            server.server_close()
        thread.join(timeout=5)


class Milestone2SurfaceTests(_HubMixin, unittest.TestCase):
    def setUp(self) -> None:
        self._data_dir = tempfile.TemporaryDirectory()
        self._prev_data_dir = os.environ.get("ANCHORLINE_DATA_DIR")
        self._prev_no_browser = os.environ.get("ANCHORLINE_NO_BROWSER")
        os.environ["ANCHORLINE_DATA_DIR"] = self._data_dir.name
        os.environ["ANCHORLINE_NO_BROWSER"] = "1"

    def tearDown(self) -> None:
        if self._prev_data_dir is None:
            os.environ.pop("ANCHORLINE_DATA_DIR", None)
        else:
            os.environ["ANCHORLINE_DATA_DIR"] = self._prev_data_dir
        if self._prev_no_browser is None:
            os.environ.pop("ANCHORLINE_NO_BROWSER", None)
        else:
            os.environ["ANCHORLINE_NO_BROWSER"] = self._prev_no_browser
        self._data_dir.cleanup()

    def test_11_capsule_bundle_and_offline_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_project(root, "CapsuleProject")
            upsert_annotation(root, target_id="PRD-001", content="不得删除结账审计锚点", severity="must_obey")
            _, pamd = propose_baseline_amendment(
                root,
                collection="workflows",
                target_id="WF-001",
                proposed_patch={"design_rationale": "capsule pending probe"},
                reason="verify capsule alert",
                usage_logic_impact="no usage change",
            )
            bundle = build_capsule_bundle(root)
            self.assertTrue(bundle["initialized"])
            self.assertEqual(bundle["pending_amendment_count"], 1)
            self.assertEqual(bundle["pending_amendments"][0]["id"], pamd["id"])
            self.assertEqual(bundle["must_obey_count"], 1)
            self.assertEqual(len(bundle["gates"]), 8)
            self.assertEqual([g["id"] for g in bundle["gates"]], [f"PATH-{i:02d}" for i in range(1, 9)])
            self.assertEqual(len(bundle["metrics"]["dimensions"]), 3)

            html = render_capsule_html(bundle)
            for marker in (
                "四轨双刻度诚实进度",
                "当前修改焦点与下一步",
                "8 关胶囊灯",
                "app_ensure_web_hub",
                "ui/open-link",
                "toggle-aux-pane",
                "待你拍板",
                "must_obey",
                "PATH-01",
                "PATH-08",
                "#usage-verdict { white-space:normal",
                'class="gname"',
            ):
                self.assertIn(marker, html)
            self.assertNotIn("slice(0, 10)", html)
            self.assertNotIn("https://", html)
            self.assertNotIn("__AL_BUNDLE__", html)

    def test_12_multi_project_registry_and_bundles(self) -> None:
        server, base, token = self._start_hub()
        with tempfile.TemporaryDirectory() as tmp:
            root_a = Path(tmp) / "alpha"
            root_b = Path(tmp) / "beta"
            root_a.mkdir()
            root_b.mkdir()
            _seed_project(root_a, "AlphaProject")
            _seed_project(root_b, "BetaProject")
            for root in (root_a, root_b):
                status, payload = _http_json(
                    base,
                    "/api/projects/register",
                    method="POST",
                    token=token,
                    body={"project_root": str(root)},
                )
                self.assertEqual(status, 200)
                self.assertTrue(payload["ok"])

            status, listing = _http_json(base, "/api/projects")
            self.assertEqual(status, 200)
            self.assertEqual(len(listing["projects"]), 2)

            for root in (root_a, root_b):
                project_id = load_baseline(root)["meta"]["project_id"]
                status, payload = _http_json(base, f"/api/projects/{project_id}/bundle")
                self.assertEqual(status, 200)
                self.assertTrue(payload["ok"])
                bundle = payload["bundle"]
                self.assertEqual(bundle["project_id"], project_id)
                self.assertIn("nodes", bundle["interactive_graph"])
                self.assertIn("edges", bundle["interactive_graph"])
                self.assertIn("flowchart", bundle["svgs"])
                self.assertIn("mindmap", bundle["svgs"])
                self.assertIn("flowchart", bundle["mermaids"])
                self.assertIn("mindmap", bundle["mermaids"])
                self.assertIn("workflows", bundle["forensics"])
                self.assertIn("prompts", bundle["forensics"])
                prompt_report = bundle["forensics"]["prompts"][0]
                self.assertIn("must_never_patterns", prompt_report)
                self.assertIn("skip_stock_check", prompt_report["must_never_patterns"])
            self.assertIsNotNone(server.server_port)

    def test_13_csrf_and_origin_rejection(self) -> None:
        _, base, token = self._start_hub()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_project(root)
            project_id = load_baseline(root)["meta"]["project_id"]
            register_project_in_hub(root)
            lock_path = f"/api/projects/{project_id}/lock"

            status, payload = _http_json(base, lock_path, method="POST", body={})
            self.assertEqual(status, 403)
            self.assertFalse(payload["ok"])

            status, payload = _http_json(base, lock_path, method="POST", token="wrong-token", body={})
            self.assertEqual(status, 403)
            self.assertFalse(payload["ok"])

            status, payload = _http_json(
                base,
                lock_path,
                method="POST",
                token=token,
                body={},
                origin="https://attacker.site",
            )
            self.assertEqual(status, 403)
            self.assertFalse(payload["ok"])

    def test_14_web_write_backs_lock_decide_focus_annotations(self) -> None:
        _, base, token = self._start_hub()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_project(root)
            project_id = load_baseline(root)["meta"]["project_id"]
            register_project_in_hub(root)

            status, payload = _http_json(
                base,
                f"/api/projects/{project_id}/lock",
                method="POST",
                token=token,
                body={"locked_by": "tc14", "baseline_version": "v1.0"},
            )
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["state"]["meta"]["baseline_lock"]["locked"])

            _, pamd_ok = propose_baseline_amendment(
                root,
                collection="workflows",
                target_id="WF-001",
                proposed_patch={"design_rationale": "M2 approved rationale"},
                reason="approve path",
                usage_logic_impact="no usage change",
            )
            status, decided = _http_json(
                base,
                f"/api/projects/{project_id}/amendments/{pamd_ok['id']}/decide",
                method="POST",
                token=token,
                body={"action": "approve", "comment": "同意升版"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(decided["pamd"]["status"], "approved")
            self.assertEqual(decided["state"]["meta"]["baseline_version"], "v1.1")
            self.assertTrue(decided["freshness"]["all_fresh"])
            mmd_path = root / ".anchorline" / "diagrams" / FLOWCHART_MMD_FILE
            svg_path = root / ".anchorline" / "diagrams" / FLOWCHART_FILE
            self.assertTrue(mmd_path.is_file() and svg_path.is_file())
            self.assertEqual(decided["freshness"]["diagrams"][FLOWCHART_MMD_FILE], "fresh")
            self.assertEqual(decided["freshness"]["diagrams"][FLOWCHART_FILE], "fresh")

            _, pamd_no = propose_baseline_amendment(
                root,
                collection="workflows",
                target_id="WF-001",
                proposed_patch={"design_rationale": "should not apply"},
                reason="reject path",
                usage_logic_impact="no usage change",
            )
            status, rejected = _http_json(
                base,
                f"/api/projects/{project_id}/amendments/{pamd_no['id']}/decide",
                method="POST",
                token=token,
                body={"action": "reject", "comment": "理由不充分，驳回重做"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(rejected["pamd"]["status"], "rejected")
            self.assertEqual(rejected["state"]["meta"]["baseline_version"], "v1.1")
            wf_after = next(w for w in load_baseline(root)["workflows"] if w["id"] == "WF-001")
            self.assertEqual(wf_after["design_rationale"], "M2 approved rationale")

            status, ann = _http_json(
                base,
                f"/api/projects/{project_id}/annotations",
                method="POST",
                token=token,
                body={
                    "target_id": "PRD-001",
                    "content": "网页端新增硬约束：不得删除审计锚点",
                    "severity": "must_obey",
                },
            )
            self.assertEqual(status, 200)
            self.assertTrue(ann["annotation"]["id"].startswith("ANN-"))
            state = load_baseline(root)
            self.assertTrue(any(a["id"] == ann["annotation"]["id"] for a in state["annotations"]))

            status, focus_res = _http_json(
                base,
                f"/api/projects/{project_id}/focus",
                method="POST",
                token=token,
                body={
                    "active_node_ids": ["PRD-001", "FN-001", "CD-001"],
                    "active_summary": "网页端切换到结账链路",
                    "immediate_next": ["补齐三线证据"],
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(focus_res["state"]["current_focus"]["active_summary"], "网页端切换到结账链路")

    def test_15_sse_connected_and_bundle_updated(self) -> None:
        _, base, _token = self._start_hub()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_project(root)
            project_id = load_baseline(root)["meta"]["project_id"]
            register_project_in_hub(root)

            events: queue.Queue[str] = queue.Queue()
            holder: dict[str, object] = {}
            stop = threading.Event()

            def reader() -> None:
                try:
                    with urllib.request.urlopen(
                        f"{base}/api/events?project={project_id}", timeout=12
                    ) as resp:
                        holder["resp"] = resp
                        while not stop.is_set():
                            raw = resp.readline()
                            if not raw:
                                break
                            line = raw.decode("utf-8", errors="replace").strip()
                            if line.startswith("event:"):
                                events.put(line.split(":", 1)[1].strip())
                except Exception as exc:  # pragma: no cover - surfaced through the queue
                    events.put(f"error:{exc}")

            thread = threading.Thread(target=reader, daemon=True)
            thread.start()
            try:
                first = events.get(timeout=6)
                self.assertEqual(first, "connected")
                upsert_annotation(
                    root,
                    target_id="PRD-001",
                    content="SSE 增量刷新探针",
                    severity="note",
                )
                second = events.get(timeout=4)
                self.assertEqual(second, "bundle_updated")
            finally:
                stop.set()
                resp = holder.get("resp")
                if resp is not None:
                    try:
                        resp.close()
                    except Exception:
                        pass
                thread.join(timeout=5)
            self.assertFalse(thread.is_alive())

    def test_16_web_console_static_interaction_anchors(self) -> None:
        html = render_hub_html([], "csrf-probe")
        hub_only = [
            'meta name="al-csrf"',
            "anchorline-hub-config",
            "project-select",
            "sse-status",
            "amend-jump",
            "X-AnchorLine-Token",
            "/api/events?project=",
            "instance_id",
            "projects_updated",
            "bundle_updated",
            "reqSeq",
            "history.replaceState",
            "BUNDLE = null",
            "尚未注册任何 AnchorLine 项目",
            "未找到项目",
            "项目基线损坏（HTTP 422）",
        ]
        shared_v3 = [
            'data-tab="roadmap"',
            'data-tab="architecture"',
            'data-tab="coupling"',
            'data-tab="audit"',
            'data-tab="vault"',
            'data-tab="docs"',
            "document.title",
            "当前为离线静态快照，请通过 http://127.0.0.1:18920 打开在线工作台执行写回",
            "window.__AL_WB_BRIDGE__",
            "svg-viewport",
            "wheel",
            "pointerdown",
            "pointermove",
            "pointerup",
            "fitCanvasToViewport",
            # TC-04: tree outline + Mermaid export + coupling protection + doc fallback
            "data-toggle-branch",
            "[-]",
            "[+]",
            "tree-view",
            "导出 Mermaid",
            ".mmd",
            "computeCoupledSet",
            "milestone_id",
            "coupled.size > 1",
            "companion_docs_text",
            "未在数据包中找到内联正文",
            "a.sha !== b.sha || a.lines !== b.lines",
            # TC-05: Tab 4 live changes/gates, Tab 5 diff & anti-regression, Tab 6 PAMD/ANN
            "changed_files",
            "in_focus_scope",
            "gate-pipeline",
            "PATH-01",
            "PATH-08",
            "side_by_side_diff",
            "diff-del",
            "diff-ins",
            "diff-rep",
            ".diff-del td.lt",
            "防复发典型反例",
            "anti-table",
            "history-select",
            "ref-filter-drift",
            "vault-card-",
            "scrollIntoView",
            "pamd-card",
            "批准升版定锁",
            "驳回重做",
            "annotation-form",
            "ann-severity",
            "data-pamd-comment",
            "UI_STATE.drafts",
            "@media (max-width: 900px)",
        ]
        for marker in hub_only + shared_v3:
            self.assertIn(marker, html)
        for legacy in ("tab-overview", "tab-canvas", "tab-reference"):
            self.assertNotIn(legacy, html)
        # The baseline removal must highlight the left column; the empty right column must stay neutral.
        self.assertNotIn(".diff-del td.rt", html)
        self.assertNotIn("slice(0, 14)", html)
        for bad in ("https://", "http://unpkg", "cdnjs", "googleapis"):
            self.assertNotIn(bad, html)

        offline = render_workbench_html({"initialized": False})
        self.assertNotIn('name="al-csrf"', offline)
        self.assertNotIn("anchorline-hub-config", offline)
        # Both online hub and offline snapshot share the exact same Version 3 workbench body.
        for marker in shared_v3:
            self.assertIn(marker, offline)
        self.assertNotIn(".diff-del td.rt", offline)

    def test_17_mcp_v2_tools_and_repo_strict_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "mcp_project"
            root.mkdir()
            _seed_project(root, "McpProject")
            env = os.environ.copy()
            env["ANCHORLINE_PROJECT_ROOT"] = str(root)
            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "ui://anchorline/capsule.html"}},
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "open_workbench", "arguments": {"project_root": str(root)}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "open_web_canvas",
                        "arguments": {"project_root": str(root), "open_browser": False},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "baseline_propose_amendment",
                        "arguments": {
                            "project_root": str(root),
                            "collection": "workflows",
                            "target_id": "WF-001",
                            "proposed_patch": {"design_rationale": "MCP proposal"},
                            "reason": "MCP tool probe",
                            "usage_logic_impact": "no usage change",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "baseline_annotate",
                        "arguments": {
                            "project_root": str(root),
                            "target_id": "GLOBAL",
                            "content": "MCP 批注探针",
                            "severity": "must_obey",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {
                        "name": "app_ensure_web_hub",
                        "arguments": {"project_root": str(root), "launch_browser": False},
                    },
                },
            ]
            stdin_bytes = ("\n".join(json.dumps(r) for r in requests) + "\n").encode("utf-8")
            hub_pid = 0
            try:
                proc = subprocess.run(
                    [sys.executable, str(REPO_ROOT / "scripts" / "run_mcp.py")],
                    input=stdin_bytes,
                    capture_output=True,
                    cwd=str(root),
                    env=env,
                    timeout=30,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
                lines = [json.loads(x) for x in proc.stdout.decode("utf-8").splitlines() if x.strip()]
                self.assertEqual(len(lines), 8)
                tools = lines[1]["result"]["tools"]
                names = {t["name"] for t in tools}
                for expected in (
                    "open_workbench",
                    "open_web_canvas",
                    "baseline_propose_amendment",
                    "baseline_annotate",
                    "app_refresh_capsule",
                    "app_ensure_web_hub",
                ):
                    self.assertIn(expected, names)

                ui_text = lines[2]["result"]["contents"][0]["text"]
                self.assertIn("<!DOCTYPE html>", ui_text)
                self.assertIn("app_ensure_web_hub", ui_text)
                self.assertIn("四轨双刻度诚实进度", ui_text)

                for idx in range(3, 8):
                    result = lines[idx]["result"]
                    self.assertFalse(result["isError"], result)
                hub_payload = lines[4]["result"]["structuredContent"]
                hub_pid = int(hub_payload["pid"])
                self.assertGreater(hub_pid, 0)
                self.assertIn("?project=", hub_payload["url"])
            finally:
                self._kill_pid(hub_pid)

            check = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "anchorline_cli.py"), "--root", str(REPO_ROOT), "check", "--strict"],
                capture_output=True,
                cwd=str(REPO_ROOT),
                timeout=120,
            )
            stdout = check.stdout.decode("utf-8", errors="replace")
            self.assertEqual(check.returncode, 0, stdout + check.stderr.decode("utf-8", errors="replace"))
            self.assertIn("8/8 PASS", stdout)
            self.assertIn("All Views Fresh : True", stdout)

    @staticmethod
    def _kill_pid(pid: int) -> None:
        if not pid:
            return
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return
        time.sleep(0.3)
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                check=False,
            )


if __name__ == "__main__":
    unittest.main()

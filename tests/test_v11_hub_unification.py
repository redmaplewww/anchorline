"""Regression & E2E verification suite for AnchorLine V1.1 Hub Unification & Anti-Bleed (TC-01..TC-10)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import anchorline
from anchorline import web_hub as web_hub_module
from anchorline.audit import audit_project_changes, collect_change_delta
from anchorline.diagrams import FLOWCHART_FILE, render_mindmap_mermaid, validate_svg_document
from anchorline.diagrams_v11 import render_rich_flowchart_svg, render_rich_mindmap_svg
from anchorline.docs_gen import _render_anti_regression, generate_companion_docs
from anchorline.schema import path_matches_pattern
from anchorline.session_trace import (
    _frames_from_audits,
    _scan_live_workspace_files,
    build_session_history_ledger,
    enrich_state_plain_metadata,
)
from anchorline.store import (
    BaselineError,
    decide_pending_amendment,
    init_project_baseline,
    load_baseline,
    lock_supreme_baseline,
    propose_baseline_amendment,
    register_project_in_hub,
    set_current_focus,
    upsert_annotation,
    upsert_batch,
)
from anchorline.web_hub import build_project_bundle, create_hub_server
from anchorline.web_hub_ui import render_hub_html
from anchorline.workbench import build_workbench_bundle, render_all_project_artifacts, render_workbench_html


def _seed_external_project(root: Path, name: str = "DemoExternal", *, with_philosophy: bool = False) -> dict:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "order.py").write_text("def place_order(sku: str) -> str:\n    return sku\n", encoding="utf-8")
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "tests" / "test_order.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    phil = {"headline": "自研思路", "lead": "核心理念：订单链路强一致"} if with_philosophy else None
    init_project_baseline(
        root,
        project_name=name,
        one_liner="外部示例项目：订单编排与库存校验",
        vision="确保外部项目展示自有内容且绝不串台 AnchorLine 文案。",
        sandbox_whitelist=["exp/**", "scratch/**"],
        product_design_philosophy=phil,
    )
    upsert_batch(
        root,
        {
            "boundaries": [
                {
                    "id": "BND-001",
                    "title": "禁止绕过库存校验",
                    "category": "business",
                    "rule": "下单前必须先校验库存",
                    "rationale": "防止超卖",
                    "forbidden_patterns": ["skip_stock_check"],
                },
                {
                    "id": "BND-002",
                    "title": "禁止外泄密钥",
                    "category": "security",
                    "rule": "不得硬编码 API Key",
                    "rationale": "安全合规",
                    "forbidden_patterns": [],
                },
            ],
            "milestones": [
                {
                    "id": "MS-01",
                    "title": "首期下单闭环",
                    "order": 1,
                    "goal": "打通下单与库存校验",
                    "exit_criteria": ["单测通过"],
                    "status": "active",
                }
            ],
            "product_nodes": [
                {
                    "id": "PRD-001",
                    "title": "用户提交商品订单",
                    "milestone_id": "MS-01",
                    "actor": "买家",
                    "user_goal": "一键提交订单并获得明确回执",
                    "entry_surface": "下单页",
                    "usage_logic": [
                        {
                            "step": 1,
                            "user_action": "点击提交订单",
                            "system_response": "校验库存并返回订单号",
                            "exit_state": "订单已创建",
                        }
                    ],
                    "non_goals": ["不做积分商城"],
                    "acceptance_criteria": ["返回合法订单号"],
                    "public_entrypoints": ["place_order(sku)"],
                    "status": "active",
                }
            ],
            "code_nodes": [
                {
                    "id": "CD-001",
                    "title": "订单核心服务模块",
                    "milestone_id": "MS-01",
                    "layer": "domain",
                    "owned_paths": ["src/order.py"],
                    "test_paths": ["tests/test_order.py"],
                    "entrypoints": ["src/order.py:place_order"],
                    "allowed_dependencies": [],
                    "forbidden_dependencies": [],
                    "status": "active",
                }
            ],
            "function_nodes": [
                {
                    "id": "FN-001",
                    "title": "库存校验与创建订单能力",
                    "milestone_id": "MS-01",
                    "summary": "校验 SKU 库存并原子创建订单",
                    "inputs": ["sku"],
                    "outputs": ["order_id"],
                    "state_transitions": ["draft -> created"],
                    "failure_recovery": ["库存不足返回明确错误"],
                    "product_ids": ["PRD-001"],
                    "code_ids": ["CD-001"],
                    "status": "active",
                }
            ],
        },
    )
    set_current_focus(
        root,
        active_node_ids=["PRD-001", "FN-001", "CD-001"],
        active_summary="推进首期下单闭环",
        immediate_next=["保留项A"],
    )
    render_all_project_artifacts(root)
    return load_baseline(root)


def _http_raw(base: str, path: str, *, method: str = "GET", token: str = "", body: dict | None = None) -> tuple[int, str]:
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Accept": "application/json,text/html"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-AnchorLine-Token"] = token
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


class V11HubUnificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_data = tempfile.TemporaryDirectory()
        self._old_data_dir = os.environ.get("ANCHORLINE_DATA_DIR")
        os.environ["ANCHORLINE_DATA_DIR"] = self._tmp_data.name

    def tearDown(self) -> None:
        if self._old_data_dir is None:
            os.environ.pop("ANCHORLINE_DATA_DIR", None)
        else:
            os.environ["ANCHORLINE_DATA_DIR"] = self._old_data_dir
        self._tmp_data.cleanup()

    def _start_hub(self):
        server = create_hub_server(port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def _stop() -> None:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.addCleanup(_stop)
        return server, f"http://127.0.0.1:{server.server_port}", server.csrf_token

    def test_tc01_external_project_zero_bleed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = _seed_external_project(root, "DemoExternal")
            enriched = enrich_state_plain_metadata(state)
            bundle = build_workbench_bundle(root)
            html = render_workbench_html(bundle)

            for forbidden in (
                "为什么 AnchorLine 要这样设计",
                "立项三维建线",
                "ZCode Worker (M1)",
                "schema.py · 数据结构与进度计算底座",
            ):
                self.assertNotIn(forbidden, html)
                self.assertNotIn(forbidden, json.dumps(enriched, ensure_ascii=False))

            cd1 = next(c for c in enriched["code_nodes"] if c["id"] == "CD-001")
            self.assertTrue(cd1.get("plain_summary"))
            self.assertNotEqual(cd1["plain_summary"], cd1["title"])

            sessions = build_session_history_ledger(root, enriched, bundle["metrics"])
            self.assertTrue(sessions)
            for s in sessions:
                self.assertNotIn("anchorline/schema.py", s.get("files", {}))

    def test_tc02_workspace_scan_pruning_sandbox_and_binary_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = _seed_external_project(root, "ScanDemo")
            (root / "scratch").mkdir(exist_ok=True)
            (root / "scratch" / "exp.py").write_text("x = 1\n", encoding="utf-8")
            (root / "node_modules" / "pkg").mkdir(parents=True, exist_ok=True)
            (root / "node_modules" / "pkg" / "index.js").write_text("module.exports = 1;\n", encoding="utf-8")
            (root / "dist").mkdir(exist_ok=True)
            (root / "dist" / "out.js").write_text("console.log(1);\n", encoding="utf-8")
            (root / "assets").mkdir(exist_ok=True)
            (root / "assets" / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00IHDR")
            (root / "data").mkdir(exist_ok=True)
            (root / "data" / "huge.txt").write_text("a" * (600 * 1024), encoding="utf-8")

            files = _scan_live_workspace_files(root, state)
            self.assertIn("src/order.py", files)
            self.assertNotIn("scratch/exp.py", files)
            self.assertNotIn("node_modules/pkg/index.js", files)
            self.assertNotIn("dist/out.js", files)
            self.assertNotIn("assets/logo.png", files)
            self.assertNotIn("data/huge.txt", files)

    def test_tc03_web_hub_v11_unified_canvas_and_html_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_external_project(root, "HubV11Demo", with_philosophy=True)
            bundle = build_project_bundle(root)
            self.assertTrue(bundle["ok"])
            self.assertIn('class="svg-node"', bundle["svgs"]["flowchart"])
            self.assertIn('data-node-id="PRD-001"', bundle["svgs"]["flowchart"])
            self.assertIn("hub-flowchart-arrow-", bundle["svgs"]["flowchart"])
            self.assertIsInstance(bundle.get("sessions"), list)
            self.assertTrue(bundle["sessions"])
            self.assertIsInstance(bundle.get("anchor_reconcile"), dict)
            self.assertIn("flowchart", bundle["mermaids"])
            self.assertIn("mindmap", bundle["mermaids"])
            self.assertIn("mindmap_tree", bundle["interactive_graph"])
            self.assertIn("README.md", bundle["companion_docs_text"])
            self.assertIn("labels", bundle)
            self.assertIn("status", bundle["labels"])

            html = render_hub_html([], "csrf-tc03")
            for marker in (
                "product_design_philosophy",
                'data-tab="roadmap"',
                'data-tab="architecture"',
                'data-tab="coupling"',
                'data-tab="audit"',
                'data-tab="vault"',
                'data-tab="docs"',
                "anchorline-hub-config",
                "project-select",
                "sse-status",
                "amend-jump",
                "X-AnchorLine-Token",
                "/api/events?project=",
                "document.title",
                "history.replaceState",
                "reqSeq",
                "fitCanvasToViewport",
                "svg-viewport",
            ):
                self.assertIn(marker, html)
            for legacy in ("tab-overview", "tab-canvas", "tab-reference"):
                self.assertNotIn(legacy, html)
            for bad in ("https://", "http://unpkg", "cdnjs", "googleapis"):
                self.assertNotIn(bad, html)

    def test_tc10_v3_template_single_pass_injection_and_dependency_boundary(self) -> None:
        html = render_hub_html([], 'csrf-probe<"&>')
        csrf_match = re.search(r'<meta name="al-csrf" content="([^"]*)">', html)
        self.assertIsNotNone(csrf_match)
        csrf_value = csrf_match.group(1)
        self.assertIn("&lt;", csrf_value)
        self.assertIn("&quot;", csrf_value)
        self.assertIn("&amp;", csrf_value)
        self.assertNotIn("<", csrf_value)

        html2 = render_hub_html(
            [{"project_id": "p1", "project_name": "Proj<1>"}],
            "tok",
            initial_project_id="__AL_PROJECTS__",
        )
        config_match = re.search(
            r'<script id="anchorline-hub-config" type="application/json">(.*?)</script>',
            html2,
            re.S,
        )
        self.assertIsNotNone(config_match)
        config = json.loads(config_match.group(1))
        self.assertEqual(config["mode"], "hub")
        self.assertEqual(config["initial_project_id"], "__AL_PROJECTS__")
        self.assertEqual(config["projects"][0]["project_name"], "Proj<1>")
        for tab in ("roadmap", "architecture", "coupling", "audit", "vault", "docs"):
            self.assertIn(f'data-tab="{tab}"', html2)
        for legacy in ("tab-overview", "tab-canvas", "tab-reference"):
            self.assertNotIn(legacy, html2)

        bundle = {
            "initialized": False,
            "source_sha256": "literal-source",
            "state": {"meta": {"project_name": "LiteralProbe"}},
            "literal": ["__WB_SHA__", "__SOURCE_SHA__", "__PAGE_TITLE__", "__EXTRA_JS__"],
        }
        workbench_html = render_workbench_html(bundle)
        data_match = re.search(
            r'<script id="anchorline-data" type="application/json">(.*?)</script>',
            workbench_html,
            re.S,
        )
        self.assertIsNotNone(data_match)
        embedded = json.loads(data_match.group(1))
        self.assertEqual(
            embedded["literal"],
            ["__WB_SHA__", "__SOURCE_SHA__", "__PAGE_TITLE__", "__EXTRA_JS__"],
        )
        meta_match = re.search(r'<meta name="anchorline-workbench" content="([^"]*)">', workbench_html)
        self.assertIsNotNone(meta_match)
        self.assertRegex(meta_match.group(1), r"^[0-9a-f]{64}$")

        for dead in ("web_hub_styles.py", "web_hub_canvas.py", "web_hub_audit_views.py"):
            self.assertFalse((REPO_ROOT / "anchorline" / dead).exists(), dead)

        import_pattern = re.compile(r"^\s*(?:from\s+\S+\s+import|import)\b.*\bweb_hub", re.MULTILINE)
        guarded = list((REPO_ROOT / "anchorline").glob("workbench*.py")) + [
            REPO_ROOT / "anchorline" / "docs_gen.py"
        ]
        for path in guarded:
            self.assertIsNone(import_pattern.search(path.read_text(encoding="utf-8")), str(path))

        fingerprint_files = set(web_hub_module.CODE_FINGERPRINT_FILES)
        for name in (
            "workbench.py",
            "workbench_bundle.py",
            "workbench_styles.py",
            "workbench_canvas_js.py",
            "workbench_views_core_js.py",
            "workbench_views_gov_js.py",
        ):
            self.assertIn(name, fingerprint_files)

    def test_tc11_v3_unified_bundle_and_anchor_drift_badge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_external_project(root, "UnifiedBundleDemo")
            upsert_batch(
                root,
                {
                    "workflows": [
                        {
                            "id": "WF-001",
                            "title": "下单主流程",
                            "trigger": "place_order 被调用",
                            "design_rationale": "库存必须先于扣款",
                            "invariants": ["库存校验先行"],
                            "history": [{"version": 1, "design_rationale": "旧版说明"}],
                            "steps": [],
                            "status": "active",
                        }
                    ],
                    "prompts": [
                        {
                            "id": "PRM-001",
                            "title": "下单守卫提示词",
                            "role": "system",
                            "design_rationale": "防止漏掉库存校验",
                            "canonical_text": "MUST_KEEP: stock_check\n",
                            "must_keep_invariants": ["stock_check"],
                            "source_binding": {"path": "src/order.py"},
                            "history": [{"version": 1, "canonical_text": "OLD"}],
                            "status": "active",
                        }
                    ],
                },
            )
            workbench_bundle = build_workbench_bundle(root)
            hub_bundle = build_project_bundle(root)

            for bundle in (workbench_bundle, hub_bundle):
                self.assertIn("pending_amendments", bundle["state"])
                self.assertIn("changed_files", bundle["live_audit"])
                self.assertIn("anchor_reconcile", bundle)
                self.assertIn("flowchart", bundle["mermaids"])
                self.assertIn("mindmap", bundle["mermaids"])
                self.assertIn("nodes", bundle["interactive_graph"])
                self.assertIn("edges", bundle["interactive_graph"])
            self.assertEqual(workbench_bundle["state"]["workflows"][0]["history"][0]["version"], 1)
            self.assertEqual(workbench_bundle["state"]["prompts"][0]["history"][0]["version"], 1)
            self.assertIn("documents", hub_bundle["companion_docs"])
            self.assertIn("README.md", hub_bundle["companion_docs"]["documents"])
            self.assertIn("README.md", hub_bundle["companion_docs_text"])
            self.assertTrue(hub_bundle["companion_docs_text"]["README.md"].strip())

            (root / "src" / "order.py").unlink()
            state_after = load_baseline(root)
            cd_node = next(c for c in state_after["code_nodes"] if c["id"] == "CD-001")
            cd_node["status"] = "implemented"
            upsert_batch(root, {"code_nodes": [cd_node]})
            render_all_project_artifacts(root)
            written_svg = (root / ".anchorline" / "diagrams" / FLOWCHART_FILE).read_text(encoding="utf-8")
            drifted_bundle = build_workbench_bundle(root)
            self.assertIn("⚠️", written_svg)
            self.assertIn("⚠️", drifted_bundle["svgs"]["flowchart"])

    def test_tc12_v3_focus_add_remove_preserves_summary_and_scope(self) -> None:
        _, base, token = self._start_hub()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_external_project(root, "FocusGuardDemo")
            project_id = load_baseline(root)["meta"]["project_id"]
            register_project_in_hub(root)
            set_current_focus(
                root,
                active_node_ids=["PRD-001"],
                active_summary="保留摘要",
                editing_scope_paths=["src/**"],
            )

            status, raw = _http_raw(
                base,
                f"/api/projects/{project_id}/focus",
                method="POST",
                token=token,
                body={"active_node_ids": ["CD-001"], "mode": "add"},
            )
            self.assertEqual(status, 200, raw)
            focus = json.loads(raw)["state"]["current_focus"]
            self.assertEqual(focus["active_node_ids"], ["PRD-001", "CD-001"])
            self.assertEqual(focus["active_summary"], "保留摘要")
            self.assertEqual(focus["editing_scope_paths"], ["src/**"])

            for bad_body in (
                {"active_node_ids": ["WF-001"], "mode": "add"},
                {"active_node_ids": ["BND-001"], "mode": "add"},
                {"active_node_ids": ["CD-001"], "mode": "replace", "editing_scope_paths": []},
                {"active_node_ids": ["PRD-001", "CD-001"], "mode": "remove"},
            ):
                status, raw = _http_raw(
                    base,
                    f"/api/projects/{project_id}/focus",
                    method="POST",
                    token=token,
                    body=bad_body,
                )
                self.assertEqual(status, 400, raw)
                self.assertFalse(json.loads(raw)["ok"])

            unchanged = load_baseline(root)["current_focus"]
            self.assertEqual(unchanged["active_node_ids"], ["PRD-001", "CD-001"])
            self.assertEqual(unchanged["editing_scope_paths"], ["src/**"])
            self.assertEqual(unchanged["active_summary"], "保留摘要")

    def test_tc13_session_trace_history_priority_and_docs_gen_arc(self) -> None:
        live_files = {
            "src/order.py": {"lines": 99, "sha": "live-sha", "symbols": ["live"], "code_ids": ["CD-001"]}
        }
        audits = [
            {
                "id": "AUD-1",
                "created_at": "2026-01-01T00:00:00",
                "summary": "historical snapshot",
                "changed_files": [
                    {
                        "path": "src/order.py",
                        "status": "M",
                        "sha": "hist-sha-1",
                        "lines": 42,
                        "symbols": ["place_order"],
                        "mapped_code_ids": ["CD-001"],
                    }
                ],
            },
            {
                "id": "AUD-2",
                "created_at": "2026-01-02T00:00:00",
                "summary": "delete snapshot",
                "changed_files": [{"path": "src/order.py", "status": "D"}],
            },
        ]
        frames = _frames_from_audits(audits, live_files)
        self.assertEqual(frames[0]["files"]["src/order.py"]["sha"], "hist-sha-1")
        self.assertEqual(frames[0]["files"]["src/order.py"]["lines"], 42)
        self.assertNotIn("src/order.py", frames[1]["files"])

        rendered = "\n".join(
            _render_anti_regression(
                {"anti_regression_cases": [{"id": "ARC-01", "title": "防越界", "expected_guard": "必须拦截"}]}
            )
        )
        self.assertIn("ARC-01", rendered)
        self.assertIn("必须拦截", rendered)

    def test_tc04_diagrams_v11_many_boundaries_validation_and_mermaid_indent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_external_project(root, "ManyBndDemo")
            extra_bnds = [
                {
                    "id": f"BND-00{i}",
                    "title": f"红线约束 {i}",
                    "category": "architecture",
                    "rule": f"必须遵守第 {i} 条架构边界",
                    "rationale": "防架构腐化",
                    "forbidden_patterns": [],
                }
                for i in range(3, 7)
            ]
            upsert_batch(root, {"boundaries": extra_bnds})
            state = enrich_state_plain_metadata(load_baseline(root))

            flow_svg = render_rich_flowchart_svg(state, slug="tc04-flow")
            for i in range(1, 7):
                self.assertIn(f"BND-00{i}", flow_svg)
            ok_f, issues_f = validate_svg_document(flow_svg)
            self.assertTrue(ok_f, issues_f)

            mm_svg = render_rich_mindmap_svg(state, slug="tc04-mm")
            ok_m, issues_m = validate_svg_document(mm_svg)
            self.assertTrue(ok_m, issues_m)

            mmd = render_mindmap_mermaid(state)
            leaf_lines = [ln for ln in mmd.splitlines() if any(tok in ln for tok in ("PRD-001", "FN-001", "CD-001", "BND-001"))]
            self.assertTrue(leaf_lines)
            for ln in leaf_lines:
                self.assertTrue(ln.startswith("      ") and not ln.startswith("       "), f"Expected 6-space indent: {ln!r}")

    def test_tc05_web_hub_xss_health_fingerprint_and_corrupt_json_422(self) -> None:
        _, base, _token = self._start_hub()
        status, html = _http_raw(base, "/?project=%3C/script%3E%3Cimg%20src=x%3E")
        self.assertEqual(status, 200)
        self.assertNotIn("</script><img", html)

        status_h, raw_h = _http_raw(base, "/api/health")
        self.assertEqual(status_h, 200)
        health = json.loads(raw_h)
        self.assertTrue(health["ok"])
        for key in ("version", "code_fingerprint", "instance_id", "data_dir"):
            self.assertTrue(health.get(key), f"Missing health key: {key}")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = _seed_external_project(root, "CorruptTest")
            pid = state["meta"]["project_id"]
            register_project_in_hub(root, state)
            (root / ".anchorline" / "baseline.json").write_text("{broken json", encoding="utf-8")
            status_b, raw_b = _http_raw(base, f"/api/projects/{pid}/bundle")
            self.assertIn(status_b, (400, 422))
            payload = json.loads(raw_b)
            self.assertFalse(payload.get("ok"))

    def test_tc06_focus_preserve_lock_idempotency_and_reject_comment_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_external_project(root, "WriteGuardDemo")
            set_current_focus(root, active_node_ids=["PRD-001"], active_summary="仅切焦点")
            st = load_baseline(root)
            self.assertEqual(st["current_focus"]["next_direction"]["immediate_next"], ["保留项A"])

            lock_supreme_baseline(root, baseline_version="v1.0", locked_by="owner")
            with self.assertRaises(BaselineError):
                lock_supreme_baseline(root, baseline_version="v1.0", locked_by="owner")

            _, pamd = propose_baseline_amendment(
                root,
                collection="product_nodes",
                target_id="PRD-001",
                proposed_patch={"user_goal": "更新目标"},
                reason="测试驳回校验",
                usage_logic_impact="无破坏",
            )
            with self.assertRaises(BaselineError):
                decide_pending_amendment(root, pamd_id=pamd["id"], action="reject", comment="   ")

    def test_tc07_glob_path02_edited_chinese_git_and_history_guards(self) -> None:
        self.assertTrue(path_matches_pattern("src/a.py", "src/**/*.py"))
        self.assertTrue(path_matches_pattern("a.py", "**/*.py"))
        self.assertTrue(path_matches_pattern("src/a.py", "src/**/*"))
        self.assertTrue(path_matches_pattern("src/a/b.py", "src/*/*"))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_external_project(root, "AuditGuardDemo")
            svg_p = root / ".anchorline" / "diagrams" / FLOWCHART_FILE
            svg_p.write_text(svg_p.read_text(encoding="utf-8") + "\n<!-- manual edit -->\n", encoding="utf-8")
            audit_res = audit_project_changes(root, diff_scope="working", record_to_ledger=False)
            gate_map = {g["id"]: g["status"] for g in audit_res["gate_results"]}
            self.assertEqual(gate_map["PATH-02"], "FAIL")

            lock_supreme_baseline(root, baseline_version="v1.0", locked_by="owner")
            for bad_patch in ({"id": "PRD-999"}, {"history": []}):
                with self.assertRaises(BaselineError):
                    propose_baseline_amendment(
                        root,
                        collection="product_nodes",
                        target_id="PRD-001",
                        proposed_patch=bad_patch,
                        reason="bad patch",
                        usage_logic_impact="none",
                    )

            for i in range(2):
                _, p = propose_baseline_amendment(
                    root,
                    collection="product_nodes",
                    target_id="PRD-001",
                    proposed_patch={"user_goal": f"目标升级 {i}"},
                    reason=f"第 {i + 1} 次升版",
                    usage_logic_impact="无破坏",
                )
                decide_pending_amendment(root, pamd_id=p["id"], action="approve", comment="同意")
            prd = next(x for x in load_baseline(root)["product_nodes"] if x["id"] == "PRD-001")
            self.assertGreaterEqual(len(prd.get("history", [])), 2)
            for h in prd["history"]:
                if isinstance(h.get("snapshot"), dict):
                    self.assertNotIn("history", h["snapshot"])

        with tempfile.TemporaryDirectory() as gtmp:
            groot = Path(gtmp)
            subprocess.run(["git", "init"], cwd=str(groot), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(groot), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(groot), check=True, capture_output=True)
            cn_dir = groot / "中文模块"
            cn_dir.mkdir(parents=True, exist_ok=True)
            cn_file = cn_dir / "核心.py"
            cn_file.write_text("def run():\n    return 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=str(groot), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=str(groot), check=True, capture_output=True)
            cn_file.write_text("def run():\n    return 2\n", encoding="utf-8")
            delta = collect_change_delta(groot, diff_scope="working")
            paths = [e["path"] for e in delta.get("changed_files", [])]
            self.assertIn("中文模块/核心.py", paths)

    def test_tc08_philosophy_lifecycle_and_sandbox_init(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = _seed_external_project(root, "PhilDemo", with_philosophy=True)
            self.assertIn("exp/**", state["meta"]["sandbox_whitelist"])
            generate_companion_docs(root, state)
            doc00 = (root / ".anchorline" / "docs" / "00-SUPREME-BASELINE.md").read_text(encoding="utf-8")
            self.assertIn("自研思路", doc00)

            lock_supreme_baseline(root, baseline_version="v1.0", locked_by="owner")
            _, pamd = propose_baseline_amendment(
                root,
                collection="product_design_philosophy",
                target_id="product_design_philosophy",
                proposed_patch={"lead": "升级后的核心理念"},
                reason="演进产品思路",
                usage_logic_impact="产品定位更清晰",
            )
            decide_pending_amendment(root, pamd_id=pamd["id"], action="approve", comment="批准演进")
            updated = load_baseline(root)
            self.assertEqual(updated["product_design_philosophy"]["lead"], "升级后的核心理念")

            _, ann = upsert_annotation(
                root,
                target_id="product_design_philosophy",
                content="设计思路演进前必须核对三线指标",
                severity="must_obey",
            )
            self.assertTrue(ann["id"].startswith("ANN-"))

    def test_tc09_skills_version_and_self_baseline_sync(self) -> None:
        self.assertEqual(anchorline.__version__, "1.2.0")
        arch_skill = (REPO_ROOT / "skills" / "anchorline-architect" / "SKILL.md").read_text(encoding="utf-8")
        gov_skill = (REPO_ROOT / "skills" / "anchorline-governor" / "SKILL.md").read_text(encoding="utf-8")
        mcp_src = (REPO_ROOT / "anchorline" / "mcp_server.py").read_text(encoding="utf-8")
        for tok in ("short_title", "plain_summary", "product_design_philosophy", "sandbox_whitelist"):
            self.assertIn(tok, arch_skill)
        self.assertIn("product_design_philosophy", gov_skill)
        self.assertIn("plain_summary", gov_skill)
        v3_tabs = (
            "主线进度与航向",
            "架构图与导图",
            "产品设计思路与三维耦合",
            "改动冲击与 Session 追溯",
            "参照排障库",
            "红线·变更单·证据",
        )
        for text in (arch_skill, gov_skill):
            for stale in ("five-view", "五视图", "五大交互画布", "改动体检与变更单审批台"):
                self.assertNotIn(stale, text)
            for tab_name in v3_tabs:
                self.assertIn(tab_name, text)
            self.assertIn("127.0.0.1:18920", text)
            self.assertIn("WORKBENCH.html", text)
            self.assertIn("Corner HUD", text)
        for stale in ("五视图", "五大交互画布"):
            self.assertNotIn(stale, mcp_src)
        self_data = (REPO_ROOT / "scripts" / "self_baseline_data.py").read_text(encoding="utf-8")
        self.assertIn("SELF_PRODUCT_DESIGN_PHILOSOPHY", self_data)

    def test_tc11_v2_finalized_workbench_skills_and_portable_bundle(self) -> None:
        from anchorline.cli import install_plugin_bundle

        arch_skill = (REPO_ROOT / "skills" / "anchorline-architect" / "SKILL.md").read_text(encoding="utf-8")
        gov_skill = (REPO_ROOT / "skills" / "anchorline-governor" / "SKILL.md").read_text(encoding="utf-8")
        required = (
            "本轮重点审核台",
            "架构全景画布",
            "全量基线底账",
            "source-preview-drawer",
            "审核聚光灯",
            "本 Session 上一轮",
            "invariants",
            "test_anchors",
            "runtime/scripts/anchorline_cli.py",
        )
        for text in (arch_skill, gov_skill):
            for token in required:
                self.assertIn(token, text)
            self.assertNotIn("六标签", text)

        for rel in ("README.md", "anchorline/mcp_server.py", "anchorline/web_hub_views.py"):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for stale in ("五视图", "六标签"):
                self.assertNotIn(stale, text, f"{stale} must not appear in {rel}")

        src_arch = REPO_ROOT / "skills" / "anchorline-architect" / "SKILL.md"
        src_gov = REPO_ROOT / "skills" / "anchorline-governor" / "SKILL.md"
        with tempfile.TemporaryDirectory() as tmp_skills, tempfile.TemporaryDirectory() as tmp_agy:
            install_plugin_bundle("skills", tmp_skills)
            install_plugin_bundle("antigravity", tmp_agy)
            skills_root, agy_root = Path(tmp_skills), Path(tmp_agy)

            installed_arch = skills_root / "anchorline-architect" / "SKILL.md"
            installed_gov = skills_root / "anchorline-governor" / "SKILL.md"
            self.assertTrue(installed_arch.is_file())
            self.assertTrue(installed_gov.is_file())
            self.assertEqual(installed_arch.read_text(encoding="utf-8"), src_arch.read_text(encoding="utf-8"))
            self.assertEqual(installed_gov.read_text(encoding="utf-8"), src_gov.read_text(encoding="utf-8"))
            self.assertTrue((skills_root / "anchorline-architect" / "agents" / "openai.yaml").is_file())
            portable = skills_root / "anchorline-architect" / "runtime" / "scripts" / "anchorline_cli.py"
            self.assertTrue(portable.is_file())
            agy_arch = agy_root / "skills" / "anchorline-architect" / "SKILL.md"
            self.assertTrue(agy_arch.is_file())
            self.assertEqual(agy_arch.read_text(encoding="utf-8"), src_arch.read_text(encoding="utf-8"))

            run = subprocess.run(
                [sys.executable, str(portable), "--help"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                cwd=str(skills_root),
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("usage", (run.stdout + run.stderr).lower())


if __name__ == "__main__":
    unittest.main()

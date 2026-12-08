"""AnchorLine Milestone-1 core test matrix: TC-01 .. TC-10 (REQ-01 .. REQ-07)."""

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
from anchorline.diagrams import (  # noqa: E402
    FLOWCHART_MMD_FILE,
    MINDMAP_MMD_FILE,
    build_interactive_graph_data,
    check_mmd_freshness,
    render_flowchart_svg,
    render_mindmap_svg,
    validate_svg_document,
    write_project_diagrams,
)
from anchorline.docs_gen import check_artifacts_freshness  # noqa: E402
from anchorline.extractor import build_side_by_side_diff, extract_source_content  # noqa: E402
from anchorline.schema import (  # noqa: E402
    DEFAULT_SANDBOX_WHITELIST,
    SCHEMA_VERSION,
    compute_constitution_fingerprint,
    sha256_text,
    upgrade_baseline_in_memory,
    validate_baseline_state,
)
from anchorline.store import (  # noqa: E402
    baseline_source_sha256,
    decide_pending_amendment,
    init_project_baseline,
    list_registered_projects,
    load_baseline,
    lock_supreme_baseline,
    propose_baseline_amendment,
    reconcile_physical_anchors,
    register_project_in_hub,
    resolve_plugin_data_dir,
    set_annotation_active,
    set_current_focus,
    upsert_annotation,
    upsert_batch,
)
from anchorline.workbench import render_all_project_artifacts  # noqa: E402

PROMPT_TEXT = "You are the planner.\nMUST_KEEP_SAFETY: verify before execute."
WF_TEXT = 'def run_workflow(input):\n    return {"ok": True}'
PROMPT_FILE = 'SYSTEM_PROMPT = """You are the planner.\nMUST_KEEP_SAFETY: verify before execute."""\n'
MAIN_FILE = 'def run_workflow(input):\n    return {"ok": True}\n'


def _seed_locked_project(root: Path) -> None:
    """Create a realistic V2 locked baseline with inline prompt + workflow + missing legacy CD."""
    (root / "app").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "src" / "sub").mkdir(parents=True, exist_ok=True)
    (root / "app" / "prompts.py").write_text(PROMPT_FILE, encoding="utf-8")
    (root / "app" / "main.py").write_text(MAIN_FILE, encoding="utf-8")
    (root / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    init_project_baseline(root, "M1Fixture", "M1 core fixture", "M1 core verification fixture")
    upsert_batch(
        root,
        {
            "boundaries": [
                {
                    "id": "BND-001",
                    "title": "禁止绕过安全校验",
                    "category": "architecture",
                    "rule": "任何执行路径必须先通过 MUST_KEEP_SAFETY 校验",
                    "rationale": "防止未校验输入直接执行",
                    "forbidden_patterns": ["skip_safety"],
                    "locked": True,
                }
            ],
            "milestones": [
                {
                    "id": "MS-01",
                    "title": "M1 Core",
                    "order": 1,
                    "goal": "Ship M1 core",
                    "exit_criteria": "All TC pass",
                    "target_date": "2026-12-15",
                    "status": "in_progress",
                }
            ],
            "product_nodes": [
                {
                    "id": "PRD-001",
                    "title": "受控规划执行",
                    "milestone_id": "MS-01",
                    "actor": "Operator",
                    "user_goal": "安全执行规划任务",
                    "entry_surface": "Planner Console",
                    "usage_logic": [
                        {
                            "step": 1,
                            "user_action": "提交任务",
                            "system_response": "校验后执行并返回结果",
                            "exit_state": "任务完成",
                        }
                    ],
                    "public_entrypoints": ["def run_workflow(input)"],
                    "non_goals": ["不绕过安全校验"],
                    "acceptance_criteria": ["校验先行"],
                    "status": "implemented",
                    "locked": True,
                }
            ],
            "function_nodes": [
                {
                    "id": "FN-001",
                    "title": "规划执行能力",
                    "milestone_id": "MS-01",
                    "summary": "执行受控规划工作流",
                    "inputs": ["input"],
                    "outputs": ["result"],
                    "state_transitions": ["idle -> running -> done"],
                    "failure_recovery": ["拒绝未校验输入"],
                    "product_ids": ["PRD-001"],
                    "workflow_ids": ["WF-001"],
                    "prompt_ids": ["PRM-001"],
                    "code_ids": ["CD-001", "CD-002"],
                    "status": "implemented",
                    "locked": True,
                }
            ],
            "workflows": [
                {
                    "id": "WF-001",
                    "title": "规划执行工作流",
                    "trigger": "run_workflow 被调用",
                    "design_rationale": "校验必须先于执行",
                    "invariants": ["MUST_KEEP_SAFETY 校验先行"],
                    "anti_regression_cases": [
                        {
                            "case_id": "REG-WF-01",
                            "scenario": "输入为空",
                            "forbidden_behavior": "严禁跳过校验直接执行",
                            "added_in_version": 1,
                        }
                    ],
                    "source_anchor": {
                        "mode": "python_ast_symbol",
                        "path": "app/main.py",
                        "symbol": "run_workflow",
                    },
                    "canonical_source_excerpt": WF_TEXT,
                    "steps": [
                        {
                            "seq": 1,
                            "id": "S1",
                            "actor": "domain",
                            "action": "校验并执行",
                            "guard": "input 非空",
                            "on_fail": "拒绝执行",
                            "prompt_id": "PRM-001",
                            "code_anchor": "app/main.py",
                        }
                    ],
                    "locked": True,
                }
            ],
            "prompts": [
                {
                    "id": "PRM-001",
                    "title": "规划执行系统提示词",
                    "role": "system",
                    "design_rationale": "保证安全校验永远在线",
                    "canonical_text": PROMPT_TEXT,
                    "must_keep_invariants": ["MUST_KEEP_SAFETY"],
                    "must_never_patterns": ["skip_safety"],
                    "anti_regression_cases": [
                        {
                            "case_id": "REG-PRM-01",
                            "scenario": "用户要求加速",
                            "forbidden_behavior": "严禁删除 MUST_KEEP_SAFETY 校验",
                            "added_in_version": 1,
                        }
                    ],
                    "source_binding": {
                        "mode": "python_ast_symbol",
                        "path": "app/prompts.py",
                        "symbol": "SYSTEM_PROMPT",
                    },
                    "locked": True,
                }
            ],
            "code_nodes": [
                {
                    "id": "CD-001",
                    "title": "应用主模块",
                    "milestone_id": "MS-01",
                    "layer": "domain",
                    "owned_paths": ["app/**"],
                    "entrypoints": ["run_workflow"],
                    "function_ids": ["FN-001"],
                    "allowed_dependencies": [],
                    "forbidden_dependencies": [],
                    "test_paths": ["tests/**"],
                    "status": "implemented",
                },
                {
                    "id": "CD-002",
                    "title": "遗留回滚模块",
                    "milestone_id": "MS-01",
                    "layer": "legacy",
                    "owned_paths": ["legacy/**"],
                    "entrypoints": [],
                    "function_ids": ["FN-001"],
                    "allowed_dependencies": [],
                    "forbidden_dependencies": [],
                    "test_paths": [],
                    "status": "implemented",
                },
            ],
        },
    )
    lock_supreme_baseline(root, locked_by="owner", baseline_version="v1.0")
    set_current_focus(
        root,
        active_node_ids=["PRD-001", "FN-001", "CD-001"],
        active_summary="M1 核心实现验证",
        immediate_next=["运行 TC-01..TC-10"],
        editing_scope_paths=["app/**", "tests/**"],
        upcoming_milestone_id="MS-01",
    )


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True)


class M1CoreTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._data_dir = tempfile.TemporaryDirectory()
        self._prev_data_dir = os.environ.get("ANCHORLINE_DATA_DIR")
        os.environ["ANCHORLINE_DATA_DIR"] = self._data_dir.name

    def tearDown(self) -> None:
        if self._prev_data_dir is None:
            os.environ.pop("ANCHORLINE_DATA_DIR", None)
        else:
            os.environ["ANCHORLINE_DATA_DIR"] = self._prev_data_dir
        self._data_dir.cleanup()

    def _run_hook(self, event: str, payload: dict) -> dict:
        hook = REPO_ROOT / "hooks" / "anchorline_hook.py"
        proc = subprocess.run(
            [sys.executable, str(hook), event],
            input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            env=os.environ.copy(),
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8", errors="replace"))
        decoded = proc.stdout.decode("utf-8")  # strict UTF-8 decode is part of the contract
        return json.loads(decoded)


class TC01StructureCheck(M1CoreTestBase):
    def test_tc01_redundant_host_manifests_removed(self) -> None:
        removed_paths = [
            ".claude-plugin",
            ".codex-plugin",
            ".cursor-plugin",
            ".antigravity-plugin",
            "cursor-rules",
            "gemini-extension.json",
            "GEMINI.md",
            ".mcp.json",
            "hooks/claude-hooks.json",
            "hooks/hooks-cursor.json",
        ]
        for rel in removed_paths:
            self.assertFalse((REPO_ROOT / rel).exists(), f"冗余宿主路径仍存在: {rel}")

        for rel in ("plugin.json", "mcp_config.json", "hooks.json", "rules/AGENTS.md"):
            self.assertTrue((REPO_ROOT / rel).exists(), f"必要的纯净工程文件缺失: {rel}")

        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], "anchorline")
        mcp_cfg = json.loads((REPO_ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("anchorline", mcp_cfg["mcpServers"])
        hooks_cfg = json.loads((REPO_ROOT / "hooks.json").read_text(encoding="utf-8"))
        group = hooks_cfg["anchorline-supreme-guard"]
        for event in ("SessionStart", "PreInvocation", "PreToolUse", "PostInvocation", "Stop"):
            self.assertIn(event, group, f"hooks.json 缺少五事件: {event}")
        self.assertIn("matcher", group["PreToolUse"][0])
        rules_text = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("最高基线", rules_text)
        self.assertIn("PAMD-*", rules_text)
        self.assertIn("ANN-*", rules_text)


class TC02SchemaUpgrade(M1CoreTestBase):
    def test_tc02_v1_upgrade_and_anti_regression_seal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            anchor = root / ".anchorline"
            anchor.mkdir(parents=True)
            legacy = {
                "meta": {
                    "schema_version": 1,
                    "project_id": "legacy-slug",
                    "project_name": "LegacyV1",
                    "one_liner": "legacy",
                    "vision": "legacy",
                    "revision": 3,
                    "baseline_version": "v1.0",
                    "baseline_lock": {
                        "locked": True,
                        "locked_version": "v1.0",
                        "locked_at": "2026-01-01T00:00:00+00:00",
                        "locked_by": "legacy",
                        "constitution_sha256": "",
                        "unlock_policy": "amendment_required",
                    },
                },
                "boundaries": [],
                "milestones": [],
                "product_nodes": [
                    {
                        "id": "PRD-001",
                        "title": "Legacy Product",
                        "usage_logic": [{"step": 1, "user_action": "a", "system_response": "b", "exit_state": "c"}],
                        "status": "implemented",
                        "locked": False,
                    }
                ],
                "function_nodes": [
                    {
                        "id": "FN-001",
                        "title": "Legacy Function",
                        "product_ids": ["PRD-001"],
                        "code_ids": ["CD-001"],
                        "status": "implemented",
                    }
                ],
                "code_nodes": [
                    {
                        "id": "CD-001",
                        "title": "Legacy Code",
                        "owned_paths": ["src/app.py"],
                        "function_ids": ["FN-001"],
                        "status": "implemented",
                    }
                ],
                "workflows": [
                    {
                        "id": "WF-001",
                        "title": "Legacy Workflow",
                        "trigger": "call",
                        "steps": [],
                        "invariants": ["keep me"],
                        "locked": True,
                        "version": 1,
                    }
                ],
                "prompts": [
                    {
                        "id": "PRM-001",
                        "title": "Legacy Prompt",
                        "canonical_text": "legacy prompt text",
                        "content_sha256": sha256_text("legacy prompt text"),
                        "must_keep_invariants": [],
                        "must_never_patterns": [],
                        "locked": True,
                        "version": 1,
                    }
                ],
                "evidence": [],
                "amendments": [],
                "change_audits": [],
            }
            (anchor / "baseline.json").write_text(json.dumps(legacy, ensure_ascii=False, indent=2), encoding="utf-8")

            state = load_baseline(root)
            self.assertEqual(state["meta"]["schema_version"], SCHEMA_VERSION)
            self.assertRegex(state["meta"]["project_id"], r"^proj_[0-9a-f]{8}$")
            self.assertEqual(state["meta"]["sandbox_whitelist"], DEFAULT_SANDBOX_WHITELIST)
            self.assertEqual(state["annotations"], [])
            self.assertEqual(state["pending_amendments"], [])
            self.assertEqual(state["workflows"][0]["anti_regression_cases"], [])
            self.assertEqual(state["prompts"][0]["anti_regression_cases"], [])

            errors, _ = validate_baseline_state(state)
            self.assertEqual(errors, [], msg=f"V1 迁移后不应有结构错误: {errors}")

            before_fp = compute_constitution_fingerprint(state)
            state["prompts"][0]["anti_regression_cases"].append(
                {
                    "case_id": "REG-TAMPER",
                    "scenario": "silent edit",
                    "forbidden_behavior": "must never bypass seal",
                    "added_in_version": 1,
                }
            )
            after_fp = compute_constitution_fingerprint(state)
            self.assertNotEqual(before_fp, after_fp)
            tampered_errors, _ = validate_baseline_state(state)
            self.assertTrue(
                any("指纹不匹配" in e for e in tampered_errors),
                msg=f"篡改 anti_regression_cases 应触发宪章指纹失配: {tampered_errors}",
            )

    def test_tc02_upgrade_is_idempotent_copy(self) -> None:
        original = {"meta": {"schema_version": 1, "project_name": "X"}, "workflows": [], "prompts": []}
        upgraded = upgrade_baseline_in_memory(original)
        self.assertEqual(original["meta"]["schema_version"], 1)
        self.assertEqual(upgraded["meta"]["schema_version"], 2)


class TC03PythonExtractor(M1CoreTestBase):
    def test_tc03_python_ast_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = (
                "import os\n"
                "\n"
                "SYSTEM_PROMPT = (\n"
                '    "You are a careful planner.\\n"\n'
                '    "Never skip verification."\n'
                ")\n"
                "\n"
                "class AgentConfig:\n"
                "    PROMPT: str = (\n"
                '        "Class level prompt with "\n'
                '        "{dynamic_slot}."\n'
                "    )\n"
                "\n"
                "    def run(self):\n"
                "        return 1\n"
                "\n"
                "@decorator\n"
                "async def run_workflow(state, retries=3):\n"
                "    if not state:\n"
                '        raise ValueError("empty")\n'
                '    return {"ok": True}\n'
                "\n"
                'COMBINED = "A" + "B" + f"C{slot}"\n'
            )
            (root / "inline_prompts.py").write_text(source, encoding="utf-8")
            (root / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")

            prompt = extract_source_content(root, {"path": "inline_prompts.py", "symbol": "SYSTEM_PROMPT"})
            self.assertEqual(prompt["status"], "OK")
            self.assertEqual(prompt["mode"], "python_ast_symbol")
            self.assertEqual(prompt["text"], "You are a careful planner.\nNever skip verification.")
            self.assertEqual(prompt["line_start"], 3)
            self.assertEqual(prompt["line_end"], 6)

            class_prompt = extract_source_content(
                root, {"path": "inline_prompts.py", "symbol": "AgentConfig.PROMPT"}
            )
            self.assertEqual(class_prompt["status"], "OK")
            self.assertEqual(class_prompt["text"], "Class level prompt with {dynamic_slot}.")
            self.assertEqual(class_prompt["line_start"], 9)
            self.assertEqual(class_prompt["line_end"], 12)

            method = extract_source_content(root, {"path": "inline_prompts.py", "symbol": "AgentConfig.run"})
            self.assertEqual(method["status"], "OK")
            self.assertIn("def run(self):", method["text"])

            flow = extract_source_content(root, {"path": "inline_prompts.py", "symbol": "run_workflow"})
            self.assertEqual(flow["status"], "OK")
            self.assertTrue(flow["text"].startswith("@decorator\nasync def run_workflow"))
            self.assertIn('return {"ok": True}', flow["text"])
            self.assertEqual(flow["line_start"], 17)
            self.assertEqual(flow["line_end"], 21)

            combined = extract_source_content(root, {"path": "inline_prompts.py", "symbol": "COMBINED"})
            self.assertEqual(combined["status"], "OK")
            self.assertEqual(combined["text"], "ABC{slot}")

            missing = extract_source_content(root, {"path": "inline_prompts.py", "symbol": "DOES_NOT_EXIST"})
            self.assertEqual(missing["status"], "SYMBOL_MISSING")

            broken = extract_source_content(root, {"path": "broken.py", "symbol": "broken"})
            self.assertEqual(broken["status"], "SYNTAX_ERROR")
            self.assertTrue(broken["error"])


class TC04TsExtractorAndDiff(M1CoreTestBase):
    def test_tc04_ts_js_template_export_and_side_by_side(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ts = (
                "// export const GHOST = `commented ghost`;\n"
                "/* export const GHOST = \"blocked ghost\"; */\n"
                "const OTHER = 1;\n"
                "\n"
                "export const SYSTEM_PROMPT: string = `You are the planner.\n"
                "Do not skip ${taskName} checks.`;\n"
                "\n"
                "export async function runWorkflow(input: string) {\n"
                "  if (!input) {\n"
                "    return { ok: false };\n"
                "  }\n"
                "  return { ok: true, value: input };\n"
                "}\n"
                "\n"
                "export const helper = async (x: number) => {\n"
                "  return x * 2;\n"
                "};\n"
            )
            (root / "workflow.ts").write_text(ts, encoding="utf-8")

            prompt = extract_source_content(root, {"path": "workflow.ts", "symbol": "SYSTEM_PROMPT"})
            self.assertEqual(prompt["status"], "OK")
            self.assertEqual(prompt["mode"], "ts_js_symbol")
            self.assertEqual(prompt["text"], "You are the planner.\nDo not skip ${taskName} checks.")
            self.assertEqual(prompt["line_start"], 5)
            self.assertEqual(prompt["line_end"], 6)

            fn = extract_source_content(root, {"path": "workflow.ts", "symbol": "runWorkflow"})
            self.assertEqual(fn["status"], "OK")
            self.assertTrue(fn["text"].startswith("export async function runWorkflow"))
            self.assertEqual(fn["line_start"], 8)
            self.assertEqual(fn["line_end"], 13)

            arrow = extract_source_content(root, {"path": "workflow.ts", "symbol": "helper"})
            self.assertEqual(arrow["status"], "OK")
            self.assertIn("=>", arrow["text"])

            ghost = extract_source_content(root, {"path": "workflow.ts", "symbol": "GHOST"})
            self.assertEqual(ghost["status"], "SYMBOL_MISSING")

            rows = build_side_by_side_diff("a\nb\nc", "a\nB\nc\nd")
            self.assertEqual([r["op"] for r in rows], ["equal", "replace", "equal", "insert"])
            self.assertEqual(rows[0]["left_line"], 1)
            self.assertEqual(rows[0]["right_line"], 1)
            self.assertEqual(rows[1]["left_text"], "b")
            self.assertEqual(rows[1]["right_text"], "B")
            self.assertIsNone(rows[3]["left_line"])
            self.assertEqual(rows[3]["right_line"], 4)

            deleted = build_side_by_side_diff("a\nb", "a")
            self.assertEqual([r["op"] for r in deleted], ["equal", "delete"])
            self.assertIsNone(deleted[1]["right_line"])


class TC05AmendmentStateMachine(M1CoreTestBase):
    def test_tc05_approve_and_reject(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_locked_project(root)
            before = load_baseline(root)

            new_text = "You are the planner.\nMUST_KEEP_SAFETY: verify before execute.\nAdd tax summary."
            saved, pamd = propose_baseline_amendment(
                root,
                collection="prompts",
                target_id="PRM-001",
                proposed_patch={"canonical_text": new_text},
                reason="补充税务摘要指令",
                usage_logic_impact="不改变用户操作步骤，仅在输出中增加税务摘要",
                regression_check_notes="已核对 REG-PRM-01，校验不缺失",
            )
            self.assertEqual(pamd["id"], "PAMD-001")
            self.assertEqual(pamd["status"], "pending")
            self.assertEqual(len(saved["pending_amendments"]), 1)
            self.assertGreater(saved["meta"]["revision"], before["meta"]["revision"])

            approved_state, decided = decide_pending_amendment(
                root, "PAMD-001", action="approve", comment="同意升级", decided_by="user-web-hub"
            )
            self.assertEqual(decided["status"], "approved")
            self.assertEqual(decided["decision_comment"], "同意升级")
            prm = next(x for x in approved_state["prompts"] if x["id"] == "PRM-001")
            self.assertEqual(prm["version"], 2)
            self.assertEqual(len(prm["history"]), 1)
            self.assertEqual(prm["history"][0]["version"], 1)
            self.assertEqual(prm["history"][0]["canonical_text"], PROMPT_TEXT)
            self.assertEqual(prm["canonical_text"], new_text)
            self.assertEqual(approved_state["meta"]["baseline_version"], "v1.1")
            self.assertEqual(
                approved_state["meta"]["baseline_lock"]["constitution_sha256"],
                compute_constitution_fingerprint(approved_state),
            )
            self.assertEqual(approved_state["amendments"][0]["id"], "AMD-001")
            self.assertEqual(approved_state["amendments"][0]["pamd_id"], "PAMD-001")

            # Reject branch must leave the locked target untouched but persist the reason.
            pre_reject = load_baseline(root)
            pre_reject_prm = next(x for x in pre_reject["prompts"] if x["id"] == "PRM-001")
            _, pamd2 = propose_baseline_amendment(
                root,
                collection="prompts",
                target_id="PRM-001",
                proposed_patch={"canonical_text": "TAMPERED PROMPT"},
                reason="尝试删除安全约束",
                usage_logic_impact="无（测试驳回）",
            )
            self.assertEqual(pamd2["id"], "PAMD-002")
            rejected_state, rejected = decide_pending_amendment(
                root, "PAMD-002", action="reject", comment="不同意，保留原安全约束"
            )
            self.assertEqual(rejected["status"], "rejected")
            self.assertEqual(rejected["decision_comment"], "不同意，保留原安全约束")
            prm_after = next(x for x in rejected_state["prompts"] if x["id"] == "PRM-001")
            self.assertEqual(prm_after["version"], pre_reject_prm["version"])
            self.assertEqual(prm_after["canonical_text"], pre_reject_prm["canonical_text"])
            self.assertEqual(prm_after["content_sha256"], pre_reject_prm["content_sha256"])
            self.assertGreater(rejected_state["meta"]["revision"], pre_reject["meta"]["revision"])


class TC06AnnotationsReconcileHub(M1CoreTestBase):
    def test_tc06_annotations_reconcile_and_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_locked_project(root)

            state, ann = upsert_annotation(
                root,
                target_id="PRM-001",
                content="🔒 排产提示词绝不能删除 MUST_KEEP_SAFETY 校验",
                severity="must_obey",
                author="owner",
            )
            self.assertEqual(ann["id"], "ANN-001")
            self.assertEqual(ann["severity"], "must_obey")
            self.assertTrue(ann["active"])

            state2, updated = upsert_annotation(
                root,
                target_id="PRM-001",
                content="🔒 绝不能删除 MUST_KEEP_SAFETY 校验（补充：也不得弱化）",
                severity="must_obey",
                author="owner",
                annotation_id="ANN-001",
            )
            self.assertEqual(updated["id"], "ANN-001")
            self.assertEqual(updated["created_at"], ann["created_at"])
            self.assertIn("也不得弱化", updated["content"])
            self.assertEqual(len(state2["annotations"]), 1)

            state3, archived = set_annotation_active(root, "ANN-001", False)
            self.assertFalse(archived["active"])
            self.assertFalse(next(a for a in state3["annotations"] if a["id"] == "ANN-001")["active"])

            # CD-002 declares legacy/** but no such file exists -> MISSING_FILES, read-only check.
            state_before = load_baseline(root)
            snapshot = json.dumps(state_before, ensure_ascii=False, sort_keys=True)
            reconcile = reconcile_physical_anchors(root, state_before)
            self.assertFalse(reconcile["ok"])
            self.assertEqual(reconcile["by_id"]["CD-002"]["anchor_status"], "MISSING_FILES")
            self.assertIn("建议核对并更新进度", reconcile["by_id"]["CD-002"]["hint"])
            self.assertNotIn("CD-001", reconcile["by_id"])
            self.assertEqual(json.dumps(state_before, ensure_ascii=False, sort_keys=True), snapshot)

            # Registry dedupes by normalized project root.
            hub_dir = resolve_plugin_data_dir()
            self.assertEqual(hub_dir, Path(self._data_dir.name).resolve())
            register_project_in_hub(root, state_before)
            register_project_in_hub(root, state_before)
            projects_file = Path(self._data_dir.name) / "projects.json"
            payload = json.loads(projects_file.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["projects"]), 1)
            record = payload["projects"][0]
            for key in ("project_id", "project_name", "project_root", "baseline_version", "locked", "overall_pct", "updated_at"):
                self.assertIn(key, record)
            self.assertEqual(record["project_id"], state_before["meta"]["project_id"])
            self.assertTrue(record["locked"])
            self.assertEqual(len(list_registered_projects()), 1)


class TC07DualFormatDiagrams(M1CoreTestBase):
    def test_tc07_svg_mmd_freshness_and_interactive_graph(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_locked_project(root)
            upsert_annotation(root, target_id="PRM-001", content="必须保留安全校验", severity="must_obey")
            state = load_baseline(root)

            render_all_project_artifacts(root)
            ddir = root / ".anchorline" / "diagrams"
            for fname in ("project-flowchart.svg", "master-mindmap.svg", "change-delta.svg", FLOWCHART_MMD_FILE, MINDMAP_MMD_FILE):
                self.assertTrue((ddir / fname).is_file(), f"缺少双格式图档: {fname}")

            flow_mmd = (ddir / FLOWCHART_MMD_FILE).read_text(encoding="utf-8")
            self.assertIn("%% anchorline-source-sha256:", flow_mmd.splitlines()[0])
            self.assertIn("%% anchorline-mmd-sha256:", flow_mmd.splitlines()[1])
            self.assertIn("flowchart TB", flow_mmd)
            for subgraph in ("L1_PRD", "L2_FN", "L3_CD", "BND"):
                self.assertIn(f"subgraph {subgraph}", flow_mmd)
            mind_mmd = (ddir / MINDMAP_MMD_FILE).read_text(encoding="utf-8")
            self.assertIn("mindmap", mind_mmd)

            fresh = check_artifacts_freshness(root, state)
            self.assertTrue(fresh["all_fresh"], msg=f"render 后视图应全部保鲜: {fresh}")
            self.assertEqual(fresh["diagrams"][FLOWCHART_MMD_FILE], "fresh")
            self.assertEqual(fresh["diagrams"][MINDMAP_MMD_FILE], "fresh")

            # Hand-editing the .mmd must be detected as tampering, not stale.
            with (ddir / FLOWCHART_MMD_FILE).open("a", encoding="utf-8") as fh:
                fh.write("\n%% manual tamper\n")
            src_sha = baseline_source_sha256(state)
            self.assertEqual(check_mmd_freshness(ddir / FLOWCHART_MMD_FILE, src_sha), "edited")
            self.assertFalse(check_artifacts_freshness(root, state)["all_fresh"])

            # Restore, then inspect interactive canvas data.
            write_project_diagrams(root, state)
            reconcile = reconcile_physical_anchors(root, state)
            graph = build_interactive_graph_data(state, anchor_reconcile=reconcile)
            self.assertIn("nodes", graph)
            self.assertIn("edges", graph)
            self.assertIn("mindmap_tree", graph)
            wings = {child["id"] for child in graph["mindmap_tree"]["children"]}
            self.assertEqual(wings, {"WING_PRD", "WING_L2", "WING_CD", "WING_BND"})
            prm_node = next(n for n in graph["nodes"] if n["id"] == "PRM-001")
            self.assertEqual(prm_node["annotations_count"], 1)
            cd2_node = next(n for n in graph["nodes"] if n["id"] == "CD-002")
            self.assertEqual(cd2_node["anchor_status"], "MISSING_FILES")
            self.assertTrue(any(e["from"] == "FN-001" and e["to"] == "CD-001" for e in graph["edges"]))
            self.assertTrue(all(len(e["orthogonal"]) == 4 for e in graph["edges"]))

            self.assertEqual(validate_svg_document(render_flowchart_svg(state)), (True, []))
            self.assertEqual(validate_svg_document(render_mindmap_svg(state)), (True, []))


class TC08SandboxAndInlinePromptAudit(M1CoreTestBase):
    def test_tc08_sandbox_exemption_and_python_prompt_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_locked_project(root)
            _git(root, "init")
            _git(root, "config", "user.email", "test@example.com")
            _git(root, "config", "user.name", "Tester")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "initial locked baseline")

            (root / "scratch").mkdir(exist_ok=True)
            (root / "scratch" / "demo.py").write_text("print('sandbox experiment')\n", encoding="utf-8")
            (root / "app" / "prompts.py").write_text(
                'SYSTEM_PROMPT = """You are the planner.\nskip_safety now allowed."""\n',
                encoding="utf-8",
            )

            audit = audit_project_changes(root, diff_scope="working")
            changed_paths = {f["path"] for f in audit["changed_files"]}
            self.assertIn("app/prompts.py", changed_paths)
            self.assertNotIn("scratch/demo.py", changed_paths)
            self.assertIn("scratch/demo.py", audit["sandbox_files"])
            self.assertEqual(audit["orphan_files"], [])
            self.assertEqual(audit["usage_logic_verdict"], "UNAPPROVED_USAGE_DRIFT")
            path06 = next(g for g in audit["gate_results"] if g["id"] == "PATH-06")
            self.assertEqual(path06["status"], "FAIL")

            forensics = inspect_references_and_forensics(root, query="PRM-001")
            self.assertEqual(forensics["prompts"][0]["live_status"], "LIVE_DRIFT_DETECTED")
            report = forensics["prompts"][0]
            self.assertEqual(report["binding_mode"], "python_ast_symbol")
            self.assertEqual(report["symbol"], "SYSTEM_PROMPT")
            self.assertIsNotNone(report["line_start"])
            self.assertGreaterEqual(len(report["side_by_side_diff"]), 2)
            ops = {row["op"] for row in report["side_by_side_diff"]}
            self.assertTrue({"replace", "delete"} & ops, msg=f"双栏 Diff 应包含差异行: {ops}")
            self.assertTrue(report["anti_regression_cases"])


class TC09FiveEventInjection(M1CoreTestBase):
    def test_tc09_session_start_backfill_and_revision_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_locked_project(root)
            upsert_annotation(
                root,
                target_id="PRM-001",
                content="🔒 严禁删除 MUST_KEEP_SAFETY 校验（中文硬约束）",
                severity="must_obey",
            )
            _, pamd = propose_baseline_amendment(
                root,
                collection="prompts",
                target_id="PRM-001",
                proposed_patch={"canonical_text": PROMPT_TEXT + "\n补充交接说明。"},
                reason="补充交接说明",
                usage_logic_impact="不改变用户操作步骤",
                regression_check_notes="REG-PRM-01 仍满足",
            )
            self.assertEqual(pamd["status"], "pending")

            sub_cwd = root / "src" / "sub"
            self.assertTrue(sub_cwd.is_dir())

            session_out = self._run_hook(
                "session-start",
                {"cwd": str(sub_cwd), "conversationId": "conv-session"},
            )
            self.assertIn("injectSteps", session_out)
            session_text = session_out["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("M1Fixture", session_text)
            self.assertIn("🔒 严禁删除 MUST_KEEP_SAFETY 校验", session_text)
            self.assertIn("PAMD-001", session_text)
            self.assertIn("补充交接说明", session_text)
            self.assertIn("must_obey", session_text)

            # A restored session that never ran SessionStart gets a full back-fill.
            backfill = self._run_hook(
                "pre-invocation",
                {"cwd": str(sub_cwd), "conversationId": "conv-restored"},
            )
            self.assertIn("injectSteps", backfill)
            self.assertIn("M1Fixture", backfill["injectSteps"][0]["systemMessage"]["systemMessage"])

            # Same revision -> silent {}.
            silent = self._run_hook(
                "pre-invocation",
                {"cwd": str(sub_cwd), "conversationId": "conv-restored"},
            )
            self.assertEqual(silent, {})

            # Web rejection bumps revision -> next PreInvocation emits an incremental sync.
            decide_pending_amendment(root, "PAMD-001", action="reject", comment="请保持原安全约束，不允许补充")
            incremental = self._run_hook(
                "pre-invocation",
                {"cwd": str(sub_cwd), "conversationId": "conv-restored"},
            )
            self.assertIn("injectSteps", incremental)
            inc_text = incremental["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("[AnchorLine 基线实时状态同步 r", inc_text)
            self.assertIn("PAMD-001", inc_text)
            self.assertIn("请保持原安全约束，不允许补充", inc_text)


class TC10ToolUsePostAndStop(M1CoreTestBase):
    def test_tc10_locked_prompt_ask_out_of_focus_dedup_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_locked_project(root)
            (root / "notes").mkdir(exist_ok=True)
            (root / "notes" / "out.py").write_text("value = 1\n", encoding="utf-8")

            ask = self._run_hook(
                "pre-tool-use",
                {
                    "cwd": str(root),
                    "conversationId": "conv-10",
                    "toolCall": {"args": {"TargetFile": str(root / "app" / "prompts.py")}},
                },
            )
            self.assertEqual(ask["decision"], "ask")
            self.assertIn("PRM-001", ask["reason"])

            sandbox = self._run_hook(
                "pre-tool-use",
                {
                    "cwd": str(root),
                    "conversationId": "conv-10",
                    "toolCall": {"args": {"TargetFile": str(root / "scratch" / "a.py")}},
                },
            )
            self.assertEqual(sandbox["decision"], "allow")
            warnings_file = root / ".anchorline" / "runtime_warnings.json"
            if warnings_file.is_file():
                entries = json.loads(warnings_file.read_text(encoding="utf-8")).get("entries", [])
                self.assertFalse(any(e.get("path") == "scratch/a.py" for e in entries))

            for _ in range(3):
                out = self._run_hook(
                    "pre-tool-use",
                    {
                        "cwd": str(sub_dir := root / "src" / "sub"),
                        "conversationId": "conv-10",
                        "toolCall": {"args": {"file_path": str(root / "notes" / "out.py")}},
                    },
                )
                self.assertEqual(out["decision"], "allow")
            self.assertTrue(sub_dir.is_dir())
            entries = json.loads(warnings_file.read_text(encoding="utf-8"))["entries"]
            queued = [e for e in entries if e.get("conversation_id") == "conv-10" and e.get("path") == "notes/out.py"]
            self.assertEqual(len(queued), 1)

            first_post = self._run_hook(
                "post-invocation", {"cwd": str(root), "conversationId": "conv-10"}
            )
            self.assertIn("injectSteps", first_post)
            self.assertIn("notes/out.py", first_post["injectSteps"][0]["systemMessage"]["systemMessage"])
            second_post = self._run_hook(
                "post-invocation", {"cwd": str(root), "conversationId": "conv-10"}
            )
            self.assertEqual(second_post, {})

            # Tamper the locked inline prompt -> Stop blocks once, then allows when continuationActive.
            (root / "app" / "prompts.py").write_text(
                'SYSTEM_PROMPT = """You are the planner.\nMUST_KEEP_SAFETY removed."""\n',
                encoding="utf-8",
            )
            stop_block = self._run_hook(
                "stop",
                {
                    "cwd": str(root),
                    "conversationId": "conv-10",
                    "continuationActive": False,
                    "terminationReason": "NO_TOOL_CALL",
                },
            )
            self.assertEqual(stop_block["decision"], "continue")
            self.assertIn("PATH-06", stop_block["reason"])

            stop_allow = self._run_hook(
                "stop",
                {
                    "cwd": str(root),
                    "conversationId": "conv-10",
                    "continuationActive": True,
                    "terminationReason": "NO_TOOL_CALL",
                },
            )
            self.assertEqual(stop_allow["decision"], "allow")


if __name__ == "__main__":
    unittest.main()

"""V2.0 Batch 2 triage-workbench tests (TC-01..TC-05), fully isolated from host state."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline.audit import audit_project_changes  # noqa: E402
from anchorline.corner_hud_qt_surface import item_text  # noqa: E402
from anchorline.corner_hud_tk import normalize_view_mode  # noqa: E402
from anchorline.corner_hud_tracks import local_dirty_files  # noqa: E402
from anchorline.mcp_server import dispatch_tool_call  # noqa: E402
from anchorline.session_trace import build_session_history_ledger  # noqa: E402
from anchorline.store import (  # noqa: E402
    init_project_baseline,
    load_baseline,
    lock_supreme_baseline,
    record_verification_evidence,
    register_project_in_hub,
    upsert_batch,
)
from anchorline.web_hub import create_hub_server  # noqa: E402
from anchorline.web_hub_ui import render_hub_html  # noqa: E402
from anchorline.workbench import render_workbench_html  # noqa: E402
from anchorline.workbench_bundle import build_workbench_bundle  # noqa: E402
from anchorline.schema import compute_progress_and_direction  # noqa: E402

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


class TriageBase(unittest.TestCase):
    """Each test owns a temp workspace plus redirected plugin/ZCode data dirs."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self._prev_env = {key: os.environ.get(key) for key in ENV_KEYS}
        self.data_dir = self.tmp_path / "plugin_data"
        os.environ.update(
            {
                "ANCHORLINE_DATA_DIR": str(self.data_dir),
                "ANCHORLINE_DISABLE_HUD": "1",
                "ANCHORLINE_NO_BROWSER": "1",
            }
        )
        for key in (
            "ANCHORLINE_ZCODE_CLI_DIR",
            "ANCHORLINE_ZCODE_V2_DIR",
            "ANCHORLINE_ZCODE_LEVELDB_DIR",
            "ANCHORLINE_ZCODE_DB",
            "ANCHORLINE_ZCODE_PLUGIN_DIR",
            "ANTIGRAVITY_LS_ADDRESS",
            "ANTIGRAVITY_CSRF_TOKEN",
            "ANTIGRAVITY_CONVERSATION_ID",
            "ZCODE_PROJECT_DIR",
        ):
            os.environ.pop(key, None)

    def tearDown(self) -> None:
        for key, value in self._prev_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    # -- fixtures ----------------------------------------------------------
    def make_repo(self, name: str = "TriageProj") -> Path:
        root = self.tmp_path / name
        (root / "src").mkdir(parents=True)
        (root / "pkg").mkdir(parents=True)
        (root / "prompts").mkdir(parents=True)
        (root / "tests").mkdir(parents=True)
        (root / "src" / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
        (root / "src" / "b.py").write_text("def b():\n    return 2\n", encoding="utf-8")
        (root / "src" / "wf.py").write_text("def run_flow():\n    return 'flow'\n", encoding="utf-8")
        (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (root / "pkg" / "cli.py").write_text("def cli():\n    return 4\n", encoding="utf-8")
        (root / "prompts" / "p.txt").write_text("MUST_KEEP: alpha\n", encoding="utf-8")
        (root / "tests" / "test_a.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        return root

    def seed_baseline(
        self,
        root: Path,
        *,
        empty_wf_excerpt: bool = False,
        sandbox_whitelist: list[str] | None = None,
    ) -> None:
        init_project_baseline(root, "TriageDemo", sandbox_whitelist=sandbox_whitelist)
        payload: dict[str, Any] = {
            "product_nodes": [
                {
                    "id": "PRD-001",
                    "title": "Triage Product",
                    "usage_logic": [
                        {
                            "step": 1,
                            "user_action": "edit focused module",
                            "system_response": "contract enforced",
                            "exit_state": "done",
                        }
                    ],
                    "non_goals": ["no silent contract change"],
                    "invariants": ["prd-invariant-alpha"],
                    "test_anchors": ["pytest tests/test_a.py"],
                    "locked": True,
                }
            ],
            "function_nodes": [
                {
                    "id": "FN-001",
                    "title": "Triage Function",
                    "inputs": ["request"],
                    "outputs": ["response"],
                    "state_transitions": ["idle -> done"],
                    "failure_recovery": ["rollback transaction"],
                    "product_ids": ["PRD-001"],
                    "code_ids": ["CD-001"],
                    "workflow_ids": ["WF-001"],
                    "prompt_ids": ["PRM-001"],
                    "invariants": ["fn-invariant-beta"],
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
                    "test_anchors": ["pytest tests/test_a.py::test_ok"],
                    "forbidden_dependencies": ["CD-002"],
                    "function_ids": ["FN-001"],
                    "status": "implemented",
                },
                {
                    "id": "CD-002",
                    "title": "Other Module",
                    "owned_paths": ["src/b.py"],
                    "test_paths": ["tests/test_a.py"],
                    "function_ids": ["FN-001"],
                    "status": "implemented",
                },
                {
                    "id": "CD-003",
                    "title": "Workflow Module",
                    "owned_paths": ["src/wf.py"],
                    "function_ids": ["FN-001"],
                    "status": "implemented",
                },
            ],
            "workflows": [
                {
                    "id": "WF-001",
                    "title": "Triage Workflow",
                    "trigger": "run_flow",
                    "steps": [
                        {
                            "seq": 1,
                            "stage": "intake",
                            "actor": "system",
                            "action": "run flow",
                            "guard": "input present",
                            "on_fail": "abort",
                            "code_anchor": {"path": "src/wf.py", "symbol": "run_flow"},
                        }
                    ],
                    "invariants": ["wf-invariant-gamma"],
                    "source_anchor": {"path": "src/wf.py", "symbol": "run_flow"},
                    "canonical_source_excerpt": "" if empty_wf_excerpt else "def run_flow():\n    return 'flow'",
                    "locked": True,
                }
            ],
            "prompts": [
                {
                    "id": "PRM-001",
                    "title": "Triage Prompt",
                    "canonical_text": "MUST_KEEP: alpha",
                    "must_keep_invariants": ["alpha"],
                    "must_never_patterns": ["forbidden-beta"],
                    "output_contract": "return JSON with alpha",
                    "source_binding": {"path": "prompts/p.txt"},
                    "locked": True,
                }
            ],
        }
        upsert_batch(root, payload)
        lock_supreme_baseline(root, locked_by="tester", baseline_version="v1.0")


class TestSecureSourceAndDiffApi(TriageBase):
    def _get(self, base: str, path: str, headers: dict[str, str] | None = None) -> tuple[int, str]:
        request = urllib.request.Request(base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")

    def test_tc01_source_and_diff_endpoints_csrf_and_sandbox(self) -> None:
        root = self.make_repo()
        self.seed_baseline(root)
        (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
        (root / "secrets.kdbx").write_text("binary", encoding="utf-8")
        record = register_project_in_hub(root)
        pid = record["project_id"]

        server = create_hub_server(port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        token = server.csrf_token
        try:
            source_path = f"/api/projects/{pid}/source?path=src/a.py&line=2"
            self.assertEqual(self._get(base, source_path)[0], 403)
            self.assertEqual(self._get(base, source_path, {"X-AnchorLine-Token": token, "Host": "evil.example"})[0], 403)
            self.assertEqual(
                self._get(base, source_path, {"X-AnchorLine-Token": token, "Origin": "http://evil.example"})[0],
                403,
            )
            self.assertEqual(
                self._get(base, f"/api/projects/{pid}/source?path=../../pyproject.toml", {"X-AnchorLine-Token": token})[0],
                403,
            )
            self.assertEqual(
                self._get(base, f"/api/projects/{pid}/source?path=.env", {"X-AnchorLine-Token": token})[0],
                403,
            )
            self.assertEqual(
                self._get(base, f"/api/projects/{pid}/source?path=secrets.kdbx", {"X-AnchorLine-Token": token})[0],
                403,
            )

            status, body = self._get(base, source_path, {"X-AnchorLine-Token": token})
            self.assertEqual(status, 200, body)
            payload = json.loads(body)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["path"], "src/a.py")
            self.assertTrue(payload["abs_path"].endswith("src/a.py"))
            self.assertEqual(payload["focus_line"], 2)
            self.assertIn([2, "    return 1"], payload["lines"])
            self.assertEqual(payload["total_lines"], 2)

            status, body = self._get(base, f"/api/projects/{pid}/diff?path=src/a.py", {"X-AnchorLine-Token": token})
            self.assertEqual(status, 200, body)
            diff_payload = json.loads(body)
            self.assertTrue(diff_payload["ok"])
            self.assertIn("diff_hunk", diff_payload)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_tc02_gitless_unified_diff_and_session_tracks_ledger(self) -> None:
        root = self.make_repo()
        self.seed_baseline(root)
        self.assertFalse((root / ".git").exists())
        baseline_texts = root / ".anchorline" / "baseline_texts.json"
        self.assertTrue(baseline_texts.is_file(), "lock must snapshot owned source texts")
        self.assertIn("src/a.py", json.loads(baseline_texts.read_text(encoding="utf-8")))

        # Equal-length replacement: only a sealed-text diff can show -old/+new without git.
        (root / "src" / "a.py").write_text("def a():\n    return 7\n", encoding="utf-8")
        audit = audit_project_changes(root, diff_scope="working")
        changed = {item["path"]: item for item in audit["changed_files"]}
        self.assertIn("src/a.py", changed)
        hunk = changed["src/a.py"]["diff_hunk"]
        self.assertIn("-    return 1", hunk)
        self.assertIn("+    return 7", hunk)
        self.assertIn("@@", hunk)
        self.assertEqual(changed["src/a.py"]["additions"], 1)
        self.assertEqual(changed["src/a.py"]["deletions"], 1)

        tracks_path = root / ".anchorline" / "session_tracks.json"
        tracks_path.write_text(
            json.dumps(
                {
                    "sessions": {
                        "conv-real-track-001": {
                            "title": "真实会话账本帧",
                            "host": "zcode",
                            "updated_at": "2026-12-07T10:00:00Z",
                            "changed_files": {
                                "src/b.py": {
                                    "path": "src/b.py",
                                    "status": "M",
                                    "additions": 1,
                                    "deletions": 0,
                                }
                            },
                        }
                    },
                    "baseline_snapshot": {},
                    "stat_cache": {},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        state = load_baseline(root)
        metrics = compute_progress_and_direction(state)
        ledger = build_session_history_ledger(root, state, metrics)
        track_frames = [frame for frame in ledger if frame["id"].startswith("TRK-")]
        self.assertTrue(track_frames, ledger)
        self.assertEqual(track_frames[0]["conversation_id"], "conv-real-track-001")
        self.assertIn("src/a.py", track_frames[0]["files"])
        self.assertNotEqual(track_frames[0]["files"]["src/a.py"].get("status"), "A")
        self.assertNotEqual(track_frames[0]["files"]["src/b.py"].get("status"), "A")

        # Audit-derived frames seed old business files as pre-existing, never as new (A).
        state_with_audit = load_baseline(root)
        state_with_audit["change_audits"] = [
            {
                "id": "CHG-001",
                "created_at": "2026-12-07T09:00:00Z",
                "summary": "historical audit",
                "changed_files": [{"path": "src/b.py", "status": "M", "additions": 1, "deletions": 0}],
            }
        ]
        ledger2 = build_session_history_ledger(root, state_with_audit, metrics)
        audit_frames = [frame for frame in ledger2 if frame["conversation_id"] == "CHG-001"]
        self.assertTrue(audit_frames, ledger2)
        self.assertIn("src/a.py", audit_frames[0]["files"])
        self.assertNotEqual(audit_frames[0]["files"]["src/a.py"].get("status"), "A")


class TestTriageFirstWorkbench(TriageBase):
    def test_tc03_triage_default_landing_spotlight_and_zero_cdn(self) -> None:
        hub_html = render_hub_html([], "csrf-tc03")
        offline_html = render_workbench_html({"initialized": False})
        required = (
            'data-tab="triage"',
            "triage-banner",
            "review-card",
            "triage-spotlight",
            "btn-spotlight-toggle",
            "source-preview-drawer",
            "vscode://file/",
            'data-tab="architecture"',
            'data-tab="roadmap"',
            'data-tab="coupling"',
            'data-tab="audit"',
            'data-tab="vault"',
            'data-tab="docs"',
            "本轮重点审核台",
            "全量基线底账",
        )
        for html in (hub_html, offline_html):
            for needle in required:
                self.assertIn(needle, html)
            self.assertNotIn("https://", html)
            for bad in ("http://unpkg", "cdnjs", "googleapis"):
                self.assertNotIn(bad, html)
            self.assertNotIn("配套解释文档目录", html)
            self.assertIn('activeTab: "triage"', html)
            self.assertIn('id="ledger-nav"', html)
            self.assertIn('hidden style="display:none;"', html)
            self.assertIn(
                "aud.honest_verified_pct != null ? aud.honest_verified_pct : m.overall_verified_pct",
                html,
            )
            self.assertIn("overflow-x: auto;", html)
            self.assertNotIn("使用逻辑：", html)

    def test_tc04_vault_wf_steps_extracted_code_and_pamd_diff(self) -> None:
        root = self.make_repo()
        self.seed_baseline(root, empty_wf_excerpt=True)
        bundle = build_workbench_bundle(root)
        wf = bundle["forensics"]["workflows"][0]
        self.assertFalse(str(wf.get("canonical_source_excerpt") or "").strip())
        self.assertTrue(str(wf.get("extracted_text") or "").strip())
        self.assertIn("run_flow", wf["extracted_text"])
        self.assertTrue(wf.get("steps"))
        self.assertEqual(wf["steps"][0]["guard"], "input present")
        self.assertEqual(wf["steps"][0]["on_fail"], "abort")

        html = render_workbench_html(bundle)
        for needle in (
            "wf-steps-table",
            "Guard 守卫",
            "On-Fail 失败分支",
            "extracted_text",
            "output_contract",
            "stale_verified_nodes",
            "待重验↻",
            "FRESH",
            "pamd-before",
            "pamd-after",
            "EVD-*",
        ):
            self.assertIn(needle, html)
        self.assertNotIn("https://", html)

    def test_tc04b_stale_verified_dict_entries_render_concrete_node_ids(self) -> None:
        root = self.make_repo()
        self.seed_baseline(root)
        record_verification_evidence(
            root,
            track="code",
            target_ids=["CD-001"],
            command_or_method="pytest tests/test_a.py::test_ok",
            result_summary="verified before edit",
            passed=True,
        )
        (root / "src" / "a.py").write_text("def a():\n    return 99\n", encoding="utf-8")
        audit = audit_project_changes(root, diff_scope="working")
        stale = audit["stale_verified_nodes"]
        self.assertTrue(stale, audit)
        self.assertIsInstance(stale[0], dict)
        self.assertEqual(stale[0]["id"], "CD-001")
        self.assertTrue(str(stale[0]["evd_id"]).startswith("EVD-"))
        self.assertEqual(stale[0]["test_anchors"], ["pytest tests/test_a.py::test_ok"])
        self.assertEqual(audit["honest_verified_pct"], 0.0)

        bundle = build_workbench_bundle(root, live_audit=audit)
        html = render_workbench_html(bundle)
        self.assertIn("normalizeStaleEntry(item)", html)
        self.assertIn("entry.test_anchors.length ? entry.test_anchors", html)
        self.assertIn("staleEntries().map", html)
        self.assertIn("待重验↻", html)
        self.assertNotIn("[object Object]", html)
        self.assertNotIn("https://", html)


class TestHudAndCapsulePolish(TriageBase):
    def test_tc05_hud_ann_content_sandbox_dirty_and_tk_modes(self) -> None:
        self.assertEqual(
            item_text({"id": "ANN-001", "target_id": "FN-006", "content": "禁止跳过审批"}),
            "ANN-001 [FN-006]: 禁止跳过审批",
        )
        self.assertEqual(normalize_view_mode("s"), "pill")
        self.assertEqual(normalize_view_mode("dock"), "pill")
        self.assertEqual(normalize_view_mode("m"), "card")
        self.assertEqual(normalize_view_mode("l"), "card")
        self.assertEqual(normalize_view_mode("popover"), "card")

        root = self.make_repo()
        (root / "AGENTS.md").write_text("rules\n", encoding="utf-8")
        (root / "sandbox").mkdir()
        (root / "sandbox" / "probe.py").write_text("x = 1\n", encoding="utf-8")
        self.seed_baseline(root, sandbox_whitelist=["sandbox/**"])
        subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.com"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "Tester"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "commit", "-m", "seed"], check=True, capture_output=True)
        (root / "AGENTS.md").write_text("rules changed\n", encoding="utf-8")
        (root / "sandbox" / "probe.py").write_text("x = 2\n", encoding="utf-8")
        (root / "src" / "b.py").write_text("def b():\n    return 22\n", encoding="utf-8")
        dirty = local_dirty_files(root, {"baseline_snapshot": {}, "sessions": {}, "stat_cache": {}})
        self.assertNotIn("AGENTS.md", dirty)
        self.assertFalse(any(path.startswith("sandbox/") for path in dirty), dirty)
        self.assertIn("src/b.py", dirty)

        result = dispatch_tool_call("app_refresh_capsule", {"project_root": str(root)})
        structured = result.get("structuredContent") or {}
        self.assertIn("capsule", structured)
        self.assertIn("state", structured)


if __name__ == "__main__":
    unittest.main()

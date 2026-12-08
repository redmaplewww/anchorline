"""M9 tests (TC-01..TC-08): Per-turn module change matrix, HUD M/L visualizations, Web spotlight & host isolation."""

from __future__ import annotations

import ast
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline.corner_hud_sessions import (
    build_multisession_hud_bundle,
    record_session_turn_end,
    record_session_turn_start,
)
from anchorline.corner_hud_tracks import read_active_workspace, read_session_tracks, write_active_workspace
from anchorline.corner_hud_turns import (
    build_module_change_matrix,
    build_web_live_sessions_payload,
    short_module_label,
    synthesize_legacy_last_turn,
)
from anchorline.schema import create_empty_baseline, utc_now_iso
from anchorline.store import register_project_in_hub, save_baseline
from anchorline.web_hub import _project_direct_url, _project_signature, build_project_bundle
from anchorline.web_hub_ui import render_hub_html
from anchorline.workbench_bundle import build_workbench_bundle


def _node(prefix: str, index: int, **extra):
    base = {
        "id": f"{prefix}-{index:03d}",
        "title": extra.pop("title", f"{prefix} 节点 {index}"),
        "status": "active",
        "locked": False,
        "version": 1,
        "depends_on": [],
    }
    base.update(extra)
    return base


def _make_project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    files = {
        "mod_a.py": "A = 1\n",
        "mod_b.py": "B = 1\n",
        "mod_c.py": "C = 1\n",
    }
    for rel, content in files.items():
        (root / rel).write_text(content, encoding="utf-8")
    state = create_empty_baseline("M9测试项目", one_liner="模块可视化测试", vision="上一轮改动模块可视化")
    state["product_nodes"] = [
        _node("PRD", 1, title="产品主入口", actor="开发者", user_goal="查看模块", entry_surface="corner_hud",
              usage_logic=[{"step": 1, "user_action": "切换", "system_response": "高亮", "exit_state": "就绪"}],
              states_covered=["ready"], non_goals=[], acceptance_criteria=["ok"], public_entrypoints=["cli:hud"], locked=True),
        _node("PRD", 2, title="Web大屏联动", actor="开发者", user_goal="查看大屏", entry_surface="web",
              usage_logic=[{"step": 1, "user_action": "打开", "system_response": "聚光灯", "exit_state": "就绪"}],
              states_covered=["ready"], non_goals=[], acceptance_criteria=["ok"], public_entrypoints=["cli:hub"], locked=False),
    ]
    state["function_nodes"] = [
        _node("FN", 1, title="领航卡引擎", summary="HUD", inputs=[], outputs=[], state_transitions=[],
              failure_recovery=[], product_ids=["PRD-001"], workflow_ids=[], prompt_ids=[], code_ids=["CD-001"]),
        _node("FN", 2, title="防漏钩子引擎", summary="Hook", inputs=[], outputs=[], state_transitions=[],
              failure_recovery=[], product_ids=["PRD-001"], workflow_ids=[], prompt_ids=[], code_ids=["CD-002"]),
        _node("FN", 3, title="Web工作台引擎", summary="Web", inputs=[], outputs=[], state_transitions=[],
              failure_recovery=[], product_ids=["PRD-002"], workflow_ids=[], prompt_ids=[], code_ids=["CD-003"]),
    ]
    state["code_nodes"] = [
        _node("CD", 1, title="多 Session 跟随可缩放常驻角落领航卡 (corner_hud*.py) 与摘要模块", layer="surface",
              owned_paths=["mod_a.py"], entrypoints=[], function_ids=["FN-001"],
              allowed_dependencies=[], forbidden_dependencies=[], test_paths=[]),
        _node("CD", 2, title="防漏注入三保险与事件卡口", layer="adapter", owned_paths=["mod_b.py"],
              entrypoints=[], function_ids=["FN-002"], allowed_dependencies=[], forbidden_dependencies=[], test_paths=[]),
        _node("CD", 3, title="127.0.0.1 审核焦点驱动 Web 工作台", layer="surface", owned_paths=["mod_c.py"],
              entrypoints=[], function_ids=["FN-003"], allowed_dependencies=[], forbidden_dependencies=[], test_paths=[]),
    ]
    save_baseline(root, state)
    return root


def _load_agy_hook():
    path = REPO_ROOT / "hooks" / "anchorline_hook.py"
    spec = importlib.util.spec_from_file_location("test_m9_agy_hook", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestM9LastTurnModuleViz(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.data_dir = self.base / "plugin_data"
        self.proj = _make_project(self.base / "proj")
        self._env = mock.patch.dict(
            os.environ,
            {
                "ANCHORLINE_DATA_DIR": str(self.data_dir),
                "ANCHORLINE_DISABLE_HUD": "1",
                "ANCHORLINE_NO_BROWSER": "1",
                "ANTIGRAVITY_LS_ADDRESS": "",
                "ANTIGRAVITY_CSRF_TOKEN": "",
                "ANTIGRAVITY_CONVERSATION_ID": "",
            },
            clear=False,
        )
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()
        self._tmp.cleanup()

    def test_tc01_last_turn_ledger_noop_preservation_and_live_diff(self) -> None:
        sid = "sess_tc01_turns"
        # Turn 1: edit CD-001
        record_session_turn_start(self.proj, sid, "turn1")
        (self.proj / "mod_a.py").write_text("A = 2\nA2 = 3\n", encoding="utf-8")
        record_session_turn_end(self.proj, sid)

        # Turn 2: edit CD-002
        record_session_turn_start(self.proj, sid, "turn2")
        (self.proj / "mod_b.py").write_text("B = 2\n", encoding="utf-8")
        record_session_turn_end(self.proj, sid)

        tracks = read_session_tracks(self.proj)
        sess = tracks["sessions"][sid]
        self.assertEqual(sess["turn_seq"], 2)
        self.assertEqual(set(sess["last_turn"]["changed_files"]), {"mod_b.py"})
        self.assertEqual(set(sess["changed_files"]), {"mod_a.py", "mod_b.py"})

        bundle2 = build_multisession_hud_bundle(self.proj, selected_session_id=sid)
        m2 = bundle2["current_session_view"]["module_matrix"]
        st2 = {row["id"]: row["state"] for row in m2["modules"]}
        self.assertEqual(m2["turn_state"], "edited")
        self.assertEqual(st2, {"CD-001": "earlier", "CD-002": "last_turn", "CD-003": "untouched"})

        # Turn 3: pure Q&A (no file changes)
        record_session_turn_start(self.proj, sid, "turn3")
        record_session_turn_end(self.proj, sid)
        tracks3 = read_session_tracks(self.proj)
        self.assertTrue(tracks3["sessions"][sid]["last_turn"]["is_noop"])
        self.assertEqual(tracks3["sessions"][sid]["last_edit_turn"]["turn_seq"], 2)
        bundle3 = build_multisession_hud_bundle(self.proj, selected_session_id=sid)
        m3 = bundle3["current_session_view"]["module_matrix"]
        self.assertEqual(m3["turn_state"], "noop_with_prev")
        self.assertEqual(m3["display_turn_seq"], 2)

        # Turn 4: in-flight edit while run_state == running
        record_session_turn_start(self.proj, sid, "turn4")
        (self.proj / "mod_c.py").write_text("C = 99\n", encoding="utf-8")
        bundle4 = build_multisession_hud_bundle(self.proj, selected_session_id=sid)
        m4 = bundle4["current_session_view"]["module_matrix"]
        st4 = {row["id"]: row["state"] for row in m4["modules"]}
        self.assertEqual(m4["turn_state"], "running")
        self.assertEqual(st4["CD-003"], "running")

        # Legacy fallback without last_turn
        legacy = {
            "changed_files": {
                "mod_a.py": {"path": "mod_a.py", "status": "M", "additions": 2, "deletions": 0, "updated_at": "2026-12-06T10:00:00+00:00"},
                "mod_b.py": {"path": "mod_b.py", "status": "M", "additions": 5, "deletions": 1, "updated_at": "2026-12-07T10:00:00+00:00"},
            }
        }
        inferred = synthesize_legacy_last_turn(legacy)
        self.assertTrue(inferred.get("inferred"))
        self.assertEqual(set(inferred["changed_files"]), {"mod_b.py"})

    def test_tc02_module_short_label_and_matrix_propagation(self) -> None:
        label = short_module_label({"title": "多 Session 跟随可缩放常驻角落领航卡 (corner_hud*.py) 与摘要模块"})
        self.assertLessEqual(len(label), 8)
        self.assertNotIn("(", label)
        self.assertNotIn("corner_hud", label)
        self.assertIn("领航卡", label)

        web_label = short_module_label({"title": "127.0.0.1 审核焦点驱动 Web 工作台"})
        self.assertIn("Web", web_label)

        sid = "sess_tc02"
        record_session_turn_start(self.proj, sid, "t1")
        (self.proj / "mod_a.py").write_text("A = 10\n", encoding="utf-8")
        record_session_turn_end(self.proj, sid)
        bundle = build_multisession_hud_bundle(self.proj, selected_session_id=sid)
        matrix = bundle["current_session_view"]["module_matrix"]
        self.assertEqual(len(matrix["modules"]), 3)
        self.assertTrue(any(p["id"] == "PRD-001" and p["locked"] is True and p["state"] == "last_turn" for p in matrix["prd_nodes"]))
        self.assertTrue(any(e["from"] == "CD-001" and e["to"] == "FN-001" and e["state"] == "last_turn" for e in matrix["edges"]))
        self.assertIn("CD-001", matrix["impact_chain"]["last"]["code_ids"])

        from anchorline.store import load_baseline
        payload = build_web_live_sessions_payload(self.proj, load_baseline(self.proj))
        self.assertIn("sessions", payload)
        self.assertTrue(any(s["session_id"] == sid and "module_matrix" in s for s in payload["sessions"]))

    def test_tc03_and_tc04_hud_m_matrix_and_l_topology(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        from anchorline.corner_hud_qt import create_qt_hud_widget

        sid = "sess_tc03"
        record_session_turn_start(self.proj, sid, "turn1")
        (self.proj / "mod_c.py").write_text("C = 2\n", encoding="utf-8")
        record_session_turn_end(self.proj, sid)
        record_session_turn_start(self.proj, sid, "turn2")
        (self.proj / "mod_a.py").write_text("A = 2\nA3 = 4\n", encoding="utf-8")
        record_session_turn_end(self.proj, sid)

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        widget = create_qt_hud_widget(initial_root=str(self.proj), enable_tray=False, enable_timers=False)
        try:
            bundle = build_multisession_hud_bundle(self.proj, selected_session_id=sid)
            widget.set_view_mode("m")
            widget.apply_bundle(bundle)
            app.processEvents()

            self.assertTrue(hasattr(widget, "moduleMatrix"))
            self.assertEqual(widget.moduleMatrix._scope, "last")
            self.assertIn("上一轮", widget.moduleMatrix.lblTurnBadge.text())
            # Legacy focus labels remain synced
            self.assertIn("mod_a.py", widget.lblFocusFiles.text())
            self.assertTrue(widget.lblFocusTitle.text())

            # Scope toggle last <-> session
            widget.moduleMatrix.btnScopeSession.click()
            self.assertEqual(widget.moduleMatrix._scope, "session")
            widget.moduleMatrix.btnScopeLast.click()
            self.assertEqual(widget.moduleMatrix._scope, "last")

            # Click module tile -> shows compact file detail; click again -> hides
            widget.moduleMatrix._toggle_module("CD-001")
            self.assertFalse(widget.moduleMatrix.lblSelectedFiles.isHidden())
            self.assertIn("mod_a.py", widget.moduleMatrix.lblSelectedFiles.text())
            widget.moduleMatrix._toggle_module("CD-001")
            self.assertTrue(widget.moduleMatrix.lblSelectedFiles.isHidden())

            # Multi-zoom and 3 themes stability + height cap
            for theme in ("dark", "light", "paper"):
                widget.set_theme(theme)
                for zoom in (75, 100, 125, 150):
                    widget.set_zoom_pct(zoom)
                    app.processEvents()
                    self.assertLessEqual(widget.height(), max(340, int(440 * (zoom / 100.0)) + 2))

            # TC-04: L-mode Tab 1 3-layer topology
            widget.set_zoom_pct(100)
            widget.set_view_mode("l")
            widget._open_l_tab(0)
            app.processEvents()
            self.assertEqual(widget.popover.tabs.tabText(0), "模块改动拓扑")
            topo = widget.popover.moduleTopology
            pm = topo.grab()
            self.assertFalse(pm.isNull())
            self.assertGreater(pm.width(), 50)
            self.assertGreater(pm.height(), 50)
            self.assertIn("CD-001", topo.node_rects)
            self.assertTrue(len(topo.edges) >= 1)
            topo.select_module("CD-001")
            self.assertFalse(topo.lblSelectedFiles.isHidden())
            self.assertIn("mod_a.py", topo.lblSelectedFiles.text())
        finally:
            widget._cleanup()
            widget.close()
            widget.deleteLater()
            app.processEvents()

    def test_tc05_hud_to_web_hub_deep_link_url(self) -> None:
        url = _project_direct_url("http://127.0.0.1:18920", "proj_123", session_id="sess_abc", view="last_turn")
        self.assertIn("project=proj_123", url)
        self.assertIn("session=sess_abc", url)
        self.assertIn("view=last_turn", url)

        plain = _project_direct_url("http://127.0.0.1:18920", "proj_123", session_id="__all__", view="last_turn")
        self.assertIn("project=proj_123", plain)
        self.assertNotIn("session=__all__", plain)

    def test_tc06_web_bundle_live_sessions_signature_and_spotlight_js(self) -> None:
        register_project_in_hub(self.proj)
        sig1 = _project_signature(self.proj)
        sid = "sess_tc06"
        record_session_turn_start(self.proj, sid, "turn1")
        (self.proj / "mod_a.py").write_text("A = 42\n", encoding="utf-8")
        record_session_turn_end(self.proj, sid)
        sig2 = _project_signature(self.proj)
        self.assertNotEqual(sig1, sig2)

        hub_bundle = build_project_bundle(self.proj)
        self.assertIn("live_sessions", hub_bundle)
        self.assertTrue(any(s["session_id"] == sid for s in hub_bundle["live_sessions"]["sessions"]))

        wb_bundle = build_workbench_bundle(self.proj)
        self.assertIn("live_sessions", wb_bundle)

        # PATH-04 decoupling guard: workbench_bundle (CD-005) must NOT import corner_hud* (CD-009)
        wb_src = (REPO_ROOT / "anchorline" / "workbench_bundle.py").read_text(encoding="utf-8")
        tree = ast.parse(wb_src)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn("corner_hud", node.module)

        html = render_hub_html([{"project_id": "proj_x", "project_name": "P"}], initial_project_id="proj_x", csrf_token="tok")
        self.assertIn("btn-live-session-spotlight", html)
        self.assertIn("live-session-select", html)
        self.assertIn("liveSessionSpotlight", html)
        self.assertIn("last_turn", html)

    def test_tc07_zcode_pre_tool_use_never_clobbers_agy_host(self) -> None:
        proj_a = _make_project(self.base / "proj_a")
        proj_b = _make_project(self.base / "proj_b")
        write_active_workspace(proj_a, True, active_session_id="agy_111", session_title="AGY会话", host="antigravity")

        hook = _load_agy_hook()
        payload = {
            "cwd": str(proj_b),
            "session_id": "sess_zzz",
            "tool_name": "write_file",
            "args": {"path": str(proj_b / "mod_a.py")},
        }
        hook.handle_pre_tool_use(payload, "zcode")

        agy = read_active_workspace("antigravity")
        zcode = read_active_workspace("zcode")
        self.assertEqual(agy.get("active_session_id"), "agy_111")
        self.assertEqual(Path(agy.get("project_root", "")).resolve(), proj_a.resolve())
        self.assertEqual(zcode.get("active_session_id"), "sess_zzz")
        self.assertEqual(Path(zcode.get("project_root", "")).resolve(), proj_b.resolve())

    def test_tc08_corner_hud_line_caps_and_no_pyside_in_turns(self) -> None:
        anchor_dir = REPO_ROOT / "anchorline"
        for py in sorted(anchor_dir.glob("corner_hud*.py")):
            lines = len(py.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(lines, 385, f"{py.name} has {lines} lines (>385)")
        turns_src = (anchor_dir / "corner_hud_turns.py").read_text(encoding="utf-8")
        self.assertLessEqual(len(turns_src.splitlines()), 300)
        self.assertNotIn("PySide6", turns_src)
        modmap_lines = len((anchor_dir / "corner_hud_qt_modmap.py").read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(modmap_lines, 350)


if __name__ == "__main__":
    unittest.main()

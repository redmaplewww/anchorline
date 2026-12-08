"""TC-01..TC-10 for the V1.8 Corner HUD redesign, session follow fixes and engineering debt."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline.corner_hud_qt import create_qt_hud_widget  # noqa: E402
from anchorline.corner_hud_qt_popover import ZOOM_STEPS, has_pyside6  # noqa: E402
from anchorline.corner_hud_sessions import (  # noqa: E402
    build_multisession_hud_bundle,
    record_session_turn_end,
    resolve_followed_session,
)
from anchorline.corner_hud_theme import HUD_THEMES  # noqa: E402
from anchorline.corner_hud_tracks import (  # noqa: E402
    active_workspace_path,
    git_dirty,
    latest_ide_host,
    load_hud_prefs,
    local_dirty_files,
    read_json,
    save_hud_prefs,
    session_tracks_path,
    snapshot_workspace_files,
    write_json_atomic,
)
from anchorline.schema import validate_baseline_state  # noqa: E402
from anchorline.store import (  # noqa: E402
    init_project_baseline,
    load_baseline,
    lock_supreme_baseline,
    register_project_in_hub,
    upsert_batch,
)
from anchorline.web_hub import create_hub_server  # noqa: E402
from anchorline.workbench import render_all_project_artifacts  # noqa: E402

FORBIDDEN_GLYPHS = ("◧", "📝")
ALL_SESSIONS_ID = "__all__"
LOCAL_SESSION_ID = "__local__"

def _seed_project(root: Path, name: str = "M6HudProj", status: str = "implemented") -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "src" / "app.py").write_text("def run():\n    return 'v1'\n", encoding="utf-8")
    (root / "tests" / "test_app.py").write_text("def test_run():\n    assert True\n", encoding="utf-8")
    init_project_baseline(root, project_name=name, one_liner="HUD 重构夹具", vision="三主题与单行会话栏")
    upsert_batch(
        root,
        {
            "boundaries": [
                {"id": "BND-001", "title": "禁止绕过校验", "category": "business",
                 "rule": "改动必须经基线审查", "rationale": "防漂移", "forbidden_patterns": ["skip_check"]},
                {"id": "BND-002", "title": "禁止外泄密钥", "category": "security",
                 "rule": "不得硬编码凭据", "rationale": "安全", "forbidden_patterns": []},
            ],
            "milestones": [
                {"id": "MS-01", "title": "首期闭环", "order": 1, "goal": "打通主流程",
                 "exit_criteria": ["单测通过"], "status": "in_progress"},
            ],
            "product_nodes": [
                {"id": "PRD-001", "title": "用户一键提交", "milestone_id": "MS-01", "actor": "用户",
                 "user_goal": "一键完成", "entry_surface": "主界面",
                 "usage_logic": [{"step": 1, "user_action": "点击提交", "system_response": "返回回执", "exit_state": "已完成"}],
                 "non_goals": ["不做多余功能"], "acceptance_criteria": ["返回合法回执"],
                 "public_entrypoints": ["run()"], "status": status},
            ],
            "function_nodes": [
                {"id": "FN-001", "title": "主流程能力", "milestone_id": "MS-01", "summary": "执行主流程",
                 "inputs": ["请求"], "outputs": ["回执"], "state_transitions": ["draft -> done"],
                 "failure_recovery": ["返回错误"], "product_ids": ["PRD-001"], "code_ids": ["CD-001"],
                 "status": status},
            ],
            "code_nodes": [
                {"id": "CD-001", "title": "应用核心模块", "milestone_id": "MS-01", "layer": "domain",
                 "owned_paths": ["src/app.py"], "test_paths": ["tests/test_app.py"], "entrypoints": ["run"],
                 "allowed_dependencies": [], "forbidden_dependencies": [], "status": status},
            ],
            "workflows": [
                {"id": "WF-001", "title": "主流程工作流", "trigger": "run()", "design_rationale": "先校验后执行",
                 "invariants": ["校验先行"], "steps": [], "status": "active"},
            ],
            "prompts": [
                {"id": "PRM-001", "title": "主流程提示词", "role": "system", "design_rationale": "防止漏校验",
                 "canonical_text": "MUST_KEEP: check\n", "must_keep_invariants": ["check"],
                 "source_binding": {"path": "src/app.py"}, "status": "active"},
            ],
        },
    )
    lock_supreme_baseline(root, locked_by="owner", baseline_version="v1.0")
    render_all_project_artifacts(root)

def _session_bundle() -> dict:
    normal = [{"session_id": f"sess_{i}", "short_id": f"S{i}", "title": f"会话{i}", "changed_count": i}
              for i in range(10)]
    sessions = [{"session_id": ALL_SESSIONS_ID, "short_id": "ALL", "title": "项目全局合并", "changed_count": 3}] + normal
    sessions.append({"session_id": LOCAL_SESSION_ID, "short_id": "LOCAL", "title": "本地手动编辑", "changed_count": 1})
    views = {item["session_id"]: {"session_id": item["session_id"], "shields": {}, "changed_files": []} for item in sessions}
    return {
        "initialized": True,
        "sessions_list": sessions,
        "session_views": views,
        "selected_session_id": "sess_0",
        "current_session_view": views["sess_0"],
        "active_session_id": "sess_0",
        "metrics": {"overall_pct": 80, "overall_verified_pct": 60, "dimensions": {
            "product": {"score_pct": 80}, "function": {"score_pct": 70}, "code": {"score_pct": 60}}},
        "focus": {"active_node_ids": ["PRD-001"], "active_summary": "验证 HUD"},
        "pending_amendment_count": 0,
        "gate_counts": {"pass": 7, "warn": 1, "fail": 0, "total": 8},
    }

class HudRedesignTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._data_dir = tempfile.TemporaryDirectory()
        self._prev_data = os.environ.get("ANCHORLINE_DATA_DIR")
        self._prev_disable = os.environ.get("ANCHORLINE_DISABLE_HUD")
        os.environ["ANCHORLINE_DATA_DIR"] = self._data_dir.name
        os.environ["ANCHORLINE_DISABLE_HUD"] = "1"
        self._project_dir = tempfile.TemporaryDirectory()
        self.root = Path(self._project_dir.name) / "M6HudProj"
        self.root.mkdir()

    def tearDown(self) -> None:
        if self._prev_data is None:
            os.environ.pop("ANCHORLINE_DATA_DIR", None)
        else:
            os.environ["ANCHORLINE_DATA_DIR"] = self._prev_data
        if self._prev_disable is None:
            os.environ.pop("ANCHORLINE_DISABLE_HUD", None)
        else:
            os.environ["ANCHORLINE_DISABLE_HUD"] = self._prev_disable
        self._project_dir.cleanup()
        self._data_dir.cleanup()

    def _widget(self, **kwargs):
        widget = create_qt_hud_widget(initial_root=str(self.root), enable_tray=False, enable_timers=False)
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        return widget

@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC01ThemesAndIcons(HudRedesignTestBase):
    def test_themes_persist_and_no_forbidden_glyphs(self) -> None:
        from PySide6 import QtWidgets
        widget = self._widget()
        self.assertEqual(widget._theme, "dark")
        widget.apply_bundle(_session_bundle())
        for name in ("light", "paper", "dark"):
            widget.set_theme(name)
            self.assertEqual(widget._theme, name)
            self.assertEqual(load_hud_prefs()["theme"], name)
            self.assertIn(HUD_THEMES[name]["BASE_BG"], widget.styleSheet())
        texts = []
        for cls in (QtWidgets.QLabel, QtWidgets.QPushButton, QtWidgets.QComboBox):
            for child in widget.findChildren(cls):
                texts.append(child.text() if hasattr(child, "text") else child.currentText())
                if isinstance(child, QtWidgets.QComboBox):
                    texts.extend(child.itemText(i) for i in range(child.count()))
        for text in texts:
            for glyph in FORBIDDEN_GLYPHS:
                self.assertNotIn(glyph, text, f"forbidden glyph {glyph!r} in {text!r}")

@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC02SingleRowSessionCombo(HudRedesignTestBase):
    def test_session_combo_compact_height_and_quick_switch(self) -> None:
        widget = self._widget()
        self._seed()
        widget.apply_bundle(_session_bundle())
        widget.show()
        from PySide6 import QtWidgets
        QtWidgets.QApplication.processEvents()
        texts = [widget.sessionCombo.itemText(i) for i in range(widget.sessionCombo.count())]
        self.assertEqual(widget.sessionCombo.count(), 10)
        self.assertIn("∑全局", texts[0])
        self.assertIn("本地", texts[-1])
        self.assertNotIn("📝", texts[-1])
        self.assertLessEqual(widget.height(), 340)
        self.assertGreaterEqual(widget.width(), 480)
        self.assertLessEqual(widget.width(), 580)

        views = _session_bundle()["session_views"]
        views["sess_99"] = {"session_id": "sess_99", "short_id": "S99", "title": "会话99", "changed_count": 99, "shields": {}}
        bundle = _session_bundle()
        bundle.update({"session_views": views, "selected_session_id": "sess_99", "current_session_view": views["sess_99"]})
        widget.apply_bundle(bundle)
        self.assertEqual(widget.sessionCombo.currentData(), "sess_99")
        self.assertTrue(any("S99" in widget.sessionCombo.itemText(i) for i in range(widget.sessionCombo.count())))

        idx = next(i for i in range(widget.sessionCombo.count()) if widget.sessionCombo.itemData(i) == "sess_2")
        widget.sessionCombo.setCurrentIndex(idx)
        self.assertEqual(widget._selected_sid, "sess_2")
        self.assertTrue(widget._manual_session)
        self.assertIn("恢复跟随", widget.btnFollow.text())
        widget.btnFollow.click()
        self.assertFalse(widget._manual_session)
        self.assertIn("跟随中", widget.btnFollow.text())

        widget.btnQuickAll.click()
        self.assertEqual(widget._selected_sid, ALL_SESSIONS_ID)
        self.assertEqual(widget.btnQuickAll.text(), "回当前")
        widget.btnQuickAll.click()
        self.assertFalse(widget._manual_session)

    def _seed(self) -> None:
        if not (self.root / ".anchorline" / "baseline.json").is_file():
            _seed_project(self.root)

@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC03LModeScrollAndAlignment(HudRedesignTestBase):
    def test_l_mode_immediate_sync_scroll_areas_and_height_cap(self) -> None:
        from PySide6 import QtCore, QtWidgets
        widget = self._widget()
        _seed_project(self.root)
        widget.apply_bundle(_session_bundle())
        widget.set_view_mode("l")
        self.assertIn("收起", widget.btnToggleExpand.text())
        self.assertTrue(widget.popover.isVisible())
        self.assertEqual(widget.popover.tabs.count(), 4)
        for index in range(4):
            areas = widget.popover.tabs.widget(index).findChildren(QtWidgets.QScrollArea)
            self.assertTrue(areas, f"tab {index} must contain a QScrollArea")
            self.assertFalse(areas[0].autoFillBackground())
            self.assertTrue(areas[0].viewport().testAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground))
        cap = int(widget._screen().availableGeometry().height() * 0.85)
        self.assertLessEqual(widget.height(), cap)
        widget.set_zoom_pct(150)
        self.assertLessEqual(widget.height(), cap)
        widget.set_zoom_pct(100)
        widget.show(); QtWidgets.QApplication.processEvents()
        widths = [label.width() for label in widget.popover._track_labels]
        values = [value.width() for value in widget.popover.track_values]
        self.assertEqual(len(set(widths)), 1, widths)
        self.assertEqual(len(set(values)), 1, values)
        lefts = {bar.mapTo(widget.popover, bar.rect().topLeft()).x() for bar in widget.popover.track_bars}
        self.assertEqual(len(lefts), 1, lefts)

@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC04NoMisclickShieldJumpsAndCompactBar(HudRedesignTestBase):
    @staticmethod
    def _click(target) -> None:
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        local = QPointF(4, 4)
        glob = QPointF(target.x() + 4, target.y() + 4)
        press = QMouseEvent(QEvent.Type.MouseButtonPress, local, glob, Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        release = QMouseEvent(QEvent.Type.MouseButtonRelease, local, glob, Qt.MouseButton.LeftButton,
                              Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        target.mousePressEvent(press); target.mouseReleaseEvent(release)

    def test_plain_click_does_not_collapse_and_shields_jump_tabs(self) -> None:
        widget = self._widget()
        _seed_project(self.root)
        widget.apply_bundle(_session_bundle())
        widget.set_view_mode("l")
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(8, 8), QPointF(widget.x() + 8, widget.y() + 8),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(8, 8), QPointF(widget.x() + 8, widget.y() + 8),
                              Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        widget.mousePressEvent(press); widget.mouseReleaseEvent(release)
        self.assertEqual(widget._mode, "l")

        widget.set_view_mode("m")
        self._click(widget.shieldRef)
        self.assertEqual(widget._mode, "l")
        self.assertEqual(widget.popover.tabs.currentIndex(), 1)
        widget.set_view_mode("m"); self._click(widget.shieldGate)
        self.assertEqual(widget.popover.tabs.currentIndex(), 2)
        widget.set_view_mode("m"); self._click(widget.shieldUsage)
        self.assertEqual(widget.popover.tabs.currentIndex(), 0)

        widget.set_view_mode("s")
        self.assertTrue(widget.lblProjectShort.text())
        widget.btnPillToM.click(); self.assertEqual(widget._mode, "m")
        widget.btnPillExpand.click(); self.assertEqual(widget._mode, "l")
        widget.set_view_mode("dock")
        self.assertEqual((widget.dock_tab.width(), widget.dock_tab.height()), (42, 126))

@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC05ZoomQssAndNoOverlap(HudRedesignTestBase):
    def test_tab_font_scales_with_zoom_and_shield_never_overlaps(self) -> None:
        from PySide6 import QtWidgets
        widget = self._widget()
        _seed_project(self.root)
        widget.apply_bundle(_session_bundle())
        widget.show(); QtWidgets.QApplication.processEvents()

        def tab_font_px() -> int:
            match = re.search(r"QTabBar::tab\s*\{([^}]*)\}", widget.styleSheet())
            self.assertIsNotNone(match)
            size = re.search(r"font-size:(\d+)px", match.group(1))
            self.assertIsNotNone(size)
            return int(size.group(1))

        widget.set_zoom_pct(100); size_100 = tab_font_px()
        widget.set_zoom_pct(150); size_150 = tab_font_px()
        self.assertGreater(size_150, size_100)
        QtWidgets.QApplication.processEvents()
        self.assertLessEqual(widget.shieldUsage.lblLabel.geometry().bottom(),
                             widget.shieldUsage.lblDetail.geometry().top() + 2)
        widget.set_zoom_pct(100)
        widths = [widget.width()]
        for step in ZOOM_STEPS[1:]:
            widget.set_zoom_pct(step); widths.append(widget.width())
        self.assertEqual(widths, sorted(widths))
        self.assertEqual(len(widths), len(set(widths)))

class TestTC06FollowNeverFallsBackToLocal(HudRedesignTestBase):
    def test_empty_active_session_follows_latest_real_session(self) -> None:
        _seed_project(self.root)
        tracks = read_json(session_tracks_path(self.root))
        tracks["baseline_snapshot"] = snapshot_workspace_files(self.root, [])
        tracks["sessions"] = {"sess_real": {"session_id": "sess_real", "short_id": "REAL", "title": "真实会话",
                                            "updated_at": "2026-12-06T01:00:00+00:00", "changed_files": {}, "focus": {}}}
        write_json_atomic(session_tracks_path(self.root), tracks)
        (self.root / "manual.py").write_text("x = 1\n", encoding="utf-8")
        write_json_atomic(active_workspace_path(), {"project_root": str(self.root.resolve()), "has_baseline": True,
                                                    "active_session_id": "", "updated_at": "2026-12-06T02:00:00+00:00"})
        bundle = build_multisession_hud_bundle(self.root)
        self.assertEqual(bundle["followed_session_id"], "sess_real")
        self.assertEqual(bundle["selected_session_id"], "sess_real")
        self.assertNotIn(bundle["followed_session_id"], (LOCAL_SESSION_ID, ALL_SESSIONS_ID))
        followed = resolve_followed_session(bundle["sessions_list"], active_ws={"active_session_id": ""})
        self.assertEqual(followed, "sess_real")

class TestTC07AgySessionPassthroughAndZcodeIsolation(HudRedesignTestBase):
    def _hook_env(self) -> dict:
        env = os.environ.copy()
        env["ANCHORLINE_DATA_DIR"] = self._data_dir.name
        env["ANCHORLINE_DISABLE_HUD"] = "1"
        for key in ("ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_CONVERSATION_ID"):
            env.pop(key, None)
        return env

    def test_all_events_publish_session_and_zcode_never_calls_agy(self) -> None:
        _seed_project(self.root)
        payload = {"cwd": str(self.root), "conversationId": "conv_abc"}
        for event in ("session-start", "pre-invocation", "pre-tool-use", "post-invocation", "stop"):
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "hooks" / "anchorline_hook.py"), event],
                input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                errors="replace", cwd=str(REPO_ROOT), env=self._hook_env(), timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            workspace = read_json(active_workspace_path())
            host_record = (workspace.get("hosts") or {}).get("antigravity") or workspace
            self.assertEqual(host_record.get("active_session_id"), "conv_abc", f"{event}: {workspace}")

        with mock.patch.dict(os.environ, {"ANTIGRAVITY_LS_ADDRESS": "http://127.0.0.1:1",
                                          "ANTIGRAVITY_CSRF_TOKEN": "tok"}):
            with mock.patch("urllib.request.urlopen") as urlopen:
                result = record_session_turn_end(self.root, "sess_z1", host="zcode")
        self.assertEqual(urlopen.call_count, 0)
        self.assertEqual(result["session_id"], "sess_z1")

@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC08HostIsolationAndProjectSwitch(HudRedesignTestBase):
    def test_last_ide_host_manual_reset_and_ghost_session(self) -> None:
        root_a = self.root
        root_b = Path(self._project_dir.name) / "OtherProj"
        root_b.mkdir()
        _seed_project(root_a, "HostA")
        _seed_project(root_b, "HostB")
        write_json_atomic(active_workspace_path(), {
            "project_root": str(root_b.resolve()), "has_baseline": True, "active_session_id": "sess_b1",
            "updated_at": "2026-12-06T03:00:00+00:00",
            "hosts": {
                "antigravity": {"project_root": str(root_a.resolve()), "has_baseline": True,
                                "active_session_id": "sess_a1", "updated_at": "2026-12-06T02:00:00+00:00"},
                "zcode": {"project_root": str(root_b.resolve()), "has_baseline": True,
                          "active_session_id": "sess_b1", "updated_at": "2026-12-06T01:00:00+00:00"},
            },
        })
        self.assertEqual(latest_ide_host(), "antigravity")
        widget = self._widget()
        self.assertEqual(widget._last_ide_host, "antigravity")
        views = {"sess_a1": {"session_id": "sess_a1", "shields": {}, "changed_files": []}}
        widget.apply_bundle({"initialized": True, "session_views": views, "sessions_list": [],
                             "selected_session_id": "sess_a1", "current_session_view": views["sess_a1"]})
        widget.select_session("sess_a1")
        self.assertTrue(widget._manual_session)
        with mock.patch("anchorline.corner_hud_qt_shell.inspect_foreground_window",
                        return_value={"process_name": "windowsterminal.exe", "title": "Terminal"}):
            widget._tick_visibility()
        self.assertEqual(widget._last_ide_host, "antigravity")
        self.assertEqual(Path(widget._root).resolve(), root_a.resolve())
        widget._switch_root(root_b)
        self.assertFalse(widget._manual_session)
        self.assertEqual(widget._selected_sid, "")

        save_hud_prefs({"selected_session_id": "stale-ghost-id", "selected_session_by_project": {}})
        ghost = create_qt_hud_widget(initial_root=str(root_a), enable_tray=False, enable_timers=False)
        try:
            ghost.apply_bundle({"initialized": True, "session_views": views, "sessions_list": [],
                                "selected_session_id": "stale-ghost-id",
                                "current_session_view": {"session_id": "stale-ghost-id", "shields": {}}})
            self.assertFalse(ghost._manual_session)
            self.assertEqual(ghost._selected_sid, "")
        finally:
            ghost.close(); ghost.deleteLater()

class TestTC09PerformanceAndCsrfDrain(HudRedesignTestBase):
    def test_stat_cache_git_shortcut_and_csrf_drain(self) -> None:
        _seed_project(self.root)
        cache: dict = {}
        snapshot = snapshot_workspace_files(self.root, [], stat_cache=cache)
        tracks = read_json(session_tracks_path(self.root))
        tracks.update({"baseline_snapshot": snapshot, "stat_cache": cache, "sessions": {}})
        write_json_atomic(session_tracks_path(self.root), tracks)
        calls = []
        original = Path.read_bytes

        def counting(path_self):
            calls.append(str(path_self))
            return original(path_self)

        with mock.patch.object(Path, "read_bytes", counting):
            local_dirty_files(self.root, tracks)
        self.assertEqual(calls, [])

        plain = Path(self._project_dir.name) / "NoGit"
        plain.mkdir()
        (plain / "a.py").write_text("x = 1\n", encoding="utf-8")
        with mock.patch("subprocess.run") as run:
            self.assertEqual(git_dirty(plain), {})
        self.assertEqual(run.call_count, 0)

        server = create_hub_server(port=0)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            register_project_in_hub(self.root)
            project_id = load_baseline(self.root)["meta"]["project_id"]
            body = json.dumps({"payload": "x" * 2048}).encode("utf-8")
            for _ in range(10):
                req = urllib.request.Request(base + f"/api/projects/{project_id}/lock", data=body, method="POST")
                req.add_header("Content-Type", "application/json")
                try:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        status = resp.status
                except urllib.error.HTTPError as exc:
                    status = exc.code
                    exc.read()
                self.assertEqual(status, 403)
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=5)

class TestTC10PolishStatusPipeline(HudRedesignTestBase):
    def test_polish_status_svg_and_offline_html(self) -> None:
        _seed_project(self.root, "PolishDemo", status="polish")
        state = load_baseline(self.root)
        errors, _warnings = validate_baseline_state(state)
        self.assertEqual(errors, [])
        out = render_all_project_artifacts(self.root)
        svg = (self.root / ".anchorline" / "diagrams" / "project-flowchart.svg").read_text(encoding="utf-8")
        self.assertIn("PRD-001", svg)
        self.assertIn("polish", svg.lower())
        html = Path(out["workbench"]).read_text(encoding="utf-8")
        self.assertIn("st-polish", html)
        self.assertIn("已完成待优化", html)

if __name__ == "__main__":
    unittest.main()

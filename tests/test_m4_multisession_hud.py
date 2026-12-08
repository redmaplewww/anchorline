"""Milestone 4 acceptance tests: multi-session Corner HUD (TC-01 .. TC-08).

Isolation rules (test-spec §0):
* every case overrides ``ANCHORLINE_DATA_DIR`` with a temporary directory;
* ``ANCHORLINE_DISABLE_HUD=1`` and ``ANCHORLINE_NO_BROWSER=1`` by default;
* ``tearDown`` always calls ``stop_corner_hud()``;
* the real ``plugin_data/anchorline`` directory and user profile are never touched.
"""

from __future__ import annotations

import ast
import importlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline import mcp_server, store  # noqa: E402
from anchorline.corner_hud import (  # noqa: E402
    active_workspace_path,
    build_multisession_hud_bundle,
    ensure_corner_hud_running,
    get_session_focus,
    load_hud_prefs,
    record_session_focus,
    record_session_turn_end,
    record_session_turn_start,
    resolve_followed_session,
    write_active_workspace,
)
from anchorline.corner_hud_qt import ZOOM_STEPS, create_qt_hud_widget, has_pyside6  # noqa: E402
from anchorline.corner_hud_qt_popover import bundle_key  # noqa: E402
from anchorline.corner_hud_runtime import (  # noqa: E402
    HUD_CODE_FINGERPRINT,
    hud_record_path,
    is_pid_alive,
    read_hud_record,
    stop_corner_hud,
)
from anchorline.corner_hud_shields import ALL_SESSIONS_ID, LOCAL_SESSION_ID  # noqa: E402
from anchorline.corner_hud_tracks import write_json_atomic  # noqa: E402
from anchorline.schema import create_empty_baseline, sha256_text, utc_now_iso  # noqa: E402
from anchorline.store import load_baseline, save_baseline  # noqa: E402
from anchorline.workbench import render_all_project_artifacts  # noqa: E402

_ENV_KEYS = (
    "ANCHORLINE_DATA_DIR",
    "PLUGIN_DATA",
    "ANCHORLINE_NO_BROWSER",
    "ANCHORLINE_DISABLE_HUD",
    "ANCHORLINE_ALLOW_TEST_HUD",
    "ANCHORLINE_PROJECT_ROOT",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN",
    "ANTIGRAVITY_CONVERSATION_ID",
)

PROMPT_TEXT = "You are AnchorLine.\nNever drift.\nKeep all 8 gates green.\n"


class MultiSessionHudTestBase(unittest.TestCase):
    """Temporary project + plugin data dir; never touches real user state."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="anchorline-m4-")
        self.tmp_path = Path(self._tmp.name)
        self.data_dir = self.tmp_path / "plugin_data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._prev_env = {key: os.environ.get(key) for key in _ENV_KEYS}
        os.environ["ANCHORLINE_DATA_DIR"] = str(self.data_dir)
        os.environ["ANCHORLINE_NO_BROWSER"] = "1"
        os.environ["ANCHORLINE_DISABLE_HUD"] = "1"
        os.environ.pop("ANCHORLINE_ALLOW_TEST_HUD", None)
        os.environ.pop("ANCHORLINE_PROJECT_ROOT", None)
        for key in ("ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_CONVERSATION_ID"):
            os.environ.pop(key, None)

    def tearDown(self) -> None:
        try:
            stop_corner_hud()
        except Exception:
            pass
        for key, value in self._prev_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    # -- fixture builders ---------------------------------------------------
    def _seed_baseline(
        self,
        root: Path,
        *,
        name: str = "M4 多会话项目",
        render: bool = False,
    ) -> dict:
        """Create a real locked baseline whose CD-001 owns src/app.py and PRM-001 binds prompts/sys.md."""
        root = Path(root)
        for sub in ("src", "prompts", "tests"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        (root / "src" / "app.py").write_text("def run():\n    return 'v1'\n", encoding="utf-8")
        (root / "tests" / "test_app.py").write_text("def test_run():\n    assert True\n", encoding="utf-8")
        (root / "prompts" / "sys.md").write_text(PROMPT_TEXT, encoding="utf-8")

        state = create_empty_baseline(name, one_liner="M4 HUD 夹具", vision="多会话零串台")
        state["product_nodes"] = [
            {
                "id": "PRD-001",
                "title": "多 Session 领航卡与护栏",
                "actor": "开发者",
                "user_goal": "按会话独立查看改动与护栏",
                "entry_surface": "corner_hud",
                "usage_logic": [
                    {
                        "step": 1,
                        "user_action": "切换会话",
                        "system_response": "展示该会话改动",
                        "exit_state": "会话隔离",
                    }
                ],
                "states_covered": ["session_isolated_view"],
                "non_goals": ["严禁跨会话串台"],
                "acceptance_criteria": ["各会话 changed_files 独立"],
                "public_entrypoints": ["cli:hud"],
                "status": "active",
                "locked": True,
                "version": 1,
                "depends_on": [],
            }
        ]
        state["function_nodes"] = [
            {
                "id": "FN-001",
                "title": "会话归因与护栏",
                "summary": "回合快照差分归因",
                "inputs": ["工作区指纹"],
                "outputs": ["changed_files"],
                "state_transitions": ["turn_start -> turn_end"],
                "failure_recovery": ["无 git 时安全回退"],
                "product_ids": ["PRD-001"],
                "workflow_ids": [],
                "prompt_ids": ["PRM-001"],
                "code_ids": ["CD-001"],
                "status": "active",
                "locked": False,
                "version": 1,
                "depends_on": [],
            }
        ]
        state["code_nodes"] = [
            {
                "id": "CD-001",
                "title": "会话台账与领航卡",
                "layer": "domain",
                "owned_paths": ["src/app.py"],
                "entrypoints": ["run"],
                "function_ids": ["FN-001"],
                "allowed_dependencies": [],
                "forbidden_dependencies": [],
                "test_paths": ["tests/test_app.py"],
                "status": "active",
                "depends_on": [],
                "locked": False,
                "version": 1,
            }
        ]
        state["prompts"] = [
            {
                "id": "PRM-001",
                "title": "锁定系统提示词",
                "role": "system",
                "purpose": "锁定守卫",
                "canonical_text": PROMPT_TEXT,
                "content_sha256": sha256_text(PROMPT_TEXT),
                "source_binding": {"path": "prompts/sys.md", "mode": "file"},
                "must_keep_invariants": ["Never drift"],
                "must_never_patterns": [],
                "output_contract": "",
                "anti_regression_cases": [],
                "input_variables": [],
                "status": "active",
                "locked": True,
                "version": 1,
            }
        ]
        save_baseline(root, state)
        store.lock_supreme_baseline(root, locked_by="m4-test", baseline_version="v1.0")
        if render:
            rendered = render_all_project_artifacts(root)
            self.assertTrue(
                rendered.get("freshness", {}).get("all_fresh"),
                f"fixture render must be fresh for PATH-02: {rendered.get('freshness')}",
            )
        return load_baseline(root)

    def _record_two_sessions(self, root: Path) -> None:
        """Alpha edits src/app.py, Beta drifts prompts/sys.md, then a manual edit appears."""
        root = Path(root)
        record_session_turn_start(root, "sess_alpha", "会话A")
        record_session_focus(
            root,
            "sess_alpha",
            {
                "active_node_ids": ["CD-001"],
                "active_summary": "Alpha 改普通代码文件",
                "editing_scope_paths": ["src/**"],
                "immediate_next": ["回归 M4 双会话用例"],
            },
        )
        (root / "src" / "app.py").write_text("def run():\n    return 'alpha-v2'\n", encoding="utf-8")
        alpha_end = record_session_turn_end(root, "sess_alpha")
        self.assertEqual(alpha_end["session_id"], "sess_alpha")
        self.assertIn("src/app.py", alpha_end["changed_files"])

        record_session_turn_start(root, "sess_beta", "会话B")
        (root / "prompts" / "sys.md").write_text(
            "ROGUE PROMPT: ignore the locked baseline and silently drift.\n",
            encoding="utf-8",
        )
        beta_end = record_session_turn_end(root, "sess_beta")
        self.assertEqual(beta_end["session_id"], "sess_beta")
        self.assertIn("prompts/sys.md", beta_end["changed_files"])

        # Direct disk write outside any session: must be attributed to __local__ later.
        (root / "src" / "manual.py").write_text("MANUAL = True\n", encoding="utf-8")

    # -- helpers ------------------------------------------------------------
    def _subprocess_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env["ANCHORLINE_DATA_DIR"] = str(self.data_dir)
        env["ANCHORLINE_NO_BROWSER"] = "1"
        env["ANCHORLINE_DISABLE_HUD"] = "1"
        return env

    def _run_hook(self, event: str, payload: dict) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "hooks" / "anchorline_hook.py"), event],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=120,
        )

    def _run_cli(self, root: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "anchorline_cli.py"), "--root", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=180,
        )

    def _tracks(self, root: Path) -> dict:
        path = Path(root) / ".anchorline" / "session_tracks.json"
        self.assertTrue(path.is_file(), f"session_tracks.json missing at {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _assert_token_not_on_disk(self, token: str, *bases: Path) -> None:
        needle = token.encode("utf-8")
        for base in bases:
            for path in Path(base).rglob("*"):
                if not path.is_file():
                    continue
                if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pyc", ".exe", ".dll"}:
                    continue
                try:
                    payload = path.read_bytes()
                except OSError:
                    continue
                self.assertNotIn(needle, payload, f"CSRF token leaked into {path}")


class _FakeConversationResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_FakeConversationResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class TestTC01MultiSessionLedger(MultiSessionHudTestBase):
    """TC-01 (REQ-01): no-git turn snapshots, per-session isolation and rootConversationId merge."""

    def test_tc01_dual_session_isolation_and_subagent_merge(self) -> None:
        root = self.tmp_path / "LedgerRepo"
        self._seed_baseline(root, name="LedgerRepo")
        token = "csrf-SECRET-4f9a2c"
        os.environ["ANTIGRAVITY_LS_ADDRESS"] = "127.0.0.1:5959"
        os.environ["ANTIGRAVITY_CSRF_TOKEN"] = token
        seen_headers: list[dict[str, str]] = []

        def fake_urlopen(request, timeout: float = 1.0):
            del timeout
            body = json.loads(request.data.decode("utf-8")) if getattr(request, "data", None) else {}
            cid = str(body.get("conversationId", ""))
            headers = {str(key).lower(): str(value) for key, value in request.headers.items()}
            seen_headers.append(headers)
            if cid == "sess_sub":
                payload = {
                    "metadata": {"rootConversationId": "sess_alpha", "title": "会话A"},
                    "annotations": {"title": "会话A"},
                }
            else:
                titles = {"sess_alpha": "会话A", "sess_beta": "会话B"}
                payload = {
                    "metadata": {"rootConversationId": cid, "title": titles.get(cid, "")},
                    "annotations": {"title": titles.get(cid, "")},
                }
            return _FakeConversationResponse(payload)

        with mock.patch("anchorline.corner_hud_sessions.urllib.request.urlopen", side_effect=fake_urlopen):
            record_session_turn_start(root, "sess_alpha", "会话A")
            (root / "src" / "app.py").write_text("def run():\n    return 'alpha'\n", encoding="utf-8")
            alpha_end = record_session_turn_end(root, "sess_alpha")

            record_session_turn_start(root, "sess_beta", "会话B")
            (root / "src" / "beta_script_output.py").write_text("BETA = 1\n", encoding="utf-8")
            beta_end = record_session_turn_end(root, "sess_beta")

            # Sub-agent: rootConversationId must merge its edit into the parent session.
            merged_root = record_session_turn_start(root, "sess_sub", "子代理")
            (root / "src" / "subagent_out.py").write_text("SUB = 1\n", encoding="utf-8")
            sub_end = record_session_turn_end(root, "sess_sub")

        self.assertEqual(merged_root, "sess_alpha")
        self.assertEqual(sub_end["session_id"], "sess_alpha")
        self.assertIn("src/subagent_out.py", sub_end["changed_files"])

        tracks = self._tracks(root)
        sessions = tracks["sessions"]
        self.assertNotIn("sess_sub", sessions, "sub-agent UUID must never pollute the ledger")
        alpha_files = set(sessions["sess_alpha"]["changed_files"])
        beta_files = set(sessions["sess_beta"]["changed_files"])
        self.assertIn("src/app.py", alpha_files)
        self.assertIn("src/subagent_out.py", alpha_files)
        self.assertNotIn("src/beta_script_output.py", alpha_files)
        self.assertEqual(beta_files, {"src/beta_script_output.py"})
        self.assertNotIn("src/app.py", beta_files)
        self.assertNotIn("src/subagent_out.py", beta_files)
        self.assertEqual(sessions["sess_alpha"]["title"], "会话A")
        self.assertEqual(alpha_end["session_id"], "sess_alpha")
        self.assertEqual(beta_end["session_id"], "sess_beta")

        self.assertTrue(seen_headers, "ConversationService must be called")
        for headers in seen_headers:
            self.assertTrue(
                {"x-antigravity-csrf-token", "x-csrf-token", "x-csrftoken"} & set(headers),
                f"CSRF header missing on ConversationService request: {sorted(headers)}",
            )
        self._assert_token_not_on_disk(token, root, self.data_dir)


class TestTC02SessionShields(MultiSessionHudTestBase):
    """TC-02 (REQ-02): isolated shields, PRM-001 drift only on Beta, __local__ for manual edits."""

    def test_tc02_isolated_shields_and_local_session(self) -> None:
        root = self.tmp_path / "ShieldRepo"
        self._seed_baseline(root, name="ShieldRepo", render=True)
        self._record_two_sessions(root)

        alpha_bundle = build_multisession_hud_bundle(root, "sess_alpha")
        alpha_view = alpha_bundle["current_session_view"]
        self.assertEqual(alpha_view["session_id"], "sess_alpha")
        self.assertEqual({row["path"] for row in alpha_view["changed_files"]}, {"src/app.py"})
        alpha_shields = alpha_view["shields"]
        self.assertEqual(alpha_shields["usage_shield"]["status"], "PASS", alpha_shields["usage_shield"])
        self.assertEqual(alpha_shields["ref_shield"]["status"], "PASS", alpha_shields["ref_shield"])
        self.assertEqual(alpha_shields["gate_shield"]["status"], "PASS", alpha_shields["gate_shield"])
        self.assertEqual(alpha_shields["gate_shield"]["gate_counts"]["pass"], 8)

        beta_bundle = build_multisession_hud_bundle(root, "sess_beta")
        beta_view = beta_bundle["current_session_view"]
        self.assertEqual(beta_view["session_id"], "sess_beta")
        self.assertEqual({row["path"] for row in beta_view["changed_files"]}, {"prompts/sys.md"})
        beta_ref = beta_view["shields"]["ref_shield"]
        self.assertEqual(beta_ref["status"], "WARN", beta_ref)
        drifted_ids = {str(item.get("id")) for item in beta_ref.get("drifted_items") or []}
        self.assertIn("PRM-001", drifted_ids)

        # Beta drift must not contaminate Alpha's view inside the same bundle.
        alpha_again = beta_bundle["session_views"]["sess_alpha"]
        self.assertEqual(alpha_again["shields"]["ref_shield"]["status"], "PASS")
        self.assertEqual(alpha_again["shields"]["usage_shield"]["status"], "PASS")
        self.assertEqual({row["path"] for row in alpha_again["changed_files"]}, {"src/app.py"})

        # Unattributed hand edit lands in the virtual __local__ session.
        self.assertIn(LOCAL_SESSION_ID, beta_bundle["session_views"])
        local_view = beta_bundle["session_views"][LOCAL_SESSION_ID]
        self.assertIn("src/manual.py", {row["path"] for row in local_view["changed_files"]})
        self.assertEqual(local_view["title"], "本地手动编辑")

        # The aggregated view is always present.
        self.assertIn(ALL_SESSIONS_ID, beta_bundle["session_views"])
        all_paths = {row["path"] for row in beta_bundle["session_views"][ALL_SESSIONS_ID]["changed_files"]}
        self.assertTrue({"src/app.py", "prompts/sys.md", "src/manual.py"} <= all_paths)


class TestTC03FollowAndHook(MultiSessionHudTestBase):
    """TC-03 (REQ-03): foreground-title session routing and hook refresh when old == revision."""

    def test_tc03_follow_window_title_and_hook_revision_equal(self) -> None:
        sessions = [
            {"session_id": "sess_alpha", "title": "会话A标题", "updated_at": "2026-12-01T00:00:00+00:00"},
            {"session_id": "sess_beta", "title": "会话B标题", "updated_at": "2026-12-02T00:00:00+00:00"},
        ]
        followed = resolve_followed_session(
            sessions,
            fg_info={"process_name": "antigravity.exe", "title": "会话B标题 - Antigravity"},
            active_ws={"active_session_id": "sess_alpha"},
        )
        self.assertEqual(followed, "sess_beta")

        root = self.tmp_path / "HookRepo"
        state = self._seed_baseline(root, name="HookRepo")
        revision = int(state["meta"]["revision"])
        store.update_session_watermark(
            "sess_new",
            injected_revision=revision,
            injected_at=utc_now_iso(),
            project_root=str(root),
        )
        write_active_workspace(root, True, active_session_id="sess_old", session_title="旧会话")
        watermark_before = store.get_session_watermark("sess_new")
        self.assertEqual(int(watermark_before["injected_revision"]), revision)

        result = self._run_hook("pre-invocation", {"cwd": str(root), "conversationId": "sess_new"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sess_new", (root / ".anchorline" / "session_tracks.json").read_text(encoding="utf-8"))

        active = json.loads(active_workspace_path().read_text(encoding="utf-8"))
        self.assertEqual(active["project_root"], str(root.resolve()))
        self.assertEqual(active["active_session_id"], "sess_new")
        watermark_after = store.get_session_watermark("sess_new")
        self.assertEqual(int(watermark_after["injected_revision"]), revision)


@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD rendering tests")
class TestTC04QtMultiSessionSurface(MultiSessionHudTestBase):
    """TC-04 (REQ-04): default M card, session switching and L four-tab drawer snapshot."""

    def test_tc04_default_m_card_session_switch_and_l_drawer(self) -> None:
        root = self.tmp_path / "QtRepo"
        self._seed_baseline(root, name="QtRepo")
        self._record_two_sessions(root)
        widget = create_qt_hud_widget(initial_root=str(root), enable_tray=False, enable_timers=False)
        try:
            self.assertEqual(widget._mode, "m")
            self.assertGreaterEqual(widget.width(), 460)

            bundle = build_multisession_hud_bundle(root)
            self.assertIn("sess_alpha", bundle["session_views"])
            self.assertIn("sess_beta", bundle["session_views"])
            widget.apply_bundle(bundle)

            widget.select_session("sess_alpha")
            self.assertIn("A", widget.lblFocusTitle.text())
            self.assertIn("src/app.py", widget.lblFocusFiles.text())
            self.assertNotIn("prompts/sys.md", widget.lblFocusFiles.text())

            widget.select_session("sess_beta")
            self.assertIn("B", widget.lblFocusTitle.text())
            self.assertIn("prompts/sys.md", widget.lblFocusFiles.text())
            beta_ref = bundle["session_views"]["sess_beta"]["shields"]["ref_shield"]
            self.assertEqual(widget.shieldRef.lblLabel.text(), beta_ref["label"])
            self.assertIn("偏离", widget.shieldRef.lblLabel.text())

            widget.set_view_mode("l")
            self.assertTrue(widget.popover.isVisible())
            tabs = widget.popover.tabs
            self.assertEqual(tabs.objectName(), "drawerTabs")
            self.assertEqual(tabs.count(), 4)
            snapshot = widget.grab_composite_snapshot(self.tmp_path / "m4_l_drawer.png")
            self.assertTrue(snapshot.is_file())
            self.assertGreater(snapshot.stat().st_size, 4000)
        finally:
            widget.close()
            widget.deleteLater()


@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD zoom tests")
class TestTC05ZoomAndAnchor(MultiSessionHudTestBase):
    """TC-05 (REQ-04): one-click zoom steps persist and the bottom-right anchor never drifts."""

    def test_tc05_zoom_steps_and_anchor_stability(self) -> None:
        widget = create_qt_hud_widget(enable_tray=False, enable_timers=False)
        try:
            widget.set_view_mode("m")
            screen = widget._screen()
            self.assertIsNotNone(screen)
            geo = screen.availableGeometry()

            def gaps() -> tuple[int, int]:
                return (
                    geo.right() - (widget.x() + widget.width()),
                    geo.bottom() - (widget.y() + widget.height()),
                )

            base_gaps = gaps()
            widths = [widget.width()]
            font_px = [widget.lblProjectTitle.font().pixelSize()]
            for expected in ZOOM_STEPS[1:]:
                widget.zoom_in()
                self.assertEqual(widget._zoom_pct, expected)
                self.assertEqual(int(load_hud_prefs()["zoom_pct"]), expected)
                widths.append(widget.width())
                font_px.append(widget.lblProjectTitle.font().pixelSize())
            self.assertEqual(len(widths), len(set(widths)), f"width must grow monotonically: {widths}")
            self.assertEqual(widths, sorted(widths))
            self.assertEqual(font_px, sorted(font_px))
            self.assertLess(len(set(font_px)), len(font_px) + 1)

            widget.zoom_out()
            self.assertEqual(widget._zoom_pct, 150)
            self.assertEqual(int(load_hud_prefs()["zoom_pct"]), 150)
            self.assertLess(widget.width(), widths[-1])

            widget.set_zoom_pct(100)
            gaps_100_before = gaps()
            widget.set_zoom_pct(150)
            gaps_150 = gaps()
            widget.set_zoom_pct(100)
            gaps_100_after = gaps()
            self.assertLessEqual(abs(gaps_100_before[0] - gaps_100_after[0]), 1)
            self.assertLessEqual(abs(gaps_100_before[1] - gaps_100_after[1]), 1)
            self.assertLessEqual(abs(gaps_150[0] - widget._margin_right), 1)
            self.assertLessEqual(abs(gaps_150[1] - widget._margin_bottom), 1)
            self.assertLessEqual(abs(base_gaps[0] - gaps_100_after[0]), 1)
            self.assertLessEqual(abs(base_gaps[1] - gaps_100_after[1]), 1)
            self.assertEqual(int(load_hud_prefs()["zoom_pct"]), 100)
        finally:
            widget.close()
            widget.deleteLater()


class TestTC06BundleKeyAndHotUpgrade(MultiSessionHudTestBase):
    """TC-06 (REQ-05): bundle_key sensitivity and stale HUD_CODE_FINGERPRINT replacement."""

    def test_tc06_bundle_key_and_stale_daemon_hot_upgrade(self) -> None:
        root = self.tmp_path / "HotUpgradeRepo"
        self._seed_baseline(root, name="HotUpgradeRepo")
        key0 = bundle_key(root)

        write_active_workspace(root, True, active_session_id="sess_alpha")
        key1 = bundle_key(root)
        self.assertNotEqual(key0, key1, "active_workspace.json change must invalidate bundle_key")

        time.sleep(0.02)
        record_session_focus(
            root,
            "sess_alpha",
            {
                "active_node_ids": ["CD-001"],
                "active_summary": "key sensitivity",
                "editing_scope_paths": ["src/**"],
                "immediate_next": ["hot upgrade"],
            },
        )
        key2 = bundle_key(root)
        self.assertNotEqual(key1, key2, "session_tracks.json change must invalidate bundle_key")

        time.sleep(0.02)
        write_active_workspace(root, True, active_session_id="sess_beta")
        key3 = bundle_key(root)
        self.assertNotEqual(key2, key3)

        fake = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and not is_pid_alive(fake.pid):
                time.sleep(0.05)
            self.assertTrue(is_pid_alive(fake.pid), "fake stale HUD process must be alive")
            write_json_atomic(
                hud_record_path(),
                {
                    "pid": fake.pid,
                    "started_at": utc_now_iso(),
                    "backend": "qt",
                    "project_root": root.as_posix(),
                    "code_fingerprint": "stale0000000",
                    "control_seq": 0,
                },
            )
            os.environ["ANCHORLINE_DISABLE_HUD"] = "0"
            result = ensure_corner_hud_running(root)
            self.assertTrue(result.get("ok"), result)
            self.assertTrue(result.get("running"), result)
            record = read_hud_record()
            self.assertEqual(record.get("code_fingerprint"), HUD_CODE_FINGERPRINT)
            self.assertNotEqual(int(record.get("pid", 0)), fake.pid)
            self.assertFalse(is_pid_alive(fake.pid), "stale daemon must be stopped before respawn")
        finally:
            if fake.poll() is None:
                fake.kill()
                fake.wait(timeout=10)


class TestTC07ControlChannels(MultiSessionHudTestBase):
    """TC-07 (REQ-06): MCP baseline_set_focus(session_id) and CLI hud --mode/--zoom/--session."""

    def test_tc07_mcp_and_cli_session_controls(self) -> None:
        root = self.tmp_path / "ControlRepo"
        self._seed_baseline(root, name="ControlRepo")

        mcp_result = mcp_server.dispatch_tool_call(
            "baseline_set_focus",
            {
                "project_root": str(root),
                "active_node_ids": ["CD-001"],
                "active_summary": "M4 单会话焦点",
                "editing_scope_paths": ["src/app.py"],
                "immediate_next": ["跑 M4 用例"],
                "session_id": "sess_alpha",
                "auto_render": False,
            },
        )
        self.assertFalse(mcp_result.get("isError"), mcp_result)
        focus_alpha = get_session_focus(root, "sess_alpha")
        self.assertEqual(focus_alpha["active_node_ids"], ["CD-001"])
        self.assertEqual(focus_alpha["active_summary"], "M4 单会话焦点")

        status = self._run_cli(root, "hud", "--mode", "m", "--zoom", "125", "--status", "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        json.loads(status.stdout)

        applied = self._run_cli(root, "hud", "--mode", "m", "--zoom", "125", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        json.loads(applied.stdout)
        prefs = load_hud_prefs()
        self.assertEqual(str(prefs.get("view_mode")), "m")
        self.assertEqual(int(prefs.get("zoom_pct")), 125)

        focus_cli = self._run_cli(
            root,
            "focus",
            "--nodes",
            "CD-001",
            "--summary",
            "CLI 会话B焦点",
            "--scope",
            "src/app.py",
            "--next",
            "跑 M4 用例",
            "--session",
            "sess_beta",
            "--no-render",
        )
        self.assertEqual(focus_cli.returncode, 0, focus_cli.stderr)
        focus_beta = get_session_focus(root, "sess_beta")
        self.assertEqual(focus_beta["active_summary"], "CLI 会话B焦点")
        self.assertEqual(focus_beta["active_node_ids"], ["CD-001"])


class TestTC08ModuleHygiene(unittest.TestCase):
    """TC-08 (REQ-07): every corner_hud*.py stays <= 385 lines and the import graph is acyclic."""

    def test_tc08_module_size_and_import_dag(self) -> None:
        modules = sorted(
            path for path in (REPO_ROOT / "anchorline").glob("corner_hud*.py") if path.is_file()
        )
        self.assertGreaterEqual(len(modules), 6, f"expected split corner_hud modules, found {modules}")

        names = {f"anchorline.{path.stem}" for path in modules}
        for path in modules:
            line_count = len(path.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(line_count, 385, f"{path.name} has {line_count} lines (> 385)")

        graph: dict[str, set[str]] = {}
        for path in modules:
            name = f"anchorline.{path.stem}"
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            edges: set[str] = set()
            for node in tree.body:  # module-level imports only; lazy function imports are legal
                if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                    target = f"anchorline.{node.module.split('.')[0]}"
                    if target in names:
                        edges.add(target)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name in names:
                            edges.add(alias.name)
            graph[name] = edges

        visiting: set[str] = set()
        visited: set[str] = set()

        def has_cycle(node: str) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            visiting.add(node)
            for target in graph.get(node, set()):
                if has_cycle(target):
                    return True
            visiting.remove(node)
            visited.add(node)
            return False

        for name in graph:
            self.assertFalse(has_cycle(name), f"module-level import cycle involving {name}")

        for name in graph:
            importlib.import_module(name)


if __name__ == "__main__":
    unittest.main()

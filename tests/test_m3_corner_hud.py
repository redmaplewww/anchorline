"""Milestone 3 acceptance tests: Corner HUD visibility, daemon lifecycle, hooks & CLI (TC-01 .. TC-08)."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline import audit, corner_hud_runtime, mcp_server, store  # noqa: E402
from anchorline.capsule_ui import build_capsule_bundle  # noqa: E402
from anchorline.corner_hud import evaluate_visibility_and_project  # noqa: E402
from anchorline.corner_hud_qt import create_qt_hud_widget, has_pyside6  # noqa: E402
from anchorline.corner_hud_runtime import (  # noqa: E402
    active_workspace_path,
    ensure_corner_hud_running,
    is_pid_alive,
    read_hud_record,
    stop_corner_hud,
)

_ENV_KEYS = (
    "ANCHORLINE_DATA_DIR",
    "PLUGIN_DATA",
    "ANCHORLINE_NO_BROWSER",
    "ANCHORLINE_DISABLE_HUD",
    "ANCHORLINE_ALLOW_TEST_HUD",
)


def _load_hook_module():
    """Import hooks/anchorline_hook.py without executing its CLI entry point."""
    spec = importlib.util.spec_from_file_location(
        "anchorline_hook_under_test", REPO_ROOT / "hooks" / "anchorline_hook.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _seed_baseline(root: Path, name: str) -> None:
    """Create a minimal real baseline project (single-instance HUD daemon needs .anchorline/baseline.json)."""
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "main.py").write_text("def run():\n    return {'ok': True}\n", encoding="utf-8")
    store.init_project_baseline(root, project_name=name, one_liner="M3 HUD test fixture", vision="No drift")


def _registered(root: Path, name: str) -> dict:
    return {
        "project_root": str(root),
        "project_name": name,
        "baseline_exists": True,
        "updated_at": "2026-12-01T00:00:00Z",
    }


class CornerHudTestBase(unittest.TestCase):
    """Every case runs against an isolated plugin data dir and never touches the real user profile."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="anchorline-m3-")
        self.tmp_path = Path(self._tmp.name)
        self.data_dir = self.tmp_path / "plugin_data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._prev_env = {key: os.environ.get(key) for key in _ENV_KEYS}
        os.environ["ANCHORLINE_DATA_DIR"] = str(self.data_dir)
        os.environ["ANCHORLINE_NO_BROWSER"] = "1"
        os.environ["ANCHORLINE_DISABLE_HUD"] = "1"
        os.environ.pop("ANCHORLINE_ALLOW_TEST_HUD", None)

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

    def _active_workspace(self) -> dict:
        path = active_workspace_path()
        self.assertTrue(path.is_file(), f"active_workspace.json missing at {path}")
        return json.loads(path.read_text(encoding="utf-8"))


class TestTC01GlobalStateDir(CornerHudTestBase):
    """TC-01 (REQ-01): store / hook / MCP resolve one plugin-global dir; legacy ~/.anchorline-hub migrates."""

    def test_tc01_cross_process_state_and_legacy_migration(self) -> None:
        expected = Path(os.environ["ANCHORLINE_DATA_DIR"]).resolve()
        self.assertEqual(store.resolve_plugin_data_dir(), expected)

        hook_mod = _load_hook_module()
        hook_mod.write_active_workspace(self.tmp_path / "HookProj", True)
        self.assertEqual(active_workspace_path().parent, expected)
        self.assertTrue(active_workspace_path().is_file())
        self.assertEqual(mcp_server._active_ws_state_file().parent, expected)

        fake_home = self.tmp_path / "fake_home"
        legacy_root = self.tmp_path / "LegacyProj"
        legacy_root.mkdir(parents=True, exist_ok=True)
        legacy_file = fake_home / ".anchorline-hub" / "projects.json"
        legacy_file.parent.mkdir(parents=True, exist_ok=True)
        legacy_file.write_text(
            json.dumps(
                {
                    "projects": [
                        {
                            "project_id": "proj_legacy",
                            "project_name": "LegacyProj",
                            "project_root": str(legacy_root),
                            "baseline_version": "v1.0",
                            "locked": True,
                            "overall_pct": 12.5,
                            "updated_at": "2025-01-01T00:00:00Z",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANCHORLINE_DATA_DIR", None)
            os.environ.pop("PLUGIN_DATA", None)
            with mock.patch.object(Path, "home", return_value=fake_home):
                resolved = store.resolve_plugin_data_dir()
                default_dir = fake_home / ".gemini" / "antigravity" / "plugin_data" / "anchorline"
                self.assertEqual(Path(os.path.normcase(resolved)), Path(os.path.normcase(default_dir.resolve())))
                self.assertTrue((default_dir / "projects.json").is_file())
                names = [str(item.get("project_name", "")) for item in store.list_registered_projects()]
                self.assertIn("LegacyProj", names)


class TestTC02NoWindowFlag(CornerHudTestBase):
    """TC-02 (REQ-02): _run_git passes CREATE_NO_WINDOW on Windows and still extracts git output."""

    def test_tc02_create_no_window_flag(self) -> None:
        fake = mock.Mock(returncode=0, stdout=" M anchorline/store.py\n")
        with mock.patch("anchorline.audit.subprocess.run", return_value=fake) as run_mock, mock.patch.object(
            os, "name", "nt"
        ):
            code, out = audit._run_git(Path("."), ["status", "--porcelain"])
        self.assertEqual(code, 0)
        self.assertIn("anchorline/store.py", out)
        kwargs = run_mock.call_args.kwargs
        self.assertIn("creationflags", kwargs)
        self.assertNotEqual(kwargs["creationflags"], 0)
        self.assertNotEqual(
            kwargs["creationflags"] & getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            0,
        )


class TestTC03VisibilityMatrix(CornerHudTestBase):
    """TC-03 (REQ-03): self-exempt, fullscreen hide, browser gating, title project switch, no-baseline, always."""

    def setUp(self) -> None:
        super().setUp()
        self.alpha = self.tmp_path / "AlphaRepo"
        self.beta = self.tmp_path / "BetaService"
        self.alpha.mkdir()
        self.beta.mkdir()
        self.registered = [_registered(self.beta, "BetaService"), _registered(self.alpha, "AlphaRepo")]
        self.active_alpha = {"project_root": str(self.alpha), "has_baseline": True}

    def _evaluate(self, fg_info: dict, *, mode: str = "smart", active_ws: dict | None = None,
                  self_pid: int = 4242, current_root: str = "") -> dict:
        return evaluate_visibility_and_project(
            fg_info,
            self_pid=self_pid,
            hud_interacting=False,
            visibility_mode=mode,
            registered_projects=self.registered,
            active_ws=self.active_alpha if active_ws is None else active_ws,
            current_root=current_root,
        )

    def test_tc03_visibility_and_project_matrix(self) -> None:
        # 1. Self PID exemption: never hide itself.
        self_info = {"pid": 9999, "process_name": "pythonw.exe", "title": "AnchorLine HUD", "is_fullscreen_cover": False}
        self.assertTrue(self._evaluate(self_info, self_pid=9999)["should_show"])

        # 2. External fullscreen video hides the HUD.
        fullscreen = {
            "pid": 2001,
            "process_name": "chrome.exe",
            "title": "Bilibili - 全屏播放",
            "is_fullscreen_cover": True,
        }
        verdict = self._evaluate(fullscreen)
        self.assertFalse(verdict["should_show"])
        self.assertEqual(verdict["reason"], "fullscreen_external")

        # 3. Plain browser page hides; AnchorLine hub / localhost pages show.
        edge_plain = {"pid": 2002, "process_name": "msedge.exe", "title": "GitHub - Dashboard",
                      "is_fullscreen_cover": False}
        self.assertFalse(self._evaluate(edge_plain)["should_show"])
        edge_hub = {"pid": 2003, "process_name": "msedge.exe",
                    "title": "AnchorLine 基线主航道 · 全景总台", "is_fullscreen_cover": False}
        self.assertTrue(self._evaluate(edge_hub)["should_show"])
        chrome_hub = {"pid": 2004, "process_name": "chrome.exe",
                      "title": "127.0.0.1:18920/?project=proj_1", "is_fullscreen_cover": False}
        self.assertTrue(self._evaluate(chrome_hub)["should_show"])

        # 4. Foreground dev-window title switches the active project immediately.
        dev_beta = {"pid": 2005, "process_name": "antigravity.exe",
                    "title": "main.py - BetaService - Antigravity", "is_fullscreen_cover": False}
        verdict = self._evaluate(dev_beta)
        self.assertTrue(verdict["should_show"])
        self.assertEqual(Path(verdict["project_root"]), self.beta)

        # 5. A workspace without baseline hides the HUD.
        plain_ws = {"project_root": "", "has_baseline": False}
        notepad = {"pid": 2006, "process_name": "notepad.exe",
                   "title": "notes - NotepadApp - Antigravity", "is_fullscreen_cover": False}
        verdict = self._evaluate(notepad, active_ws=plain_ws)
        self.assertFalse(verdict["should_show"])
        self.assertEqual(verdict["reason"], "no_baseline_workspace")

        # 6. always mode stays visible over an ordinary browser window.
        self.assertTrue(self._evaluate(edge_plain, mode="always")["should_show"])


class TestTC04QtHudRendering(CornerHudTestBase):
    """TC-04 (REQ-05): real PySide6 pill/popover/dock switching, drift alert text and PNG snapshot."""

    def test_tc04_qt_hud_three_states_and_snapshot(self) -> None:
        self.assertTrue(has_pyside6(), "PySide6 is required for the real Corner HUD rendering test")
        widget = create_qt_hud_widget(enable_tray=False, enable_timers=False)
        try:
            normal_bundle = {
                "locked": True,
                "baseline_version": "v1.4",
                "overall_pct": 97.9,
                "overall_verified_pct": 91.4,
                "focus": {"active_node_ids": ["PRD-007"]},
                "gate_counts": {"pass": 8, "warn": 0, "fail": 0, "total": 8},
                "pending_amendment_count": 0,
            }
            widget.apply_bundle(normal_bundle)

            widget.set_view_mode("pill")
            self.assertEqual(widget.objectName(), "cornerPill")
            self.assertTrue(widget.isVisible())
            self.assertFalse(widget.popover.isVisible())
            self.assertFalse(widget.dock_tab.isVisible())
            self.assertGreaterEqual(widget.height(), 32)
            self.assertLessEqual(widget.height(), 48)
            self.assertIn("v1.4", widget.lblLock.text())
            self.assertIn("PRD-007", widget.lblFocusChip.text())
            self.assertIn("8/8", widget.lblGateLamp.text())

            widget.set_view_mode("popover")
            self.assertTrue(widget.popover.isVisible())
            snapshot = widget.grab_composite_snapshot(self.tmp_path / "popover.png")
            self.assertTrue(snapshot.is_file())
            self.assertGreater(snapshot.stat().st_size, 3000)

            widget.set_view_mode("dock")
            self.assertTrue(widget.dock_tab.isVisible())
            self.assertFalse(widget.isVisible())

            drift_bundle = {
                "locked": True,
                "baseline_version": "v1.4",
                "overall_pct": 61.0,
                "overall_verified_pct": 40.0,
                "focus": {"active_node_ids": ["PRD-007"]},
                "gate_counts": {"pass": 3, "warn": 2, "fail": 3, "total": 8},
                "pending_amendment_count": 2,
                "path_compliance_verdict": "NON_COMPLIANT_DRIFT_BLOCKED",
            }
            widget.apply_bundle(drift_bundle)
            widget.set_view_mode("pill")
            self.assertIn("待拍板(2)", widget.lblFocusChip.text())
            self.assertIn("漂移阻断", widget.lblGateLamp.text())

            # Real project bundle (regression for P1 field mapping): PRD/FN/CD tracks and next step
            # must come from metrics.dimensions[*].score_pct and focus.next_direction.immediate_next.
            widget.apply_bundle(build_capsule_bundle(REPO_ROOT))
            widget.set_view_mode("popover")
            self.assertTrue(widget.popover.isVisible())
            self.assertNotEqual(widget.popover.track_values[1].text(), "0% (验0%)")
            self.assertNotEqual(widget.popover.lblNext.text(), "下一步：—")
        finally:
            widget.close()
            widget.deleteLater()


class TestTC05HudDaemonLifecycle(CornerHudTestBase):
    """TC-05 (REQ-04): single live daemon reused across calls; stop_corner_hud leaves no record/process."""

    def test_tc05_single_instance_and_clean_stop(self) -> None:
        root = self.tmp_path / "HudDaemonProj"
        _seed_baseline(root, "HudDaemonProj")
        os.environ["ANCHORLINE_DISABLE_HUD"] = "0"

        first = ensure_corner_hud_running(root)
        self.assertTrue(first.get("ok"), first)
        self.assertTrue(first.get("running"), first)
        self.assertGreater(int(first.get("pid", 0)), 0)

        second = ensure_corner_hud_running(root, show_mode="dock")
        self.assertEqual(second.get("pid"), first.get("pid"))
        self.assertFalse(second.get("spawned"))
        self.assertTrue(is_pid_alive(first["pid"]))

        stopped = stop_corner_hud()
        self.assertTrue(stopped.get("ok"))
        self.assertFalse(is_pid_alive(first["pid"]))
        self.assertEqual(read_hud_record(), {})


class TestTC06HookWorkspaceState(CornerHudTestBase):
    """TC-06 (REQ-06): hook marks has_baseline correctly and never pops UI in isolated test runs."""

    def test_tc06_hook_flags_baseline_presence(self) -> None:
        root_with_bl = self.tmp_path / "BlProj"
        _seed_baseline(root_with_bl, "BlProj")
        result = self._run_hook("session-start", {"cwd": str(root_with_bl)})
        self.assertEqual(result.returncode, 0, result.stderr)
        record = self._active_workspace()
        self.assertTrue(record.get("has_baseline"))
        self.assertEqual(Path(record.get("project_root", "")), root_with_bl)
        self.assertFalse(read_hud_record(), "isolated hook run must not spawn a HUD")

        plain_dir = self.tmp_path / "plain_dir"
        plain_dir.mkdir()
        result = self._run_hook("session-start", {"cwd": str(plain_dir)})
        self.assertEqual(result.returncode, 0, result.stderr)
        record = self._active_workspace()
        self.assertFalse(record.get("has_baseline"))
        self.assertEqual(record.get("project_root"), "")
        self.assertFalse(read_hud_record(), "isolated hook run must not spawn a HUD")


class TestTC07NoAuxPaneMCPAndCLI(CornerHudTestBase):
    """TC-07 (REQ-07): no aux_pane contribution, open_corner_hud tool exists, CLI hud --status --json works."""

    def test_tc07_plugin_mcp_cli_surfaces(self) -> None:
        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertNotIn("contributes", plugin)

        tools = {str(tool.get("name", "")): tool for tool in mcp_server.TOOLS_SCHEMA}
        self.assertIn("open_corner_hud", tools)
        self.assertIn("open_workbench", tools)
        meta = tools["open_workbench"].get("_meta", {})
        self.assertNotIn("com.google.antigravity/ui", meta)
        self.assertEqual((meta.get("ui") or {}).get("resourceUri"), "ui://anchorline/capsule.html")

        result = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "anchorline_cli.py"), "hud", "--status", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertIn("running", payload)


class TestTC08FullRegression(CornerHudTestBase):
    """TC-08 (REQ-08 + regression): render then check --strict must report 8/8 PASS and fresh views."""

    def test_tc08_render_and_strict_check(self) -> None:
        env = self._subprocess_env()
        render = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "anchorline_cli.py"), "--root", str(REPO_ROOT), "render"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            env=env,
            timeout=300,
        )
        self.assertEqual(render.returncode, 0, render.stdout + render.stderr)

        check = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "anchorline_cli.py"), "--root", str(REPO_ROOT),
             "check", "--strict"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            env=env,
            timeout=300,
        )
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn("8/8 PASS", check.stdout)
        self.assertIn("All Views Fresh : True", check.stdout)


if __name__ == "__main__":
    unittest.main()

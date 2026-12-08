"""Milestone 5 acceptance tests: ZCode session hooks and unconditional HUD follow (TC-01..TC-12).

Isolation: every env var below points inside one TemporaryDirectory; real ``~/.zcode`` and
``~/.gemini`` are never read or written. LevelDB fixtures are real log records, the DB fixture is a
real sqlite file and only ``handle_pre_tool_use``'s return value is substituted (translation runs).
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import zlib
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline import zcode_hooks_install, zcode_leveldb, zcode_meta, zcode_session_watch  # noqa: E402
from anchorline.corner_hud import active_workspace_path, load_hud_prefs, read_active_workspace, write_active_workspace  # noqa: E402
from anchorline.corner_hud_qt import create_qt_hud_widget, has_pyside6  # noqa: E402
from anchorline.corner_hud_sessions import (  # noqa: E402
    adopt_external_session,
    record_session_focus,
    record_zcode_turn_start,
)
from anchorline.corner_hud_shields import ALL_SESSIONS_ID, LOCAL_SESSION_ID  # noqa: E402
from anchorline.corner_hud_tracks import (  # noqa: E402
    _trim_stat_cache,
    read_session_tracks,
    session_tracks_path,
    snapshot_workspace_files,
    write_json_atomic,
)
from anchorline.schema import create_empty_baseline  # noqa: E402
from anchorline.store import save_baseline  # noqa: E402
from anchorline.zcode_hooks_install import EVENTS, HOOK_SCRIPT_NAME, install, zcode_doctor  # noqa: E402

ENV_KEYS = (
    "ANCHORLINE_DATA_DIR", "PLUGIN_DATA", "ANCHORLINE_ZCODE_CLI_DIR", "ANCHORLINE_ZCODE_V2_DIR",
    "ANCHORLINE_ZCODE_LEVELDB_DIR", "ANCHORLINE_ZCODE_DB", "ANCHORLINE_ZCODE_PLUGIN_DIR",
    "ANCHORLINE_DISABLE_HUD", "ANCHORLINE_NO_BROWSER", "ANCHORLINE_DISABLE_ZCODE_FOLLOW",
    "ANCHORLINE_PROJECT_ROOT", "ANCHORLINE_ALLOW_TEST_HUD", "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_CONVERSATION_ID", "ZCODE_PROJECT_DIR",
)
HOOK_OUTPUT_KEYS = {
    "additionalContext", "additional_context", "continue", "decision", "hookSpecificOutput",
    "reason", "stopReason", "suppressOutput", "systemMessage",
}
SESSION_A = "sess_11111111-1111-4111-8111-111111111111"
SESSION_B = "sess_22222222-2222-4222-8222-222222222222"
SESSION_C = "sess_33333333-3333-4333-8333-333333333333"


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        chunk, value = value & 0x7F, value >> 7
        out.append(chunk | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _ls_key(workspace: str, utf16: bool = False) -> bytes:
    encoded = urllib.parse.quote("zcode-v4-last-session:v1:" + workspace, safe="")
    payload = encoded.encode("utf-16-le") if utf16 else encoded.encode("utf-8")
    return b"_file://\x00" + (b"\x00" if utf16 else b"\x01") + payload


def _batch(seq: int, entries: list[tuple[int, bytes, bytes]]) -> bytes:
    out = struct.pack("<Q", seq) + struct.pack("<I", len(entries))
    for tag, key, value in entries:
        if tag == 1:
            out += b"\x01" + _varint(len(key)) + key + _varint(len(value)) + value
        else:
            out += b"\x00" + _varint(len(key)) + key
    return out


def _write_log(path: Path, batches: list[bytes]) -> None:
    data = b""
    for payload in batches:
        offset = len(data) % 32768
        if offset + 7 + len(payload) > 32768:
            data += b"\x00" * (32768 - offset)
        data += struct.pack("<IHB", zlib.crc32(b"\x01" + payload) & 0xFFFFFFFF, len(payload), 1) + payload
    path.write_bytes(data)


def _is_anchorline(hook: dict) -> bool:
    args = hook.get("args") if isinstance(hook.get("args"), list) else []
    return HOOK_SCRIPT_NAME in str(hook.get("command") or "") or any(HOOK_SCRIPT_NAME in str(a) for a in args)


class ZcodeTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="anchorline-m5-")
        self.tmp_path = Path(self._tmp.name)
        self.data_dir, self.cli_dir = self.tmp_path / "plugin_data", self.tmp_path / "zcode_cli"
        self.v2_dir, self.leveldb_dir = self.tmp_path / "zcode_v2", self.tmp_path / "leveldb"
        self.plugin_dir = self.tmp_path / "plugin"
        for folder in (self.data_dir, self.cli_dir, self.v2_dir, self.leveldb_dir, self.plugin_dir / "hooks"):
            folder.mkdir(parents=True, exist_ok=True)
        self.db_path = self.tmp_path / "zcode.db"
        shutil.copy2(REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME, self.plugin_dir / "hooks" / HOOK_SCRIPT_NAME)
        self._prev = {key: os.environ.get(key) for key in ENV_KEYS}
        os.environ.update({
            "ANCHORLINE_DATA_DIR": str(self.data_dir),
            "ANCHORLINE_ZCODE_CLI_DIR": str(self.cli_dir),
            "ANCHORLINE_ZCODE_V2_DIR": str(self.v2_dir),
            "ANCHORLINE_ZCODE_LEVELDB_DIR": str(self.leveldb_dir),
            "ANCHORLINE_ZCODE_DB": str(self.db_path),
            "ANCHORLINE_ZCODE_PLUGIN_DIR": str(self.plugin_dir),
            "ANCHORLINE_DISABLE_HUD": "1",
            "ANCHORLINE_NO_BROWSER": "1",
        })
        for key in ("PLUGIN_DATA", "ANCHORLINE_DISABLE_ZCODE_FOLLOW", "ANCHORLINE_PROJECT_ROOT",
                    "ANCHORLINE_ALLOW_TEST_HUD", "ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN",
                    "ANTIGRAVITY_CONVERSATION_ID", "ZCODE_PROJECT_DIR"):
            os.environ.pop(key, None)
        zcode_leveldb.clear_cache()
        zcode_session_watch.clear_cache()

    def tearDown(self) -> None:
        zcode_leveldb.clear_cache()
        zcode_session_watch.clear_cache()
        for key, value in self._prev.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    # -- fixtures -----------------------------------------------------------
    def _seed_baseline(self, root: Path) -> None:
        root.mkdir(parents=True, exist_ok=True)
        save_baseline(root, create_empty_baseline(root.name, one_liner="M5 ZCode 夹具"))

    def _make_db(self, rows: list[tuple]) -> None:
        connection = sqlite3.connect(str(self.db_path))
        connection.execute(
            "create table session (id text primary key, parent_id text, title text, directory text, "
            "time_updated integer, time_deleted integer)"
        )
        connection.executemany("insert into session values (?, ?, ?, ?, ?, ?)", rows)
        connection.commit()
        connection.close()

    def _write_ui(self, workspace: Path | str, tab_index: int = 0) -> None:
        payload = {"lastActiveWorkspace": {"workspacePath": str(workspace)}, "lastActiveTabIndex": tab_index}
        (self.v2_dir / "setting.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def _run_hook(self, event: str, stdin_text: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "hooks" / "anchorline_zcode_hook.py"), event],
            input=stdin_text, capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO_ROOT), env=os.environ.copy(), timeout=180,
        )

    def _run_cli(self, root: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "anchorline_cli.py"), "--root", str(root), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO_ROOT), env=os.environ.copy(), timeout=180,
        )


class TestZcodeMeta(ZcodeTestBase):
    def test_tc01_db_meta_and_parent_resolution(self) -> None:
        self._make_db([
            (SESSION_A, None, "父会话标题", r"F:\Proj\Root", 100, None),
            (SESSION_B, SESSION_A, "子代理标题", r"F:\Proj\Root\sub", 200, None),
        ])
        meta = zcode_meta.read_session_meta(SESSION_B)
        self.assertEqual(meta["root_id"], SESSION_A)
        self.assertEqual(meta["title"], "父会话标题")
        self.assertEqual(meta["directory"], r"F:\Proj\Root")
        self.assertEqual(meta["parent_id"], SESSION_A)
        self.assertTrue(meta["alive"])

        empty = zcode_meta.read_session_meta("sess_missing")
        self.assertEqual(empty["root_id"], "sess_missing")
        self.assertFalse(empty["alive"])
        self.assertEqual(empty["title"], "")

        connection = zcode_meta._connect()
        self.assertIsNotNone(connection)
        try:
            with self.assertRaises(sqlite3.Error):
                connection.execute("insert into session (id) values ('sess_forbidden')")
        finally:
            connection.close()

    def test_tc01b_meta_single_connection_no_leak(self) -> None:
        self._make_db([
            (SESSION_A, None, "父会话标题", r"F:\Proj\Root", 100, None),
            (SESSION_B, SESSION_A, "子代理标题", r"F:\Proj\Root\sub", 200, None),
        ])
        calls: list[int] = []
        opened: list[sqlite3.Connection] = []
        original = zcode_meta._connect

        def tracking():
            calls.append(1)
            connection = original()
            if connection is not None:
                opened.append(connection)
            return connection

        with mock.patch.object(zcode_meta, "_connect", side_effect=tracking):
            meta = zcode_meta.read_session_meta(SESSION_B)
            self.assertEqual(meta["root_id"], SESSION_A)
            self.assertEqual(len(calls), 1, "read_session_meta must open exactly one connection per call")
            for _ in range(50):
                self.assertEqual(zcode_meta.read_session_meta(SESSION_B)["root_id"], SESSION_A)
        self.assertEqual(len(opened), 51, "one connection per call: no duplicate _connect opens")
        for connection in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("select 1")

    def test_tc02_ui_state_and_latest_session_fallback(self) -> None:
        workspace = r"F:\Proj\Case"
        self._write_ui(workspace, tab_index=3)
        ui_state = zcode_meta.read_ui_state()
        self.assertEqual(ui_state["workspace_path"], workspace)
        self.assertEqual(ui_state["tab_index"], 3)
        self.assertTrue(ui_state["raw"])

        self._make_db([
            ("sess_old", None, "旧会话", workspace + "/", 100, None),
            ("sess_new", None, "新会话", workspace + "//", 200, None),
            ("sess_child", "sess_new", "子会话", workspace, 300, None),
        ])
        self.assertEqual(zcode_meta.latest_session_in_workspace(workspace), "sess_new")

        (self.v2_dir / "setting.json").write_text("{broken json", encoding="utf-8")
        broken = zcode_meta.read_ui_state()
        self.assertEqual(broken["workspace_path"], "")
        self.assertEqual(broken["tab_index"], 0)
        self.assertEqual(broken["raw"], {})


class TestZcodeLevelDb(ZcodeTestBase):
    def test_tc03_leveldb_log_last_session(self) -> None:
        workspace = r"F:\Proj\Zcode"
        key_utf16, key_utf8 = _ls_key(workspace, utf16=True), _ls_key(workspace, utf16=False)
        _write_log(self.leveldb_dir / "000123.log", [
            _batch(1, [(1, key_utf16, SESSION_A.encode("utf-8"))]),
            _batch(2, [(0, key_utf16, b""), (1, key_utf8, SESSION_B.encode("utf-8"))]),
            _batch(3, [(1, key_utf8, SESSION_C.encode("utf-8"))]),
        ])
        # SSTable fallback for a second workspace: raw key followed by its value.
        ldb_workspace = r"F:\Proj\Ldb"
        (self.leveldb_dir / "000122.ldb").write_bytes(
            b"\x00\x00\x00\x00" + _ls_key(ldb_workspace) + b"\x00\x00\x00\x00" + SESSION_A.encode("utf-8")
        )
        old = time.time() - 60
        os.utime(self.leveldb_dir / "000122.ldb", (old, old))

        calls: list[Path] = []
        original = zcode_leveldb._read_bytes

        def counting(path: Path) -> bytes:
            calls.append(path)
            return original(path)

        with mock.patch.object(zcode_leveldb, "_read_bytes", counting):
            zcode_leveldb.clear_cache()
            first = zcode_leveldb.read_last_session(workspace)
            reads_after_first = len(calls)
            second = zcode_leveldb.read_last_session(workspace)

        self.assertEqual(first, SESSION_C)
        self.assertEqual(second, SESSION_C)
        self.assertEqual(reads_after_first, 1, "first call must read exactly one file")
        self.assertEqual(len(calls), reads_after_first, "second call must hit the file cache")
        self.assertEqual(zcode_leveldb.read_last_session(ldb_workspace), SESSION_A)
        self.assertEqual(zcode_leveldb.read_last_session(r"F:\Proj\Missing"), "")

    def test_tc03b_ldb_prefers_last_duplicate_key(self) -> None:
        workspace = r"F:\Proj\LdbDup"
        key = _ls_key(workspace)
        payload = (
            b"\x00" * 8 + key + b"\x00" + SESSION_A.encode("utf-8")
            + b"\x00" * 16 + key + b"\x00" + SESSION_B.encode("utf-8")
        )
        (self.leveldb_dir / "000121.ldb").write_bytes(payload)
        self.assertEqual(zcode_leveldb.read_last_session(workspace), SESSION_B)


class TestZcodeWatch(ZcodeTestBase):
    def test_tc04_watch_project_matching_and_fallbacks(self) -> None:
        root_a = self.tmp_path / "ProjA"
        root_b = root_a / "ProjB"
        self._seed_baseline(root_a)
        self._seed_baseline(root_b)
        subdir = root_b / "sub"
        subdir.mkdir()
        self._write_ui(subdir)
        self._make_db([(SESSION_A, None, "DB 会话", str(subdir), 10, None)])
        registered = [
            {"project_root": str(root_a), "baseline_exists": True},
            {"project_root": str(root_b), "baseline_exists": True},
        ]
        zcode_foreground = {"process_name": "ZCode.exe", "title": "ZCode"}
        with mock.patch.object(zcode_session_watch, "inspect_foreground_window", return_value=zcode_foreground):
            zcode_session_watch.clear_cache()
            active = zcode_session_watch.read_active_session(registered)
        self.assertIsNotNone(active)
        self.assertEqual(Path(active["project_root"]), root_b.resolve())
        self.assertEqual(active["session_id"], SESSION_A)
        self.assertEqual(active["source"], "db")

        with mock.patch.object(zcode_session_watch, "inspect_foreground_window", return_value={"process_name": "chrome.exe"}):
            zcode_session_watch.clear_cache()
            self.assertIsNone(zcode_session_watch.read_active_session(registered))

        no_baseline = self.tmp_path / "NoBaseline"
        no_baseline.mkdir()
        self._write_ui(no_baseline)
        with mock.patch.object(zcode_session_watch, "inspect_foreground_window", return_value=zcode_foreground):
            zcode_session_watch.clear_cache()
            active = zcode_session_watch.read_active_session(registered + [{"project_root": str(no_baseline), "baseline_exists": False}])
        self.assertIsNone(active)


class TestZcodeHook(ZcodeTestBase):
    def test_tc05_lenient_payload_and_session_events(self) -> None:
        root = self.tmp_path / "HookProj"
        self._seed_baseline(root)
        (root / "code.py").write_text("VALUE = 1\n", encoding="utf-8")
        prompt = "PLEASE-IGNORE-THIS-FULL-PROMPT-" + "z" * 40
        payload = {"session_id": SESSION_A, "cwd": str(root), "prompt": prompt}

        started = self._run_hook("user-prompt-submit", json.dumps(payload, ensure_ascii=False) + ". ")
        self.assertEqual(started.returncode, 0, started.stderr)
        output = json.loads(started.stdout.strip())
        self.assertLessEqual(set(output), HOOK_OUTPUT_KEYS)
        self.assertNotEqual(output.get("decision"), "allow")

        tracks = read_session_tracks(root)
        self.assertIn(SESSION_A, tracks["sessions"])
        self.assertLessEqual(len(tracks["sessions"][SESSION_A]["title"]), 28)
        active = json.loads(active_workspace_path().read_text(encoding="utf-8"))
        self.assertEqual(active["active_session_id"], SESSION_A)
        self.assertEqual(active["project_root"], str(root.resolve()))
        for path in root.rglob("*.json"):
            self.assertNotIn(prompt, path.read_text(encoding="utf-8"), f"full prompt leaked into {path}")

        stopped = self._run_hook("stop", json.dumps({"session_id": SESSION_A, "cwd": str(root)}) + ".")
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertLessEqual(set(json.loads(stopped.stdout.strip())), HOOK_OUTPUT_KEYS)
        self.assertEqual(read_session_tracks(root)["sessions"][SESSION_A]["run_state"], "idle")
        self.assertEqual(json.loads(active_workspace_path().read_text(encoding="utf-8"))["active_session_id"], SESSION_A)

    def test_tc05b_stop_uses_root_session_and_rejects_default(self) -> None:
        root = self.tmp_path / "StopProj"
        self._seed_baseline(root)
        (root / "src").mkdir()
        (root / "src" / "a.py").write_text("A = 1\n", encoding="utf-8")
        self._make_db([
            (SESSION_A, None, "父会话", str(root), 100, None),
            (SESSION_B, SESSION_A, "子代理", str(root), 200, None),
        ])
        self.assertEqual(record_zcode_turn_start(root, SESSION_A)[0], SESSION_A)
        (root / "src" / "a.py").write_text("A = 2 # changed content\n", encoding="utf-8")

        stopped = self._run_hook("stop", json.dumps({"session_id": SESSION_B, "cwd": str(root)}) + ".")
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertEqual(json.loads(stopped.stdout.strip()), {})
        tracks = read_session_tracks(root)
        self.assertIn(SESSION_A, tracks["sessions"])
        self.assertNotIn(SESSION_B, tracks["sessions"], "subagent id must not own the Stop ledger entry")
        self.assertNotIn("default", tracks["sessions"])
        self.assertIn("src/a.py", tracks["sessions"][SESSION_A]["changed_files"])
        self.assertEqual(tracks["sessions"][SESSION_A]["run_state"], "idle")

        before = set(tracks["sessions"])
        no_sid = self._run_hook("stop", json.dumps({"cwd": str(root)}) + ".")
        self.assertEqual(no_sid.returncode, 0, no_sid.stderr)
        self.assertEqual(json.loads(no_sid.stdout.strip()), {})
        self.assertEqual(set(read_session_tracks(root)["sessions"]), before, "missing session_id must not write the ledger")

    def test_tc05c_user_prompt_registers_new_project(self) -> None:
        root = self.tmp_path / "RegisterProj"
        self._seed_baseline(root)
        projects_file = self.data_dir / "projects.json"
        projects_file.unlink(missing_ok=True)  # save_baseline auto-registers; start from an empty registry
        self.assertFalse(projects_file.exists())
        started = self._run_hook(
            "user-prompt-submit",
            json.dumps({"session_id": SESSION_A, "cwd": str(root), "prompt": "hello"}) + ".",
        )
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertTrue(projects_file.is_file(), "ZCode-only project must enter the hub registry")
        payload = json.loads(projects_file.read_text(encoding="utf-8"))
        roots = {
            str(Path(str(item.get("project_root") or "")).resolve())
            for item in payload.get("projects") or [] if isinstance(item, dict)
        }
        self.assertIn(str(root.resolve()), roots)

    def test_tc07c_pre_tool_use_without_baseline_skips_agy_import(self) -> None:
        spec = importlib.util.spec_from_file_location("anchorline_zcode_adapter_c", REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME)
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        empty = self.tmp_path / "NoBaselineGuard"
        empty.mkdir()
        with mock.patch.object(adapter, "_load_agy_hook") as loader:
            output = adapter.handle_pre_tool_use_event(
                {"session_id": SESSION_A, "cwd": str(empty), "tool_input": {"path": "x.py"}}
            )
        self.assertEqual(output, {})
        loader.assert_not_called()

    def test_tc07_pre_tool_use_decision_translation(self) -> None:
        spec = importlib.util.spec_from_file_location("anchorline_zcode_adapter", REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME)
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        agy_hook = adapter._load_agy_hook()
        cases = [({"decision": "allow"}, None), ({"decision": "ask", "reason": "锁定契约文件"}, "ask"),
                 ({"decision": "block", "reason": "越界写入"}, "deny")]
        for result, expected in cases:
            with mock.patch.object(agy_hook, "handle_pre_tool_use", return_value=result) as spy:
                output = adapter.handle_pre_tool_use_event({"tool_input": {"path": "src/app.py"}, "session_id": SESSION_A})
            self.assertTrue(spy.called, "translation layer must call the AGY hook")
            self.assertLessEqual(set(output), HOOK_OUTPUT_KEYS)
            if expected is None:
                self.assertEqual(output, {})
                continue
            self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "PreToolUse")
            self.assertEqual(output["hookSpecificOutput"]["permissionDecision"], expected)
            self.assertEqual(output["hookSpecificOutput"]["permissionDecisionReason"], result["reason"])
        self.assertEqual(adapter.translate_decision({"decision": "allow"}), {})

    def test_tc07b_pre_tool_use_bootstrap_and_real_subprocess(self) -> None:
        root = self.tmp_path / "BootstrapProj"
        self._seed_baseline(root)
        (root / "src").mkdir()
        (root / "src" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        spec = importlib.util.spec_from_file_location("anchorline_zcode_adapter_b", REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME)
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)

        with mock.patch.object(adapter, "_bootstrap", wraps=adapter._bootstrap) as spy:
            output = adapter.handle_pre_tool_use_event(
                {"session_id": SESSION_A, "cwd": str(root), "tool_input": {"path": "src/app.py"}}
            )
        self.assertGreaterEqual(spy.call_count, 1, "cwd-resolved PreToolUse must still bootstrap the plugin package path")
        self.assertEqual(output, {})
        self.assertTrue(hasattr(adapter._load_agy_hook(), "handle_pre_tool_use"), "AGY guard must be importable")

        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env.pop("ZCODE_PROJECT_DIR", None)
        result = subprocess.run(
            [sys.executable, str(REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME), "pre-tool-use"],
            input=json.dumps({"session_id": SESSION_C, "cwd": str(root), "tool_input": {"path": "src/app.py"}}) + ".",
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(root), env=env, timeout=180,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout.strip()), {})
        self.assertNotIn("ImportError", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        warnings = json.loads((root / ".anchorline" / "runtime_warnings.json").read_text(encoding="utf-8"))
        self.assertTrue(
            any(entry.get("conversation_id") == SESSION_C and entry.get("path") == "src/app.py"
                for entry in warnings.get("entries") or []),
            "subprocess PreToolUse guard produced no attribution warning: the guard was silently skipped",
        )


class TestSessionLedger(ZcodeTestBase):
    def test_tc06_adopt_external_session_and_fast_turn_start(self) -> None:
        root = self.tmp_path / "LedgerProj"
        (root / "src").mkdir(parents=True)
        (root / "src" / "a.py").write_text("A = 1\n", encoding="utf-8")
        record_session_focus(root, "sess_A", {"active_node_ids": ["CD-001"], "active_summary": "A 焦点",
                                             "editing_scope_paths": ["src/**"]})
        tracks = read_session_tracks(root)
        tracks["sessions"]["sess_A"]["changed_files"] = {"src/a.py": {"path": "src/a.py", "status": "M", "additions": 1,
                                                                     "deletions": 0, "updated_at": "t", "sha": "abc123"}}
        write_json_atomic(session_tracks_path(root), tracks)

        first = adopt_external_session(root, "sess_B", "标题B")
        self.assertEqual(first["host"], "zcode")
        second = adopt_external_session(root, "sess_B", "标题B")
        self.assertEqual(second["updated_at"], first["updated_at"], "existing adopt must not refresh updated_at")
        tracks = read_session_tracks(root)
        self.assertEqual(tracks["sessions"]["sess_A"]["changed_files"]["src/a.py"]["sha"], "abc123")
        self.assertEqual(tracks["sessions"]["sess_A"]["focus"]["active_summary"], "A 焦点")
        self.assertEqual({key for key in tracks["sessions"] if key.startswith("sess_")}, {"sess_A", "sess_B"})

        root_id, title = record_zcode_turn_start(root, "sess_B", "P" * 40)
        self.assertEqual(root_id, "sess_B")
        self.assertEqual(title, "P" * 28)
        tracks = read_session_tracks(root)
        self.assertEqual(tracks["sessions"]["sess_B"]["run_state"], "running")
        self.assertTrue(tracks["sessions"]["sess_B"]["pre_turn_snapshot"])
        self.assertIn("src/a.py", tracks["sessions"]["sess_B"]["pre_turn_snapshot"])

        tracks["sessions"]["sess_B"]["run_state"] = "idle"
        write_json_atomic(session_tracks_path(root), tracks)
        before = dict(tracks["sessions"]["sess_B"]["pre_turn_snapshot"])
        with mock.patch.object(
            sys.modules["anchorline.corner_hud_sessions"], "snapshot_workspace_files",
            wraps=snapshot_workspace_files,
        ) as spy:
            record_zcode_turn_start(root, "sess_B", "P" * 40)
        self.assertEqual(spy.call_count, 0, "idle session after Stop must reuse the post-Stop snapshot")
        self.assertEqual(read_session_tracks(root)["sessions"]["sess_B"]["pre_turn_snapshot"], before)

    def test_tc06b_adopt_bootstraps_baseline_snapshot(self) -> None:
        root = self.tmp_path / "AdoptFresh"
        root.mkdir()
        (root / "src").mkdir()
        (root / "src" / "boot.py").write_text("BOOT = 1\n", encoding="utf-8")
        adopted = adopt_external_session(root, "sess_fresh", "全新会话")
        tracks = read_session_tracks(root)
        self.assertTrue(tracks["baseline_snapshot"], "first adopt must bootstrap the baseline snapshot")
        self.assertIn("src/boot.py", tracks["baseline_snapshot"])
        self.assertEqual(adopted["pre_turn_snapshot"], tracks["baseline_snapshot"],
                         "first Stop must diff against the adoption baseline, not an empty snapshot")

    def test_tc14_host_active_workspace_isolation(self) -> None:
        agy_root, zcode_root = self.tmp_path / "AgyProj", self.tmp_path / "ZcodeProj"
        agy_root.mkdir(); zcode_root.mkdir()
        write_active_workspace(agy_root, True, "sess_agy", "AGY 会话", host="antigravity")
        write_active_workspace(zcode_root, True, "sess_zcode", "ZCode 会话", host="zcode")
        agy = read_active_workspace("antigravity")
        zcode = read_active_workspace("zcode")
        self.assertEqual(agy["project_root"], str(agy_root.resolve()))
        self.assertEqual(agy["active_session_id"], "sess_agy")
        self.assertEqual(zcode["project_root"], str(zcode_root.resolve()))
        self.assertEqual(zcode["active_session_id"], "sess_zcode")
        self.assertEqual(read_active_workspace()["project_root"], str(zcode_root.resolve()),
                         "top-level remains the last writer for legacy readers")
        write_active_workspace(agy_root, True, host="antigravity")
        self.assertEqual(read_active_workspace("antigravity")["active_session_id"], "sess_agy",
                         "same-root AGY write must keep its own session, not inherit ZCode's")

    def test_tc08_stat_cache_reuses_unchanged_files(self) -> None:
        root = self.tmp_path / "CacheProj"
        root.mkdir()
        (root / "one.py").write_text("ONE = 1\n", encoding="utf-8")
        (root / "two.py").write_text("TWO = 2\n", encoding="utf-8")
        cache: dict = {}
        first = snapshot_workspace_files(root, [], stat_cache=cache)
        self.assertEqual(set(first), {"one.py", "two.py"})
        self.assertEqual(set(cache), {"one.py", "two.py"})

        calls: list[Path] = []
        original = Path.read_bytes

        def counting(path: Path) -> bytes:
            calls.append(path)
            return original(path)

        with mock.patch.object(Path, "read_bytes", counting):
            second = snapshot_workspace_files(root, [], stat_cache=cache)
        self.assertEqual(calls, [], "unchanged mtime/size must not re-read the file")
        self.assertEqual(second, first)

        target = root / "one.py"
        target.write_text("ONE = 111\n", encoding="utf-8")
        stat = target.stat()
        os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
        third = snapshot_workspace_files(root, [], stat_cache=cache)
        self.assertNotEqual(third["one.py"]["sha"], first["one.py"]["sha"])
        self.assertEqual(third["one.py"]["sha"], hashlib.sha256(target.read_bytes()).hexdigest()[:12])

        (root / "two.py").unlink()
        snapshot_workspace_files(root, [], stat_cache=cache)
        self.assertNotIn("two.py", cache, "deleted files must be pruned from the cache")

        oversized = {f"f{i}.py": {"mtime_ns": 1, "size": 1} for i in range(6000)}
        _trim_stat_cache(oversized, {f"f{i}.py": {"sha": "x", "lines": 1} for i in range(5001)})
        self.assertEqual(oversized, {}, "trees above 5000 files must not persist a stat cache")


@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD follow tests")
class TestHudFollow(ZcodeTestBase):
    def test_tc09_tick_zcode_unconditional_follow(self) -> None:
        root_a, root_b = self.tmp_path / "HudA", self.tmp_path / "HudB"
        self._seed_baseline(root_a)
        self._seed_baseline(root_b)
        widget = create_qt_hud_widget(initial_root=str(root_a), enable_tray=False, enable_timers=False)
        try:
            widget.select_session("sess_alpha")
            self.assertTrue(widget._manual_session)
            active = {"project_root": str(root_b.resolve()), "session_id": "sess_B", "title": "标题B",
                      "workspace": str(root_b), "source": "db"}
            with mock.patch.object(zcode_session_watch, "read_active_session", return_value=active):
                widget._tick_zcode()
                self.assertFalse(widget._manual_session, "ZCode switch must clear the manual pin")
                self.assertEqual(widget._selected_sid, "sess_B")
                self.assertEqual(str(widget._root), str(root_b.resolve()))
                written = json.loads(active_workspace_path().read_text(encoding="utf-8"))
                self.assertEqual(written["active_session_id"], "sess_B")
                stamp = active_workspace_path().stat().st_mtime_ns
                time.sleep(0.05)
                widget._tick_zcode()
                self.assertEqual(active_workspace_path().stat().st_mtime_ns, stamp, "same root/session must not rewrite")
            self.assertIn("sess_B", read_session_tracks(root_b)["sessions"])
        finally:
            widget.close()
            widget.deleteLater()

    def test_tc09b_tick_zcode_does_not_hijack_antigravity(self) -> None:
        root_a, root_b = self.tmp_path / "HudAgy", self.tmp_path / "HudZcode"
        self._seed_baseline(root_a)
        self._seed_baseline(root_b)
        widget = create_qt_hud_widget(initial_root=str(root_a), enable_tray=False, enable_timers=False)
        try:
            widget._active_host = "antigravity"
            active = {"project_root": str(root_b.resolve()), "session_id": "sess_z", "title": "标题Z",
                      "workspace": str(root_b), "source": "db"}
            with mock.patch.object(zcode_session_watch, "read_active_session", return_value=active):
                widget._tick_zcode()
            self.assertEqual(str(widget._root), str(root_a.resolve()), "AGY foreground must keep its own project")
            self.assertNotEqual(widget._selected_sid, "sess_z")
            self.assertNotIn("sess_z", read_session_tracks(root_b)["sessions"])
        finally:
            widget.close()
            widget.deleteLater()

    def test_tc10_session_tabs_and_persisted_selection(self) -> None:
        from PySide6 import QtWidgets

        root = self.tmp_path / "TabsProj"
        self._seed_baseline(root)
        normal = [{"session_id": f"sess_{i}", "short_id": f"S{i}", "title": f"会话{i}", "changed_count": i}
                  for i in range(10)]
        sessions = [{"session_id": ALL_SESSIONS_ID, "short_id": "ALL", "title": "项目全局合并"}] + normal
        sessions.append({"session_id": LOCAL_SESSION_ID, "short_id": "LOCAL", "title": "本地手动编辑"})
        views = {item["session_id"]: {"session_id": item["session_id"], "shields": {}} for item in sessions}
        bundle = {"initialized": True, "sessions_list": sessions, "session_views": views,
                  "selected_session_id": "sess_0", "current_session_view": views["sess_0"], "active_session_id": "sess_0"}

        def combo_texts() -> list[str]:
            return [widget.sessionCombo.itemText(i) for i in range(widget.sessionCombo.count())]

        widget = create_qt_hud_widget(initial_root=str(root), enable_tray=False, enable_timers=False)
        try:
            widget.apply_bundle(bundle)
            texts = combo_texts()
            self.assertEqual(len(texts), 10, f"1 ALL + 8 normal + 1 LOCAL expected: {texts}")
            self.assertIn("∑全局", texts[0])
            self.assertIn("本地", texts[-1])
            self.assertNotIn("📝", texts[-1])
            self.assertTrue(any("[S7]" in text for text in texts))
            self.assertFalse(any("[S8]" in text or "[S9]" in text for text in texts))
            self.assertEqual(widget.sessionCombo.currentData(), "sess_0")

            views["sess_99"] = {"session_id": "sess_99", "short_id": "S99", "title": "会话99",
                                "changed_count": 99, "shields": {}}
            bundle_99 = dict(bundle)
            bundle_99.update({"session_views": views, "selected_session_id": "sess_99",
                              "current_session_view": views["sess_99"]})
            widget.apply_bundle(bundle_99)
            texts = combo_texts()
            self.assertEqual(len(texts), 10)
            self.assertTrue(any("S99" in text for text in texts), f"selected session must replace the last slot: {texts}")
            self.assertFalse(any("[S7]" in text for text in texts))
            self.assertEqual(widget.sessionCombo.currentData(), "sess_99")

            # Switching the single-row combo triggers select_session and lights the resume-follow control.
            idx = next(i for i in range(widget.sessionCombo.count()) if widget.sessionCombo.itemData(i) == "sess_5")
            widget.sessionCombo.setCurrentIndex(idx)
            self.assertEqual(widget._selected_sid, "sess_5")
            self.assertTrue(widget._manual_session)
            self.assertIn("恢复跟随", widget.btnFollow.text())
            self.assertEqual(load_hud_prefs()["selected_session_id"], "sess_5")

            widget.btnFollow.click()
            self.assertFalse(widget._manual_session)
            self.assertEqual(widget._selected_sid, "")
            self.assertIn("跟随中", widget.btnFollow.text())
            self.assertEqual(load_hud_prefs()["selected_session_id"], "")

            widget.select_session("sess_5")
            self.assertEqual(load_hud_prefs()["selected_session_id"], "sess_5")
            second = create_qt_hud_widget(initial_root=str(root), enable_tray=False, enable_timers=False)
            try:
                self.assertEqual(second._selected_sid, "sess_5")
                self.assertTrue(second._manual_session)
                second.follow_session()
                self.assertEqual(load_hud_prefs()["selected_session_id"], "")
            finally:
                second.close()
                second.deleteLater()
        finally:
            widget.close()
            widget.deleteLater()


class TestInstaller(ZcodeTestBase):
    def _orca_config(self) -> dict:
        return {"hooks": {"enabled": True, "events": {
            event: [{"hooks": [{"type": "command", "command": "orca.cmd", "timeout": 10}]}]
            for event, _arg in EVENTS
        }}}

    def test_tc11_install_merge_idempotent_and_uninstall(self) -> None:
        config, mirror = self.cli_dir / "config.json", self.cli_dir / "setting.json"
        orca_payload = json.dumps(self._orca_config(), ensure_ascii=False)
        config.write_text(orca_payload, encoding="utf-8")
        mirror.write_text(orca_payload, encoding="utf-8")

        first = install("user")
        self.assertTrue(first["installed"])
        self.assertFalse(first["plugin_installed"])
        install("user")
        for path in (config, mirror):
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(data["hooks"]["enabled"])
            events = data["hooks"]["events"]
            self.assertEqual(len([h for g in events["PreToolUse"] for h in g["hooks"] if h["command"] == "orca.cmd"]), 1)
            for event, event_arg in EVENTS:
                anchorline = [h for g in events[event] for h in g["hooks"] if _is_anchorline(h)]
                self.assertEqual(len(anchorline), 1, f"{event} must hold exactly one AnchorLine hook")
                self.assertEqual(anchorline[0]["type"], "process")
                self.assertEqual(anchorline[0]["command"], sys.executable)
                self.assertEqual(anchorline[0]["timeoutMs"], 8000)
                self.assertIn(event_arg, anchorline[0]["args"])
            self.assertTrue(list(path.parent.glob(path.name + ".bak.*")), f"backup missing for {path}")

        before = config.read_bytes()
        dry = install("user", dry_run=True)
        self.assertFalse(dry["installed"])
        self.assertEqual(config.read_bytes(), before, "dry_run must not touch disk")

        removed = install("user", uninstall=True)
        self.assertTrue(removed["ok"])
        for path in (config, mirror):
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(data["hooks"]["enabled"], "uninstall must not disable hooks.enabled")
            events = data["hooks"]["events"]
            self.assertFalse([h for groups in events.values() for g in groups for h in g["hooks"] if _is_anchorline(h)])
            self.assertEqual(sum(1 for groups in events.values() for g in groups for h in g["hooks"]
                                 if h["command"] == "orca.cmd"), len(EVENTS))

    def test_tc12_doctor_and_cli_commands(self) -> None:
        root = self.tmp_path / "CliProj"
        self._seed_baseline(root)
        installed = self._run_cli(root, "install-zcode-hooks", "--json")
        self.assertEqual(installed.returncode, 0, installed.stderr)
        payload = json.loads(installed.stdout)
        self.assertIn("installed", payload)
        self.assertIsInstance(payload["installed"], bool)
        self.assertNotIn("Traceback", installed.stderr)

        report = zcode_doctor(root)
        self.assertIsInstance(report["ok"], bool)
        names = {check["name"] for check in report["checks"]}
        self.assertTrue({"config_hooks", "hook_script", "python", "setting_json", "db", "leveldb",
                         "foreground", "project"} <= names, names)

        doctor = self._run_cli(root, "zcode-doctor", "--json")
        self.assertEqual(doctor.returncode, 0, doctor.stderr)
        doctor_payload = json.loads(doctor.stdout)
        self.assertIn("checks", doctor_payload)
        self.assertIsInstance(doctor_payload["ok"], bool)
        self.assertNotIn("Traceback", doctor.stderr)

    def test_tc12b_cli_plugin_sync_and_no_cli_import(self) -> None:
        source = inspect.getsource(zcode_hooks_install)
        self.assertNotIn("from .cli", source, "installer must not import the CLI module (CD-011)")
        self.assertNotIn("install_plugin_bundle", source, "plugin sync belongs to the CLI dispatch layer")
        self.assertNotIn("_sync_plugin", source)

        root = self.tmp_path / "SyncProj"
        self._seed_baseline(root)
        shutil.rmtree(self.plugin_dir)
        hook = self.plugin_dir / "hooks" / HOOK_SCRIPT_NAME
        self.assertFalse(hook.is_file())

        installed = self._run_cli(root, "install-zcode-hooks", "--json")
        self.assertEqual(installed.returncode, 0, installed.stderr)
        payload = json.loads(installed.stdout)
        self.assertTrue(payload["plugin_installed"], payload)
        self.assertTrue(payload["installed"], payload)
        self.assertTrue(hook.is_file(), "CLI must sync the plugin bundle into ANCHORLINE_ZCODE_PLUGIN_DIR")
        self.assertIn("hooks", json.loads((self.cli_dir / "config.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()

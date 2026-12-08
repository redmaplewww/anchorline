"""Milestone 8 acceptance tests: AGY click-to-session follow (TC-01 .. TC-05).

Isolation: every case points ``ANCHORLINE_DATA_DIR`` and ``ANCHORLINE_AGY_DATA_DIR`` inside one
``TemporaryDirectory``; the real ``~/.gemini/antigravity`` profile and ``plugin_data`` are never
read or written.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from anchorline import corner_hud_agy_watch, mcp_server  # noqa: E402
from anchorline import zcode_session_watch  # noqa: E402
from anchorline.corner_hud import active_workspace_path, read_active_workspace  # noqa: E402
from anchorline.corner_hud_qt import create_qt_hud_widget, has_pyside6  # noqa: E402
from anchorline.corner_hud_sessions import adopt_external_session  # noqa: E402
from anchorline.corner_hud_tracks import read_session_tracks, write_json_atomic  # noqa: E402
from anchorline.schema import create_empty_baseline  # noqa: E402
from anchorline.store import register_project_in_hub, save_baseline  # noqa: E402

_ENV_KEYS = (
    "ANCHORLINE_DATA_DIR", "PLUGIN_DATA", "ANCHORLINE_AGY_DATA_DIR", "ANCHORLINE_DISABLE_HUD",
    "ANCHORLINE_NO_BROWSER", "ANCHORLINE_DISABLE_AGY_FOLLOW", "ANCHORLINE_DISABLE_ZCODE_FOLLOW",
    "ANCHORLINE_PROJECT_ROOT", "ANCHORLINE_ALLOW_TEST_HUD", "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_CONVERSATION_ID", "ZCODE_PROJECT_DIR",
)
AGY_FOREGROUND = {"process_name": "Antigravity.exe", "title": "Antigravity"}
ZCODE_FOREGROUND = {"process_name": "ZCode.exe", "title": "ZCode"}


def _file_uri(path: Path) -> str:
    text = str(Path(path).resolve()).replace("\\", "/").lstrip("/")
    return "file:///" + urllib.parse.quote(text, safe="/")


def _octal(text: str) -> str:
    return "".join("\\" + format(byte, "03o") for byte in text.encode("utf-8"))


def _write_annotation(folder: Path, conversation_id: str, seconds: int, nanos: int = 0,
                      title: str = "", octal: bool = False) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    body = f"last_user_view_time:{{seconds:{seconds} nanos:{nanos}}}\n"
    if title:
        body += f'title:"{_octal(title) if octal else title}"\n'
    path = folder / f"{conversation_id}.pbtxt"
    path.write_text(body, encoding="utf-8")
    return path


def _write_summaries(db_path: Path, rows: list[dict]) -> None:
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, title TEXT, "
            "workspace_uris TEXT, status TEXT, parent_conversation_id TEXT, last_modified_time INTEGER)")
        for row in rows:
            connection.execute(
                "INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?)",
                (row["conversation_id"], row.get("title", ""), row.get("workspace_uris", "[]"),
                 row.get("status", "completed"), row.get("parent_conversation_id", ""),
                 int(row.get("last_modified_time", 0))))
        connection.commit()
    finally:
        connection.close()


def _insert_summary(db_path: Path, row: dict) -> None:
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            "INSERT OR REPLACE INTO conversation_summaries VALUES (?,?,?,?,?,?)",
            (row["conversation_id"], row.get("title", ""), row.get("workspace_uris", "[]"),
             row.get("status", "completed"), row.get("parent_conversation_id", ""),
             int(row.get("last_modified_time", 0))))
        connection.commit()
    finally:
        connection.close()


class AgyFollowTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="anchorline-m8-")
        self.tmp_path = Path(self._tmp.name)
        self.data_dir = self.tmp_path / "plugin_data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.agy_dir = self.tmp_path / "agy"
        self.agy_dir.mkdir(parents=True, exist_ok=True)
        self._prev_env = {key: os.environ.get(key) for key in _ENV_KEYS}
        os.environ["ANCHORLINE_DATA_DIR"] = str(self.data_dir)
        os.environ["ANCHORLINE_AGY_DATA_DIR"] = str(self.agy_dir)
        os.environ["ANCHORLINE_NO_BROWSER"] = "1"
        os.environ["ANCHORLINE_DISABLE_HUD"] = "1"
        os.environ.pop("ANCHORLINE_ALLOW_TEST_HUD", None)
        os.environ.pop("ANCHORLINE_PROJECT_ROOT", None)
        os.environ.pop("ANCHORLINE_DISABLE_AGY_FOLLOW", None)
        for key in ("ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_CONVERSATION_ID",
                    "ZCODE_PROJECT_DIR"):
            os.environ.pop(key, None)
        corner_hud_agy_watch.clear_cache()

    def tearDown(self) -> None:
        corner_hud_agy_watch.clear_cache()
        for key, value in self._prev_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def seed(self, root: Path, name: str | None = None) -> Path:
        """Minimal baseline project (registry-compatible) under the temp tree."""
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        save_baseline(root, create_empty_baseline(name or root.name, one_liner="M8 AGY 跟随夹具"))
        return root

    def register(self, *roots: Path) -> list[dict]:
        records = [register_project_in_hub(root) for root in roots]
        return [record for record in records if record]


class TC01AgyWatchTest(AgyFollowTestBase):
    """REQ-01: pbtxt parsing, read-only DB metadata, URI decode and parent-dir matching."""

    def test_tc01_annotations_octal_and_nanosecond_ordering(self) -> None:
        annotations = self.agy_dir / "annotations"
        _write_annotation(annotations, "conv_old", seconds=100, title="旧会话")
        _write_annotation(annotations, "conv_new", seconds=200, nanos=5, title="项目管理器", octal=True)
        _write_annotation(annotations, "conv_mid", seconds=200, nanos=1, title="中间")

        self.assertEqual(corner_hud_agy_watch.agy_data_dir(), self.agy_dir.resolve())
        latest = corner_hud_agy_watch._latest_annotation()
        self.assertIsNotNone(latest)
        self.assertEqual(latest["conversation_id"], "conv_new")
        self.assertEqual(latest["title"], "项目管理器", "octal protobuf escapes must decode to Chinese")
        self.assertEqual(latest["view_time_ns"], 200 * 1_000_000_000 + 5)

        _write_annotation(annotations, "conv_old", seconds=300, title="旧会话")
        corner_hud_agy_watch.clear_cache()
        self.assertEqual(corner_hud_agy_watch._latest_annotation()["conversation_id"], "conv_old")

    def test_tc01_readonly_db_meta_uri_decode_and_parent_collapse(self) -> None:
        project = self.seed(self.tmp_path / "项目管理器")
        workspace_uri = _file_uri(project)
        self.assertTrue(workspace_uri.startswith("file:///"), workspace_uri)
        _write_annotation(self.agy_dir / "annotations", "root_1", seconds=10, title="根会话")
        _write_summaries(self.agy_dir / "conversation_summaries.db", [
            {"conversation_id": "root_1", "title": "根会话", "workspace_uris": json.dumps([workspace_uri])},
            {"conversation_id": "child_1", "title": "", "workspace_uris": json.dumps([workspace_uri]),
             "parent_conversation_id": "root_1"},
        ])

        with mock.patch.object(corner_hud_agy_watch.sqlite3, "connect",
                               wraps=corner_hud_agy_watch.sqlite3.connect) as connect:
            meta = corner_hud_agy_watch.read_agy_session_meta("child_1")
        uri = connect.call_args.args[0]
        self.assertIn("?mode=ro", uri, "BND-002: AGY SQLite must be opened read-only")
        self.assertEqual(meta["root_id"], "root_1")
        self.assertEqual(meta["title"], "根会话", "empty child title falls back to the root annotation title")
        self.assertEqual(meta["workspace_uris"], [str(project.resolve())])
        self.assertEqual(meta["workspace"], str(project.resolve()))

        with self.assertRaises(sqlite3.OperationalError):
            bad = sqlite3.connect((self.agy_dir / "conversation_summaries.db").as_uri(), uri=True)
            try:
                bad.execute("PRAGMA query_only=ON")
                bad.execute("UPDATE conversation_summaries SET title='x'")
            finally:
                bad.close()

    def test_tc01_tier_matching_parent_dir_workspace(self) -> None:
        parent = self.tmp_path / "AgyParent"
        child_a = self.seed(parent / "paperpilot-workbench", "paperpilot")
        child_b = self.seed(parent / "另一个项目", "另一个项目")
        roots = [{"project_root": str(child_a)}, {"project_root": str(child_b)}]
        self.assertEqual(corner_hud_agy_watch._match_project([str(child_a)], roots), str(child_a))
        self.assertEqual(corner_hud_agy_watch._match_project([str(parent)], roots, title="paperpilot"),
                         str(child_a), "multiple children resolve by the conversation title")

        solo_parent = self.tmp_path / "SoloParent"
        solo = self.seed(solo_parent / "only-project", "only")
        self.assertEqual(corner_hud_agy_watch._match_project([str(solo_parent)], [{"project_root": str(solo)}]),
                         str(solo), "a single registered child hits directly")

        write_json_atomic(child_a / ".anchorline" / "session_tracks.json",
                          {"sessions": {"conv_track": {"session_id": "conv_track"}}})
        self.assertEqual(corner_hud_agy_watch._match_project([str(parent)], roots, conversation_id="conv_track"),
                         str(child_a), "session_tracks.json wins over title heuristics")

        unregistered = self.seed(self.tmp_path / "SelfBaseline", "self")
        self.assertEqual(corner_hud_agy_watch._match_project([str(unregistered)], []), str(unregistered),
                         "Tier 4 returns a self-baselined workspace")
        outside = self.tmp_path / "outside-of-project"
        outside.mkdir()
        self.assertEqual(corner_hud_agy_watch._match_project([str(outside)], roots), "")

    def test_tc01_read_active_session_foreground_gate_and_ttl(self) -> None:
        project = self.seed(self.tmp_path / "ActiveProj")
        _write_annotation(self.agy_dir / "annotations", "conv_active", seconds=50, title="活动会话")
        _write_summaries(self.agy_dir / "conversation_summaries.db", [
            {"conversation_id": "conv_active", "title": "活动会话",
             "workspace_uris": json.dumps([_file_uri(project)])},
        ])
        registered = [{"project_root": str(project)}]
        self.assertIsNone(corner_hud_agy_watch.read_active_session(registered, fg_info=ZCODE_FOREGROUND))
        active = corner_hud_agy_watch.read_active_session(registered, fg_info=AGY_FOREGROUND)
        self.assertEqual(active["project_root"], str(project.resolve()))
        self.assertEqual(active["session_id"], "conv_active")
        self.assertEqual(active["title"], "活动会话")
        self.assertEqual(active["source"], "annotations+db")
        self.assertEqual(active["view_time_ns"], 50 * 1_000_000_000)

        _write_annotation(self.agy_dir / "annotations", "conv_newer", seconds=90, title="更新")
        _insert_summary(self.agy_dir / "conversation_summaries.db",
                        {"conversation_id": "conv_newer", "title": "更新",
                         "workspace_uris": json.dumps([_file_uri(project)])})
        cached = corner_hud_agy_watch.read_active_session(registered, fg_info=AGY_FOREGROUND)
        self.assertEqual(cached["session_id"], "conv_active", "positive TTL keeps the cached hit for 250ms")
        corner_hud_agy_watch.clear_cache()
        refreshed = corner_hud_agy_watch.read_active_session(registered, fg_info=AGY_FOREGROUND)
        self.assertEqual(refreshed["session_id"], "conv_newer")
        self.assertIn("matched_project", corner_hud_agy_watch.probe_agy_status(registered))


@unittest.skipUnless(has_pyside6(), "PySide6 is required for real HUD follow tests")
class TC02TickAgyTest(AgyFollowTestBase):
    """REQ-02: _tick_agy switches root/session, clears manual pins, refreshes ledgers."""

    def _widget(self, root: Path):
        return create_qt_hud_widget(initial_root=str(root), enable_tray=False, enable_timers=False)

    def test_tc02_tick_agy_switches_project_and_session(self) -> None:
        root_a = self.seed(self.tmp_path / "HudAgyA", "项目A")
        root_b = self.seed(self.tmp_path / "HudAgyB", "项目B")
        _write_annotation(self.agy_dir / "annotations", "session_b2", seconds=60, title="会话B2")
        _write_summaries(self.agy_dir / "conversation_summaries.db", [
            {"conversation_id": "session_b2", "title": "会话B2",
             "workspace_uris": json.dumps([_file_uri(root_b)])},
        ])
        widget = self._widget(root_a)
        try:
            widget.select_session("stale_pin")
            self.assertTrue(widget._manual_session)
            widget._active_host = "antigravity"
            active = {"project_root": str(root_b.resolve()), "session_id": "session_b2",
                      "title": "会话B2", "workspace": str(root_b), "source": "annotations+db"}
            with mock.patch.object(corner_hud_agy_watch, "read_active_session", return_value=active):
                widget._tick_agy()
            self.assertFalse(widget._manual_session, "AGY click must release the manual session pin")
            self.assertEqual(widget._selected_sid, "session_b2")
            self.assertEqual(widget._agy_sid, "session_b2")
            self.assertEqual(str(widget._root), str(root_b.resolve()))
            self.assertEqual(widget._last_ide_host, "antigravity")
            self.assertEqual(widget._active_host, "antigravity")
            written = json.loads(active_workspace_path().read_text(encoding="utf-8"))
            self.assertEqual(written["hosts"]["antigravity"]["project_root"], str(root_b.resolve()))
            self.assertEqual(written["hosts"]["antigravity"]["active_session_id"], "session_b2")
            self.assertEqual(written["hosts"]["antigravity"]["session_title"], "会话B2")
            tracks = read_session_tracks(root_b)
            self.assertIn("session_b2", tracks["sessions"])
            self.assertEqual(tracks["sessions"]["session_b2"]["title"], "会话B2")

            stamp = active_workspace_path().stat().st_mtime_ns
            with mock.patch.object(corner_hud_agy_watch, "read_active_session", return_value=active):
                widget._tick_agy()
            self.assertEqual(active_workspace_path().stat().st_mtime_ns, stamp,
                             "same root/session must not rewrite the workspace file")

            _write_annotation(self.agy_dir / "annotations", "session_b1", seconds=30, title="会话B1")
            second = {"project_root": str(root_b.resolve()), "session_id": "session_b1",
                      "title": "会话B1", "workspace": str(root_b), "source": "annotations+db"}
            with mock.patch.object(corner_hud_agy_watch, "read_active_session", return_value=second):
                widget._tick_agy()
            self.assertEqual(widget._selected_sid, "session_b1", "session 1 -> session 2 follows within one tick")
            self.assertEqual(widget._agy_sid, "session_b1")
            self.assertEqual(str(widget._root), str(root_b.resolve()))
        finally:
            widget.close()
            widget.deleteLater()

    def test_tc02_disable_env_and_missing_hit_are_noops(self) -> None:
        root_a = self.seed(self.tmp_path / "HudAgyDisabled", "禁用")
        widget = self._widget(root_a)
        try:
            widget._active_host = "antigravity"
            other = {"project_root": str(self.tmp_path), "session_id": "x", "title": "x", "source": "annotations+db"}
            os.environ["ANCHORLINE_DISABLE_AGY_FOLLOW"] = "1"
            with mock.patch.object(corner_hud_agy_watch, "read_active_session", return_value=other) as reader:
                widget._tick_agy()
            self.assertEqual(reader.call_count, 0, "kill switch must short-circuit before reading AGY state")
            self.assertEqual(str(widget._root), str(root_a.resolve()))
            os.environ.pop("ANCHORLINE_DISABLE_AGY_FOLLOW", None)
            with mock.patch.object(corner_hud_agy_watch, "read_active_session", return_value=None):
                widget._tick_agy()
            self.assertEqual(str(widget._root), str(root_a.resolve()))
        finally:
            widget.close()
            widget.deleteLater()


class TC03McpPersistTest(AgyFollowTestBase):
    """REQ-03: _persist_active_root always writes hosts + active_session_id."""

    def test_tc03_persist_active_root_writes_agy_host(self) -> None:
        root = self.seed(self.tmp_path / "McpProj")
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_CONVERSATION_ID": "conv_mcp"}, clear=False):
            mcp_server._persist_active_root(root)
        record = read_active_workspace("antigravity")
        self.assertEqual(record["project_root"], str(root.resolve()))
        self.assertEqual(record["active_session_id"], "conv_mcp")
        self.assertEqual(record["host"], "antigravity")
        top = json.loads(active_workspace_path().read_text(encoding="utf-8"))
        self.assertEqual(top["host"], "antigravity")
        self.assertEqual(top["hosts"]["antigravity"]["active_session_id"], "conv_mcp")

    def test_tc03_persist_active_root_infers_zcode_host(self) -> None:
        root = self.seed(self.tmp_path / "McpZcodeProj")
        with mock.patch.dict(os.environ, {"ZCODE_PROJECT_DIR": str(root)}, clear=False):
            mcp_server._persist_active_root(root)
            self.assertEqual(mcp_server._host_from_env(), "zcode")
        record = read_active_workspace("zcode")
        self.assertEqual(record["project_root"], str(root.resolve()))
        self.assertEqual(record["host"], "zcode")
        self.assertEqual(record["active_session_id"], "", "ZCode has no AGY conversation id")
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:1"}, clear=False):
            self.assertEqual(mcp_server._host_from_env(), "antigravity", "AGY markers win over ZCODE_PROJECT_DIR")


class TC04HookAndAdoptTest(AgyFollowTestBase):
    """REQ-04: lastUserInput, local DB title fallback and in-place placeholder backfill."""

    def _load_hook(self):
        spec = importlib.util.spec_from_file_location("anchorline_hook_m8", REPO_ROOT / "hooks" / "anchorline_hook.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_tc04_user_input_text_prefers_last_user_input(self) -> None:
        hook = self._load_hook()
        self.assertEqual(hook._user_input_text({"lastUserInput": " 官方字段 "}), "官方字段")
        self.assertEqual(hook._user_input_text({"userInput": "legacy"}), "legacy")
        self.assertEqual(hook._user_input_text({}), "")

    def test_tc04_resolve_meta_falls_back_to_local_db_title(self) -> None:
        from anchorline.corner_hud_sessions import resolve_agy_conversation_meta
        _write_annotation(self.agy_dir / "annotations", "root_zh", seconds=1, title="中文标题")
        _write_summaries(self.agy_dir / "conversation_summaries.db", [
            {"conversation_id": "root_zh", "title": "", "workspace_uris": "[]"},
            {"conversation_id": "sub_zh", "title": "", "workspace_uris": "[]", "parent_conversation_id": "root_zh"},
        ])
        meta = resolve_agy_conversation_meta("sub_zh")
        self.assertEqual(meta["root_id"], "root_zh")
        self.assertEqual(meta["title"], "中文标题")

    def test_tc04_adopt_backfills_placeholder_without_clobbering(self) -> None:
        root = self.seed(self.tmp_path / "AdoptProj")
        adopt_external_session(root, "cdaf1e", "")
        changed = {"src/a.py": {"path": "src/a.py", "status": "M", "additions": 3, "deletions": 1}}
        focus = {"active_node_ids": ["CD-009"], "active_summary": "保留焦点", "editing_scope_paths": ["src/a.py"],
                 "immediate_next": ["继续"]}
        tracks = read_session_tracks(root)
        tracks["sessions"]["cdaf1e"].update(changed_files=changed, focus=focus)
        write_json_atomic(root / ".anchorline" / "session_tracks.json", tracks)

        updated = adopt_external_session(root, "cdaf1e", "真实中文标题")
        self.assertEqual(updated["title"], "真实中文标题")
        self.assertEqual(updated["changed_files"], changed, "changed_files must survive the title backfill")
        self.assertEqual(updated["focus"], focus, "focus must survive the title backfill")
        self.assertEqual(read_session_tracks(root)["sessions"]["cdaf1e"]["title"], "真实中文标题")

        tracks = read_session_tracks(root)
        tracks["sessions"]["sess_8"] = {"session_id": "sess_8", "short_id": "sess_8", "title": "sess_8",
                                        "changed_files": changed, "focus": focus}
        write_json_atomic(root / ".anchorline" / "session_tracks.json", tracks)
        adopt_external_session(root, "sess_8", "会话八")
        self.assertEqual(read_session_tracks(root)["sessions"]["sess_8"]["title"], "会话八")
        self.assertEqual(read_session_tracks(root)["sessions"]["sess_8"]["changed_files"], changed)

        adopt_external_session(root, "cdaf1e", "再次传入")
        self.assertEqual(read_session_tracks(root)["sessions"]["cdaf1e"]["title"], "真实中文标题",
                         "a real title is never overwritten by a later adopt")


class TC05IsolationAndCapTest(AgyFollowTestBase):
    """REQ-05: cross-host isolation, no-baseline stability and the 385-line HUD cap."""

    def _widget(self, root: Path):
        return create_qt_hud_widget(initial_root=str(root), enable_tray=False, enable_timers=False)

    def test_tc05_cross_host_ticks_never_hijack(self) -> None:
        root_a = self.seed(self.tmp_path / "IsoA", "隔离A")
        root_b = self.seed(self.tmp_path / "IsoB", "隔离B")
        widget = self._widget(root_a)
        try:
            other = {"project_root": str(root_b.resolve()), "session_id": "sid_b", "title": "B",
                     "workspace": str(root_b), "source": "annotations+db"}
            widget._active_host = "zcode"
            with mock.patch.object(corner_hud_agy_watch, "read_active_session", return_value=other):
                widget._tick_agy()
            self.assertEqual(str(widget._root), str(root_a.resolve()), "ZCode foreground must block AGY follow")
            self.assertNotIn("sid_b", read_session_tracks(root_b)["sessions"])

            zcode_active = {"project_root": str(root_b.resolve()), "session_id": "sid_z", "title": "Z", "source": "db"}
            widget._active_host = "antigravity"
            with mock.patch.object(zcode_session_watch, "read_active_session", return_value=zcode_active):
                widget._tick_zcode()
            self.assertEqual(str(widget._root), str(root_a.resolve()), "AGY foreground must block ZCode follow")
            self.assertNotIn("sid_z", read_session_tracks(root_b)["sessions"])
        finally:
            widget.close()
            widget.deleteLater()

    def test_tc05_no_baseline_conversation_returns_none_and_keeps_hud_stable(self) -> None:
        root_a = self.seed(self.tmp_path / "StableA", "稳定A")
        outside = self.tmp_path / "outside-of-project"
        outside.mkdir()
        _write_annotation(self.agy_dir / "annotations", "conv_outside", seconds=500, title="普通对话")
        _write_summaries(self.agy_dir / "conversation_summaries.db", [
            {"conversation_id": "conv_outside", "title": "普通对话",
             "workspace_uris": json.dumps([_file_uri(outside)])},
        ])
        registered = [{"project_root": str(root_a)}]
        self.assertIsNone(corner_hud_agy_watch.read_active_session(registered, fg_info=AGY_FOREGROUND))
        widget = self._widget(root_a)
        try:
            widget._active_host = "antigravity"
            with mock.patch.object(corner_hud_agy_watch, "inspect_foreground_window", return_value=AGY_FOREGROUND):
                widget._tick_agy()
            self.assertEqual(str(widget._root), str(root_a.resolve()), "no-baseline chats must not bounce the HUD")
            self.assertEqual(widget._agy_sid, "")
        finally:
            widget.close()
            widget.deleteLater()

    def test_tc05_all_corner_hud_modules_within_line_cap(self) -> None:
        modules = sorted((REPO_ROOT / "anchorline").glob("corner_hud*.py"))
        self.assertIn(REPO_ROOT / "anchorline" / "corner_hud_agy_watch.py", modules)
        for path in modules:
            lines = len(path.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(lines, 385, f"{path.name} has {lines} lines (cap 385)")
        watcher_lines = len((REPO_ROOT / "anchorline" / "corner_hud_agy_watch.py").read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(watcher_lines, 300, f"corner_hud_agy_watch.py has {watcher_lines} lines (cap 300)")
        from anchorline.corner_hud_runtime import HUD_CODE_FINGERPRINT
        self.assertEqual(len(HUD_CODE_FINGERPRINT), 12, "the new module joins the auto hot-upgrade fingerprint")


if __name__ == "__main__":
    unittest.main()

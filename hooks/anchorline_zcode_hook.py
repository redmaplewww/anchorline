#!/usr/bin/env python3
"""AnchorLine adapter for ZCode host hooks (SessionStart / UserPromptSubmit / PreToolUse / Stop).

ZCode parses exactly one strict JSON object from stdout. Every failure path degrades to ``{}`` and
exit 0 so a hook can never break the host session. Diagnostics (if any) belong on stderr only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

EVENTS = ("session-start", "user-prompt-submit", "pre-tool-use", "stop")
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
_AGY_HOOK: Any = None


def _bootstrap() -> None:
    root = str(PLUGIN_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def lenient_json(raw: Any) -> dict[str, Any]:
    """Tolerate BOM/blank input, a trailing ``.`` and any prefix/suffix noise around the object."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    text = str(raw or "").lstrip("\ufeff").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            data = json.loads(text[start:end + 1])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    return {}


def _first(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def session_id(payload: dict[str, Any]) -> str:
    return _first(payload, ("session_id", "sessionId", "conversation_id", "conversationId", "thread_id", "threadId"))


def _prompt(payload: dict[str, Any]) -> str:
    return _first(payload, ("prompt", "user_input", "userInput", "message", "text", "content"))


def _find_baseline_root(raw: str) -> str:
    try:
        path = Path(raw).expanduser()
        if path.is_file():
            path = path.parent
        path = path.resolve()
    except (OSError, ValueError):
        return ""
    for current in [path, *path.parents]:
        if (current / ".anchorline" / "baseline.json").is_file():
            return str(current)
    return ""


def resolve_project_root(payload: dict[str, Any]) -> str:
    """cwd walk-up -> DB meta.directory -> ZCODE_PROJECT_DIR; empty when no baseline is found."""
    root = _find_baseline_root(_first(payload, ("cwd", "workspace_root", "workspaceRoot", "project_dir", "projectDir", "root")))
    if root:
        return root
    sid = session_id(payload)
    if sid:
        try:
            _bootstrap()
            from anchorline import zcode_meta
            directory = str(zcode_meta.read_session_meta(sid).get("directory") or "")
            if directory:
                root = _find_baseline_root(directory)
                if root:
                    return root
        except Exception:
            pass
    env_root = os.environ.get("ZCODE_PROJECT_DIR", "").strip()
    return _find_baseline_root(env_root) if env_root else ""


def translate_decision(result: Any, event: str = "PreToolUse") -> dict[str, Any]:
    """Map AnchorLine allow/ask/block onto ZCode's strict PreToolUse permission schema."""
    data = result if isinstance(result, dict) else {}
    decision = str(data.get("decision") or "allow").lower()
    if decision not in ("ask", "block"):
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": event,
            "permissionDecision": "deny" if decision == "block" else "ask",
            "permissionDecisionReason": str(data.get("reason") or ""),
        }
    }


def _load_agy_hook() -> Any:
    """Load the sibling AGY hook script once (importlib, never modified, only called)."""
    global _AGY_HOOK
    if _AGY_HOOK is None:
        _bootstrap()  # second safety net: the AGY hook imports the anchorline package itself
        path = Path(__file__).resolve().parent / "anchorline_hook.py"
        spec = importlib.util.spec_from_file_location("anchorline_agy_hook", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules.setdefault("anchorline_agy_hook", module)
        _AGY_HOOK = module
    return _AGY_HOOK


def handle_pre_tool_use_event(payload: dict[str, Any]) -> dict[str, Any]:
    data = dict(payload or {})
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict):
        data["args"] = dict(tool_input)
    root = resolve_project_root(data)
    if not root:
        return {}  # non-AnchorLine workspace: never pay the AGY hook import cost
    data["cwd"] = root
    result = _load_agy_hook().handle_pre_tool_use(data, "zcode")
    return translate_decision(result)


def _zcode_cache_path() -> Path:
    from anchorline.store import resolve_plugin_data_dir

    return resolve_plugin_data_dir() / "zcode_briefing_cache.json"


def _read_briefing_cache() -> dict[str, Any]:
    path = _zcode_cache_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_briefing_cache(data: dict[str, Any]) -> None:
    path = _zcode_cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def _cache_key(root: str, root_id: str) -> str:
    return os.path.normcase(os.path.abspath(root)) + "::" + str(root_id)


def _consume_warnings(root: str, ids: set[str]) -> list[str]:
    """Mark queued runtime_warnings for this session/root as pushed and return their reminders."""
    path = Path(root) / ".anchorline" / "runtime_warnings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, json.JSONDecodeError):
        return []
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return []
    reminders: list[str] = []
    changed = False
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("pushed", False):
            continue
        if str(entry.get("conversation_id", "")) not in ids:
            continue
        entry["pushed"] = True
        entry["pushed_at"] = import_time_iso()
        changed = True
        reminders.append(
            f"- `{entry.get('path', '')}` {entry.get('reason', '未在当前焦点范围内')}"
        )
    if changed:
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass
    return reminders


def import_time_iso() -> str:
    from anchorline.schema import utc_now_iso

    return utc_now_iso()


def _handle_session_event(
    payload: dict[str, Any],
    end: bool = False,
    event_name: str = "",
) -> dict[str, Any]:
    sid = session_id(payload)
    if not sid:
        return {}
    root = resolve_project_root(payload)
    if not root:
        return {}
    _bootstrap()
    from anchorline import zcode_meta
    from anchorline.corner_hud import write_active_workspace
    from anchorline.corner_hud_sessions import (
        get_session_focus,
        record_session_turn_end,
        record_zcode_turn_start,
    )
    from anchorline.corner_hud_tracks import read_session_tracks
    from anchorline.store import load_baseline, register_project_in_hub

    try:
        register_project_in_hub(Path(root))
    except Exception:
        pass

    if end:
        meta = zcode_meta.read_session_meta(sid)
        root_id = str(meta.get("root_id") or sid)
        record_session_turn_end(root, root_id, host="zcode")
        title = str(meta.get("title") or "")
        write_active_workspace(root, True, root_id, title, host="zcode")
        if payload.get("stop_hook_active"):
            return {}
        try:
            state = load_baseline(Path(root))
        except Exception:
            return {}
        if not state.get("meta", {}).get("baseline_lock", {}).get("locked", False):
            return {}
        try:
            tracks = read_session_tracks(root)
            session = (tracks.get("sessions") or {}).get(root_id) or {}
            sess_files = [str(p) for p in (session.get("changed_files") or {}).keys() if str(p).strip()]
        except Exception:
            sess_files = []
        if not sess_files:
            return {}
        from anchorline.audit import audit_project_changes

        audit_res = audit_project_changes(
            Path(root),
            explicit_files=sess_files,
            session_id=root_id,
            strict_focus=True,
            record_to_ledger=False,
        )
        if audit_res.get("path_compliance_verdict") != "NON_COMPLIANT_DRIFT_BLOCKED":
            return {}
        failed = [
            f"{gate.get('id')}({gate.get('name')}): {gate.get('detail')}"
            for gate in audit_res.get("gate_results", [])
            if gate.get("status") == "FAIL"
        ]
        reason = (
            "[AnchorLine 收尾合规拦截] 本次 ZCode 会话改动未通过最高基线门禁：\n- "
            + "\n- ".join(failed)
            + "\n请回滚未授权漂移或补齐焦点认领与三线证据。"
        )
        return {"decision": "block", "reason": reason}

    root_id, title = record_zcode_turn_start(root, sid, _prompt(payload))
    write_active_workspace(root, True, root_id, title, host="zcode")
    try:
        state = load_baseline(Path(root))
    except Exception:
        return {}
    session_focus = get_session_focus(root, root_id)
    reminder_lines = _consume_warnings(root, {sid, root_id})

    lock = state.get("meta", {}).get("baseline_lock", {})
    effective_ids = [
        str(x) for x in (session_focus.get("active_node_ids") or state.get("current_focus", {}).get("active_node_ids") or [])
        if str(x).strip()
    ]
    has_must_obey = any(
        isinstance(ann, dict) and ann.get("active", True) and ann.get("severity") == "must_obey"
        for ann in state.get("annotations", [])
    )
    revision = int(state.get("meta", {}).get("revision", 1) or 1)
    hook = _load_agy_hook()
    focus_sig = hook._focus_signature(state, session_focus)
    cache = _read_briefing_cache()
    key = _cache_key(root, root_id)
    record = cache.get(key) if isinstance(cache.get(key), dict) else {}
    synced = (
        int(record.get("revision", -1) or -1) == revision
        and str(record.get("focus_sig", "")) == focus_sig
    )
    needs_briefing = bool(lock.get("locked")) or bool(effective_ids) or has_must_obey
    chunks: list[str] = []
    if reminder_lines:
        chunks.append("【AnchorLine 越界修改提醒（已拦截入队）】\n" + "\n".join(reminder_lines))
    if needs_briefing and not synced:
        chunks.append(hook._build_full_briefing(Path(root), state, session_focus))
        cache[key] = {
            "revision": revision,
            "focus_sig": focus_sig,
            "synced_at": import_time_iso(),
            "root": os.path.abspath(root),
            "root_id": root_id,
        }
        _write_briefing_cache(cache)
    if not chunks:
        return {}
    event = "SessionStart" if event_name == "session-start" else "UserPromptSubmit"
    return {
        "hookSpecificOutput": {
            "hookEventName": event,
            "additionalContext": "\n\n".join(chunk for chunk in chunks if chunk),
        }
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    event = str(args[0] if args else "").strip().lower()
    output: dict[str, Any] = {}
    try:
        _bootstrap()
        if event in EVENTS:
            stream = getattr(sys.stdin, "buffer", None)
            raw = stream.read() if stream is not None else sys.stdin.read()
            payload = lenient_json(raw)
            if event == "pre-tool-use":
                output = handle_pre_tool_use_event(payload)
            else:
                output = _handle_session_event(payload, end=event == "stop", event_name=event)
    except Exception:
        output = {}
    try:
        sys.stdout.buffer.write((json.dumps(output, ensure_ascii=True) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

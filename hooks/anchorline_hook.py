#!/usr/bin/env python3
"""AnchorLine five-event lifecycle guard (SessionStart / PreInvocation / PreToolUse / PostInvocation / Stop).

Implements the three-layer anti-missing-injection design:
1. SessionStart pushes a generous full baseline briefing (<= 12,000 chars) and records the revision watermark.
2. PreInvocation back-fills the full briefing for restored/mid-line sessions that never ran SessionStart,
   and pushes a compact incremental sync whenever the on-disk baseline revision grew (e.g. web approval).
3. PreToolUse / PostInvocation cooperatively guard locked contracts and out-of-focus edits; Stop enforces
   the 8-gate path compliance verdict without ever looping.

Hard rules honoured here: no ``git`` subprocess in session-start/pre-invocation, never use ``print``,
always emit UTF-8 JSON through ``sys.stdout.buffer`` and always exit 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from anchorline.audit import audit_project_changes  # noqa: E402
from anchorline.corner_hud import spawn_corner_hud_nonblocking, write_active_workspace  # noqa: E402
from anchorline.corner_hud_sessions import (  # noqa: E402
    get_session_focus,
    record_session_turn_end,
    record_session_turn_start,
    resolve_agy_conversation_meta,
)
from anchorline.schema import (  # noqa: E402
    ANCHOR_DIR_NAME,
    compute_progress_and_direction,
    normalize_rel_path,
    path_matches_pattern,
    utc_now_iso,
)
from anchorline.store import (  # noqa: E402
    anchor_dir,
    baseline_exists,
    get_session_watermark,
    load_baseline,
    register_project_in_hub,
    update_session_watermark,
)

MAX_BRIEF_CHARS = 12000
MAX_RECENT_REJECTED = 5


# ---------------------------------------------------------------------------
# IO helpers
# ---------------------------------------------------------------------------

def _read_stdin_json() -> dict[str, Any]:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Temp-file + os.replace with bounded Windows PermissionError retries."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".hook-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
        for attempt in range(8):
            try:
                os.replace(tmp_name, str(path))
                return
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.025 * (attempt + 1))
    finally:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass


def _read_json_file(path: Path) -> dict[str, Any]:
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


# ---------------------------------------------------------------------------
# Workspace / payload helpers
# ---------------------------------------------------------------------------

def _find_baseline_root(raw_path: str) -> Path | None:
    """Walk from a file/dir upward to the nearest ancestor containing .anchorline/baseline.json."""
    try:
        p = Path(raw_path).expanduser()
        if p.is_file():
            p = p.parent
        p = p.resolve()
    except (OSError, ValueError):
        return None
    for current in [p, *p.parents]:
        if (current / ANCHOR_DIR_NAME / "baseline.json").is_file():
            return current
    return None


def _workspace_candidates(payload: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    for key in ("cwd", "workspace_root", "workspaceRoot", "projectDir", "project_dir", "root"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            candidates.append(val.strip())
    for key in ("workspacePaths", "workspace_roots", "workspaceRoots"):
        vals = payload.get(key)
        if isinstance(vals, list):
            for item in vals:
                if isinstance(item, str) and item.strip():
                    candidates.append(item.strip())
    env_cwd = os.environ.get("ANCHORLINE_PROJECT_ROOT", "").strip()
    if env_cwd:
        candidates.append(env_cwd)
    if not candidates:
        candidates.append(os.getcwd())
    return candidates


def _publish_agy_workspace(root: Path, payload: dict[str, Any] | None = None, root_cid: str = "", host: str = "antigravity") -> str:
    """Always publish a non-empty active_session_id (root_cid > payload cid; never ``default``)."""
    sid = str(root_cid or "").strip() or _conversation_id(payload or {})
    if sid == "default":
        sid = ""
    try:
        write_active_workspace(root, True, active_session_id=sid, host=host)
        register_project_in_hub(root)
    except Exception:
        pass
    return sid


def _persist_active_workspace(root: Path, payload: dict[str, Any] | None = None, host: str = "antigravity") -> None:
    _publish_agy_workspace(root, payload, host=host)


_WORKSPACE_PAYLOAD_KEYS = ("cwd", "workspace_root", "workspaceRoot", "workspacePaths")


def _notify_workspace_presence(payload: dict[str, Any], root: Path | None, event_name: str) -> None:
    """Publish the current workspace to the global Corner HUD state without ever blocking."""
    if root is not None:
        _persist_active_workspace(root, payload)
        if os.environ.get("ANCHORLINE_DISABLE_HUD") == "1":
            return
        if os.environ.get("ANCHORLINE_DATA_DIR") and os.environ.get("ANCHORLINE_ALLOW_TEST_HUD") != "1":
            return
        spawn_corner_hud_nonblocking(root)
        return
    if event_name in ("session-start", "pre-invocation") and any(
        key in payload for key in _WORKSPACE_PAYLOAD_KEYS
    ):
        try:
            write_active_workspace("", False, host="antigravity")
        except Exception:
            pass


def _find_workspace_with_baseline(payload: dict[str, Any], host: str = "antigravity") -> Path | None:
    for candidate in _workspace_candidates(payload):
        root = _find_baseline_root(candidate)
        if root is not None:
            _persist_active_workspace(root, payload, host)
            return root
    return None


def _conversation_id(payload: dict[str, Any]) -> str:
    for key in ("conversationId", "conversation_id", "sessionId", "session_id", "threadId", "thread_id"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    env_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    if env_cid:
        return env_cid
    return "default"


def _user_input_text(payload: dict[str, Any]) -> str:
    for key in ("lastUserInput", "userInput", "user_input", "prompt", "message", "text", "content"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _cap_brief(text: str) -> str:
    if len(text) <= MAX_BRIEF_CHARS:
        return text
    keep = MAX_BRIEF_CHARS - 80
    return text[:keep] + "\n…[简报已达 12000 字符安全上限，其余条目请调用 baseline_status 查阅]"


def _inject_payload(host: str, event_name: str, text: str) -> dict[str, Any]:
    if host == "antigravity":
        return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}
    return {"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}}


# ---------------------------------------------------------------------------
# Briefing builders
# ---------------------------------------------------------------------------

def _annotation_lines(state: dict[str, Any], *, must_obey_only: bool = True) -> list[str]:
    annotations = state.get("annotations", [])
    active = [a for a in annotations if isinstance(a, dict) and a.get("active", True)]
    if must_obey_only:
        active = [a for a in active if a.get("severity") == "must_obey"]
    lines: list[str] = []
    for ann in active:
        lines.append(
            f"  - [{ann.get('id', '')}] target={ann.get('target_id', '')} severity={ann.get('severity', '')} "
            f"author={ann.get('author', '')} :: {ann.get('content', '')}"
        )
    return lines


def _focus_note_annotations(state: dict[str, Any], focus_coupling: dict[str, Any]) -> list[dict[str, Any]]:
    targets = set(focus_coupling.get("product_ids", []))
    targets |= set(focus_coupling.get("function_ids", []))
    targets |= set(focus_coupling.get("workflow_ids", []))
    targets |= set(focus_coupling.get("prompt_ids", []))
    targets |= set(focus_coupling.get("code_ids", []))
    notes: list[dict[str, Any]] = []
    for ann in state.get("annotations", []):
        if isinstance(ann, dict) and ann.get("active", True) and ann.get("severity") == "note" and ann.get("target_id") in targets:
            notes.append(ann)
    return notes


def _pamd_lines(state: dict[str, Any], *, include_rejected: bool = True, limit_rejected: int = MAX_RECENT_REJECTED) -> list[str]:
    pamds = [p for p in state.get("pending_amendments", []) if isinstance(p, dict)]
    lines: list[str] = []
    pending = [p for p in pamds if p.get("status") == "pending"]
    if pending:
        lines.append("【待用户拍板的 PAMD-* 变更单】")
        for p in pending:
            lines.append(
                f"  - {p.get('id')} status=pending collection={p.get('collection')} target={p.get('target_id')} "
                f"reason={p.get('reason', '')} usage_logic_impact={p.get('usage_logic_impact', '')} "
                f"regression_check_notes={p.get('regression_check_notes', '') or '-'} "
                f"proposed_by={p.get('proposed_by', '')} at={p.get('proposed_at', '')}"
            )
            patch = p.get("proposed_patch", {})
            if isinstance(patch, dict):
                patch_keys = ", ".join(sorted(patch.keys()))
                lines.append(f"    proposed_patch 字段: {patch_keys}")
    if include_rejected:
        rejected = sorted(
            [p for p in pamds if p.get("status") == "rejected"],
            key=lambda x: str(x.get("decided_at", "")),
            reverse=True,
        )[:limit_rejected]
        if rejected:
            lines.append("【最近被用户驳回的 PAMD-* 变更单（必须按原基线调整）】")
            for p in rejected:
                lines.append(
                    f"  - {p.get('id')} status=rejected target={p.get('target_id')} "
                    f"decision_by={p.get('decision_by', '')} decided_at={p.get('decided_at', '')} "
                    f"驳回意见={p.get('decision_comment', '') or '（未填写）'}"
                )
    return lines


def _node_quick_list(state: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    labels = (
        ("product_nodes", "PRD"),
        ("function_nodes", "FN"),
        ("workflows", "WF"),
        ("prompts", "PRM"),
        ("code_nodes", "CD"),
    )
    for coll, tag in labels:
        items = state.get(coll, [])
        if not items:
            continue
        lines.append(f"【{tag}-* 速查清单】")
        for item in items:
            lock = " [LOCK]" if item.get("locked") else ""
            status = item.get("status")
            if coll in ("workflows", "prompts") and status not in (
                "planned", "active", "implemented", "verified", "blocked", "drifted", "polish",
            ):
                status = "verified" if item.get("locked") else "implemented"
            lines.append(
                f"  - {item.get('id', '')} | {item.get('title', '')} | status={status or 'planned'}{lock}"
            )
    return lines


def _fmt_list(values: Any, sep: str = "；") -> str:
    return sep.join(str(x) for x in values or [] if str(x).strip())


def build_focused_contract_briefing(
    state: dict[str, Any],
    session_focus: dict[str, Any] | None = None,
) -> str:
    """Render the one-hop coupled contract subgraph for the effective focus (pure, no IO).

    The section intentionally spells out every hard invariant / anti-regression case / owned path so
    an agent editing a focused module cannot claim it never saw the locked contract.
    """
    focus = session_focus if isinstance(session_focus, dict) else {}
    active = [str(x) for x in focus.get("active_node_ids") or [] if str(x).strip()]
    if not active:
        global_focus = state.get("current_focus") if isinstance(state.get("current_focus"), dict) else {}
        active = [str(x) for x in global_focus.get("active_node_ids") or [] if str(x).strip()]
    if not active:
        return ""

    active_set = set(active)
    prd_ids: set[str] = set()
    fn_ids: set[str] = set()
    cd_ids: set[str] = set()
    wf_ids: set[str] = set()
    prm_ids: set[str] = set()

    prds = {str(p.get("id")): p for p in state.get("product_nodes", []) if isinstance(p, dict) and p.get("id")}
    fns = {str(f.get("id")): f for f in state.get("function_nodes", []) if isinstance(f, dict) and f.get("id")}
    cds = {str(c.get("id")): c for c in state.get("code_nodes", []) if isinstance(c, dict) and c.get("id")}
    wfs = {str(w.get("id")): w for w in state.get("workflows", []) if isinstance(w, dict) and w.get("id")}
    prms = {str(p.get("id")): p for p in state.get("prompts", []) if isinstance(p, dict) and p.get("id")}

    for node_id in active:
        if node_id.startswith("PRD-"):
            prd_ids.add(node_id)
        elif node_id.startswith("FN-"):
            fn_ids.add(node_id)
        elif node_id.startswith("CD-"):
            cd_ids.add(node_id)
        elif node_id.startswith("WF-"):
            wf_ids.add(node_id)
        elif node_id.startswith("PRM-"):
            prm_ids.add(node_id)

    for fn_id, fn in fns.items():
        fn_prds = {str(x) for x in fn.get("product_ids", [])}
        fn_cds = {str(x) for x in fn.get("code_ids", [])}
        fn_wfs = {str(x) for x in fn.get("workflow_ids", [])}
        fn_prms = {str(x) for x in fn.get("prompt_ids", [])}
        if fn_id in active_set or (fn_prds & active_set) or (fn_cds & active_set) or (fn_wfs & active_set) or (fn_prms & active_set):
            fn_ids.add(fn_id)

    for fn_id in fn_ids:
        fn = fns.get(fn_id) or {}
        prd_ids.update(str(x) for x in fn.get("product_ids", []))
        cd_ids.update(str(x) for x in fn.get("code_ids", []))
        wf_ids.update(str(x) for x in fn.get("workflow_ids", []))
        prm_ids.update(str(x) for x in fn.get("prompt_ids", []))
    for cd_id, cd in cds.items():
        if cd_id in cd_ids:
            fn_ids.update(str(x) for x in cd.get("function_ids", []))
            for fn in fns.values():
                if cd_id in [str(x) for x in fn.get("code_ids", [])]:
                    fn_ids.add(str(fn.get("id")))
    for fn_id in fn_ids:
        fn = fns.get(fn_id) or {}
        prd_ids.update(str(x) for x in fn.get("product_ids", []))
        cd_ids.update(str(x) for x in fn.get("code_ids", []))
        wf_ids.update(str(x) for x in fn.get("workflow_ids", []))
        prm_ids.update(str(x) for x in fn.get("prompt_ids", []))

    blocks: list[str] = []
    for pid in sorted(prd_ids):
        node = prds.get(pid)
        if not node:
            continue
        lines = [f"[{pid}] {node.get('title', '')}"]
        if node.get("invariants"):
            lines.append(f"  invariants: {_fmt_list(node.get('invariants'))}")
        usage = []
        for step in node.get("usage_logic") or []:
            if not isinstance(step, dict):
                continue
            usage.append(
                f"{step.get('step', '')}. {step.get('user_action', '')} -> "
                f"{step.get('system_response', '')} [{step.get('exit_state', '')}]"
            )
        if usage:
            lines.append("  usage_logic: " + "；".join(usage))
        for key in ("non_goals", "public_entrypoints", "test_anchors"):
            if node.get(key):
                lines.append(f"  {key}: {_fmt_list(node.get(key))}")
        if len(lines) > 1:
            blocks.append("\n".join(lines))

    for fid in sorted(fn_ids):
        node = fns.get(fid)
        if not node:
            continue
        lines = [f"[{fid}] {node.get('title', '')}"]
        for key in ("invariants", "state_transitions", "failure_recovery", "test_anchors"):
            if node.get(key):
                lines.append(f"  {key}: {_fmt_list(node.get(key))}")
        cases = [
            f"{case.get('scenario', '')} => {case.get('forbidden_behavior', '')}"
            for case in node.get("anti_regression_cases") or []
            if isinstance(case, dict) and str(case.get("scenario", "")).strip()
        ]
        if cases:
            lines.append("  anti_regression_cases: " + "；".join(cases))
        if len(lines) > 1:
            blocks.append("\n".join(lines))

    for wid in sorted(wf_ids):
        node = wfs.get(wid)
        if not node:
            continue
        lines = [f"[{wid}] {node.get('title', '')}"]
        if node.get("invariants"):
            lines.append(f"  invariants: {_fmt_list(node.get('invariants'))}")
        steps = []
        for step in node.get("steps") or []:
            if not isinstance(step, dict):
                continue
            steps.append(
                f"{step.get('seq', '')}. {step.get('actor', '')}: {step.get('action', '')} "
                f"[{step.get('guard', '')} -> {step.get('on_fail', '')}]"
            )
        if steps:
            lines.append("  steps: " + "；".join(steps))
        cases = [
            f"{case.get('scenario', '')} => {case.get('forbidden_behavior', '')}"
            for case in node.get("anti_regression_cases") or []
            if isinstance(case, dict) and str(case.get("scenario", "")).strip()
        ]
        if cases:
            lines.append("  anti_regression_cases: " + "；".join(cases))
        if len(lines) > 1:
            blocks.append("\n".join(lines))

    for pid in sorted(prm_ids):
        node = prms.get(pid)
        if not node:
            continue
        lines = [f"[{pid}] {node.get('title', '')}"]
        for key in ("must_keep_invariants", "must_never_patterns"):
            if node.get(key):
                lines.append(f"  {key}: {_fmt_list(node.get(key))}")
        if str(node.get("output_contract", "")).strip():
            lines.append(f"  output_contract: {node.get('output_contract', '')}")
        if len(lines) > 1:
            blocks.append("\n".join(lines))

    for cid in sorted(cd_ids):
        node = cds.get(cid)
        if not node:
            continue
        lines = [f"[{cid}] {node.get('title', '')}"]
        for key in ("owned_paths", "forbidden_dependencies"):
            if node.get(key):
                lines.append(f"  {key}: {_fmt_list(node.get(key))}")
        if len(lines) > 1:
            blocks.append("\n".join(lines))

    if not blocks:
        return ""
    section = "【当前焦点耦合硬契约全文（动代码必守）】\n" + "\n".join(blocks)
    if len(section) > 4500:
        section = section[:4420] + "\n…[焦点契约段落已达 4500 字符安全上限，余项请调用 baseline_status 查阅]"
    return section


def _effective_focus(state: dict[str, Any], session_focus: dict[str, Any] | None = None) -> dict[str, Any]:
    focus = session_focus if isinstance(session_focus, dict) else {}
    ids = [str(x) for x in focus.get("active_node_ids") or [] if str(x).strip()]
    scope = [str(x) for x in focus.get("editing_scope_paths") or []]
    if not ids:
        current = state.get("current_focus") if isinstance(state.get("current_focus"), dict) else {}
        ids = [str(x) for x in current.get("active_node_ids") or [] if str(x).strip()]
        scope = [str(x) for x in current.get("editing_scope_paths") or []]
    return {"active_node_ids": ids, "editing_scope_paths": scope}


def _focus_signature(state: dict[str, Any], session_focus: dict[str, Any] | None = None) -> str:
    focus = _effective_focus(state, session_focus)
    payload = json.dumps(
        {"ids": sorted(focus["active_node_ids"]), "scope": sorted(focus["editing_scope_paths"])},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _read_session_cache(conversation_id: str) -> dict[str, Any]:
    try:
        return get_session_watermark(conversation_id)
    except Exception:
        return {}


def _write_session_cache(conversation_id: str, root: Path, revision: int, focus_sig: str) -> None:
    _record_watermark(conversation_id, root, revision, focus_sig)


def _build_full_briefing(root: Path, state: dict[str, Any], session_focus: dict[str, Any] | None = None) -> str:
    meta = state.get("meta", {})
    lock = meta.get("baseline_lock", {})
    focus = state.get("current_focus", {})
    metrics = compute_progress_and_direction(state)
    sandbox = meta.get("sandbox_whitelist", []) if isinstance(meta.get("sandbox_whitelist"), list) else []

    lock_badge = (
        f"LOCKED {meta.get('baseline_version', 'v1.0')} · constitution_sha256={str(lock.get('constitution_sha256', ''))[:12]}"
        if lock.get("locked")
        else f"DRAFT {meta.get('baseline_version', 'v0.1')}（尚未定锁）"
    )
    parts: list[str] = [
        f"[AnchorLine 最高基线已激活 · {meta.get('project_name', root.name)}]",
        f"- 项目根: {root.as_posix()} | project_id={meta.get('project_id', '')} | revision=r{meta.get('revision', 1)}",
        f"- 定锁状态: {lock_badge}",
        (
            f"- 双刻度进度: 综合实现 {metrics['overall_pct']}% | 已验真 {metrics['overall_verified_pct']}% | "
            f"PRD {metrics['dimensions']['product']['score_pct']}% / "
            f"FN {metrics['dimensions']['function']['score_pct']}% / "
            f"CD {metrics['dimensions']['code']['score_pct']}%"
        ),
        (
            f"- 当前焦点: {', '.join(focus.get('active_node_ids', [])) or '尚未认领（改代码前必须先认领）'} — "
            f"{focus.get('active_summary') or '-'}"
        ),
        f"- 修改意图: {focus.get('intent_statement') or '-'}",
        f"- 允许编辑范围: {', '.join(focus.get('editing_scope_paths', [])) or '未声明（默认按焦点耦合推导）'}",
        f"- 下一步方向: {'；'.join(focus.get('next_direction', {}).get('immediate_next', [])) or '按拓扑推荐推进'}",
    ]

    parts.append("")
    parts.append("【全部 active=true 且 severity=must_obey 的人工硬约束批注全文】")
    must_lines = _annotation_lines(state, must_obey_only=True)
    parts.extend(must_lines or ["  - 暂无 must_obey 人工批注"])

    notes = _focus_note_annotations(state, metrics.get("focus_coupling", {}))
    if notes:
        parts.append("【当前焦点耦合链上的常规批注（note）】")
        for ann in notes:
            parts.append(f"  - [{ann.get('id', '')}] target={ann.get('target_id', '')} :: {ann.get('content', '')}")

    parts.append("")
    parts.extend(_pamd_lines(state, include_rejected=True))

    parts.append("")
    parts.append("【禁区红线与非目标边界 BND-*】")
    boundaries = state.get("boundaries", [])
    if boundaries:
        for bnd in boundaries:
            parts.append(f"  - {bnd.get('id', '')} | {bnd.get('title') or bnd.get('rule', '')} | 规则: {bnd.get('rule', '')}")
    else:
        parts.append("  - 暂无登记红线")

    parts.append(f"【实验沙盒豁免目录】{', '.join(f'`{p}`' for p in sandbox) if sandbox else '未配置'}")

    parts.append("")
    parts.extend(_node_quick_list(state))

    focused_section = build_focused_contract_briefing(state, session_focus)
    if focused_section:
        parts.append("")
        parts.append(focused_section)

    parts.append("")
    parts.append(
        "【主线铁律】1) 先认领焦点再动代码；2) 禁止暗改已锁定 PRD/WF/PRM/BND 与 anti_regression_cases，"
        "变更须提交 PAMD-* 待审单；3) 怀疑工作流/提示词异常先查参照库与防复发反例；4) 人工 must_obey 批注绝对服从；"
        "5) 收尾必须调用 baseline_audit_change 过 8 关门禁并记录三线证据。"
    )
    return _cap_brief("\n".join(parts))


def _build_incremental_briefing(
    root: Path,
    state: dict[str, Any],
    old_revision: int,
    session_focus: dict[str, Any] | None = None,
) -> str:
    meta = state.get("meta", {})
    lock = meta.get("baseline_lock", {})
    focus = state.get("current_focus", {})
    new_revision = _as_int(meta.get("revision", 1), 1)
    lock_badge = (
        f"LOCKED {meta.get('baseline_version', 'v1.0')} · sha256={str(lock.get('constitution_sha256', ''))[:12]}"
        if lock.get("locked")
        else f"DRAFT {meta.get('baseline_version', 'v0.1')}"
    )
    header = (
        f"[AnchorLine 基线实时状态同步 r{old_revision} -> r{new_revision}]"
        if old_revision != new_revision
        else "[AnchorLine 焦点契约实时变更同步]"
    )
    parts: list[str] = [
        header,
        f"- 项目: {meta.get('project_name', root.name)} | 定锁状态: {lock_badge}",
        (
            f"- 当前焦点: {', '.join(focus.get('active_node_ids', [])) or '未认领'} — "
            f"{focus.get('active_summary') or '-'}"
        ),
        f"- 允许编辑范围: {', '.join(focus.get('editing_scope_paths', [])) or '未声明'}",
    ]
    must_lines = _annotation_lines(state, must_obey_only=True)
    parts.append("【最新生效 must_obey 人工批注】")
    parts.extend(must_lines or ["  - 无"])
    parts.extend(_pamd_lines(state, include_rejected=True, limit_rejected=3))
    focused_section = build_focused_contract_briefing(state, session_focus)
    if focused_section:
        parts.append(focused_section)
    parts.append("请立即按最新基线状态调整当前工作，严禁继续沿用旧契约。")
    return _cap_brief("\n".join(parts))


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------

def _record_watermark(
    conversation_id: str,
    root: Path,
    revision: int,
    focus_sig: str = "",
) -> None:
    try:
        fields: dict[str, Any] = {
            "injected_revision": revision,
            "injected_at": utc_now_iso(),
            "project_root": str(root),
        }
        if focus_sig:
            fields["injected_focus_sig"] = focus_sig
        update_session_watermark(conversation_id, **fields)
    except Exception:
        pass


def _session_focus_for(root: Path, cid: str, root_cid: str = "") -> dict[str, Any]:
    try:
        focus = get_session_focus(root, cid)
        if not focus and root_cid and root_cid != cid:
            focus = get_session_focus(root, root_cid)
        return focus if isinstance(focus, dict) else {}
    except Exception:
        return {}


def handle_session_start(payload: dict[str, Any], host: str) -> dict[str, Any]:
    root = _find_workspace_with_baseline(payload)
    _notify_workspace_presence(payload, root, "session-start")
    if root is None:
        return {}
    state = load_baseline(root)
    cid = _conversation_id(payload)
    revision = _as_int(state.get("meta", {}).get("revision", 1), 1)
    root_cid = ""
    try:
        root_cid = record_session_turn_start(root, cid, _user_input_text(payload))
        _publish_agy_workspace(root, payload, root_cid)
    except Exception:
        pass
    session_focus = _session_focus_for(root, cid, root_cid)
    _record_watermark(cid, root, revision, _focus_signature(state, session_focus))
    return _inject_payload(host, "SessionStart", _build_full_briefing(root, state, session_focus))


def handle_pre_invocation(payload: dict[str, Any], host: str) -> dict[str, Any]:
    root = _find_workspace_with_baseline(payload)
    _notify_workspace_presence(payload, root, "pre-invocation")
    if root is None:
        return {}
    state = load_baseline(root)
    cid = _conversation_id(payload)
    revision = _as_int(state.get("meta", {}).get("revision", 1), 1)
    root_cid = ""
    try:
        root_cid = record_session_turn_start(root, cid, _user_input_text(payload))
        _publish_agy_workspace(root, payload, root_cid)
    except Exception:
        pass
    session_focus = _session_focus_for(root, cid, root_cid)
    focus_sig = _focus_signature(state, session_focus)
    watermark = _read_session_cache(cid)
    injected = watermark.get("injected_revision") if isinstance(watermark, dict) else None

    if injected is None:
        _write_session_cache(cid, root, revision, focus_sig)
        return _inject_payload(host, "PreInvocation", _build_full_briefing(root, state, session_focus))

    old = _as_int(injected, revision)
    last_sig = str((watermark or {}).get("injected_focus_sig") or "")
    if old != revision or (last_sig and last_sig != focus_sig) or (not last_sig and session_focus):
        _write_session_cache(cid, root, revision, focus_sig)
        return _inject_payload(
            host, "PreInvocation", _build_incremental_briefing(root, state, old, session_focus)
        )
    return {}


def _extract_tool_args(payload: dict[str, Any]) -> dict[str, Any]:
    for key in ("toolCall", "tool_call", "tool", "call"):
        node = payload.get(key)
        if isinstance(node, dict):
            args = node.get("args", node.get("arguments", node.get("input")))
            if isinstance(args, dict):
                return args
            if isinstance(args, str):
                try:
                    parsed = json.loads(args)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    pass
    args = payload.get("args")
    if isinstance(args, dict):
        return args
    return payload


def _extract_target_file(payload: dict[str, Any]) -> str:
    args = _extract_tool_args(payload)
    direct_keys = (
        "Path",
        "path",
        "TargetFile",
        "targetFile",
        "target_file",
        "file_path",
        "filePath",
        "filepath",
        "targetPath",
        "target_path",
        "File",
        "file",
    )
    for key in direct_keys:
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    lower_map = {str(k).lower(): v for k, v in args.items()}
    for key in ("path", "targetfile", "target_file", "file_path", "filepath", "file"):
        val = lower_map.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _rel_path_in_root(raw: str, root: Path) -> str | None:
    if not raw:
        return None
    candidate = Path(raw)
    if candidate.is_absolute():
        try:
            rel = candidate.resolve().relative_to(root.resolve())
        except (OSError, ValueError):
            return None
        return normalize_rel_path(str(rel))
    return normalize_rel_path(raw)


def _binding_matches(rel_path: str, binding: dict[str, Any]) -> bool:
    pattern = normalize_rel_path(str(binding.get("path", "")))
    if not pattern:
        return False
    return path_matches_pattern(rel_path, pattern)


def _locked_contract_targets(state: dict[str, Any], rel_path: str) -> list[str]:
    matched: list[str] = []
    for prm in state.get("prompts", []):
        if not prm.get("locked"):
            continue
        binding = prm.get("source_binding") or {}
        if isinstance(binding, dict) and _binding_matches(rel_path, binding):
            matched.append(str(prm.get("id", "")))
    for wf in state.get("workflows", []):
        if not wf.get("locked"):
            continue
        anchor = wf.get("source_anchor") or {}
        if isinstance(anchor, dict) and _binding_matches(rel_path, anchor):
            matched.append(str(wf.get("id", "")))
    return [x for x in matched if x]


def _version_key(value: Any) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in str(value or "").replace("v", "").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 2:
        parts.append(0)
    return tuple(parts)


def _has_approved_current_amendment(
    state: dict[str, Any],
    target_ids: list[str],
    session_focus: dict[str, Any] | None = None,
) -> bool:
    targets = {str(t) for t in target_ids if str(t).strip()}
    if not targets:
        return False
    current_version = str(state.get("meta", {}).get("baseline_version", ""))
    node_versions: list[Any] = []
    for coll in ("workflows", "prompts"):
        for node in state.get(coll, []) or []:
            if isinstance(node, dict) and str(node.get("id", "")) in targets:
                node_versions.append(node.get("locked_version") or node.get("version") or 1)
    for amd in reversed([a for a in state.get("amendments", []) if isinstance(a, dict)]):
        if not targets & {str(t) for t in amd.get("target_ids", [])}:
            continue
        target_version = amd.get("baseline_version_to", "")
        if str(target_version) == current_version:
            return True
        key = _version_key(target_version)
        if any(key >= _version_key(v) for v in node_versions):
            return True
    return False


def _is_sandbox_path(state: dict[str, Any], rel_path: str) -> bool:
    whitelist = state.get("meta", {}).get("sandbox_whitelist", [])
    if not isinstance(whitelist, list):
        return False
    return any(path_matches_pattern(rel_path, str(pattern)) for pattern in whitelist if str(pattern).strip())


def _resolve_root_cid(cid: str, host: str) -> str:
    """Resolve a subagent conversation to its root id without ever contacting the wrong host."""
    raw = str(cid or "").strip()
    if not raw or raw == "default":
        return ""
    if host == "zcode":
        try:
            from anchorline import zcode_meta
            return str(zcode_meta.read_session_meta(raw).get("root_id") or "")
        except Exception:
            return ""
    try:
        return str(resolve_agy_conversation_meta(raw).get("root_id") or "")
    except Exception:
        return ""


def _record_out_of_focus_warning(root: Path, conversation_id: str, rel_path: str, reason: str) -> None:
    path = anchor_dir(root) / "runtime_warnings.json"
    data = _read_json_file(path)
    entries = data.get("entries")
    if not isinstance(entries, list):
        entries = []
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or entry.get("conversation_id") != conversation_id
            or entry.get("path") != rel_path
        ):
            continue
        if entry.get("pushed") is False:
            return  # already queued and not yet surfaced: never duplicate the reminder
        # A previously pushed warning must re-enter the queue when the same violation repeats.
        entry["pushed"] = False
        entry["reason"] = reason
        entry["created_at"] = utc_now_iso()
        entry.pop("pushed_at", None)
        data["entries"] = entries[-500:]
        data["updated_at"] = utc_now_iso()
        _atomic_write_json(path, data)
        return
    entries.append(
        {
            "conversation_id": conversation_id,
            "path": rel_path,
            "reason": reason,
            "pushed": False,
            "created_at": utc_now_iso(),
        }
    )
    data["entries"] = entries[-500:]
    data["updated_at"] = utc_now_iso()
    _atomic_write_json(path, data)


_READ_ONLY_TOOLS = {
    "read", "read_file", "view_file", "view_file_outline", "view_code_item", "grep",
    "grep_search", "glob", "find_by_name", "list_dir", "ls", "search_files",
}


def handle_pre_tool_use(payload: dict[str, Any], host: str = "antigravity") -> dict[str, Any]:
    allow = {"decision": "allow"}
    tool_name = str(
        payload.get("tool_name") or payload.get("toolName") or payload.get("name") or ""
    ).strip().lower()
    if tool_name and tool_name in _READ_ONLY_TOOLS:
        return allow

    root = _find_workspace_with_baseline(payload, host)
    if root is None:
        return allow
    raw_path = _extract_target_file(payload)
    rel_path = _rel_path_in_root(raw_path, root)
    if not rel_path:
        return allow
    if rel_path.startswith(f"{ANCHOR_DIR_NAME}/"):
        return allow

    state = load_baseline(root)
    if _is_sandbox_path(state, rel_path):
        return allow

    cid = _conversation_id(payload)
    root_cid = _resolve_root_cid(cid, host)
    session_focus = _session_focus_for(root, cid, root_cid)

    locked_targets = _locked_contract_targets(state, rel_path)
    if locked_targets and not _has_approved_current_amendment(state, locked_targets, session_focus):
        return {
            "decision": "ask",
            "reason": (
                f"[AnchorLine 锁定契约保护] AI 正在修改已锁定的系统提示词/工作流绑定文件 {rel_path}"
                f"（关联 {', '.join(locked_targets)}）。若未经变更单审批直接修改将导致基线漂移，是否允许本次写入？"
            ),
        }

    focus = state.get("current_focus", {})
    active_ids = list(focus.get("active_node_ids", []) or [])
    scope = list(focus.get("editing_scope_paths", []) or [])
    # A session that registered its own focus is judged strictly by that focus. Only sessions
    # without any exclusive focus may fall back to the workspace-global current_focus.
    if isinstance(session_focus, dict) and (
        session_focus.get("active_node_ids") or session_focus.get("editing_scope_paths")
    ):
        active_ids = [str(x) for x in session_focus.get("active_node_ids") or []]
        scope = [str(p) for p in session_focus.get("editing_scope_paths") or []]
    in_scope = bool(active_ids) and any(path_matches_pattern(rel_path, str(pat)) for pat in scope)
    if not in_scope:
        reason = (
            f"文件 {rel_path} 不在当前认领焦点范围内"
            if active_ids
            else f"尚未认领当前焦点即修改文件 {rel_path}"
        )
        try:
            _record_out_of_focus_warning(root, root_cid or cid, rel_path, reason)
        except Exception:
            pass
    return allow


def handle_post_invocation(payload: dict[str, Any], host: str = "antigravity") -> dict[str, Any]:
    root = _find_workspace_with_baseline(payload)
    if root is None:
        return {}
    cid = _conversation_id(payload)
    root_cid = _resolve_root_cid(cid, host) or cid
    try:
        record_session_turn_end(root, root_cid)
        _publish_agy_workspace(root, payload, root_cid)
    except Exception:
        pass
    path = anchor_dir(root) / "runtime_warnings.json"
    data = _read_json_file(path)
    entries = data.get("entries")
    if not isinstance(entries, list):
        return {}

    pending = [
        e
        for e in entries
        if isinstance(e, dict)
        and e.get("conversation_id") in {cid, root_cid}
        and not e.get("pushed", False)
    ]
    if not pending:
        return {}

    for entry in pending:
        entry["pushed"] = True
        entry["pushed_at"] = utc_now_iso()
    data["entries"] = entries
    data["updated_at"] = utc_now_iso()
    try:
        _atomic_write_json(path, data)
    except Exception:
        pass

    lines = [
        f"刚才修改的文件 `{entry.get('path', '')}` {entry.get('reason', '未在当前认领焦点范围内')}"
        "（或尚未归属 CD-*），请调用 baseline_set_focus / baseline_upsert 补齐归属，以免收尾门禁拦截。"
        for entry in pending
    ]
    return _inject_payload(host, "PostInvocation", "\n".join(lines))


def handle_stop(payload: dict[str, Any], host: str = "antigravity") -> dict[str, Any]:
    allow = {"decision": "allow"} if host == "antigravity" else {}

    # Never loop more than once per user turn, or while background subagents/tasks are still running.
    if (
        payload.get("fullyIdle") is False
        or payload.get("continuationActive")
        or payload.get("stop_hook_active")
        or _as_int(payload.get("executionNum"), 0) > 0
    ):
        return allow

    term_reason = str(payload.get("terminationReason") or "NO_TOOL_CALL")
    if term_reason not in ("NO_TOOL_CALL", ""):
        return allow

    root = _find_workspace_with_baseline(payload, host)
    if root is None:
        return allow

    try:
        cid = _conversation_id(payload)
        root_cid = _resolve_root_cid(cid, host) or cid
        record_session_turn_end(root, root_cid)
        _publish_agy_workspace(root, payload, root_cid, host)
    except Exception:
        root_cid = _conversation_id(payload)

    state = load_baseline(root)
    if not state.get("meta", {}).get("baseline_lock", {}).get("locked", False):
        return allow

    audit_res = audit_project_changes(
        root,
        diff_scope="working",
        record_to_ledger=False,
        session_id=root_cid,
        strict_focus=True,
    )
    if not audit_res.get("changed_files"):
        return allow
    if audit_res.get("path_compliance_verdict") != "NON_COMPLIANT_DRIFT_BLOCKED":
        return allow

    failed_gates = [
        f"{g['id']}({g['name']}): {g['detail']}"
        for g in audit_res.get("gate_results", [])
        if g.get("status") == "FAIL"
    ]
    reason_msg = (
        "[AnchorLine 收尾合规拦截] 当前改动未通过最高基线门禁：\n- "
        + "\n- ".join(failed_gates)
        + "\n请回滚未授权漂移、补齐焦点认领/测试/图档同步，或调用 baseline_propose_amendment 提交待审变更单请用户在大屏拍板。"
    )
    if host == "antigravity":
        return {"decision": "continue", "reason": reason_msg}
    return {"decision": "block", "reason": reason_msg}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="AnchorLine five-event lifecycle guard")
    parser.add_argument(
        "event",
        choices=["session-start", "pre-invocation", "pre-tool-use", "post-invocation", "stop"],
    )
    parser.add_argument("--host", default="antigravity", choices=["antigravity", "claude", "cursor"])
    args = parser.parse_args()

    payload = _read_stdin_json()
    try:
        if args.event == "session-start":
            out = handle_session_start(payload, args.host)
        elif args.event == "pre-invocation":
            out = handle_pre_invocation(payload, args.host)
        elif args.event == "pre-tool-use":
            out = handle_pre_tool_use(payload, args.host)
        elif args.event == "post-invocation":
            out = handle_post_invocation(payload, args.host)
        else:
            out = handle_stop(payload, args.host)
    except Exception:
        # A hook must never crash the host session.
        if args.event in ("pre-tool-use", "stop") and args.host == "antigravity":
            out = {"decision": "allow"}
        else:
            out = {}

    try:
        sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

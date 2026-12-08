<!-- anchorline-source-sha256: 57d63d4415820e96efa2d43d3251128d3f2c4c8b65034e34201d4594a9fdd0fd -->
<!-- anchorline-doc-sha256: 6bd6f7c355ead63677668f9465a253ce5ba1aa56b7856b98b36309a0da945d29 -->
# 03 · 代码维度规范与模块解耦边界 (`CD-*`)

> **所属项目**：AnchorLine 基线主航道 ｜ **基线状态**：已锁定 (v1.23) ｜ **Revision**：`r114` ｜ **同源渲染**：由 `.anchorline/baseline.json` 自动生成，严禁手改本文档


本文档对应架构流程图 [`../diagrams/project-flowchart.svg`](../diagrams/project-flowchart.svg) 底层 **L3 代码架构泳道**。静态依赖审计器会自动扫描源码 `import`，凡命中 `forbidden_dependencies` 跨层逆向引用的改动直接判为路径违规。

## `CD-001` 核心 Schema V2·自动迁移与双刻度诚实进度引擎（分层：`domain` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/__init__.py`, `anchorline/schema.py`
- **核心入口符号 (`entrypoints`)**：`upgrade_baseline_in_memory`, `validate_baseline_state`, `compute_progress_and_direction`
- **承接功能节点 (`function_ids`)**：`FN-001`
- **允许依赖模块**：仅标准库/基础层
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-002`, `CD-003`, `CD-004`, `CD-005`, `CD-006`, `CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`, `tests/test_anchorline.py`

## `CD-002` Python/TS 四模式源码提取器与双栏行级对齐 Diff（分层：`domain` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/extractor.py`
- **核心入口符号 (`entrypoints`)**：`extract_source_content`, `build_side_by_side_diff`
- **承接功能节点 (`function_ids`)**：`FN-002`
- **允许依赖模块**：`CD-001`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-003`, `CD-004`, `CD-005`, `CD-006`, `CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`

## `CD-003` 排他锁存储·PAMD/AMD 状态机·批注·失步校准与多项目注册表（分层：`infra` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/store.py`
- **核心入口符号 (`entrypoints`)**：`propose_baseline_amendment`, `decide_pending_amendment`, `upsert_annotation`, `reconcile_physical_anchors`
- **承接功能节点 (`function_ids`)**：`FN-001`
- **允许依赖模块**：`CD-001`, `CD-002`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-004`, `CD-005`, `CD-006`, `CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`, `tests/test_anchorline.py`

## `CD-004` 正交 SVG + Mermaid (.mmd) 双格式图引擎与可折叠导图数据（分层：`domain` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/diagrams.py`, `anchorline/diagrams_v11.py`
- **核心入口符号 (`entrypoints`)**：`render_flowchart_svg`, `render_flowchart_mermaid`, `render_mindmap_mermaid`, `build_interactive_graph_data`, `render_rich_flowchart_svg`, `render_rich_mindmap_svg`
- **承接功能节点 (`function_ids`)**：`FN-003`
- **允许依赖模块**：`CD-001`, `CD-003`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-006`, `CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`, `tests/test_anchorline.py`

## `CD-005` 双向锚定解释文档套件生成·无状态产物编排与保鲜校验器（分层：`domain` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/docs_gen.py`, `anchorline/workbench.py`, `anchorline/workbench_*.py`
- **核心入口符号 (`entrypoints`)**：`generate_companion_docs`, `check_artifacts_freshness`, `render_all_project_artifacts`, `build_workbench_bundle`, `render_workbench_html`
- **承接功能节点 (`function_ids`)**：`FN-003`, `FN-006`
- **允许依赖模块**：`CD-001`, `CD-002`, `CD-003`, `CD-004`, `CD-006`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`, `tests/test_anchorline.py`

## `CD-006` 沙盒豁免·生产/测试分离解耦·8关合规与内联参照审计器（分层：`domain` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/audit.py`, `anchorline/session_trace.py`
- **核心入口符号 (`entrypoints`)**：`collect_change_delta`, `audit_project_changes`, `inspect_references_and_forensics`, `build_session_history_ledger`
- **承接功能节点 (`function_ids`)**：`FN-004`
- **允许依赖模块**：`CD-001`, `CD-002`, `CD-003`, `CD-005`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`, `tests/test_anchorline.py`

## `CD-007` 防漏注入三保险与 Antigravity 五事件卡口·纯净插件配置包（分层：`plugin` · 已验真）

- **归属路径 (`owned_paths`)**：`hooks.json`, `hooks/**`, `rules/**`, `plugin.json`, `mcp_config.json`, `skills/**`, `agents/**`, `assets/**`, `pyproject.toml`, `README.md`, `.gitignore`
- **核心入口符号 (`entrypoints`)**：`hooks/anchorline_hook.py`, `rules/AGENTS.md`
- **承接功能节点 (`function_ids`)**：`FN-005`
- **允许依赖模块**：`CD-001`, `CD-003`, `CD-006`, `CD-009`
- **严禁依赖模块 (`forbidden_dependencies`)**：无特定禁止
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`, `tests/test_anchorline.py`, `tests/test_m3_corner_hud.py`, `tests/test_m4_multisession_hud.py`

## `CD-008` V1 产品与工程完整规格书套件 (docs/01~05) 与 M1/M2 交付契约（分层：`plugin` · 已验真）

- **归属路径 (`owned_paths`)**：`docs/**`
- **核心入口符号 (`entrypoints`)**：`docs/README.md`, `docs/01-产品需求与用户动线规格书.md`, `docs/05-实施拆解与代码·功能·产品三线验收标准.md`
- **承接功能节点 (`function_ids`)**：`FN-001`, `FN-008`
- **允许依赖模块**：仅标准库/基础层
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-001`, `CD-002`, `CD-003`, `CD-004`, `CD-005`, `CD-006`, `CD-007`, `CD-009`, `CD-010`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m1_core.py`

## `CD-009` 多 Session 跟随可缩放常驻角落领航卡 (corner_hud*.py) 与摘要模块 (capsule_ui.py)（分层：`ui` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/capsule_ui.py`, `anchorline/corner_hud*.py`, `anchorline/zcode_meta.py`, `anchorline/zcode_leveldb.py`, `anchorline/zcode_session_watch.py`, `anchorline/zcode_hooks_install.py`, `hooks/anchorline_zcode_hook.py`
- **核心入口符号 (`entrypoints`)**：`build_capsule_bundle`, `render_capsule_html`, `ensure_corner_hud_running`, `run_corner_hud`, `build_multisession_hud_bundle`
- **承接功能节点 (`function_ids`)**：`FN-006`
- **允许依赖模块**：`CD-001`, `CD-003`, `CD-005`, `CD-006`, `CD-010`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-002`, `CD-004`, `CD-007`, `CD-008`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m2_surfaces.py`, `tests/test_m3_corner_hud.py`, `tests/test_m4_multisession_hud.py`, `tests/test_m5_zcode_hooks.py`

## `CD-010` 127.0.0.1:18920 审核焦点驱动三视角蓝图工作台与同源安全源码/Diff 服务（分层：`ui` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/web_hub.py`, `anchorline/web_hub_ui.py`, `anchorline/web_hub_views.py`, `scripts/run_web_hub.py`
- **核心入口符号 (`entrypoints`)**：`create_hub_server`, `run_web_hub`, `ensure_web_hub_running`, `render_hub_html`
- **承接功能节点 (`function_ids`)**：`FN-007`
- **允许依赖模块**：`CD-001`, `CD-002`, `CD-003`, `CD-004`, `CD-005`, `CD-006`, `CD-009`
- **严禁依赖模块 (`forbidden_dependencies`)**：`CD-007`, `CD-008`, `CD-011`
- **配套测试路径 (`test_paths`)**：`tests/test_m2_surfaces.py`, `tests/test_v11_hub_unification.py`

## `CD-011` MCP Server V2·CLI V2 与 M1/M2 全量测试套件（分层：`entry` · 已验真）

- **归属路径 (`owned_paths`)**：`anchorline/mcp_server.py`, `anchorline/cli.py`, `anchorline/__main__.py`, `scripts/**`, `tests/**`
- **核心入口符号 (`entrypoints`)**：`run_stdio_server`, `dispatch_tool_call`, `main`
- **承接功能节点 (`function_ids`)**：`FN-008`
- **允许依赖模块**：`CD-001`, `CD-002`, `CD-003`, `CD-004`, `CD-005`, `CD-006`, `CD-007`, `CD-008`, `CD-009`, `CD-010`
- **严禁依赖模块 (`forbidden_dependencies`)**：无特定禁止
- **配套测试路径 (`test_paths`)**：`tests/**`


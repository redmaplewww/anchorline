<!-- anchorline-source-sha256: 57d63d4415820e96efa2d43d3251128d3f2c4c8b65034e34201d4594a9fdd0fd -->
<!-- anchorline-doc-sha256: 431e830937dfa102ef9623a49fb0980ffa1937112d6e10d70eab39ed4d8aaee7 -->
# 04 · 代码·功能·产品三维耦合矩阵与受控变更日志

> **所属项目**：AnchorLine 基线主航道 ｜ **基线状态**：已锁定 (v1.23) ｜ **Revision**：`r114` ｜ **同源渲染**：由 `.anchorline/baseline.json` 自动生成，严禁手改本文档


## 1. 全链路三维耦合追踪表 (`Product ↔ Function ↔ Workflow/Prompt ↔ Code`)

| 产品节点 (PRD) | 功能契约 (FN) | 工作流 / 提示词 (WF / PRM) | 代码模块与归属路径 (CD) | 当前状态 |
| --- | --- | --- | --- | --- |
| `PRD-001` UL-01 立项三维建线·双格式图档审阅与网页端一键定锁<br>`PRD-004` UL-04 受控基线变更单申请 (PAMD-*) 与网页端一键批准/驳回拍板<br>`PRD-006` UL-06 三线实测证据门禁与轻量物理锚点失步校准<br>`PRD-007` UL-07 多 Session 跟随常驻角落领航卡与审核焦点驱动三视角 Web 工作台协同 | `FN-001` REQ-02/04 V2 Schema·PAMD 待审变更状态机·人工批注与物理失步校准 | - | `CD-001` 核心 Schema V2·自动迁移与双刻度诚实进度引擎 (`anchorline/__init__.py`)<br>`CD-003` 排他锁存储·PAMD/AMD 状态机·批注·失步校准与多项目注册表 (`anchorline/store.py`)<br>`CD-008` V1 产品与工程完整规格书套件 (docs/01~05) 与 M1/M2 交付契约 (`docs/**`) | 已验真 |
| `PRD-005` UL-05 工作流与内联系统提示词 4 模式提取·防复发反例与双栏 Diff 时光机 | `FN-002` REQ-03 Python/TS 四模式内联提示词与工作流提取及双栏行对齐 Diff | `WF-002` | `CD-002` Python/TS 四模式源码提取器与双栏行级对齐 Diff (`anchorline/extractor.py`) | 已验真 |
| `PRD-001` UL-01 立项三维建线·双格式图档审阅与网页端一键定锁 | `FN-003` REQ-05 SVG + Mermaid (.mmd) 双格式架构图·可折叠导图数据与解释文档引擎 | `WF-001` | `CD-004` 正交 SVG + Mermaid (.mmd) 双格式图引擎与可折叠导图数据 (`anchorline/diagrams.py`)<br>`CD-005` 双向锚定解释文档套件生成·无状态产物编排与保鲜校验器 (`anchorline/docs_gen.py`) | 已验真 |
| `PRD-002` UL-02 日常会话防失忆三保险注入·焦点认领与实验沙盒白名单<br>`PRD-003` UL-03 动刀越界实时预警 (PreToolUse/PostInvocation) 与改动三维体检<br>`PRD-005` UL-05 工作流与内联系统提示词 4 模式提取·防复发反例与双栏 Diff 时光机<br>`PRD-006` UL-06 三线实测证据门禁与轻量物理锚点失步校准 | `FN-004` REQ-06 沙盒白名单·生产/测试解耦分离·四级使用逻辑与 8 关合规审计 | `WF-002`, `PRM-001`, `PRM-002` | `CD-006` 沙盒豁免·生产/测试分离解耦·8关合规与内联参照审计器 (`anchorline/audit.py`) | 已验真 |
| `PRD-002` UL-02 日常会话防失忆三保险注入·焦点认领与实验沙盒白名单<br>`PRD-003` UL-03 动刀越界实时预警 (PreToolUse/PostInvocation) 与改动三维体检<br>`PRD-004` UL-04 受控基线变更单申请 (PAMD-*) 与网页端一键批准/驳回拍板 | `FN-005` REQ-07 防注入失败三保险与 Antigravity 五事件生命周期卡口 | `WF-002`, `PRM-001` | `CD-007` 防漏注入三保险与 Antigravity 五事件卡口·纯净插件配置包 (`hooks.json`) | 已验真 |
| `PRD-007` UL-07 多 Session 跟随常驻角落领航卡与审核焦点驱动三视角 Web 工作台协同 | `FN-006` REQ-09 多 Session 独立归因跟随引擎与可缩放常驻角落领航卡 (corner_hud*.py) | - | `CD-009` 多 Session 跟随可缩放常驻角落领航卡 (corner_hud*.py) 与摘要模块 (capsule_ui.py) (`anchorline/capsule_ui.py`)<br>`CD-005` 双向锚定解释文档套件生成·无状态产物编排与保鲜校验器 (`anchorline/docs_gen.py`) | 已验真 |
| `PRD-001` UL-01 立项三维建线·双格式图档审阅与网页端一键定锁<br>`PRD-003` UL-03 动刀越界实时预警 (PreToolUse/PostInvocation) 与改动三维体检<br>`PRD-004` UL-04 受控基线变更单申请 (PAMD-*) 与网页端一键批准/驳回拍板<br>`PRD-005` UL-05 工作流与内联系统提示词 4 模式提取·防复发反例与双栏 Diff 时光机<br>`PRD-007` UL-07 多 Session 跟随常驻角落领航卡与审核焦点驱动三视角 Web 工作台协同 | `FN-007` REQ-10/11 127.0.0.1 多项目实时 Web 总台与审核焦点驱动三视角蓝图工作台 | `WF-001`, `WF-002` | `CD-010` 127.0.0.1:18920 审核焦点驱动三视角蓝图工作台与同源安全源码/Diff 服务 (`anchorline/web_hub.py`) | 已验真 |
| `PRD-001` UL-01 立项三维建线·双格式图档审阅与网页端一键定锁<br>`PRD-004` UL-04 受控基线变更单申请 (PAMD-*) 与网页端一键批准/驳回拍板<br>`PRD-006` UL-06 三线实测证据门禁与轻量物理锚点失步校准<br>`PRD-007` UL-07 多 Session 跟随常驻角落领航卡与审核焦点驱动三视角 Web 工作台协同 | `FN-008` REQ-12/13 MCP V2 与 CLI V2 全工具集·双端自动化测试与三线视觉封版 | `WF-001`, `WF-002`, `PRM-001`, `PRM-002` | `CD-008` V1 产品与工程完整规格书套件 (docs/01~05) 与 M1/M2 交付契约 (`docs/**`)<br>`CD-011` MCP Server V2·CLI V2 与 M1/M2 全量测试套件 (`anchorline/mcp_server.py`) | 已验真 |

## 2. 待审变更单台账 (`PAMD-*`)

| 变更单 ID | 状态 | 目标节点 | 变更原因 | 使用逻辑影响 | 防复发核对 | 申请人 / 时间 | 用户裁决意见 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `PAMD-001` | ✅ 已批准 | `product_nodes` / `PRD-002` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:11+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-002` | ✅ 已批准 | `product_nodes` / `PRD-003` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-003` | ✅ 已批准 | `product_nodes` / `PRD-005` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-004` | ✅ 已批准 | `product_nodes` / `PRD-006` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-005` | ✅ 已批准 | `product_nodes` / `PRD-007` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-006` | ✅ 已批准 | `function_nodes` / `FN-001` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-007` | ✅ 已批准 | `function_nodes` / `FN-002` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-008` | ✅ 已批准 | `function_nodes` / `FN-004` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-009` | ✅ 已批准 | `function_nodes` / `FN-005` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-010` | ✅ 已批准 | `function_nodes` / `FN-006` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-011` | ✅ 已批准 | `function_nodes` / `FN-007` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-012` | ✅ 已批准 | `function_nodes` / `FN-008` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:12+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-013` | ✅ 已批准 | `workflows` / `WF-001` | V2.0 升级：将 WF-001 从整文件 marker 升级为 python_ast_symbol 精确函数切片并录制权威快照 | 消除同文件无关函数修改误报，同时确保目标函数逻辑篡改 100% 检出 | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:13+00:00 | User confirmed V2.0 plan & mockup |
| `PAMD-014` | ✅ 已批准 | `workflows` / `WF-002` | V2.0 升级：将 WF-002 绑定至 audit_project_changes AST 符号切片并录制最新 V2.0 函数权威快照 | 实现工作流函数级精确 SHA-256 对拍与双栏 Diff | Verified against V2.0 test suites (test_m6_v2_antidrift & test_m7_v2_triage_workbench) | agent / 2026-12-06T19:16:13+00:00 | User confirmed V2.0 plan & mockup |

## 3. 受控基线变更台账 (`AMD-*`)

| 修订单 ID | 版本跃迁 | 变更目标 | 变更原因 | 产品使用逻辑影响说明 | 批准来源 | 时间 |
| --- | --- | --- | --- | --- | --- | --- |
| `AMD-001` | `v1.0` → `v1.1` | `PRD-007` | 用户在侧边栏评审后明确要求补齐节点双行白话展示+点击看详情、画布拖拽平移+滚轮缩放、跨轮次 Session 改动冲击追溯，以及在三维耦合页突出产品设计思路（允许修改·严审入基线）与功能总结文字 | 增强侧边栏交互画布、多轮 Session 差异追溯与三维耦合页产品设计思路呈现，保留本地 127.0.0.1 Web 大屏一键唤醒能力，待用户实测拍板后升为 verified | user-chat-explicit | 2026-12-02T06:24:37+00:00 |
| `AMD-002` | `v1.1` → `v1.1` | `PRD-004` | 诚实双刻度校准：PAMD 网页审批端到端代码与功能自动化测试已通过，产品轨保留 implemented 待用户真实点击审批验收后再标 verified | 无产品交互逻辑改动，仅按诚实双刻度原则校准验证状态 | user-chat-explicit | 2026-12-02T06:24:37+00:00 |
| `AMD-003` | `v1.1` → `v1.2` | `BND-001` | 用户确认将盯盘形态切换为桌面常驻角落胶囊状态栏 (Corner HUD)，需允许 corner_hud.py 延迟加载本机 PySide6 并保留标准库兜底 | 保持核心包与 Web 总台零强依赖不变，仅扩展桌面角落 HUD 的可选图形后端边界。 | user-explicit | 2026-12-02T12:39:41+00:00 |
| `AMD-004` | `v1.2` → `v1.3` | `PRD-007` | 用户审阅确认常驻角落胶囊状态栏产品示意图，替代独占整页的右侧辅助栏默认入口 | 将日常盯盘主入口由宿主内部整列侧边栏升级为跨 Agent 常驻桌面右下角胶囊 HUD + 上浮微卡片，释放右侧代码 Diff / 文档栏并保留本地全景 Web 大屏协同。 | user-explicit | 2026-12-02T12:39:43+00:00 |
| `AMD-005` | `v1.3` → `v1.4` | `FN-006` | 配合 PRD-007 升级落地 corner_hud.py 桌面角落常驻胶囊与防自隐/防闪黑框机制 | FN-006 同时承接桌面角落胶囊 HUD 守护渲染与窄屏摘要数据包组装，向 PRD-007 提供常驻角落状态栏能力。 | user-explicit | 2026-12-02T12:39:52+00:00 |
| `AMD-006` | `v1.4` → `v1.5` | `PRM-001` | 经同构双盲灰测验证（S1~S6 全场景零质量损失，额外补齐已有简报免重调 baseline_status 去重与禁直接 read_file 读取 WORKBENCH.html 防爆仓边界），将常驻规则由 1180 tokens 精简至 614 tokens (-48.0%) | 保持全部五条铁律、ARC-PRM1 自足操作条款与必留锚点 100% 不变，降低常驻底噪与重复查状态开销 | user-graybox-verified | 2026-12-03T07:03:49+00:00 |
| `AMD-007` | `v1.5` → `v1.6` | `FN-007` | 用户明确指定版本 3（六标签蓝图交互工作台）作为唯一目标基准，淘汰版本 2 五视图 Web 壳并统一两份 Skill 设计与离线/在线工作台体验 | 在线 Web Hub (127.0.0.1:18920) 与离线 .anchorline/WORKBENCH.html 彻底统一为同一套版本 3 六标签蓝图交互工作台，完整保留多项目切换、SSE 热刷新、CSRF 受控写回（定锁/焦点/PAMD 审批/人工批注）与防污染守卫，不破坏 PRD-007 Corner HUD 与既有 HTTP API 契约 | user-explicit | 2026-12-03T07:59:34+00:00 |
| `AMD-008` | `v1.6` → `v1.7` | `PRD-007` | 用户确认升级为多 Session 独立变动展示常驻领航卡、跟随 AGY 会话切换并增加放大胶囊按钮 | 将单行小胶囊升级为支持 S/M/L 三档、100%~175% 一键放大缩小与多 Session 独立变动归因跟随的常驻角落领航卡。 | user-explicit | 2026-12-03T08:18:10+00:00 |
| `AMD-009` | `v1.7` → `v1.8` | `FN-006` | 配合 PRD-007 落地单项目多 Session 独立变动归因、AGY 会话跟随与胶囊放大缩小能力 | 扩展 FN-006 支持会话级焦点/文件/传导/护栏隔离计算及 S/M/L 多档缩放领航卡渲染。 | user-explicit | 2026-12-03T08:18:11+00:00 |
| `AMD-010` | `v1.8` → `v1.9` | `WF-002` | 按用户拍板的 V2.0 方案升级审计流契约：支持包内相对导入解析、分会话焦点隔离、Stop 跨焦点阻断与 EVD 源码哈希保鲜 | 增强八关门禁精确度与双宿主防漂移能力，保持既有 CLI/MCP 调用契约向后兼容 | user-explicit | 2026-12-06T17:01:49+00:00 |
| `AMD-011` | `v1.9` → `v1.10` | `PRD-002` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-012` | `v1.10` → `v1.11` | `PRD-003` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-013` | `v1.11` → `v1.12` | `PRD-005` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-014` | `v1.12` → `v1.13` | `PRD-006` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-015` | `v1.13` → `v1.14` | `PRD-007` | V2.0 升级：补齐刀刃不变量 (invariants) 与可执行单测锚点 (test_anchors)，确立审核焦点驱动工作台契约 | 提升防漂移机检精度与人工审核聚焦效率，原有 CLI/MCP 公共入口完全兼容 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-016` | `v1.14` → `v1.15` | `FN-001` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-017` | `v1.15` → `v1.16` | `FN-002` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-018` | `v1.16` → `v1.17` | `FN-004` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-019` | `v1.17` → `v1.18` | `FN-005` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-020` | `v1.18` → `v1.19` | `FN-006` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-021` | `v1.19` → `v1.20` | `FN-007` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-022` | `v1.20` → `v1.21` | `FN-008` | V2.0 升级：为功能契约补齐刀刃不变量与自动化单测保鲜锚点 | 把功能目录摘要升级为可机检的硬契约断言 | user-explicit | 2026-12-06T19:16:12+00:00 |
| `AMD-023` | `v1.21` → `v1.22` | `WF-001` | V2.0 升级：将 WF-001 从整文件 marker 升级为 python_ast_symbol 精确函数切片并录制权威快照 | 消除同文件无关函数修改误报，同时确保目标函数逻辑篡改 100% 检出 | user-explicit | 2026-12-06T19:16:13+00:00 |
| `AMD-024` | `v1.22` → `v1.23` | `WF-002` | V2.0 升级：将 WF-002 绑定至 audit_project_changes AST 符号切片并录制最新 V2.0 函数权威快照 | 实现工作流函数级精确 SHA-256 对拍与双栏 Diff | user-explicit | 2026-12-06T19:16:13+00:00 |

## 4. 三线验证证据台账 (`EVD-*`)

| 证据 ID | 验证轨道 | 覆盖节点 | 执行命令 / 验证方法 | 结果摘要 | 结论 |
| --- | --- | --- | --- | --- | --- |
| `EVD-021` | `product` | `PRD-001, PRD-002, PRD-003, PRD-005, PRD-006, PRD-007` | `render_modmap.py (6 PNGs) + live browser 127.0.0.1:18920/?project=proj_04b35007&view=last_turn` | 6 张三主题/150% 缩放 HUD 实机 PNG 像素验收通过，127.0.0.1:18920 浏览器实测 0 控制台报错、19 节点高亮与 7 未改节点置灰、0 未命名胶囊 | **PASS** |
| `EVD-022` | `code` | `CD-007, CD-008, CD-011` | `pytest tests/test_m6_v2_antidrift.py -k test_tc04 && pytest tests/test_m9_last_turn_module_viz.py -q` | 修复 PostInvocation AGY 兼容并补齐 CD-008 双文档与 M9 单测证据 | **PASS** |
| `EVD-023` | `product` | `PRD-002, PRD-003, PRD-006` | `pytest tests/test_m6_v2_antidrift.py tests/test_m9_last_turn_module_viz.py -q` | 确认 PRD-002/003/006 与钩子防漏及三线证据全绿 | **PASS** |
| `EVD-024` | `function` | `FN-005, FN-008` | `pytest tests/test_m6_v2_antidrift.py tests/test_m9_last_turn_module_viz.py -q` | 复核钩子防漏与测试矩阵全绿 | **PASS** |
| `EVD-025` | `product` | `PRD-001, PRD-007` | `pytest tests/test_m4_multisession_hud.py tests/test_m7_v2_triage_workbench.py tests/test_m9_last_turn_module_viz.py -q` | 确认领航卡与大屏协同全绿 | **PASS** |
| `EVD-026` | `code` | `CD-009` | `pytest tests/test_m9_last_turn_module_viz.py -q` | 优化短名提炼逻辑（杜绝左截断）与 HUD 自重启指令，补齐本项目 26 节点清晰 short_label | **PASS** |
| `EVD-027` | `function` | `FN-006` | `pytest tests/test_m9_last_turn_module_viz.py -q` | 验证跨项目模块短名清晰可读与 M9 单测全绿 | **PASS** |
| `EVD-028` | `product` | `PRD-007` | `audit_labels.py + test_m9_last_turn_module_viz.py` | 确认领航卡与大屏模块短名易懂无晦涩术语 | **PASS** |
| `EVD-029` | `code` | `CD-009` | `pytest tests/test_m9_last_turn_module_viz.py -q` | 修复新启动 HUD 误读残留 quit/restart 指令立即自退 bug，并保持 corner_hud_qt.py <=385 行 | **PASS** |
| `EVD-030` | `function` | `FN-006` | `pytest tests/test_m9_last_turn_module_viz.py -q` | 验证 HUD 启动抗残留指令与 M9 全绿 | **PASS** |
| `EVD-031` | `product` | `PRD-007` | `pytest tests/test_m9_last_turn_module_viz.py -q` | 确认领航卡重启稳定可见无秒退 | **PASS** |
| `EVD-032` | `code` | `CD-007, CD-008, CD-010, CD-011` | `pytest tests/test_v11_hub_unification.py tests/test_m6_v2_antidrift.py tests/test_m7_v2_triage_workbench.py tests/test_m5_zcode_hooks.py -q --tb=short` | V2.0 三视角基线工作台定版与双 Skill 便携包单测全绿（test_tc09/test_tc11、防漂移 M6、审核台 M7、ZCode Hook M5 全部通过，零五视图/六标签残留） | **PASS** |
| `EVD-033` | `function` | `FN-001, FN-005, FN-007, FN-008` | `python scripts/anchorline_cli.py --root . ref --json && python scripts/anchorline_cli.py --root . install-plugin --target default && python ~/.agents/skills/anchorline-architect/runtime/scripts/anchorline_cli.py --root . zcode-doctor` | WF-001/002 与 PRM-001/002 零漂移 (drift_count=0)；双 Skill 便携包与 AGY 插件同步安装落盘成功，便携 runtime CLI 与 ZCode 四事件钩子体检正常 | **PASS** |
| `EVD-034` | `product` | `PRD-001, PRD-002, PRD-003, PRD-005, PRD-006, PRD-007` | `open_web_canvas(127.0.0.1:18920/?project=proj_04b35007) HTTP 200 实测 + WORKBENCH.html 同源校验` | 在线 127.0.0.1:18920 三视角基线工作台（1.本轮重点审核台 / 2.双聚光灯架构全景画布 / 3.五子页基线底账 + 右侧同源源码抽屉）HTTP 200 实测 THREE_VIEW_OK=True，与离线 WORKBENCH.html 及双 Skill 定版规范 100% 同源一致 | **PASS** |
| `EVD-035` | `code` | `CD-007, CD-011` | `pytest tests/test_m1_core.py -k test_tc01 -q --tb=short` | 公开仓 .gitignore 隐私隔离、pyproject.toml v1.2.0 对齐与纯净克隆环境 TC01 结构测试通过 | **PASS** |
| `EVD-036` | `function` | `FN-005, FN-008` | `python scripts/anchorline_cli.py --root . install-plugin --target default && python scripts/anchorline_cli.py --root . ref --json` | 插件与双 Skill 便携包同步验证通过，锁定契约 WF/PRM 零漂移 | **PASS** |
| `EVD-037` | `product` | `PRD-001, PRD-002, PRD-003, PRD-006, PRD-007` | `open_web_canvas(127.0.0.1:18920/?project=proj_04b35007) + WORKBENCH.html 同源新鲜度校验` | 公开仓交付前在线/离线三视角基线工作台同源保鲜与 8 关门禁实测通过 | **PASS** |
| `EVD-038` | `code` | `CD-007` | `pytest tests/test_m1_core.py -k test_tc01 -q --tb=short` | .gitignore 补屏蔽 .anchorline/runtime_warnings.json 本地运行队列，TC01 结构校验通过 | **PASS** |
| `EVD-039` | `function` | `FN-005` | `python scripts/anchorline_cli.py --root . ref --json` | 生命周期卡口与锁定规则零漂移核验通过 | **PASS** |
| `EVD-040` | `product` | `PRD-002, PRD-003` | `python scripts/anchorline_cli.py --root . check --strict` | 会话注入、越界预警与公开仓纯净文件树 8/8 PASS 门禁通过 | **PASS** |

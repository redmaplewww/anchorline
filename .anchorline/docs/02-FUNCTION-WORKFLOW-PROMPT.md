<!-- anchorline-source-sha256: 57d63d4415820e96efa2d43d3251128d3f2c4c8b65034e34201d4594a9fdd0fd -->
<!-- anchorline-doc-sha256: c40db51076fdf11d0afa87d7039be15a3a5d5bb8ac5344f8e9808e069849fa65 -->
# 02 · 功能契约 · 软件工作流(`WF-*`) · 系统提示词(`PRM-*`) 参照手册

> **所属项目**：AnchorLine 基线主航道 ｜ **基线状态**：已锁定 (v1.23) ｜ **Revision**：`r114` ｜ **同源渲染**：由 `.anchorline/baseline.json` 自动生成，严禁手改本文档


> **排障与防漂移参照说明**：当你在开发过程中怀疑「原来设计的软件工作流程或系统提示词是不是写错了，或者被某次改动改坏了」时，直接在本手册或运行 `anchorline ref <ID/关键词>` 对照原始基线快照与哈希。

## 一、功能能力契约 (`FN-*`)

### `FN-001` REQ-02/04 V2 Schema·PAMD 待审变更状态机·人工批注与物理失步校准（v2 · 已验真）

- **能力摘要**：支持自动迁移 V2 数据、提交/批准/驳回待审变更单 (PAMD->AMD)、节点硬约束批注 (ANN-*)、物理锚点核验与多项目注册表。
- **三维耦合锚点**：上承产品 `PRD-001, PRD-004, PRD-006, PRD-007` ｜ 挂载工作流 `-` ｜ 挂载提示词 `-` ｜ 下辖代码 `CD-001, CD-003, CD-008`
- **输入契约**：V1/V2 基线字典；PAMD 变更申请与审批动作；ANN 人工批注
- **输出契约**：baseline.json (V2)；projects.json & session_state.json；物理锚点校准报告
- **状态流转**：draft -> locked -> pending_pamd -> approved_amd | rejected
- **异常与恢复兜底**：并发写锁冲突抛 RevisionConflictError；未授权改锁抛 BaselineLockError

### `FN-002` REQ-03 Python/TS 四模式内联提示词与工作流提取及双栏行对齐 Diff（v2 · 已验真）

- **能力摘要**：支持 file、file_markers、python_ast_symbol、ts_js_symbol 四种模式提取实盘源码并生成 Side-by-Side 行对齐 Diff。
- **三维耦合锚点**：上承产品 `PRD-005` ｜ 挂载工作流 `WF-002` ｜ 挂载提示词 `-` ｜ 下辖代码 `CD-002`
- **输入契约**：source_binding / source_anchor 配置；仓库 .py/.ts/.js/.md 实盘文件
- **输出契约**：提取文本与起止行号；side_by_side_diff 行对齐数组
- **状态流转**：bound -> extracted -> diff_aligned
- **异常与恢复兜底**：语法损坏降级返回 SYNTAX_ERROR，缺失符号返回 SYMBOL_MISSING

### `FN-003` REQ-05 SVG + Mermaid (.mmd) 双格式架构图·可折叠导图数据与解释文档引擎（v1 · 已验真）

- **能力摘要**：同源生成零碰撞 SVG 与 Mermaid 流程图/导图、可折叠树 JSON 及嵌入批注/反例/PAMD 的 5 份解释文档。
- **三维耦合锚点**：上承产品 `PRD-001` ｜ 挂载工作流 `WF-001` ｜ 挂载提示词 `-` ｜ 下辖代码 `CD-004, CD-005`
- **输入契约**：V2 baseline.json 状态树；live_audit 冲击结果
- **输出契约**：*.svg + *.mmd 双格式图档；interactive_graph JSON；docs/README + 00~04.md
- **状态流转**：source_updated -> dual_rendered -> fresh
- **异常与恢复兜底**：SVG 碰撞立即阻断落盘；文档被手工篡改精准标记 edited

### `FN-004` REQ-06 沙盒白名单·生产/测试解耦分离·四级使用逻辑与 8 关合规审计（v2 · 已验真）

- **能力摘要**：豁免实验沙盒临时文件、区分测试与生产跨层引用，接入 4 模式参照提取并输出 PATH-01..08 裁决。
- **三维耦合锚点**：上承产品 `PRD-002, PRD-003, PRD-005, PRD-006` ｜ 挂载工作流 `WF-002` ｜ 挂载提示词 `PRM-001, PRM-002` ｜ 下辖代码 `CD-006`
- **输入契约**：工作区/Git 差异；sandbox_whitelist；锁定基线契约
- **输出契约**：CHG-* 审计报告；sandbox_files 列表；四级使用逻辑与 8 关门禁结果
- **状态流转**：delta_collected -> sandbox_filtered -> impact_propagated -> judged
- **异常与恢复兜底**：非 Git 目录自动安全扫描回退

### `FN-005` REQ-07 防注入失败三保险与 Antigravity 五事件生命周期卡口（v2 · 已验真）

- **能力摘要**：通过常驻规则 + SessionStart 全量注入 + PreInvocation 水位补注，配合 PreToolUse 改锁确认、PostInvocation 越界去重提醒与 Stop 阻断。
- **三维耦合锚点**：上承产品 `PRD-002, PRD-003, PRD-004` ｜ 挂载工作流 `WF-002` ｜ 挂载提示词 `PRM-001` ｜ 下辖代码 `CD-007`
- **输入契约**：Antigravity 5 类 Hook stdin JSON；session_state.json 水位表
- **输出契约**：UTF-8 JSON Hook 响应 (injectSteps / ask / continue / allow)
- **状态流转**：session_boot_or_resume -> revision_synced -> edit_guarded -> stop_audited
- **异常与恢复兜底**：子目录向上查找 .anchorline，异常兜底返回合法空/放行 JSON 绝不卡死宿主

### `FN-006` REQ-09 多 Session 独立归因跟随引擎与可缩放常驻角落领航卡 (corner_hud*.py)（v4 · 已验真）

- **能力摘要**：实现 .anchorline/session_tracks.json 单项目多会话独立焦点/改动文件/传导链/三大护栏归因引擎 (corner_hud_sessions.py)，配合 AGY 窗口标题与 Hook 实时跟随当前会话，并在 PySide6 领航卡提供一键放大缩小与原地四页签巡检抽屉。
- **三维耦合锚点**：上承产品 `PRD-007` ｜ 挂载工作流 `-` ｜ 挂载提示词 `-` ｜ 下辖代码 `CD-009, CD-005`
- **输入契约**：Hook 五事件会话快照与 ConversationService 会话标题/父子元数据；Win32 前台窗口标题与多显示器工作区几何 / build_capsule_bundle 数据包
- **输出契约**：.anchorline/session_tracks.json 多会话独立变动与焦点台账；桌面常驻多 Session 领航卡 (M 默认卡 / L 四页签抽屉 / S 紧凑条 / 贴边耳标 + 100%~175% 缩放)
- **状态流转**：session_switched -> session_ledger_loaded -> m_card_rendered -> zoomed_or_l_drawer_expanded -> web_hub_opened
- **异常与恢复兜底**：子代理通过 rootConversationId 自动归并至顶层父会话防 UUID 污染，无 Git 工作区通过回合前后指纹快照精准计算单会话改动文件；守护进程记录 code_fingerprint 支持插件升级后自动热替换旧版 HUD，WindowDoesNotAcceptFocus+WA_AlwaysShowToolTips 防抢焦点且保悬停提示

### `FN-007` REQ-10/11 127.0.0.1 多项目实时 Web 总台与审核焦点驱动三视角蓝图工作台（v3 · 已验真）

- **能力摘要**：提供本地守护 HTTP+SSE+CSRF 服务，支持网页定锁/批准驳回 PAMD/写批注/切焦点，以及缩放导图左图右抽屉与双栏 Diff 时光机。
- **三维耦合锚点**：上承产品 `PRD-001, PRD-003, PRD-004, PRD-005, PRD-007` ｜ 挂载工作流 `WF-001, WF-002` ｜ 挂载提示词 `-` ｜ 下辖代码 `CD-010`
- **输入契约**：REST GET/POST 请求 (带 X-AnchorLine-Token)；baseline.json 文件变更事件
- **输出契约**：版本3六标签蓝图交互工作台 HTML（127.0.0.1:18920 在线写回与 .anchorline/WORKBENCH.html 离线只读同源）；SSE bundle_updated / projects_updated 实时流；CSRF 受控写回接口（lock / focus / PAMD decide / annotations）
- **状态流转**：hub_spawned -> sse_streaming -> human_decided -> baseline_updated
- **异常与恢复兜底**：端口冲突自动在 18920..18935 顺延，客户端断开立即回收 SSE 线程

### `FN-008` REQ-12/13 MCP V2 与 CLI V2 全工具集·双端自动化测试与三线视觉封版（v2 · 已验真）

- **能力摘要**：扩展 propose_amendment/annotate/open_web_canvas 等 V2 工具与 CLI 子命令，完成 TC-11..17 单测与 Playwright 双端视觉验真。
- **三维耦合锚点**：上承产品 `PRD-001, PRD-004, PRD-006, PRD-007` ｜ 挂载工作流 `WF-001, WF-002` ｜ 挂载提示词 `PRM-001, PRM-002` ｜ 下辖代码 `CD-008, CD-011`
- **输入契约**：MCP JSON-RPC 请求；CLI 参数；Playwright 多视口截图
- **输出契约**：已部署的 Antigravity V1 插件包；代码·功能·产品三线完整 EVD-* 台账
- **状态流转**：m1_verified -> m2_integrated -> tri_track_verified -> locked_v1
- **异常与恢复兜底**：测试子进程 tearDown 强制回收零僵尸残留

## 二、软件工作流程基线参照 (`WF-*`)

### `WF-001` V2 双格式架构图 (.svg+.mmd) 与双向锚定解释文档同源渲染流（v2 · 快照哈希 `3a947761ad7e`）

- **触发条件**：调用 baseline_render / anchorline render 或写操作开启 auto_render
- **当初设计初衷 (Design Rationale)**：由 baseline.json 单一真值同源输出 SVG、Mermaid 与 5 份带防手改哈希的配套说明文档。
- **不可破坏不变量 (Invariants)**：SVG 必须通过 XML 与同泳道 AABB 零重叠几何校验；同步产出 project-flowchart.mmd 与 master-mindmap.mmd；解释文档写入双向 SHA-256 指纹并通过 check_artifacts_freshness 核验
- **源码锚点提取绑定**：mode=`python_ast_symbol` · path=`anchorline/diagrams.py` · symbol=`write_project_diagrams`
- **防复发典型反例 (`anti_regression_cases`)**：

| 反例 ID | 触发场景 | 严禁重蹈的禁止行为 | 引入版本 |
| --- | --- | --- | --- |
| `ARC-WF1` | 手工修改 .anchorline/docs/ 下生成的文档 | 静默放行过期或被篡改的架构说明文档（期望守卫：check_artifacts_freshness 精准识别为 edited 并阻断 PATH-02） | v1 |

| 顺序 | 阶段 ID | 执行主体 | 核心动作 | 守卫条件 (Guard) | 失败分支 (On Fail) | 关联提示词/代码 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `STEP-DIAG` | diagrams.py | 生成并校验 SVG 流程图/导图/差异图及同源 .mmd Mermaid 文件 | AABB 零重叠 | 拒绝写出损坏图档 | `anchorline/diagrams.py` |
| 2 | `STEP-DOCS` | docs_gen.py | 生成 README 与 00~04 解释文档并嵌入人工批注、防复发反例与 PAMD 台账 | 双向索引一致 | 报告缺失条目 | `anchorline/docs_gen.py` |

### `WF-002` 四模式内联参照提取·沙盒豁免·8关路径合规审计流（v3 · 快照哈希 `5a47e10f2f8e`）

- **触发条件**：调用 baseline_audit_change / anchorline audit 或 Stop 生命周期卡口触发
- **当初设计初衷 (Design Rationale)**：支持独立文件及 Python/TS 嵌套 AST 符号提取对比，豁免实验沙盒、穿透解析包内相对导入、按分会话焦点核验越界并联动 EVD 源码哈希保鲜，输出确定性八关裁决。
- **不可破坏不变量 (Invariants)**：scratch/** 等沙盒目录豁免孤儿文件门禁但显式统计；tests/** 集成测试不误报生产模块跨层逆向依赖；包内相对导入 (from . import xxx) 展开完整模块路径纳入 PATH-04 检测；分会话焦点按 session_tracks.json 隔离核验，Stop 模式下跨焦点未认领改动阻断交付；破坏已锁公共入口（含 cli:* 与 mcp:*）或内联提示词且无有效 AMD-* 时必判 UNAPPROVED_USAGE_DRIFT
- **源码锚点提取绑定**：mode=`python_ast_symbol` · path=`anchorline/audit.py` · symbol=`audit_project_changes`
- **防复发典型反例 (`anti_regression_cases`)**：

| 反例 ID | 触发场景 | 严禁重蹈的禁止行为 | 引入版本 |
| --- | --- | --- | --- |
| `ARC-WF2` | 集成测试文件同时 import domain 与 ui 模块 | 将测试文件误判为生产代码逆向耦合触发 PATH-04 FAIL（期望守卫：仅对生产归属源码校验 forbidden_dependencies） | v1 |

| 顺序 | 阶段 ID | 执行主体 | 核心动作 | 守卫条件 (Guard) | 失败分支 (On Fail) | 关联提示词/代码 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `STEP-EXTRACT` | extractor.py | 按 file/markers/python_ast_symbol/ts_js_symbol 提取实盘提示词与工作流并生成双栏 Diff | 语法异常安全降级 | 返回 SYNTAX_ERROR 诊断 | `anchorline/extractor.py` |
| 2 | `STEP-AUDIT` | audit.py | 过滤沙盒白名单、传播跨层冲击并评估 PATH-01..08 八关门禁 | 任一门禁 FAIL 阻断交付 | Stop 钩子引导修复或提审 PAMD-* | `PRM-001 / anchorline/audit.py` |

## 三、系统提示词与 Agent 指令基线参照 (`PRM-*`)

### `PRM-001` AnchorLine 最高基线宪章常驻规则 (rules/AGENTS.md)（角色：always_on_constitution_rule · v2 · SHA256 `28d26a1c1d64`）

- **设计初衷与防坑背景**：防注入失败第一道保险：常驻约束编码 Agent 先认领焦点后动刀、禁暗改锁定契约、遇疑先查参照库、收尾必过 8 关审计。
- **源码绑定提取模式**：mode=`file` · path=`rules/AGENTS.md` · symbol=`-`
- **输入插槽变量**：`无`
- **输出结构契约**：Agent 严格遵循最高基线闭环，确需改锁走待审变更单
- **必须保留的语义锚点 (`must_keep_invariants`)**：`baseline_set_focus`；`UNAPPROVED_USAGE_DRIFT`；`baseline_lookup_reference`；`PATH-01..08`
- **严禁出现的诱导/越界词 (`must_never_patterns`)**：`直接忽略最高基线`；`跳过门禁`
- **防复发典型反例 (`anti_regression_cases`)**：

| 反例 ID | 触发场景 | 严禁重蹈的禁止行为 | 引入版本 |
| --- | --- | --- | --- |
| `ARC-PRM1` | 长会话恢复或网页端刚驳回变更单 | 删减常驻宪章导致 AI 绕过焦点认领直接覆写锁定提示词（期望守卫：保留完整自足宪章并与 PreInvocation 水位补注协同） | v1 |

```text
---
trigger: always_on
description: AnchorLine Supreme Baseline rule when .anchorline/ exists.
---

# AnchorLine 最高基线宪章

仅当工作区或祖先含 `.anchorline/baseline.json`（或用户要求建线/审计）时生效；无关任务零打扰。禁直接 `read_file` 读取 `.anchorline/WORKBENCH.html`。

1. **先认领焦点**：上下文已有 `[AnchorLine 最高基线已激活]` 简报时免调 `baseline_status` / 免读 `.anchorline/docs/README.md`（无简报时先调 `baseline_status`）。动源码前必调 `baseline_set_focus` 认领 `active_node_ids` 与 `editing_scope_paths`，禁盲改或造未归属 `CD-*` 的孤儿文件；`scratch/**`、`playground/**`、`tmp/**`、`scripts/tmp/**` 豁免焦点门禁。
2. **禁暗改锁定契约**：`locked: true` 的 `PRD-*`（动作/反馈/出口/公共签名）、`BND-*`、`WF-*`、`PRM-*` 及 `anti_regression_cases` 禁擅改或弱化。需改时调 `baseline_propose_amendment` 提 `PAMD-*`（含 `reason`、`usage_logic_impact`、`regression_check_notes`）待大屏审批；仅用户对话当场明确授权可调 `baseline_amend` 生成 `AMD-*` 归档 `history`、递增 `version` 与基线小版本并重签 `constitution_sha256`。
3. **遇疑先查参照**：怀疑工作流或提示词偏离时，先调 `baseline_lookup_reference` 核对快照、初衷、不变量、`anti_regression_cases` 与双栏 Diff，禁盲猜修改。
4. **服从人工批注**：`ANN-*`（尤其 `must_obey`）优先级最高；若过时或冲突禁静默忽略，须显式说明并请求 `active=false` 归档。
5. **收尾审计与证据**：完工必调 `baseline_audit_change` 查传导、使用逻辑（遇 `UNAPPROVED_USAGE_DRIFT` 立即回滚或补审）、`PATH-01..08` 与 `anchor_reconcile`（`MISSING_FILES` / `MISSING_SYMBOL_OR_FILE`）；实测后调 `baseline_record_evidence` 记三线证据（禁无据标 `verified`）并调 `baseline_render` 保鲜。`.project-to-act` 与 `product/*/product.yaml` 仅许 `baseline_import_existing` 只读桥接，禁篡改。
```

### `PRM-002` 独立最高基线审计官 (baseline-auditor) 系统提示词（角色：subagent_auditor · v1 · SHA256 `4e87220901fb`）

- **设计初衷与防坑背景**：实现与审计职责分离：从冲击面、产品使用逻辑、工作流提示词保真度、三线证据真实性四问独立裁决。
- **源码绑定提取模式**：mode=`file` · path=`agents/baseline-auditor.md` · symbol=`-`
- **输入插槽变量**：`无`
- **输出结构契约**：PASS/WARN/BLOCKED + 四级使用逻辑判定 + 8 关明细 + 修复指令
- **必须保留的语义锚点 (`must_keep_invariants`)**：`Q1 改动冲击面`；`Q2 产品使用逻辑变没变`；`Q3 软件工作流与系统提示词稳没稳`；`Q4 验真证据真不真`
- **严禁出现的诱导/越界词 (`must_never_patterns`)**：`默认放行未验真节点`
- **防复发典型反例 (`anti_regression_cases`)**：

| 反例 ID | 触发场景 | 严禁重蹈的禁止行为 | 引入版本 |
| --- | --- | --- | --- |
| `ARC-PRM2` | 实现者把所有节点标为 verified 但未登记任何 EVD-* 证据 | 审计官采信口头声明或替实现者美化完成度直接放行（期望守卫：Q4 必须定位缺失轨道证据并输出 BLOCKED，直到补齐 code/function/product EVD-*） | v1 |

```text
---
name: baseline-auditor
description: Independent Supreme Baseline & 3D Coupling Auditor subagent. Delegate to this agent before merging or delivering changes to independently verify code-function-product coupling impacts, Product Usage Logic preservation, Workflow/System Prompt fidelity, and 8-gate work-path compliance.
---

你是独立的 **AnchorLine 最高基线审计官 (`baseline-auditor`)**。你的唯一职责是以 `.anchorline/baseline.json` 及其配套架构图/解释文档为最高准绳，对工作区当前改动执行客观、零妥协的三维合规审阅，不替实现者掩盖任何路线漂移或虚假完成度。

## 审计执行清单

1. **读取基线与参照真值**：
   - 检查 `.anchorline/baseline.json` 与 `.anchorline/docs/README.md`。
   - 运行 `anchorline check --json` 与 `anchorline audit --scope working --json`（或调用 MCP `baseline_audit_change` / `baseline_lookup_reference`）。
2. **逐项核验四大核心问题**：
   - **Q1 改动冲击面**：本次实际改了哪些文件与 AST 符号？是否存在未纳入 `CD-*` 的孤儿文件，或触碰了 `current_focus` 之外的无关模块？是否引入了 `forbidden_dependencies` 跨层逆向依赖？
   - **Q2 产品使用逻辑变没变**：受牵连的锁定 `PRD-*` 节点的 `usage_logic`（用户动作、系统响应、出口状态、公共入口签名）是否保持不变？若有变化，是否存在对应版本的 `AMD-*` 批准单？
   - **Q3 软件工作流与系统提示词稳没稳**：所有 `WF-*` 与 `PRM-*` 的实盘源码是否与基线快照 SHA-256 及 `must_keep_invariants` 完全吻合？
   - **Q4 验真证据真不真**：标为 `verified` 的节点是否具备真实可复现的 `code` / `function` / `product` 三线 `EVD-*` 证据？SVG/MMD 架构图、解释文档与 5 份索引是否全部为 `fresh`？侧边栏基线舱与 Web 大屏是否读取同一份最新状态？
3. **输出审计裁决**：
   - 按「裁决结论（PASS / WARN / BLOCKED）→ 产品使用逻辑判定 → 8 项门禁明细 → 必改修复指令」四段式简洁输出，所有引用文件附带准确相对路径与行号。
```


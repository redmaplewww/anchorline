<!-- anchorline-source-sha256: 57d63d4415820e96efa2d43d3251128d3f2c4c8b65034e34201d4594a9fdd0fd -->
<!-- anchorline-doc-sha256: 285ecf784a8da0c1712d06046d3f686d56344dfeab299545ed5c372e44e54d85 -->
# 01 · 产品维度规范与使用逻辑图解说明 (`PRD-*`)

> **所属项目**：AnchorLine 基线主航道 ｜ **基线状态**：已锁定 (v1.23) ｜ **Revision**：`r114` ｜ **同源渲染**：由 `.anchorline/baseline.json` 自动生成，严禁手改本文档


本文档对应架构流程图 [`../diagrams/project-flowchart.svg`](../diagrams/project-flowchart.svg) 顶层 **L1 产品维度泳道**。任何代码或功能修改若在未获 `AMD-*` 批准的情况下改变了下述已锁定节点的 `usage_logic`（用户操作序列、系统反馈契约或公共入口），均将被审计器判定为 **`UNAPPROVED_USAGE_DRIFT`**。

## `PRD-001` UL-01 立项三维建线·双格式图档审阅与网页端一键定锁（v1 · 已验真 · 🔒 已锁定基线）

- **目标角色与场景**：项目负责人 / 架构师 — 从需求或既有账本建立三维基线，左图右文档对照审阅后在网页端添加批注并一键定锁。
- **交互入口面**：MCP baseline_init + 本地 Web 大屏『全景画布 & 左图右文抽屉』
- **受保护公共入口标识**：`cli:init`, `cli:lock`, `cli:render`
- **明确非目标**：一期不做无文档存量老代码自动逆向 scan

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | 发起立项建线或导入既有账本 | 生成 V2 baseline.json 与 .svg/.mmd/.md 资产并注册至总台 | 草稿基线就绪 |
| Step 2 | 在本地 Web 大屏缩放导图/流程图并点击节点 | 右侧抽屉同步展开对应解释章节与批注栏 | 图文对照审阅完成 |
| Step 3 | 补充节点批注并点击顶栏『定锁最高基线』 | 封存契约生成 constitution_sha256 并通过 SSE 同步双端 | LOCKED v1.0 生效 |

### 验收标准 (Acceptance Criteria)

- [x] 支持 .svg 与 .mmd 双格式落盘
- [x] 左图点击节点与右侧文档抽屉双向联动并支持网页定锁

## `PRD-002` UL-02 日常会话防失忆三保险注入·焦点认领与实验沙盒白名单（v2 · 已验真 · 🔒 已锁定基线）

- **目标角色与场景**：协作开发 Agent / 开发者 — 新开、恢复历史会话或网页中途拍板后 100% 自动同步基线与硬约束批注，试错脚本豁免孤儿阻断。
- **交互入口面**：SessionStart + PreInvocation 水位钩子 + baseline_set_focus
- **受保护公共入口标识**：`cli:status`, `cli:focus`
- **明确非目标**：不做低字符暴力截断破坏提示完整性

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | 新开或恢复旧会话发送开发指令 | SessionStart / PreInvocation 按 revision 水位自动注入完整基线、must_obey 批注与变更单动态 | AI 零失忆对齐 |
| Step 2 | 动代码前调用 baseline_set_focus 认领节点 | 自动推导允许编辑路径范围并高亮聚焦节点 | 边界收敛就绪 |
| Step 3 | 在 scratch/ 或 playground/ 编写临时脚本 | 命中 sandbox_whitelist 豁免 PATH-03 孤儿文件阻断 | 自由试错不污染主线 |

### 验收标准 (Acceptance Criteria)

- [x] 恢复旧会话与网页端 revision 递增后 PreInvocation 100% 补注成功
- [x] scratch/** 临时文件零孤儿误报

## `PRD-003` UL-03 动刀越界实时预警 (PreToolUse/PostInvocation) 与改动三维体检（v2 · 已验真 · 🔒 已锁定基线）

- **目标角色与场景**：编码 Agent / 审阅者 — 触碰锁定提示词当刻弹窗确认、越出焦点去重提醒，收尾通过 Diff 染色画布与 8 关流水线审阅冲击面。
- **交互入口面**：PreToolUse / PostInvocation / Stop 卡口 + Web 大屏『改动体检台』
- **受保护公共入口标识**：`cli:audit`, `cli:check`
- **明确非目标**：不强行劫持用户本地 git commit 命令

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | AI 编辑锁定提示词源码或焦点外业务文件 | PreToolUse 返回 ask 确认或 PostInvocation 去重注入越界提醒 | 越界动刀实时受控 |
| Step 2 | 触发 baseline_audit_change 或打开改动体检台 | 架构图切换 Diff 叠加染色态，输出四级使用逻辑裁决与 8 关闯关结果 | 冲击面与合规性清晰可判 |

### 验收标准 (Acceptance Criteria)

- [x] 触碰锁定提示词触发 ask，同文件越界提醒不重复刷屏
- [x] 大屏支持 Diff 染色画布与 8 关明细

## `PRD-004` UL-04 受控基线变更单申请 (PAMD-*) 与网页端一键批准/驳回拍板（v2 · 已实现·待验真 · 🔒 已锁定基线）

- **目标角色与场景**：项目负责人 (Human-in-the-Loop) — AI 确需调整锁定逻辑或提示词时提交待审变更单，由人在网页大屏并排对比后一键批准升版或写意见驳回。
- **交互入口面**：baseline_propose_amendment + Web 大屏『变更审批台』
- **受保护公共入口标识**：`cli:amend`, `cli:propose-amend`, `cli:decide-amend`, `mcp:baseline_propose_amendment`, `mcp:baseline_annotate`
- **明确非目标**：严禁 AI 未经审批自行覆盖已锁定契约

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | Agent 调用 propose_amendment 提交拟变更补丁与原因 | 生成 pending 状态 PAMD-* 并在双端亮起待审角标 | 进入透明待审态 |
| Step 2 | 用户在网页大屏点击『批准升版』或填写理由点击『驳回重做』 | 批准则归档旧版、升版重签哈希生成 AMD-*；驳回则保留原契约并在下一轮 PreInvocation 通知 AI 回滚 | 人机拍板闭环 |

### 验收标准 (Acceptance Criteria)

- [ ] 批准后自动升版归档并重签 constitution_sha256
- [ ] 驳回后下一轮会话自动收到驳回理由

## `PRD-005` UL-05 工作流与内联系统提示词 4 模式提取·防复发反例与双栏 Diff 时光机（v2 · 已验真 · 🔒 已锁定基线）

- **目标角色与场景**：AI 应用开发者 — 怀疑软件工作流或代码内联提示词写偏时，对照当初设计初衷、防复发典型反例与左右双栏高亮 Diff 3 秒定位问题。
- **交互入口面**：baseline_lookup_reference + Web 大屏『参照时光机』
- **受保护公共入口标识**：`cli:ref`
- **明确非目标**：不将提示词上传任何外部云服务

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | 检索 WF-*/PRM-* 或在参照时光机筛选漂移项 | 展示基准原文、设计初衷、不变量、防复发反例栏 (anti_regression_cases) 与历史版本切换器 | 找回完整设计上下文 |
| Step 2 | 自动从独立文件或 .py/.ts 内联常量/函数中提取实盘代码对拍 | 渲染基准版 vs 实盘版 Side-by-Side 左右双栏逐行高亮 Diff | 精准定性误改或迭代需求 |

### 验收标准 (Acceptance Criteria)

- [x] 支持 Python AST 与 TS/JS 模板字符串内联提示词精准提取
- [x] 大屏渲染左右双栏高亮 Diff 与防复发反例表

## `PRD-006` UL-06 三线实测证据门禁与轻量物理锚点失步校准（v2 · 已验真 · 🔒 已锁定基线）

- **目标角色与场景**：项目负责人 / 独立审计官 — 区分已写代码待验真 (75%封顶) 与三线实测验真 (100%)，并在切分支或回滚导致源码消失时自动提示物理失步。
- **交互入口面**：baseline_record_evidence + reconcile_physical_anchors
- **受保护公共入口标识**：`cli:evidence`
- **明确非目标**：禁止无对应轨道 EVD-* 虚标 100%

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | 完成实测后按 code/function/product 轨道登记 EVD-* | 节点由 75% 晋升为 100% 已验真，双刻度进度条深绿实测段推进 | 诚实反映无水分进度 |
| Step 2 | git reset 或删除已实现节点的绑定文件后查看状态 | 温和标记 MISSING_FILES 物理锚点失步提示核对进度，不崩溃锁死 | 账面与物理现场对齐 |

### 验收标准 (Acceptance Criteria)

- [x] 无证据节点严格封顶 75%/85%
- [x] 物理文件缺失时准确输出 MISSING_FILES 校准提示

## `PRD-007` UL-07 多 Session 跟随常驻角落领航卡与审核焦点驱动三视角 Web 工作台协同（v5 · 已验真 · 🔒 已锁定基线）

- **目标角色与场景**：同时推进多个项目的开发者 — 在 2K/4K 桌面右下角以清晰舒展的常驻领航卡实时跟随 AGY 当前会话，独立查看每个 Session 改了哪些文件、影响了哪些节点、产品逻辑与提示词偏没偏，并支持一键放大缩小与原地四页签深查。
- **交互入口面**：桌面右下角常驻多 Session 领航卡 (corner_hud*.py) + 原地 L 档四页签抽屉 + http://127.0.0.1:18920 全景 Web 大屏
- **受保护公共入口标识**：`cli:hub`, `cli:hud`, `cli:install-plugin`, `mcp:open_corner_hud`, `mcp:open_web_canvas`, `mcp:app_ensure_web_hub`
- **明确非目标**：严禁默认霸占宿主右侧辅助栏整页高度或闪出 git.exe 黑色控制台窗口抢夺输入焦点

### 产品使用逻辑契约（User-Observable Usage Logic）

| 步序 | 用户触发动作 (User Action) | 系统必有反馈 (System Response) | 出口状态 (Exit State) |
| --- | --- | --- | --- |
| Step 1 | 在 Antigravity 中切换不同项目或同一项目的不同会话开展工作 | 右下角常驻 M 档领航卡自动定位当前项目与当前 AGY 会话（顶栏排列 S1/S2/全局标签），直显四维双刻度进度、三大防漂移护栏、该会话实改文件及传导节点与下一步 | 随 AGY 会话实时切换并独立展示该会话变动与三大护栏 |
| Step 2 | 点击领航卡顶栏『放大/缩小』按钮或『展开/收窄/贴边』按钮 | 点击放大/缩小按比例缩放整卡字号与尺寸并锚定角落；点击展开原地打开 L 档四页签巡检抽屉查看提示词偏离对比与8关明细，点击收窄变 S 条或贴边耳标 | 适配 2K/4K 大屏清晰阅读且80%排障原地闭环 |
| Step 3 | 点击『全景大屏 ↗』按钮 | 跨进程共享全局目录唤醒单实例 127.0.0.1 全景大屏审阅完整架构图/导图与审批 PAMD-* 变更单 | 全景架构图与全文双栏 Diff 深度拍板 |

### 验收标准 (Acceptance Criteria)

- [x] 默认以 M 档常驻领航卡展示多 Session 标签切换栏、四维双刻度进度、产品逻辑/提示词参照/8关三大护栏徽章、当前 Session 实改文件与传导链及下一步，并带一键放大/缩小胶囊按钮 (100%~175%) 与 S/M/L/贴边四态切换
- [x] 同一项目多 Session 独立记录各自认领焦点、实改文件与三大护栏状态，自动跟随 AGY 当前切换或活跃的顶层会话（子代理自动归并至父会话），支持点击标签平行查看任意会话或全局合并视图
- [x] 点击展开按钮原地拉出 L 档四页签详情抽屉（改动冲击明细 / 提示词工作流参照对比 / 8关门禁逐条 / 待拍板与人工铁律），全程免抢焦点且跨显示器缩放锚定右下角不挡任务栏


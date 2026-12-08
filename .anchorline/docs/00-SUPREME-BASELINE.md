<!-- anchorline-source-sha256: 57d63d4415820e96efa2d43d3251128d3f2c4c8b65034e34201d4594a9fdd0fd -->
<!-- anchorline-doc-sha256: f897e1d312af55ce09dabae3e9c04f21626cfdd12b2a27cd05a1a72eb47e7d5a -->
# 00 · 最高基线宪章与开发路线 (Supreme Baseline)

> **所属项目**：AnchorLine 基线主航道 ｜ **基线状态**：已锁定 (v1.23) ｜ **Revision**：`r114` ｜ **同源渲染**：由 `.anchorline/baseline.json` 自动生成，严禁手改本文档


## 1. 北极星定位与开发主线

- **一句话定义**：AI 开发最高基线与代码·功能·产品三维耦合防漂移治理插件（Antigravity 侧边栏舱 + 本地实时 Web 大屏）
- **最高愿景与主线原则**：以 .anchorline/baseline.json 为不可静默篡改的开发最高基线，同源驱动 SVG/Mermaid 架构图、渐进式解释文档、Antigravity 窄侧边栏基线舱与 127.0.0.1 单端口多项目实时 Web 大屏；实时可视化诚实双刻度进度、当前焦点与下一步方向；对每次改动自动量化跨层冲击面、判定产品使用逻辑是否漂移、核验 8 项工作路径合规门禁，并提供工作流与系统提示词四模式提取、防复发反例与双栏 Diff 参照排障库。
- **综合完成度**：**98.9%**（其中三线证据齐备已验真：**95.7%**；已实现含待验：**100.0%**）
  - 产品维度 (`PRD-*`)：96.4%（已验真 85.7%）
  - 功能维度 (`FN-*`)：100.0%（已验真 100.0%）
  - 代码维度 (`CD-*`)：100.0%（已验真 100.0%）

## 2. 当前修改焦点与下一步航向

- **当前认领节点**：`PRD-001, PRD-007, FN-005, FN-006, FN-007, FN-008, CD-005, CD-007, CD-008, CD-009, CD-010, CD-011`
- **当前修改内容说明**：定版 V2.0 审核焦点驱动三视角基线工作台规范，升级双 Skill、插件/MCP 元数据与回归测试
- **允许触碰的代码范围**：`.gitignore, README.md, agents/**, anchorline/__init__.py, anchorline/__main__.py, anchorline/capsule_ui.py, anchorline/cli.py, anchorline/corner_hud*.py, anchorline/diagrams.py, anchorline/diagrams_v11.py, anchorline/docs_gen.py, anchorline/mcp_server.py, anchorline/schema.py, anchorline/store.py, anchorline/web_hub.py, anchorline/web_hub_ui.py, anchorline/web_hub_views.py, anchorline/workbench.py, anchorline/workbench_*.py, anchorline/zcode_hooks_install.py, anchorline/zcode_leveldb.py, anchorline/zcode_meta.py, anchorline/zcode_session_watch.py, assets/**, docs/**, hooks.json, hooks/**, hooks/anchorline_zcode_hook.py, mcp_config.json, plugin.json, pyproject.toml, rules/**, scripts/**, scripts/run_web_hub.py, skills/**, tests/**, tests/test_anchorline.py, tests/test_m1_core.py, tests/test_m2_surfaces.py, tests/test_m3_corner_hud.py, tests/test_m4_multisession_hud.py, tests/test_m5_zcode_hooks.py, tests/test_v11_hub_unification.py`
- **受牵连耦合面**：产品 `PRD-001, PRD-002, PRD-003, PRD-004, PRD-005, PRD-006, PRD-007` ｜ 功能 `FN-001, FN-003, FN-005, FN-006, FN-007, FN-008` ｜ 工作流 `WF-001, WF-002` ｜ 提示词 `PRM-001, PRM-002`
- **下一步推进方向**：
  1. 完成全局插件/Skill 同步安装与三线证据封版

## 3. 严禁漂移红线与非目标边界 (`BND-*`)

| ID | 类别 | 红线规则（违反即判定路线漂移） | 自动拦截特征 | 设立依据 |
| --- | --- | --- | --- | --- |
| `BND-001` | architecture | anchorline 核心包、MCP 服务与本地 Web Hub 仅使用 Python 3.10+ 标准库且 pyproject.toml 保持零必选第三方强依赖；桌面角落状态栏 (corner_hud.py) 通过运行期延迟加载优先使用可选 PySide6 并提供标准库 tkinter 兜底，前端零外部 CDN 依赖。 | `re:^\s*import\s+(fastapi|pydantic|flask|sqlalchemy|uvicorn)\b` | 确保核心治理链路在任意 Python 环境零安装即插即用，同时允许桌面角落 HUD 优先利用本机图形库渲染高清圆角悬浮胶囊。 |
| `BND-002` | security_governance | 严禁反向修改 .project-to-act 账本、严禁触碰 ~/.gemini/config/config.json、Web 服务仅监听 127.0.0.1 回环地址。 | `re:\(\s*['"]0\.0\.0\.0['"]\s*,` | 遵循只读基座协同契约与本机安全边界，防止跨工具状态污染与局域网暴露。 |
| `BND-003` | product_contract | 凡定锁后的产品使用逻辑(PRD-*)、功能契约(FN-*)、工作流(WF-*)与系统提示词(PRM-*)，必须经 PAMD-* 申请获批生成 AMD-* 后方可升版。 | `re:#\s*anchorline:\s*bypass-lock` | 杜绝长周期 AI 开发静默删改交互步骤或防坑提示词。 |

## 4. 阶段里程碑路线图 (`MS-*`)

| 里程碑 | 名称 | 状态 | 进度 | 核心目标 | 目标日期 |
| --- | --- | --- | --- | --- | --- |
| `MS-01` | Stage 1 · V2 数据底座·4模式内联提取与 PAMD/批注存储状态机 | completed | 100.0% (6/6 已验) | 落地 Schema V2、Python/TS 内联提示词提取器、PAMD 审批/驳回状态机、ANN 人工批注、轻量失步校准与多项目注册表。 | 2026-12-02 |
| `MS-02` | Stage 2 · SVG+Mermaid 双格式图档·8关审计与五事件防漏注入卡口 | completed | 100.0% (8/8 已验) | 落地 .svg+.mmd 双格式图档、沙盒白名单、生产/测试解耦分离与 SessionStart/PreInvocation/PreToolUse/PostInvocation/Stop 五事件卡口。 | 2026-12-02 |
| `MS-03` | Stage 3 · Antigravity 侧边栏紧凑摘要舱 (capsule_ui.py) | completed | 100.0% (3/3 已验) | 完成 360px–440px 专属窄屏侧边栏 MCP App 摘要舱，支持双刻度四轨进度、焦点卡片、8 关胶囊灯与一键拉起本地全景画布。 | 2026-12-02 |
| `MS-04` | Stage 4 · 127.0.0.1:18920 单端口多项目实时 Web 大屏总台与 MCP V2 | completed | 96.9% (7/8 已验) | 落地 ThreadingHTTPServer + CSRF + SSE 实时热刷 + 网页定锁/审批变更单/批注 API + 左图右文档抽屉/双栏 Diff 五大视图及 MCP V2 工具集。 | 2026-12-02 |
| `MS-05` | Stage 5 · 双端 Playwright 真实渲染核验·插件同步与 V1 正式定锁封板 | completed | 100.0% (1/1 已验) | 完成侧边栏摘要舱与本地 Web 大屏多视口明暗主题截图核验，同步插件至 Antigravity 并正式执行 lock v1.0。 | 2026-12-02 |

## 5. 实验沙盒豁免白名单 (`meta.sandbox_whitelist`)

以下目录内的临时实验文件不计入业务改动、不参与孤儿文件阻断，可放心用于技术验证：

| 通配路径 | 审计语义 |
| --- | --- |
| `scratch/**` | 归入 `sandbox_files[]` 温和展示，不触发 `PATH-03` |
| `playground/**` | 归入 `sandbox_files[]` 温和展示，不触发 `PATH-03` |
| `tmp/**` | 归入 `sandbox_files[]` 温和展示，不触发 `PATH-03` |
| `scripts/tmp/**` | 归入 `sandbox_files[]` 温和展示，不触发 `PATH-03` |

## 6. 全局最高优先级人工批注 (`GLOBAL · must_obey`)

_暂无全局 must_obey 人工批注。_

## 7. 产品设计思路与受控演进 (`product_design_philosophy`)

### 审核焦点驱动（Triage-First）与刀刃契约防漂移哲学

基线不写臃肿的正向开发流水账，只守每个节点 3~5 条可证伪刀刃不变量；工作台不按数据库表平铺陈列，默认首屏只把本轮需人介入的规则⟷代码 Diff 对照卡推到眼前。

| 原则 ID | 原则名称 | 解决的真实痛点 | 设计做法 |
| --- | --- | --- | --- |
| `-` | DP-01 · 刀刃契约替代开发文档 | 基线写成功能简介防不住漂移，写太细又变成难维护的开发文档。 | 每个锁定 PRD/FN 仅保留 3~5 条可证伪不变量 (invariants)、历史反例与可执行单测锚点 (test_anchors)。 |
| `-` | DP-02 · 双宿主按焦点精准投喂 | 全局只推标题导致 AGY 与 ZCode 盲猜规则。 | 认领焦点后自动将耦合子图硬契约全文注入 AGY 与 ZCode，并封堵 ** 泛焦点。 |
| `-` | DP-03 · 写时软提醒 + 收尾强阻断 | 写前每次弹窗打断心流，完全放行又导致越界漏网。 | PreToolUse 放行只读工具并对越界写入当轮软提醒，回合结束 Stop 对未认领越界改动硬阻断。 |
| `-` | DP-04 · 审核焦点驱动与诚实保鲜 | 95% 静态绿灯底账淹没 5% 待审风险，改码后旧 100% 验真率失真。 | 首屏固定按 P0/P1 展示规则⟷Diff 配对审核卡与架构聚光灯；源码改动后证据自动回落待重验↻。 |

**产品设计思路受控演进四步门禁**（允许演进 · 严审入基线）

完全允许随认知深化迭代设计与不变量，但禁止 AI 静默暗改。

1. **1. 提交 PAMD 变更提案**：并排展示修改前原字段值与修改后新值。
2. **2. 聚光灯评估跨层冲击**：定位波及的 PRD ↔ FN ↔ CD 链路。
3. **3. 人类拍板签发 AMD-***：归档旧版历史并重签 V2 宪章指纹。
4. **4. 单测锚点实测保鲜**：重跑绑定 test_anchors 记录带源码哈希的 EVD-*。


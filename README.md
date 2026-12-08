# AnchorLine 基线主航道 (`v1.2.0`)

> **AI 开发最高基线 · 代码↔功能↔产品三维耦合 · 审核焦点驱动三视角基线工作台 · 刀刃契约与双宿主防漂移 · 工作流与系统提示词参照排障**

`AnchorLine` 是一套零第三方运行时依赖（纯 Python 3.10+ 标准库）、面向 **Antigravity** 与 **ZCode** 并提供通用 Agent Skills 的项目治理插件。它以 `.anchorline/baseline.json` 为项目开发的**最高宪章基线（Supreme Baseline）**，解决 AI 长周期开发中「意图静默变形、产品使用逻辑暗改、模块边界失守、工作流与系统提示词无处对齐」四大痛点。

---

## 核心能力全景

1. **双刻度诚实进度 · 精准焦点 · 下一步航向**
   - 区分综合进度、三线证据齐备验真率（`verified %`）与产品（`PRD-*`）/ 功能（`FN-*`）/ 代码（`CD-*`）分项进度；`EVD-*` 证据自动绑定 `code_tree_sha256`，改码后自动标为 `待重验↻`，拒绝无证据虚报 100%。
   - 显式展示当前焦点、允许触碰路径、上下游耦合冲击与拓扑就绪的下一步方向；每个 Session 焦点独立隔离。
2. **审核焦点驱动三视角基线工作台（在线 / 离线 / MCP / HUD 同源）**
   - **在线 `127.0.0.1:18920`**：多项目切换、SSE 实时热刷新（含 `.anchorline/session_tracks.json` 轮次签名）、四类 CSRF 写回（定锁 / 焦点 / `PAMD-*` 审批 / `ANN-*` 批注）与四重防护的 `/source`、`/diff` 只读接口；
   - **离线 `.anchorline/WORKBENCH.html`**：零服务、零外部 CDN 的同源只读快照；
   - 固定结构：顶栏审核总纲 `#triage-banner` + 一级三视角 + 二级五底账 + 全局右侧源码预览抽屉 `#source-preview-drawer`：
     1. `🎯 1. 本轮重点审核台`（默认首屏）：P0 `PAMD-*` 契约变更拍板卡、P0 越界/门禁阻断卡、P1 代码抽查与待重验卡（`invariants` / `test_anchors` ⟷ `diff_hunk`）、免审绿条与架构位置聚光灯；
     2. `🗺️ 2. 架构全景画布`：**架构图与导图**（流程图 / 导图 / 差异图 / 树形大纲 + `.svg` / `.mmd` 导出）与 **`🔦 审核聚光灯`** + **`🔥 本 Session 上一轮`** 模块聚光灯条；
     3. `📚 3. 全量基线底账`：`主线进度与航向`、`产品设计思路与三维耦合`、`改动冲击与 Session 追溯`、`参照排障库`、`红线·变更单·证据` 五子页。
3. **多 Session 跟随桌面 `Corner HUD`**
   - M 档 4 列模块热力色块矩阵 + `CD ➜ FN ➜ PRD` 传导胶囊条；L 档四页签含三列贝塞尔模块改动拓扑图；S 紧凑条；Dock 贴边耳标；`WindowDoesNotAcceptFocus` 零抢焦点；100%～175% 缩放；点击「全景大屏 ↗」自动携带 `?session=<sid>&view=last_turn` 深链点亮工作台 Session 上一轮聚光灯。
4. **刀刃契约与双宿主防漂移**
   - `PRD-*` / `FN-*` / `WF-*` / `PRM-*` 固化 `invariants`、`anti_regression_cases`、`test_anchors`；锁定后任何受保护字段变更必须走 `PAMD-*` 审批或用户当场明确授权；
   - AGY 五事件 + ZCode 四事件生命周期卡口：按 revision 与焦点水位自动注入当前焦点耦合子图硬契约；`PreToolUse` 只读放行、跨焦点实时预警、`Stop` 硬门禁；`active_workspace.json` 按 `hosts.{antigravity,zcode}` 严格隔离。
5. **四模式 `WF-*` / `PRM-*` 参照排障库**
   - 工作流源码锚点优先 `python_ast_symbol` 精确提取函数体；提示词支持独立文件与 `.py` / `.ts` 内联四模式提取；
   - 对照设计初衷、不变量、防复发反例、历史版本与当前实盘 SHA-256 / Unified Diff 双栏行级红绿对齐。
6. **既有治理资产只读桥接**
   - 原生支持从 `.project-to-act/docs/project-manager/state.json` 与 `product/*/product.yaml` 只读导入需求、动线与里程碑（零反向污染）。

---

## 多 Agent 插件安装与启用

```bash
# 默认安装到 Antigravity (~/.gemini/config/plugins/anchorline) + 通用 Agent Skills (~/.agents/skills)
python scripts/anchorline_cli.py install-plugin --target default

# 仅安装到通用 Agent Skills 目录
python scripts/anchorline_cli.py install-plugin --target skills

# 挂载 ZCode 四事件防漂移钩子并自检
python scripts/anchorline_cli.py install-zcode-hooks --scope user
python scripts/anchorline_cli.py zcode-doctor
```

| 宿主环境 | 清单与挂载入口 | 核心组件能力 |
| --- | --- | --- |
| **Antigravity** | `plugin.json` + `mcp_config.json` + `hooks.json` | 侧边栏/全局 `AnchorLine 基线舱` MCP App（`ui://anchorline/capsule.html`）+ 19 个 MCP 工具 + 五事件防漂移钩子 + `rules/AGENTS.md` + 双技能 + `baseline-auditor` 子智能体 |
| **ZCode** | `install-zcode-hooks --scope user` + `zcode-doctor` | 四事件防漂移钩子、会话跟随与 `Corner HUD` 联动、`hosts.zcode` 严格隔离 |
| **通用 Agent Skills** | `~/.agents/skills/anchorline-architect` + `anchorline-governor` | 跨 Agent 可复用的建线 SOP、三视角审核治理流程、便携运行时与独立审计官 |

便携 Skill 运行时（任意 Agent 零安装）：

```bash
python "<SKILL_DIR>/runtime/scripts/anchorline_cli.py" --root "<project_root>" <subcommand>
```

---

## CLI 速查

```bash
# 1. 初始化并只读导入既有项目状态（可选）
python scripts/anchorline_cli.py --root . init --name "MyProject" --one-liner "一句话定位" --vision "主线边界"
python scripts/anchorline_cli.py --root . import-external

# 2. 定锁最高基线并声明当前开发焦点
python scripts/anchorline_cli.py --root . lock --version v1.0
python scripts/anchorline_cli.py --root . focus --nodes PRD-001,FN-001,CD-001 --summary "实现核心解析模块" --next "补齐三线实测与门禁校验"

# 3. 查看进度、检索工作流/提示词参照库、审计改动与工作路径
python scripts/anchorline_cli.py --root . status
python scripts/anchorline_cli.py --root . ref PRM-001
python scripts/anchorline_cli.py --root . audit --scope working --record
python scripts/anchorline_cli.py --root . render
python scripts/anchorline_cli.py --root . check --strict

# 4. 提交/审批待审变更单、写人工批注、拉起三视角工作台与桌面 HUD
python scripts/anchorline_cli.py --root . propose-amend --collection workflows --target WF-001 --patch-file patch.json --reason "..." --impact "..."
python scripts/anchorline_cli.py --root . decide-amend PAMD-0001 --action approve --comment "同意升版"
python scripts/anchorline_cli.py --root . annotate --target GLOBAL --content "任何情况下不得删除审计台账"
python scripts/anchorline_cli.py --root . hub --port 18920 --open
python scripts/anchorline_cli.py --root . hud
```

---

## 质量与安全红线

- **零第三方强依赖**：`anchorline` 核心包、MCP 服务与本地 Web 总台仅用 Python 3.10+ 标准库；桌面 HUD 运行期延迟加载可选 PySide6，并提供 tkinter 兜底；前端零外部 CDN。
- **只读边界**：严禁反向修改 `.project-to-act` 与 `~/.gemini/config/config.json`；Web 仅监听 `127.0.0.1`。
- **禁手改基线**：`.anchorline/baseline.json` 一律经 CLI / MCP / 受控变更单写入；严禁 Agent 直读大体积 `.anchorline/WORKBENCH.html`。
- **定锁保护**：锁定后的 `PRD-*` / `BND-*` / `FN-*` / `WF-*` / `PRM-*` 与 `product_design_philosophy` 变更必须经 `PAMD-*` → `AMD-*` 审批或用户当场明确授权。

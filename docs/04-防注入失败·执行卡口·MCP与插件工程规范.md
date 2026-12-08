# 04 · 防注入失败·执行卡口·MCP与插件工程规范

## 1. 防注入失败三保险架构（最高可靠性设计）

> **核心工程原则**：对于最高基线插件而言，**“漏注入导致 AI 失忆跑偏”的破坏力远大于多消耗几百个 Token**。因此严禁对基线简报做苛刻的低字符截断，仅设置宽裕的防极端异常保护阈值（`12,000 字符 ≈ 3,500–4,000 tokens`），并通过以下**三层冗余防线**确保新会话、恢复的老会话、压缩后的会话以及网页端中途拍板后的会话 **100% 注入成功**。

### 1.1 真实场景中导致“注入失败”的四大根因与工程对策
| 潜在注入失败根因 | 传统单点 `SessionStart` 的盲区 | AnchorLine 工程根治对策 |
| --- | --- | --- |
| **1. 恢复历史会话或中途建线** | Antigravity 的 `SessionStart` 仅在新建会话第 1 轮触发一次；恢复已有长会话、执行 `/compact` 或对话中途刚执行 `init` 建线时，`SessionStart` 不再触发 | 引入 **`PreInvocation` 水位兜底**：按 `conversationId` 检查是否完成过基线注入；凡未注入过的会话，在模型调用前由 `PreInvocation` 自动补齐完整基线简报 |
| **2. 网页端中途审批/加批注失步** | 用户在浏览器大屏点了「驳回变更单」或给节点新写了 `must_obey` 批注，回到已打开的聊天窗口继续发消息时，AI 读不到最新决定 | `PreInvocation` 比对 `session_state.json[conversationId].last_revision` 与磁盘 `baseline.json.meta.revision`；一旦发现版本号上升，立即向当前轮次注入**基线增量变更通知** |
| **3. Windows 控制台编码破坏 JSON** | Windows 下 `cmd /c python` 默认 `stdout` 为 `cp936 (GBK)`，一旦输出含中文或特殊符号（如 `🔒`、`↔`），非 UTF-8 字节流会导致宿主 JSON 解析失败并静默丢弃整条注入 | 所有 Hook 脚本严禁使用 `print()`，统一使用 `sys.stdout.buffer.write(json.dumps(..., ensure_ascii=False).encode("utf-8") + b"\n")`，且全局捕获异常保证 100% 输出合法 JSON |
| **4. 子目录工作路径或慢进程超时** | `cwd` 位于子目录（如 `repo/backend`）找不到上级 `.anchorline/`；或在 Hook 内跑慢速 `git diff` 导致超过宿主 `timeout` 被强杀 | ① 路径查找对 `cwd` 与全部 `workspacePaths` 执行向上父目录遍历直至磁盘根；<br>② `SessionStart` 与 `PreInvocation` **严禁调用任何 `git` 子进程**，纯内存读取 `baseline.json` 控制在 **`< 50ms`** 内返回 |

### 1.2 三层保险协同逻辑
1. **第一保险：`rules/AGENTS.md`（`trigger: always_on` 完整常驻宪章）**
   - 保留完整、自足的核心操作宪章（约 `350–450 tokens`，绝不阉割成残缺短句）：明确规定只要工作区存在 `.anchorline/baseline.json`（或祖先目录存在），动代码前必须核对基线状态并认领焦点、严禁暗改锁定契约、怀疑工作流/提示词异常必查参照库、收尾必过 8 关审计。即便极端情况下所有外部进程 Hook 被用户关闭，AI 仍能依靠此规则主动调用 `baseline_status` 自对齐。
2. **第二保险：`SessionStart` 全景基线注入（宽裕容量，完整呈现）**
   - 完整注入以下 6 项核心上下文（不截断关键业务信息）：
     1. 项目名、最高基线锁状态（`LOCKED vX.Y` + `constitution_sha256` 前 12 位）、综合与三维（`PRD/FN/CD`）双刻度进度百分比；
     2. **全部 `active=true` 且 `severity="must_obey"` 的人工硬约束批注全文**，以及挂在当前焦点耦合链上的常规批注；
     3. **全部 `pending` 待裁决变更单与最近被用户 `rejected` 驳回的变更单及驳回理由全文**；
     4. 当前认领焦点节点（`active_node_ids`）、修改意图、允许编辑路径范围（`editing_scope_paths`）与下一步方向（`immediate_next`）；
     5. 全部禁区红线（`BND-*`）标题与规则摘要、沙盒豁免目录列表；
     6. 三维核心节点与参照库速查目录（`PRD-* / FN-* / WF-* / PRM-* / CD-*` 的 `ID + 标题 + 状态 + 锁定标记` 简表），确保 AI 准确知道有哪些现成节点与参照项可查，绝不编造假 ID。
3. **第三保险：`PreInvocation` 水位追踪与实时同步补注**
   - 读取 `<plugin_data_dir>/session_state.json` 中当前 `conversationId` 记录的 `injected_revision`：
     - 若无记录（如恢复旧会话或对话中途新建了 `.anchorline/`）：立即输出与 `SessionStart` 相同的完整全景基线注入，并记录 `injected_revision = current_revision`；
     - 若 `injected_revision < current_revision`（如用户刚在本地 Web 大屏点了定锁、批准/驳回了 `PAMD-*`、切换了焦点或新增了 `ANN-*` 批注）：立即注入紧凑清晰的 `[AnchorLine 实时状态同步 rOld → rNew]` 消息，把最新的锁状态、焦点、人工批注与变更单裁决完整告知 AI，随后更新水位；
     - 若 `injected_revision == current_revision`：15ms 内直接返回 `{}`（零额外消耗）。

---

## 2. Antigravity 生命周期钩子精确协议规范（`hooks.json`）

> **协议红线（对照 Antigravity 原生规范）**：
> 1. `hooks.json` 必须直接放置在插件根目录（`<plugin_root>/hooks.json`），顶层键为具名 Hook 组名。
> 2. 命令工作目录固定为 `hooks.json` 所在插件根目录，且宿主不会展开命令行字符串里的 `${PLUGIN_ROOT}`，因此命令一律写相对路径 `python ./hooks/anchorline_hook.py <subcommand>`，在 Python 内通过 `os.environ.get("PLUGIN_DATA")` 获取数据目录。
> 3. 所有输入输出 JSON 键名严格使用 **camelCase**（protojson 规范）；`SessionStart`、`PreInvocation`、`PostInvocation`、`Stop` 为扁平处理器数组，**仅 `PreToolUse` 与 `PostToolUse` 需包裹 `matcher` + `hooks` 结构**！
> 4. `PreToolUse` 的返回契约为 `{"decision": "allow"|"deny"|"ask"|"force_ask", "reason": "..."}`（不支持 `injectSteps`）；向模型注入非阻断动态提醒必须通过 `PostInvocation` 或 `PreInvocation` 的 `injectSteps` 完成！

### 2.1 标准 `hooks.json` 配置文件
```json
{
  "anchorline-supreme-guard": {
    "SessionStart": [
      {
        "type": "command",
        "command": "python ./hooks/anchorline_hook.py session-start",
        "timeout": 8
      }
    ],
    "PreInvocation": [
      {
        "type": "command",
        "command": "python ./hooks/anchorline_hook.py pre-invocation",
        "timeout": 8
      }
    ],
    "PreToolUse": [
      {
        "matcher": "edit_file|write_file|multi_edit|replace_file_content|write_to_file",
        "hooks": [
          {
            "type": "command",
            "command": "python ./hooks/anchorline_hook.py pre-tool-use",
            "timeout": 6
          }
        ]
      }
    ],
    "PostInvocation": [
      {
        "type": "command",
        "command": "python ./hooks/anchorline_hook.py post-invocation",
        "timeout": 6
      }
    ],
    "Stop": [
      {
        "type": "command",
        "command": "python ./hooks/anchorline_hook.py stop",
        "timeout": 10
      }
    ]
  }
}
```

### 2.2 五个事件处理器的精确输入/输出行为
1. **`session-start`**：
   - 定位工作区 `.anchorline/baseline.json`；不存在则返回 `{}`。
   - 存在则写入 `session_state.json[conversationId].injected_revision = rev`，返回：
     ```json
     {
       "injectSteps": [
         {
           "systemMessage": {
             "systemMessage": "<完整全景基线简报>"
           }
         }
       ]
     }
     ```
2. **`pre-invocation`**：
   - 执行第 1.2 节「第三保险」水位比对逻辑；无需补注时返回 `{}`，需补注时返回 `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}`。
3. **`pre-tool-use`（动刀前卡口）**：
   - 从 `stdin` 的 `toolCall.args` 提取目标文件路径（兼容 `Path`、`TargetFile`、`file_path` 等字段），转为相对项目根路径 `rel_path`（若为 `.anchorline/` 内部或 `sandbox_whitelist` 实验沙盒路径，直接返回 `{"decision": "allow"}`）。
   - **情形 A · 直接修改已锁定的系统提示词（`PRM-*`）或软件工作流（`WF-*`）绑定源码文件**（且当前不存在针对该节点已 `approved` 的同版本修订）：
     - 返回原生确认拦截，把最终决定权交给用户：
       ```json
       {
         "decision": "ask",
         "reason": "[AnchorLine 锁定契约保护] AI 正在修改已锁定的系统提示词/工作流绑定文件 app/agent/prompts.py (关联 PRM-001)。若未经变更单审批直接修改将导致基线漂移，是否允许本次写入？"
       }
       ```
   - **情形 B · 未认领焦点（`active_node_ids` 为空）或目标文件超出 `editing_scope_paths`**：
     - 不强行阻断写代码（返回 `{"decision": "allow"}`），但将该文件路径记入 `.anchorline/runtime_warnings.json` 的待提醒队列（按 `conversationId + rel_path` 去重）。
4. **`post-invocation`（去重越界提醒注入）**：
   - 检查 `.anchorline/runtime_warnings.json` 是否存在当前会话尚未推送过的越界文件记录；
   - 若有，取出并标为已推送，返回 `injectSteps` 提醒 AI：“刚才修改的文件 `xxx` 未在当前认领焦点范围内（或尚未归属 `CD-*`），请调用 `baseline_set_focus` / `baseline_upsert` 补齐归属，以免收尾门禁拦截”；若无则返回 `{}`。
5. **`stop`（收尾 8 关门禁把关）**：
   - 若 `continuationActive == true` 或 `terminationReason != "NO_TOOL_CALL"` 或基线未定锁：立即返回 `{"decision": "allow"}`（严防死循环）。
   - 执行 `audit_project_changes(diff_scope="working")`：若存在业务文件变更且 `path_compliance_verdict == "NON_COMPLIANT_DRIFT_BLOCKED"`，返回：
     ```json
     {
       "decision": "continue",
       "reason": "[AnchorLine 收尾合规拦截] 当前改动未通过最高基线门禁：\n- PATH-05: ...\n请回滚未授权漂移、补齐测试/图档同步，或调用 baseline_propose_amendment 提交待审变更单请用户在大屏拍板。"
     }
     ```
   - 其余情况返回 `{"decision": "allow"}`。

---

## 3. 工作流与系统提示词源码精准提取引擎（`extractor.py`）

为了支持你在参照台对**独立文件**和**代码内联变量/函数**一视同仁做实时 SHA-256 校验与 Side-by-Side Diff，提取器按以下确定性算法实现：

### 3.1 Python 源码 AST 提取（`mode = "python_ast_symbol"`）
输入 `path` 与 `symbol`（支持 `"CONST_NAME"`、`"ClassName.ATTR"`、`"func_name"`）：
1. 读取源码 `source` 并调用 `ast.parse(source)`。
2. 遍历顶层或目标 `ast.ClassDef` 子节点：
   - **匹配赋值语句（`ast.Assign` / `ast.AnnAssign`）**：用于提取内联系统提示词常量。
     - 递归求值右侧静态字符串表达式：支持 `ast.Constant(str)`、括号包裹的多行隐式拼接字符串、`str1 + str2`（`ast.BinOp(ast.Add)`），以及不含动态函数调用的 `f-string`（`ast.JoinedStr`，将插槽还原为 `{var_name}` 占位符以便与 `canonical_text` 稳定对比！）。
   - **匹配函数定义（`ast.FunctionDef` / `ast.AsyncFunctionDef`）**：用于提取软件工作流入口函数。
     - 使用 `ast.get_source_segment(source, node)` 提取包含装饰器与完整函数体的精确源码文本，并记录起止行号 `line_start..line_end`。
3. 若符号未找到，返回状态 `SYMBOL_MISSING`（触发参照台与 `PATH-06` 漂移告警）。

### 3.2 TypeScript / JavaScript 源码符号提取（`mode = "ts_js_symbol"`）
不依赖外部 Node 编译器，内置轻量词法扫描器（正确跳过单行 `//`、多行 `/* */` 注释及字符串内部转义）：
1. 定位 `(?:export\s+)?(?:const|let|var)\s+<symbol>\b`：
   - 若右侧为反引号模板字符串 `` `...` `` 或单双引号字符串，完整提取字面量内容（将 `${expr}` 保留原样）及起止行号。
2. 定位 `(?:export\s+)?(?:async\s+)?function\s+<symbol>\b` 或箭头函数赋值：
   - 基于词法 Token 平衡追踪 `{ ... }` 大括号深度直至归零，完整截取函数源码块与起止行号。

### 3.3 双栏逐行 Diff 计算（Side-by-Side Diff Data）
除输出标准 Unified Diff 外，额外使用 `difflib.SequenceMatcher` 生成供前端双栏并排渲染的结构化行对齐数组：
`[{"left_line": 12, "left_text": "...", "right_line": 12, "right_text": "...", "op": "equal|replace|delete|insert"}]`，前端据此渲染 GitHub 级左右并排高亮对比视图。

---

## 4. 三维改动审计与 8 关工作路径判定规则（`audit.py`）

### 4.1 扫描范围与豁免过滤
1. **自动忽略系统与外部协同元数据**：`.anchorline/`、`.git/`、任何层级的 `/.agents/` 及同级自动生成的 Shadow Memory `AGENTS.md / CLAUDE.md`、`/.project-to-act/`、`__pycache__/`、`node_modules/`、`.venv/`、编译产物（`.pyc` 等）。
2. **实验沙盒白名单豁免（`sandbox_whitelist`）**：命中 `meta.sandbox_whitelist`（默认 `scratch/**`、`playground/**`、`tmp/**`、`scripts/tmp/**`）的文件单独归入 `sandbox_files[]` 列表供 UI 温和展示，**不计入 `orphan_files`，不触发 `PATH-03` 阻断**。
3. **生产代码 vs 测试代码分离**：
   - `in_owned`（匹配 `CD-*.owned_paths`）与 `in_tests`（仅匹配 `CD-*.test_paths`）分别统计；
   - `forbidden_dependencies` 跨模块逆向引用检查与 `BND-*` 源码内容模式扫描**仅作用于 `in_owned` 生产代码文件**。

### 4.2 产品使用逻辑四级裁决（`usage_logic_verdict`）
1. `UNAPPROVED_USAGE_DRIFT`（红灯阻断）：满足以下任一且未被当前版本已批准 `AMD-*` 覆盖——① 锁定 `PRD-*` 的 `public_entrypoints` 签名/路由被删除或改变；② 关联的锁定 `WF-*` 或 `PRM-*` 出现 `LIVE_DRIFT_DETECTED / SOURCE_MISSING / SYMBOL_MISSING`；③ 命中锁定的 `BND-*` 红线。
2. `AMENDED_WITH_APPROVAL`（蓝灯通过）：上述受保护契约变动均已匹配当前基线版本通过审批的 `AMD-*` 修订单。
3. `PLANNED_PROGRESSION`（黄绿通过）：改动推进处于 `planned / active` 状态的待建节点，且未破坏任何已锁定契约。
4. `PRESERVED`（绿灯通过）：纯内部代码实现演进、重构或补测试，外部产品使用逻辑、工作流与系统提示词零变化。

### 4.3 8 关工作路径门禁（`PATH-01` ～ `PATH-08`）
| 门禁 ID | 关卡名称 | PASS 条件 | WARN 条件 | FAIL（阻断）条件 |
| --- | --- | --- | --- | --- |
| `PATH-01` | 最高基线结构与定锁 | Schema 零错误且 `locked == true` | Schema 合法但尚处于 `DRAFT` | Schema 校验报错或 `constitution_sha256` 篡改失配 |
| `PATH-02` | 图档多格式同源保鲜 | `.svg`、`.mmd`、`docs/*.md` 全部 `fresh` 且双向索引一致 | 存在 `stale`（基线改后未 `render`） | 发现生成文档或 SVG 被绕过基线直接手工篡改（`edited`） |
| `PATH-03` | 焦点认领与零孤儿收敛 | 已认领焦点，且全部非沙盒变更文件均归属 `CD-*` 并落在焦点范围内 | 归属 `CD-*` 但跨出了当前声明焦点 | 未认领焦点即改业务代码，或产生未归属 `CD-*` 的孤儿源码文件 |
| `PATH-04` | 禁区红线与模块解耦 | 零 `BND-*` 违规且生产代码零 `forbidden_dependencies` 逆向引用 | — | 任一生产文件触碰红线或违反跨层禁止依赖 |
| `PATH-05` | 产品使用逻辑防漂移 | 裁决为 `PRESERVED / PLANNED_PROGRESSION / AMENDED_WITH_APPROVAL` | 存在 `pending` 待用户拍板的 `PAMD-*` | 裁决为 `UNAPPROVED_USAGE_DRIFT` |
| `PATH-06` | 工作流与提示词保真 | 全部 `WF-*` 与 `PRM-*` 实盘提取结果均为 `MATCHED_BASELINE` | — | 任一锁定工作流或提示词发生实盘漂移、文件缺失或符号丢失 |
| `PATH-07` | 三线实测验真证据 | 所有标为 `verified` 的节点均具备对应轨道 `passed=true` 的 `EVD-*` | — | 存在无证据虚标 `verified` 的节点 |
| `PATH-08` | 下一步连续性 | `current_focus.next_direction.immediate_next` 非空 | 未填写下一步计划 | — |

---

## 5. MCP Server 工具表与 Antigravity 纯净插件结构

### 5.1 MCP 资源与工具全集（`anchorline` Server）
- **UI 资源**：`ui://anchorline/capsule.html`（`mimeType: "text/html;profile=mcp-app"`，专为侧边栏与内联卡片打造的紧凑摘要舱视图）。
- **Model + App 共用工具**：
  1. `open_workbench(project_root?)`：挂载 `aux_pane` 与 `global` 入口点（标题：`AnchorLine 基线舱`），打开/刷新侧边栏摘要舱并确保项目已注册至本地 Web 总台。
  2. `open_web_canvas(project_root?, open_browser=true)`：按需后台拉起 `127.0.0.1:18920` 多项目总台，返回大屏直达 URL 并可选自动在系统浏览器打开。
  3. `baseline_status(project_root?)`：返回双刻度进度、当前焦点、下一步、人工批注、待审变更单与轻量物理锚点校准结果。
  4. `baseline_init(project_name, one_liner?, vision?, sandbox_whitelist?, force?, project_root?)`
  5. `baseline_import_existing(project_root?)`：只读无损导入 `.project-to-act` 与 `product/*/product.yaml`。
  6. `baseline_upsert(collection?, item?, batch?, auto_render=true, project_root?)`：支持单条写入或 `batch` 多集合原子事务写入（自动双向同步 `FN.code_ids ↔ CD.function_ids`）。
  7. `baseline_lock(locked_by?, baseline_version?, project_root?)`
  8. `baseline_set_focus(active_node_ids, active_summary, immediate_next?, editing_scope_paths?, intent_statement?, upcoming_milestone_id?, project_root?)`
  9. `baseline_propose_amendment(collection, target_id, proposed_patch, reason, usage_logic_impact, regression_check_notes?, project_root?)`：创建 `PAMD-*` 待审变更单请用户在大屏拍板。
  10. `baseline_amend(collection, target_id, patch, reason, usage_logic_impact, approved_by="user-in-chat", project_root?)`：用户在对话中已明确批准时的直接修订通道。
  11. `baseline_lookup_reference(query?, project_root?)`：检索 `WF-* / PRM-*` 设计初衷、不变量、防复发反例与实盘 AST/文件双栏 Diff。
  12. `baseline_audit_change(diff_scope="working", git_ref?, explicit_files?, record_to_ledger=false, render_delta=true, project_root?)`
  13. `baseline_record_evidence(track, target_ids, command_or_method, result_summary, passed=true, artifact_path?, project_root?)`
  14. `baseline_render(project_root?)`：同源生成 `.svg`、`.mmd` 与 `.anchorline/docs/*.md`。
- **App 专属内部工具（`_meta.ui.visibility = ["app"]`，隐藏于模型上下文以节省工具列表体积）**：
  - `app_refresh_capsule(project_root?)`：刷新侧边栏摘要舱实时状态。
  - `app_ensure_web_hub(project_root?, launch_browser=true)`：拉起守护进程并返回带定位参数的本地大屏 URL。

### 5.2 Antigravity 原生插件目录规范（`~/.gemini/config/plugins/anchorline/`）
严格只保留 Antigravity 原生识别的标准结构（`plugin.json` 严禁包含未知顶层字段）：
```text
anchorline/
├── plugin.json                        # 仅含 name, displayName, version, description, logo, suggestedPrompts, author, disabled
├── mcp_config.json                    # 启动 ${PLUGIN_ROOT}/scripts/run_mcp.py，自动继承 PLUGIN_DATA
├── hooks.json                         # 五事件卡口配置（SessionStart/PreInvocation/PreToolUse/PostInvocation/Stop）
├── assets/
│   └── logo.svg                       # 128x128 10% 安全边距高对比方形图标
├── rules/
│   └── AGENTS.md                      # 完整常驻最高基线宪章（第一重防失忆保险）
├── skills/
│   ├── anchorline-architect/SKILL.md  # 立项建线、三维建模、图档渲染与只读导入技能
│   └── anchorline-governor/SKILL.md   # 日常焦点认领、改动审计、参照排障与变更申请技能
├── agents/
│   └── baseline-auditor.md            # 独立三维耦合与 8 关门禁审查子智能体
├── hooks/
│   └── anchorline_hook.py             # 防注入失败与动刀/收尾卡口实现
├── scripts/
│   ├── run_mcp.py                     # 零依赖 Stdio MCP 启动器
│   ├── run_web_hub.py                 # 单端口多项目本地实时 Web 总台后台守护进程入口
│   └── anchorline_cli.py              # 通用命令行入口
└── anchorline/                        # 核心 Python 引擎包（纯 Python 3.10+ 标准库）
```

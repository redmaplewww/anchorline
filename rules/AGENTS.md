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

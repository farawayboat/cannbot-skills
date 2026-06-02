# Dead Code & Orphaned File Audit
*审计时间：2026-03-02*

---

## 一、双状态文件冗余（最核心问题）

两个文件维护同一份「当前阶段」信息，长期不同步：

| 文件 | 路径 | 写入方 | 可信度 |
|------|------|--------|--------|
| `workflow_state.json` | `sessions/{id}/workflow_state.json` | `WorkflowEngine._save_state()` | ✅ 权威（每次转移都更新） |
| `session.json` `.workflow.current_phase` | `sessions/{id}/session.json` | `SessionManager.update_workflow_phase()` | ❌ 从不更新（Bug，已修复） |
| `session.json` `.workflow.phases_completed` | 同上 | 同上 | ❌ 同上 |

**根因**：`_transition_to()` 只调用 `_save_state()`（更新 workflow_state.json），从不调用 `update_workflow_phase()`（更新 session.json）。
**修复状态**：已在 `workflow.py` 的 `_transition_to()` 中补调 `sm.update_workflow_phase()`（2026-03-02）。

**长期建议**：将 `session.json.workflow` 的 `current_phase`/`phases_completed` 字段标记为 deprecated，改为从 `workflow_state.json.history` 动态计算。这样消除冗余，保留 `session.json` 仅用于 op_name、resources、created_at 等元数据。

---

## 二、明确废弃的文件

### `scripts/analysis_engine/auto_tag.py`
- **状态**：**已废弃**（workflow.py 注释原文：`auto_tag.py 已废弃，不再作为 fallback`，见 workflow.py 第 421 行）
- **用途**：基于关键词启发式自动打标签，是 `code_tag` subskill 的早期替代品
- **当前引用**：workflow.py 仅在质量检测中**拒绝**其生成的缓存，不再调用它
- **建议**：移入 `_deprecated/` 目录或直接删除，避免误用

---

## 三、孤立工具（存在但未集成到工作流）

### `scripts/analysis_engine/tag_validator.py`
- **状态**：独立 CLI 工具，不被 workflow.py / cli.py 导入
- **功能**：验证 tag 文件是否符合 tag_taxonomy.md，支持 hook 模式（exit code 1 on failure）
- **问题**：设计为 "Called automatically after tag generation"，但实际从未自动调用
- **建议**：在 TAG 阶段（workflow.py `_run_tag()`）的 tag 生成完成后调用它作为验证 hook；或删除后将验证逻辑内联到 TAG 阶段

### `scripts/utils/compare_sessions.py`
- **状态**：独立 CLI 工具，不被任何其他脚本 import
- **功能**：对比两个 session 的性能结果
- **问题**：应在 COMPARE 阶段被使用，但 workflow.py 的 COMPARE 阶段自行实现了对比逻辑
- **建议**：保留作为手动工具（`workflow.py sessions --compare` 等），或在 `cmd_status` 中集成

---

## 四、活跃但架构分散的文件

### `scripts/analysis_engine/cli.py` ← 仍被调用
- workflow.py 第 478 行以 **subprocess** 方式调用 `cli.py score`（SCORE 阶段）
- `cli.py` 内部使用 `suggest_template.py`、`evidence_extractor.py`、`applied_pattern_detector.py`
- **问题**：SCORE 逻辑以 subprocess 调用，无法共享内存状态，且错误处理弱（stdout/stderr 混用）
- **建议**：将 `cli.py` 的 `score` 函数直接 import 到 workflow.py，消除 subprocess 边界

### `scripts/analysis_engine/suggest_template.py`
- 仅由 `cli.py` 调用（`SuggestionGenerator`），在 SUGGEST 阶段用于生成 markdown 模板
- 目前与 workflow.py 的 SUGGEST 阶段（由 Agent 执行 subskill）存在职责重叠
- **状态**：过渡期产物（旧的程序化建议生成 vs 新的 LLM subskill 模式）

---

## 五、修复与改进记录

| 问题 | 修复位置 | 日期 | 状态 |
|------|----------|------|------|
| `phases_completed` 永远为空 | `workflow.py._transition_to()` 原补调 `update_workflow_phase()` | 2026-03-02 | ✅ 已彻底解决（字段已删除，改从 workflow_state.json 读） |
| `resume` 跨天复用旧 session | `workflow.py.cmd_resume()` | 2026-03-02 | ✅ 已修复 |
| `resume` 复用当天 DONE session | `workflow.py.cmd_resume()` | 2026-03-02 | ✅ 已修复（读 workflow_state.json 判断 phase） |
| `auto_tag.py` 遗留 | 移入 `_deprecated/auto_tag.py` | 2026-03-02 | ✅ 已完成 |
| `tag_validator.py` 未集成 | `workflow.py._phase_tag()` TAG 验证后插入（non-blocking） | 2026-03-02 | ✅ 已集成 |
| SCORE 阶段 subprocess 调用 cli.py | `workflow.py._phase_score()` 改为 `from cli import score_rules` | 2026-03-02 | ✅ 已完成 |
| 双状态冗余：`session.json.workflow` vs `workflow_state.json` | `session_manager.py` 删除 `workflow: Dict` 字段及相关方法；`cmd_status()` 改读 `workflow_state.json`；`from_dict()` 加字段过滤保兼容 | 2026-03-02 | ✅ 已彻底消除 |

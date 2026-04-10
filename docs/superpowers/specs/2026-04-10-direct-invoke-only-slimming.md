# PR Slimming: Direct-Invoke Only

## 目标

PR 分支只保留直调（`direct`）模式所需的文件和功能，彻底移除完整算子（`full`）模式相关的所有内容。预计将 PR 从 47K 行 135 文件缩减到约 25K 行 80 文件左右。

## 背景

`pr/ascendc-fusion-ops` 当前支持两种 invoke_mode：
- `full`：生成完整算子包（spec.json → design.md → ops-*/ 源码 → 算子测试）
- `direct`：生成单个 `.asc` 文件，用 `<<<>>>` 调用，快速 kernel 开发

用户反馈：现在 PR 只需要支持 `direct` 模式，`full` 模式相关的所有 scaffolding、agent、scripts 全部删除。`designer`、`implementer`、`compile_debugger`、`precision_debugger` 这四个核心 agent 要保留（kernel 代码生成和调试仍需要），`operator_catalog.json` 保留（作为参考算子查询）。

## 删除清单

### A. `teams/ascendc-fusion-ops-team/references/` (~3600 行)

**删除**：
- `workflows/new_operator.md` (~1127 行) — 完整算子工作流
- `workflows/modify_operator.md` (~230 行) — 改现有算子
- `guidelines/spec-guidelines.md` (~178 行) — spec.json 格式
- `guidelines/planning-guidelines.md` (~85 行) — 多 phase 规划
- `guidelines/design-template.md` (270 行) — 完整算子 design 模板
- `operator_cards/dynamic_mx_quant.md` (~1400 行) — 具体算子示例
- `process/hook_interface.md` (634 行) — Claude Code hooks，无引用
- `process/requirements_question_checklist.md` (173 行) — 需求问答，无引用
- `knowledge_cards/operator_classification_common.md` (267 行) — 算子分类，直调用不上

**保留**：
- `workflows/kernel_direct_invoke.md` — 核心
- `guidelines/design-guidelines.md` — 精简后
- `guidelines/coding-guidelines.md`（如有）
- `operator_cards/elewise_membase_template.md` — 一个简单模板留着
- `api_reference/` 全部
- `conventions/` 全部
- `templates/direct_invoke/` 全部
- `process/process_cards.md` — session context recovery
- `setup/` 全部
- `operator_catalog.json`

### B. `agents/ascendc-fusion-ops/`

**删除**：
- `ascendc-fusion-ops-spec-reviewer.md` — 无 spec.json
- `ascendc-fusion-ops-validator.md` — 无多文件包
- `ascendc-fusion-ops-architect.md` — 无架构变更审查场景
- `ascendc-fusion-ops-cross-reviewer.md` — full mode 产物一致性
- `ascendc-fusion-ops-knowledge.md` — 已标废弃

**保留**：
- `ascendc-fusion-ops-designer.md` （直调也需要设计）
- `ascendc-fusion-ops-implementer.md`
- `ascendc-fusion-ops-compile-debugger.md`
- `ascendc-fusion-ops-precision-debugger.md`
- `ascendc-fusion-ops-tester.md`（精简）

### `scripts/fusion_ops/`（删除约 7000 行）

**删除整个目录**：
- `scripts/fusion_ops/generate/` — kernel/tiling/op_def 代码生成
- `scripts/fusion_ops/gate/` — full 模式的多 gate 检查
- `scripts/fusion_ops/tests/test_generate*.py`、`test_gate*.py`

**保留**：
- `scripts/fusion_ops/knowledge/` — repo 模式的工具链
- `scripts/fusion_ops/knowledge_match.py`、`search_knowledge.py` 等
- `scripts/fusion_ops/exec_backend.py`（编译/cannsim 后端）
- `scripts/fusion_ops/precision_test.py`
- `scripts/fusion_ops/config.py`、`env.py`、`logger.py`
- `scripts/fusion_ops/gen_data.py`、`verify.py`
- 根级的 `__init__.py`

### `teams/ascendc-fusion-ops-team/CLAUDE.md` & AGENT.md

精简改写：
- 移除"模式 1（完整算子）"分支，只保留直调
- 移除模式 6（修改）、模式 7（架构审查）
- 移除已删 agent 的条目
- 移除 `new_operator.md` 的引用
- 通用规则改写为 direct-invoke 视角

### B. 保留项

| 类别 | 文件 |
|------|------|
| Workflows | `kernel_direct_invoke.md` |
| API refs | `api_reference/950/*.md`, `api_reference/910b/*.md` |
| Conventions | `conventions/950/*.md`, `conventions/910b/*.md`, `conventions/common/*.md` |
| Templates | `templates/direct_invoke/**` |
| Process | `process/process_cards.md` |
| Setup | `setup/setup_guide.md`（如有） |
| Catalog | `operator_catalog.json`（用户要求保留作参考） |
| Agents | `designer`, `implementer`, `compile-debugger`, `precision-debugger`, `tester` |
| Scripts | `exec_backend`, `precision_test*.py`, `config.py`, `env_check.py`, `knowledge/` |

## 预期效果

| 区域 | 当前 | 目标 | 减少 |
|------|------|------|------|
| references/ | ~16K 行 | ~9K 行 | -7K |
| agents/ | ~8.7K 行 | ~4.5K 行 | -4.2K |
| scripts/fusion_ops/ | ~11.5K 行 | ~4K 行 | -7.5K |
| CLAUDE.md/AGENT.md | ~1.7K 行 | ~1.2K 行 | -0.5K |
| tests/fusion_ops/ | ~4.3K 行 | ~2K 行 | -2.3K |
| **合计** | ~47K 行 | ~25K 行 | **-22K (-47%)** |

## 风险

1. `designer` / `implementer` 等保留 agent 里有 spec-reviewer 的交叉引用 → 改写
2. `workflows/kernel_direct_invoke.md` 里可能引用已删除的 guidelines → 改写或内嵌
3. `tests/fusion_ops/` 里的测试依赖已删除模块 → 同步删除或改写
4. `CLAUDE.md` 里 full-op 相关段落需要连带改写

## 实现策略

分 6 阶段：
1. Delete full-op workflows, guidelines, templates
2. Delete full-op agents (5 个)
3. Delete full-op scripts (generate/, gate/)
4. Delete related tests
5. Rewrite CLAUDE.md + AGENT.md
6. Fix remaining references in kept files

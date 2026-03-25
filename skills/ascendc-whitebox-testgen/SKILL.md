---
name: ascendc-whitebox-testgen
description: Ascend C 算子白盒测试用例生成系统。基于覆盖率驱动的白盒方法，从算子源码自动提取分支结构和边界条件，生成多维度覆盖矩阵用例。支持 low/medium/high 三档覆盖级别、ascend910b/ascend950 两个平台。触发场景：(1) "为 X 算子生成白盒测试用例" (2) "whitebox test generation" (3) "--whitebox 模式"。
---

## 概述

覆盖率驱动的白盒测试用例生成系统，由 5 个 Phase 组成：

- **Phase 0**: 需求交互（收集算子名、平台、覆盖档位）
- **Phase 1**: source-analyzer（LLM 结构化提取分支/阈值）
- **Phase 2**: rules-verifier（LLM 交叉验证规则）
- **Phase 3**: engine（确定性 Python 引擎生成用例）
- **Phase 4**: final-reviewer（LLM 最终审查）

---

## 完成标准

| 检查项 | 完成条件 |
|--------|---------|
| Phase 0 | 已确认算子名、平台、覆盖档位、parsed_info.json 已生成 |
| Phase 1 | `extra_rules.json` + `test_design.md` + `analysis_notes.md` 已写入 |
| Phase 2 | `verification_report.json` status 为 `"pass"` |
| Phase 3 | `test_cases.json` + `test_cases.csv` + `generation_summary.json` 已写入 |
| Phase 4 | `review_report.json` status 为 `"pass"` |

---

## Phase 0：需求交互

向用户展示系统能力并收集信息：

1. 算子名
2. 平台（ascend950 / ascend910b）
3. 覆盖档位（low / medium / high）
4. 源码路径（自动搜索或手动提供）
5. 自动从 `_def.cpp` 解析生成 `parsed_info.json`：

```bash
python -m scripts.engine.def_parser <def_file> -o <output>/parsed_info.json
```

详细流程参考：[`references/workflow.md`](references/workflow.md)

---

## Phase 1：Source Analysis

使用 Task tool 调度 source-analyzer 子 Agent，提示词模板：

```
references/prompts/source-analyzer.md
```

**输入**：源码 + `parsed_info.json` + `references/template/extra-rules-schema.json`
**输出**：`extra_rules.json` + `test_design.md` + `analysis_notes.md`

---

## Phase 2：Rules Verification

调度 rules-verifier 子 Agent，提示词模板：

```
references/prompts/rules-verifier.md
```

**关键**：rules-verifier 启动时会读取 `references/template/extra-rules-schema.json` 作为权威 Schema。

**输出**：`verification_report.json`
**循环**：验证不通过时重新调度 source-analyzer，最多 3 轮。

---

## Phase 3：Engine 执行

确定性 Python 引擎，无需 LLM。

```bash
python scripts/run.py \
  --extra_rules <path>/extra_rules.json \
  --parsed_info <path>/parsed_info.json \
  --output_dir <path>/ \
  --coverage low|medium|high \
  --seed 42
```

**输出文件**：
- `test_cases.json` — 完整用例
- `test_cases.csv` — CSV 格式（UTF-8 BOM，Excel 兼容）
- `generation_summary.json` — 生成统计

### 覆盖级别

| 级别 | 策略 | 预估用例数（15 分支算子） |
|------|------|--------------------------|
| `low` | 各维度独立（one-at-a-time） | ~200-300 |
| `medium` | Pairwise 交叉（IPO 算法） | ~600-900 |
| `high` | 全笛卡尔积 | ~2000-4000 |

---

## Phase 4：Final Review

调度 final-reviewer 子 Agent，提示词模板：

```
references/prompts/final-reviewer.md
```

**输入**：源码 + `test_cases.json` + `extra_rules.json` + `test_design.md` + `parsed_info.json`
**输出**：`review_report.json`（14 项一致性检查 + 源码交叉验证）

审查不通过时的修复路径：
- **路径 A**（规则问题）→ 回 Phase 1/2 重走
- **路径 B**（少量缺漏）→ final-reviewer 直接补充
- **路径 C**（源码路径未覆盖）→ 展示给用户决策

---

## 核心设计原则

| 原则 | 说明 |
|------|------|
| 覆盖率矩阵驱动 | 用例由 CoverageMatrix 确定性展开，非 LLM 创意 |
| 阈值自动展开 | LLM 提取阈值，引擎自动生成 v-1/v/v+1 等边界值 |
| Shape Propagation 显式规则 | 禁止克隆 x_shape，必须为可选输入指定传播规则 |
| 约束生成时应用 | dtype_constraints 在生成时检查，不后置过滤 |
| 编码公式驱动分支 | 从 tiling key 编码公式推导分支，REGISTER 宏交叉验证 |

---

## 资源文件

### 参考文档

| 文件 | 用途 |
|------|------|
| [`references/workflow.md`](references/workflow.md) | 5-Phase 编排流程详细说明 |
| [`references/prompts/source-analyzer.md`](references/prompts/source-analyzer.md) | Phase 1 子 Agent 提示词 |
| [`references/prompts/rules-verifier.md`](references/prompts/rules-verifier.md) | Phase 2 子 Agent 提示词 |
| [`references/prompts/check-interpreter.md`](references/prompts/check-interpreter.md) | OP_CHECK_IF 解释器提示词 |
| [`references/prompts/final-reviewer.md`](references/prompts/final-reviewer.md) | Phase 4 子 Agent 提示词 |

### 模板和 Schema

| 文件 | 用途 |
|------|------|
| [`references/template/extra-rules-schema.json`](references/template/extra-rules-schema.json) | extra_rules.json 权威 JSON Schema |
| [`references/template/test-design-template.md`](references/template/test-design-template.md) | test_design.md 模板 |
| [`references/template/analysis-notes-template.md`](references/template/analysis-notes-template.md) | analysis_notes.md 模板 |

### 可执行脚本

| 脚本 | 用途 |
|------|------|
| `scripts/run.py` | Phase 3 引擎入口 |
| `scripts/engine/` | 核心引擎模块（9 个 .py, ~2150 行） |

---

## 运行前提

- Python 3.10+
- 算子源码目录（op_host/ + op_kernel/）
- 无额外 pip 依赖（仅使用 stdlib）

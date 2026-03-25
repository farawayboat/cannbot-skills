# White-box Test Generation Workflow

## Overview

5-phase pipeline: **需求交互 → source-analyzer → rules-verifier → engine → final-reviewer**

Phase 0 收集用户需求，Phases 1-2 做 LLM 驱动的结构化提取，Phase 3 确定性引擎生成用例，Phase 4 一致性审查。

---

## Phase 0: 需求交互（Requirements Gathering）

用户进入工程时，MasterAgent 主动展示系统能力并收集必要信息。

### Step 0.1: 欢迎与能力介绍

向用户展示：
```
你好！我是 Ascend C 算子白盒测试用例生成系统。

我可以帮你：
- 从算子源码自动提取分支结构和边界条件
- 生成覆盖率驱动的白盒测试用例（支持 low/medium/high 三档覆盖级别）
- 支持 ascend910b 和 ascend950 两个平台

请告诉我你想为哪个算子生成测试用例？
```

### Step 0.2: 收集算子信息

用户给出算子名后，使用 `AskUserQuestion` tool 逐步收集信息。

**第一个问题（平台）**：
```
AskUserQuestion:
  question: "目标平台是哪个？"
  header: "平台"
  options:
    - label: "ascend950"
      description: "Ascend 950 平台 (arch35, regbase/DAG 范式)"
    - label: "ascend910b"
      description: "Ascend 910B 平台 (pipeline 范式)"
```

**第二个问题（覆盖档位）**：
```
AskUserQuestion:
  question: "测试覆盖档位选哪个？"
  header: "覆盖档位"
  options:
    - label: "medium (推荐)"
      description: "标准覆盖，pairwise 交叉，~600-900 用例（15 分支算子基准）"
    - label: "low"
      description: "快速验证，各维度独立，~200-300 用例"
    - label: "high"
      description: "全覆盖，全笛卡尔积，~2000-4000 用例（不在意用例数量时选）"
```

两个问题可以合并为一次 AskUserQuestion 调用（最多 4 个问题）。

**自动处理**（不需要问用户）：

| # | 信息 | 如何获取 |
|---|------|---------|
| 源码路径 | 自动搜索 `ops-math/`、`ops-nn/`、`ops-cv/`、`ops-transformer/` 中匹配算子名的目录。找不到则用 AskUserQuestion 提问。 |
| parsed_info.json | 从 `{source_dir}/op_host/*_def.cpp` 自动解析生成：`python -m engine.def_parser <def_file> -o result/{op_name}/parsed_info.json`。生成后向用户展示摘要。 |

### Step 0.3: 确认参数并启动

汇总收集到的信息，用 `AskUserQuestion` 做最终确认：
```
AskUserQuestion:
  question: "以下信息确认无误？\n- 算子: {op_name}\n- 平台: {platform}\n- 覆盖档位: {coverage_level}\n- 源码: {source_dir}\n- 输出: result/{op_name}/\n\n确认后开始 Phase 1 源码分析。"
  header: "确认"
  options:
    - label: "确认，开始"
      description: "进入 Phase 1 源码分析"
    - label: "需要修改"
      description: "返回修改上面的配置"
```

### Step 0.4: 自动生成 parsed_info.json

从 `_def.cpp` 文件解析生成：
```bash
python -m engine.def_parser {source_dir}/op_host/{op_name}_def.cpp \
  -o result/{op_name}/parsed_info.json
```

向用户展示解析结果摘要：
```
已从 _def.cpp 解析生成 parsed_info.json:
- Inputs:  7 个（x[REQUIRED], weight_scale[OPTIONAL], ...）
- Outputs: 2 个（y, scale）
- Attrs:   9 个（activate_left, quant_mode, dst_type, ...）
- Platforms: ascend910b, ascend950

请确认解析结果是否正确？
```

如用户发现解析有误（复杂 _def.cpp 可能有 regex 解析局限），可手动修正后继续。

用户确认后，设置变量并进入 Phase 1：
- `{op_name}` — 算子名
- `{platform}` — ascend910b | ascend950
- `{coverage_level}` — low | medium | high
- `{source_dir}` — 算子源码根目录
- `{parsed_info_path}` — parsed_info.json 路径
- `{output_dir}` — `result/{op_name}/`

### 平台对源码路径的影响

| 平台 | 源码特征 | kernel 文件 |
|------|---------|------------|
| ascend910b | `op_kernel/<op>.cpp` + `<op>.h` | pipeline 范式 |
| ascend950 | `op_kernel/<op>_apt.cpp` + `<op>_regbase.h` 或 `<op>_dag.h` | regbase/DAG 范式，arch35/ 子目录 |

source-analyzer 需要根据平台选择正确的源文件。

---

## Prerequisites（Phase 0 完成后自动满足）

- `parsed_info.json` 已确认存在
- 算子源码路径已确认（op_host/ + op_kernel/）
- `references/template/extra-rules-schema.json` 在工程内

---

## Phase 1: Source Analysis (source-analyzer, Opus)

### Step 1.1: Dispatch source-analyzer

Task prompt template with variable slots: `{source_dir}`, `{parsed_info_path}`, `{output_dir}`

```
Agent:   source-analyzer (Opus)
Inputs:
  - {source_dir}/op_host/         — tiling source code (primary extraction target)
  - {source_dir}/op_kernel/       — kernel source code (validation + supplementary extraction)
  - {parsed_info_path}            — parsed_info.json
  - references/template/extra-rules-schema.json  — schema reference
Outputs:
  - {output_dir}/extra_rules.json       — branch-centric rules with thresholds
  - {output_dir}/test_design.md         — per-branch test strategy for human review
  - {output_dir}/analysis_notes.md      — observations (human-only, not consumed by engine)
```

The agent performs structured extraction:
- Scans tiling code for `if`/`switch`/comparison ops → `branch_split` thresholds
- Scans tiling code for division/`CeilDiv` ops → `divisor` thresholds
- Scans tiling code for `RoundUp`/alignment ops → `alignment` thresholds
- Validates kernel code: every kernel branch on `tilingData` members must trace back to a tiling threshold
- Identifies free attrs per branch (unfixed attrs after trigger condition is applied)
- Identifies `optional_validity` (which optional inputs are expected present/absent per branch)
- Writes `shape_propagation` rules (explicit rule per optional input; NEVER clone x_shape)

---

## Phase 2: Rules Verification (rules-verifier, Opus)

### Step 2.1: Dispatch rules-verifier

```
Agent:   rules-verifier (Opus)
Inputs:
  - {source_dir}/op_host/         — tiling source code
  - {source_dir}/op_kernel/       — kernel source code
  - {output_dir}/extra_rules.json
  - {output_dir}/test_design.md
  - {parsed_info_path}
Outputs:
  - {output_dir}/verification_report.json   — check results with pass/fail per check
  - {output_dir}/extra_rules.json           — may be corrected in-place
  - {output_dir}/test_design.md             — may be corrected in-place
```

The agent runs 9 verification checks:
1. Schema conformance — extra_rules.json matches schema
2. `registered_keys` completeness — all trigger keys are in `registered_keys`, no orphans
3. Trigger condition validity — attrs/dtypes referenced in conditions exist in `parsed_info`
4. Threshold completeness — every `if`/comparison/division/alignment in source has a threshold
5. Shape propagation completeness — every optional input has a `shape_propagation` rule
6. `free_attrs` consistency — values are valid per `parsed_info`
7. `test_design.md` alignment — branch count and threshold count match `extra_rules.json`
8. Constraint consistency — no impossible attr/dtype combinations
9. Negative trigger sanity — valid field names and supported mutation types

`verification_report.json` status field is either `"pass"` or `"fail"`.

### Step 2.2: Fix loop (max 3 iterations)

If `verification_report.json` status is not `"pass"`:
1. Re-dispatch source-analyzer with the verification report as corrections input
2. Re-dispatch rules-verifier (Step 2.1)
3. Repeat up to 3 iterations total

If status is still not `"pass"` after 3 iterations: escalate to human with the latest `verification_report.json` and halt pipeline.

### Step 2.3: Human confirmation gate

Phase 2 通过后，向用户展示 **已验证的** `test_design.md` 中的关键信息：
- 第一章：AI 对算子的理解（tiling 路由、kernel 分支）
- 第二章：用例分布全景（分支分配表、预算总计）

然后用 `AskUserQuestion` 确认：
```
AskUserQuestion:
  question: "test_design.md 已通过 AI 验证，请确认以上设计是否合理？"
  header: "测试设计"
  options:
    - label: "确认，继续生成"
      description: "进入 Phase 3 引擎生成用例"
    - label: "有问题，需要修改"
      description: "请在备注中说明问题，将回到 Phase 1 重新分析"
```

如果用户选择"有问题"：
- 将反馈作为修正输入重新调度 source-analyzer
- 重新走 Phase 2 验证
- 回到 Step 2.3

**全自动模式**：跳过确认，直接进入 Phase 3。

---

## Phase 3: Engine Execution (deterministic Python)

### Step 3.1: Run engine

```bash
python run.py \
  --parsed_info {parsed_info_path} \
  --extra_rules {output_dir}/extra_rules.json \
  --output_dir {output_dir} \
  --coverage low|medium|high \
  --seed 42
```

Coverage level determines expansion strategy per branch:

| Level | Intra-branch expansion | Est. cases (15-branch op) |
|-------|----------------------|---------------------------|
| `low` | One-at-a-time (each dimension independent, no cross) | ~200–300 |
| `medium` | Pairwise cross (all-pairs IPO algorithm) | ~600–900 |
| `high` | Full Cartesian product | ~2000–4000 |

The engine:
1. Expands thresholds → boundary shape values per branch
2. Constructs `CoverageMatrix` per branch (dimensions: shape, free attrs, optional combos)
3. Expands matrix using the configured coverage level
4. Appends interior random cases per branch (seeded, reproducible)
5. Appends data range cases (6 patterns × representative shapes)
6. Appends negative cases (one per `negative_trigger`)
7. Deduplicates (key = shape + dtype_map + attrs + optional_combo; data_range not in key)
8. Validates generated keys against `registered_keys` whitelist (warns, does not drop)
9. Writes output files

Output files:
- `{output_dir}/test_cases.json`
- `{output_dir}/test_cases.csv`
- `{output_dir}/generation_summary.json`

### Step 3.2: Check output

Read `generation_summary.json` and verify:
- `total` case count is within expected bounds for the chosen coverage level
- `registered_key_warnings` is empty (if non-empty, review before proceeding)
- `warnings` list — non-fatal but should be reviewed before dispatching final-reviewer

If `registered_key_warnings` is non-empty: surface to user and ask whether to proceed.

---

## Phase 4: Engine Review (final-reviewer, Opus)

### Step 4.1: Dispatch final-reviewer

```
Agent:   final-reviewer (Opus)
Inputs:
  - {source_dir}/op_host/         — tiling source code
  - {source_dir}/op_kernel/       — kernel source code
  - {output_dir}/test_cases.json
  - {output_dir}/extra_rules.json
  - {output_dir}/test_design.md
  - {parsed_info_path}
Outputs:
  - {output_dir}/review_report.json
```

final-reviewer **同时读源码和最终用例**，做"用例 vs 源码"的交叉验证。与 Phase 2 的区别：Phase 2 审查中间产物（rules 是否完整），Phase 4 审查最终产物（用例是否真正覆盖源码路径）。

The agent runs 9 checks,分两类：

**一致性检查（rules vs test_cases）：**
1. Branch coverage — every tiling key in branches[] has >= 1 test case
2. Threshold coverage — every expanded boundary value appears in at least one case's shape
3. Dtype coverage — all trigger dtypes represented
4. Optional input coverage — each optional has enabled + disabled cases
5. Negative case coverage — every negative_trigger has EXPECT_FAIL case
6. Shape propagation correctness — optional shapes follow rules (no cloning)

**源码交叉验证（source vs test_cases）：**
7. 源码路径覆盖 — 对照源码 if/switch 分支，确认每条代码路径至少有一个用例能命中
8. 遗漏阈值检测 — 扫描源码中的常量/比较，检查是否有 rules 和 Phase 2 都漏掉的阈值
9. 边界充分性 — 源码中的关键阈值（fullLoad、blockSize 等）是否在用例的 shape 中被 ±1 覆盖

### Step 4.2: Interpret review

Read `review_report.json`:

- **All checks pass** (`status: "pass"`): pipeline complete. Surface `generation_summary.json` statistics to user.

- **Issues found** (`status: "issues_found"`): 根据问题类型选择修复路径：

  **路径 A：规则问题 → 回 Phase 1/2 重走**
  适用于：一致性检查发现的缺分支（check 1）、缺阈值（check 2）、缺 dtype（check 3）、shape propagation 错误（check 6），以及源码交叉验证发现的遗漏阈值（check 8）、边界不充分（check 9）。
  根因在 extra_rules.json 不完整，重跑引擎不会改变结果。
  → 将 review_report 反馈给 source-analyzer 修正 extra_rules.json → Phase 2 重新验证 → Phase 3 重跑引擎 → Phase 4 重新审查

  **路径 B：直接修补最终用例**
  适用于：少量可选输入覆盖缺失（check 4）、少量负例缺失（check 5）。
  如果只差几个 case，让 final-reviewer 直接生成补充用例追加到 test_cases.json，比走完整流程更高效。
  → final-reviewer 输出补充用例 → 追加到 test_cases.json → 重新审查

  **路径 C：源码路径未覆盖 → 向用户展示**
  适用于：源码路径覆盖检查（check 7）发现有代码路径没有对应用例。
  可能是 rules 提取遗漏（走路径 A），也可能是该路径确实不需要测试（由用户判断）。
  → 展示未覆盖路径的源码位置，由用户决定是否需要补充

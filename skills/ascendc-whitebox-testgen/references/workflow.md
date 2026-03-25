# White-box Pytest Test Generation Workflow

## Overview

6-step pipeline: **用户输入 → 源码分析 → 交叉验证 → 参数枚举 → pytest 生成 → 最终审查**

## 产物流转

```
Step 1  用户输入算子路径、平台、覆盖档位
           │
Step 2  子 agent 并行分析源码
           ├─→ dimensions.json    （维度定义，引擎消费）
           └─→ test_design.md     （人可读设计文档）
           │
Step 3  verifier 子 agent 交叉验证
           └─→ verification_report.json
           │    fail → 回 Step 2 修正，最多 3 轮
           │
Step 4  run.py 调用 enumerator
           └─→ params.json        （参数组合列表）
           │
Step 5  主 Claude 生成 pytest
           └─→ test_{op_name}.py  （可直接 pytest 执行）
           │
Step 6  reviewer 子 agent 审查
           └─→ review_report.json
```

## Step 1: 用户输入

收集以下信息：
- 算子源码路径
- 目标平台（如 ascend950）
- 覆盖档位（low / medium / high）

## Step 2: 源码分析

派多个子 agent 并行读取算子源码（tiling 代码、kernel 代码、torch 接口等），提取源码事实后归纳测试维度。

**输入**：算子源码文件
**输出**：
- `dimensions.json` — 维度定义（groups 格式，引擎消费）
- `test_design.md` — 人可读的测试设计文档

参考提示词：`references/prompts/source-analyzer.md`

## Step 3: 交叉验证

派独立的 verifier 子 agent，对照源码验证 dimensions.json 和 test_design.md 的正确性。

**输入**：dimensions.json + test_design.md + 源码路径
**输出**：`verification_report.json`（status: pass/fail）

status 为 fail 时回 Step 2 修正，最多 3 轮。

参考提示词：`references/prompts/verifier.md`

## Step 4: 参数枚举

调用 enumerator 引擎展开参数组合。

```bash
python scripts/run.py \
  --dimensions <path>/dimensions.json \
  --output_dir <path>/ \
  --coverage medium \
  --seed 42
```

**输入**：dimensions.json
**输出**：`params.json`（参数组合列表，每个元素是一个 dict）

## Step 5: Pytest 生成

主 Claude 读取 params.json、reference 实现、torch 接口信息，生成完整的可执行 pytest 文件。

**输入**：params.json + reference 实现 + 接口信息
**输出**：`test_{op_name}.py`

要求：
- 可直接 `pytest test_{op_name}.py` 执行
- PARAMS 列表内嵌在代码中
- 包含 reference 实现（复用已有或自行编写）
- 使用 `torch.testing.assert_close` 做精度对比
- 使用 `is_valid_combo()` 过滤不合法的参数组合（如 round_mode 与 dst_type 的约束）

## Step 6: 最终审查

派独立的 reviewer 子 agent 审查生成的 pytest 文件。

**输入**：test_{op_name}.py + dimensions.json + params.json + 源码路径
**输出**：`review_report.json`

参考提示词：`references/prompts/reviewer.md`

## 最终产物

```
result/{op_name}/
├── dimensions.json          # Step 2
├── test_design.md           # Step 2
├── verification_report.json # Step 3
├── params.json              # Step 4
├── test_{op_name}.py        # Step 5
└── review_report.json       # Step 6
```

## 覆盖级别

| 级别 | 策略 | 说明 |
|------|------|------|
| `low` | 各维度独立（one-at-a-time） | 最少组合，快速冒烟 |
| `medium` | Pairwise（IPO 算法） | 任意两维的值对至少出现一次 |
| `high` | 全笛卡尔积 | 所有组合，最完整 |

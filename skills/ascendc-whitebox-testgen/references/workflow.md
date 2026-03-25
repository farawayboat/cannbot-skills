# White-box Pytest Test Generation Workflow

## Overview

6-step pipeline: **用户输入 → 源码分析 → 交叉验证 → 参数枚举 → 组合审查 → pytest 生成**

## 产物流转

```
Step 1  用户输入算子路径、平台、覆盖档位
           │
Step 2  子 agent 并行分析源码
           ├─→ dimensions.json    （维度定义 + constraints，引擎消费）
           └─→ test_design.md     （人可读设计文档）
           │
Step 3  test-design-checker 子 agent 交叉验证
           └─→ verification_report.json
           │    fail → 回 Step 2 修正，最多 3 轮
           │
Step 4  run.py 调用 enumerator（消费 dimensions + constraints）
           └─→ params.json        （过滤后的参数组合列表）
           │
Step 5  result-checker 子 agent 审查 params.json
           └─→ review_report.json
           │    fail → 检查 constraints 是否遗漏，回 Step 2 或 Step 4 修正
           │
Step 6  主 Claude 生成 pytest
           └─→ test_{op_name}.py  （可直接 pytest 执行）
```

## Step 1: 用户输入

从用户消息中提取以下信息，缺失项主动询问（一次性问完）：

- **算子源码路径**（必选，无默认值）
- **目标平台**（可选，默认 ascend950）
- **覆盖档位**（可选，默认 medium）
  - low：常见网络 shape，~10-30 组合，快速冒烟
  - medium：Pairwise 组合 + 常见网络 shape，~100-300 组合，日常回归
  - high：全笛卡尔积 + 常见网络 shape，~1000+ 组合，全量覆盖
- **输出目录**（可选，默认 `./whitebox_result/{op_name}/`）

用户明确说"用默认值"或不想选时，使用默认值。
向用户声明输出目录："结果将输出到 `./whitebox_result/{op_name}/`，如需修改请告知。"

确认平台后声明平台参数：
- ascend910b：48 核 (AIV)，192 KB UB
- ascend950：64 核 (AIV)，240 KB UB

用户可自定义修改。写入 dimensions.json：`platform_cores` + `platform_ub_kb`。

## Step 2: 源码分析 + 用户确认

派多个子 agent 并行读取算子源码（tiling 代码、kernel 代码、torch 接口等），提取源码事实后归纳测试维度。

**输入**：算子源码文件
**输出**：
- `dimensions.json` — 维度定义 + constraints + low_configs（引擎消费）
- `test_design.md` — 人可读的测试设计文档

**输出后向用户展示 test_design.md**，重点确认：
1. 第 4 节 group 摘要和 shape 范围是否合理
2. 第 5 节未确认项——用户逐条决定：忽略/补充信息/需要额外测试

用户确认后才进入 Step 3。

参考提示词：`references/prompts/code-analyzer.md`

## Step 3: 交叉验证 + 用户确认

派独立的 test-design-checker 子 agent，对照源码验证 dimensions.json 和 test_design.md 的正确性。

**输入**：dimensions.json + test_design.md + 源码路径
**输出**：`verification_report.json`（status: pass / fail / pass_with_warnings）

**处理流程**：
1. fail 项 → 必须修正，回 Step 2，最多 3 轮
2. warn 项 → 逐条判断是否修正，将结论写入 test_design.md 的"验证结论"节
3. 将 verification_report 摘要更新到 test_design.md
4. **停下来等用户确认 test_design.md 和 dimensions.json**
5. 用户确认后才能进入 Step 4

参考提示词：`references/prompts/test-design-checker.md`

## Step 4: 参数枚举

调用 enumerator 引擎展开参数组合。引擎会读取 constraints 并自动过滤不合法的组合。

```bash
python scripts/run.py \
  --dimensions <path>/dimensions.json \
  --output_dir <path>/ \
  --coverage medium \
  --seed 42
```

**输入**：dimensions.json（含 dimensions + constraints）
**输出**：`params.json`（过滤后的参数组合列表）

## Step 5: 组合审查

派独立的 result-checker 子 agent，审查 params.json 中的参数组合是否合法、完整。

**输入**：params.json + dimensions.json + 源码路径
**输出**：`review_report.json`

参考提示词：`references/prompts/result-checker.md`

## Step 6: Pytest 生成

主 Claude 读取 params.json、reference 实现、接口信息，生成完整的可执行 pytest 文件。params.json 到这一步已经是干净的（经过引擎 constraints 过滤 + reviewer 审查）。

**输入**：params.json + reference 实现 + 接口信息
**输出**：`test_{op_name}.py`

参考提示词：`references/prompts/pytest-generator.md`

## 最终产物

```
whitebox_result/{op_name}/
├── dimensions.json          # Step 2
├── test_design.md           # Step 2
├── verification_report.json # Step 3
├── params.json              # Step 4
├── review_report.json       # Step 5
└── test_{op_name}.py        # Step 6
```

## 覆盖级别

| 级别 | 策略 | 说明 |
|------|------|------|
| `low` | 各维度独立（one-at-a-time） | 最少组合，快速冒烟 |
| `medium` | Pairwise（IPO 算法） | 任意两维的值对至少出现一次 |
| `high` | 全笛卡尔积 | 所有组合，最完整 |

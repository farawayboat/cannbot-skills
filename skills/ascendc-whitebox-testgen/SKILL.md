---
name: ascendc-whitebox-testgen
description: Ascend C 算子白盒 Pytest 用例生成系统。分析算子源码提取参数维度，自动枚举参数组合，生成可直接 pytest 执行的测试文件。支持 low/medium/high 三档覆盖级别。触发场景：(1) "为 X 算子生成 pytest 用例" (2) "whitebox test generation" (3) "生成白盒测试"。
---

## 概述

AI 驱动的白盒 Pytest 用例生成系统，6 步工作流程：

1. **Step 1**: 用户输入（算子路径、平台、覆盖档位）
2. **Step 2**: 并行分析源码 → `dimensions.json` + `test_design.md`
3. **Step 3**: 交叉验证 → `verification_report.json`
4. **Step 4**: 枚举参数组合 → `params.json`
5. **Step 5**: 生成完整可执行 `test_{op_name}.py`
6. **Step 6**: 最终审查 → `review_report.json`

详细流程参考：[`references/workflow.md`](references/workflow.md)

---

## Step 2：并行分析源码

派多个子 agent 并行分析算子源码（tiling 代码、kernel 代码、torch 接口等），先提取源码事实，再归纳测试维度。

输出：`dimensions.json` + `test_design.md`

参考提示词：`references/prompts/source-analyzer.md`

---

## Step 3：交叉验证

派独立的 verifier 子 agent，对照源码验证 dimensions.json。

fail 时回 Step 2 修正，最多 3 轮。

参考提示词：`references/prompts/verifier.md`

---

## Step 4：枚举参数组合

```bash
python scripts/run.py \
  --dimensions <path>/dimensions.json \
  --output_dir <path>/ \
  --coverage medium --seed 42
```

---

## Step 5：生成 pytest

读取 params.json + reference + 接口信息，生成 `test_{op_name}.py`。

要求：
- 可直接 `pytest` 执行（需 NPU + torch_npu）
- PARAMS 列表内嵌
- 包含 reference 实现
- 使用 `torch.testing.assert_close` 精度对比
- 使用 `is_valid_combo()` 过滤不合法的参数组合

---

## Step 6：最终审查

派独立的 reviewer 子 agent 审查 pytest 文件。

参考提示词：`references/prompts/reviewer.md`

---

## dimensions.json 格式

每个 group 代表一个测试关注点，维度有两种格式：

**枚举列表**（离散值）：
```json
{
  "id": "static_quant_int32",
  "description": "静态量化 + int32 输入的约束组合",
  "based_on": ["quant_mode=static 要求 x=int32"],
  "dimensions": {
    "dst_type": [2, 34, 35, 36, 40, 41],
    "bias_dtype": ["none", "int32", "float32"],
    "has_activation_scale": [false, true]
  }
}
```

**阈值/范围定义**（数值边界）：
```json
{
  "id": "fullload_boundary",
  "description": "fullload vs not-fullload 边界测试",
  "based_on": ["outDimy <= 5120 决定 fullload"],
  "constraints": ["outDimy = x_last / 2"],
  "dimensions": {
    "x_dtype": ["float16", "bfloat16"],
    "D": {"thresholds": [{"value": 5120, "type": "branch_split"}], "min": 2, "max": 65536}
  }
}
```

阈值类型：`branch_split`（v-1,v,v+1）、`alignment`（k*v-1,k*v）、`divisor`（k*v,k*v+1）

---

## 资源文件

| 文件 | 用途 |
|------|------|
| `references/workflow.md` | 6 步流程说明 |
| `references/prompts/source-analyzer.md` | Step 2 分析提示词 |
| `references/prompts/verifier.md` | Step 3 验证提示词 |
| `references/prompts/reviewer.md` | Step 6 审查提示词 |
| `scripts/run.py` | Step 4 CLI 入口 |
| `scripts/engine/enumerator.py` | 参数枚举器 |

---

## 运行前提

- Python 3.10+
- 算子源码（tiling 代码 + kernel 代码，或 torch 接口）
- 无额外 pip 依赖（仅 stdlib）

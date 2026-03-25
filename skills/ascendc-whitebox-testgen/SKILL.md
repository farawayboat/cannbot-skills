---
name: ascendc-whitebox-testgen
description: Ascend C 算子白盒 Pytest 用例生成系统。分析算子源码提取参数维度，自动枚举参数组合，生成可直接 pytest 执行的测试文件。支持 low/medium/high 三档覆盖级别。触发场景：(1) "为 X 算子生成 pytest 用例" (2) "whitebox test generation" (3) "生成白盒测试"。
---

## 概述

AI 驱动的白盒 Pytest 用例生成系统，6 步工作流程：

1. **Step 1**: 用户输入（算子路径、平台、覆盖档位）
2. **Step 2**: 子 agent 并行分析源码 → `dimensions.json` + `test_design.md`
3. **Step 3**: verifier 子 agent 交叉验证 → `verification_report.json`
4. **Step 4**: enumerator 枚举参数组合 → `params.json`
5. **Step 5**: 生成完整可执行 `test_{op_name}.py`
6. **Step 6**: reviewer 子 agent 最终审查 → `review_report.json`

---

## Step 2：并行分析源码

派 2-3 个子 agent 并行（Agent tool, subagent_type="general-purpose"）：

- **Agent A（tiling）**: op_host/*_tiling*.cpp, config/*.ini → 阈值、分支条件、key 编码
- **Agent B（kernel）**: op_kernel/arch35/*.h → 内部分支、dtype 处理
- **Agent C（接口）**: _def.cpp 或 torch_ops_extension/csrc/ → dtype 组合、属性、shape 规则

合并输出：`dimensions.json` + `test_design.md`

参考提示词：`references/prompts/source-analyzer.md`

---

## Step 3：交叉验证

派 1 个 verifier 子 agent（独立视角）。

参考提示词：`references/prompts/verifier.md`

fail 时回 Step 2 修正，最多 3 轮。

---

## Step 4：枚举参数组合

```bash
python scripts/run.py \
  --dimensions result/{op}/dimensions.json \
  --output_dir result/{op}/ \
  --coverage medium --seed 42
```

---

## Step 5：生成 pytest

主 Claude 读取 params.json + reference + 接口信息，生成 `test_{op_name}.py`。

要求：
- 可直接 `pytest` 执行（需 NPU + torch_npu）
- PARAMS 列表内嵌
- 包含 reference 实现
- `torch.testing.assert_close` 精度对比

---

## Step 6：最终审查

派 1 个 reviewer 子 agent。参考提示词：`references/prompts/reviewer.md`

---

## dimensions.json 格式

```json
{
  "groups": [
    {"id": "path_a", "dimensions": {"x_dtype": ["fp16"], "D": {"thresholds": [...], "min": 2, "max": 10240}}},
    {"id": "path_b", "dimensions": {"x_dtype": ["int32"], "D": {"thresholds": [...], "min": 10242, "max": 65536}}}
  ],
  "coverage": "medium"
}
```

维度值两种写法：
- 枚举列表：`["float16", "bfloat16"]`
- 阈值/范围：`{"thresholds": [...], "min": N, "max": N, "alignment": N}`

阈值类型：`branch_split`（v-1,v,v+1）、`alignment`（k*v-1,k*v）、`divisor`（k*v,k*v+1）

---

## 资源文件

| 文件 | 用途 |
|------|------|
| `references/prompts/source-analyzer.md` | Step 2 分析提示词 |
| `references/prompts/verifier.md` | Step 3 验证提示词 |
| `references/prompts/reviewer.md` | Step 6 审查提示词 |
| `references/workflow.md` | 流程说明 |
| `scripts/run.py` | Step 4 CLI 入口 |
| `scripts/engine/enumerator.py` | 参数枚举器（~270 行） |

---

## 运行前提

- Python 3.10+
- 算子源码（op_host/ + op_kernel/ 或 torch_ops_extension/）
- 无额外 pip 依赖（仅 stdlib）

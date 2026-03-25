---
name: ascendc-whitebox-testgen
description: Ascend C 算子白盒 Pytest 用例生成系统。分析算子源码提取参数维度，自动枚举参数组合，生成可直接 pytest 执行的测试文件。支持 low/medium/high 三档覆盖级别。触发场景：(1) "为 X 算子生成 pytest 用例" (2) "whitebox test generation" (3) "生成白盒测试"。
---

## 概述

AI 驱动的白盒 Pytest 用例生成系统，6 步工作流程：

1. **Step 1**: 用户输入（算子路径、平台、覆盖档位）
2. **Step 2**: 并行分析源码 → `dimensions.json` + `test_design.md`
3. **Step 3**: 交叉验证 → `verification_report.json`
4. **Step 4**: 枚举参数组合（含 constraints 过滤）→ `params.json`
5. **Step 5**: 审查参数组合 → `review_report.json`
6. **Step 6**: 生成 `test_{op_name}.py`

详细流程参考：[`references/workflow.md`](references/workflow.md)

---

## Step 1：输入收集

从用户消息中提取以下信息。如果用户已经提供了，直接使用；如果缺失，**主动询问**：

| 输入 | 必选/可选 | 询问方式 | 默认值 |
|------|----------|---------|--------|
| **算子源码路径** | 必选 | "请提供算子源码路径" | 无（必须提供） |
| **目标平台** | 可选 | "目标平台是？（如 ascend950）" | ascend950 |
| **覆盖档位** | 可选 | "覆盖档位选哪个？low / medium / high" | medium |
| **输出目录** | 可选 | — | `./whitebox_result/{op_name}/` |

输出目录默认在用户当前工作目录下创建 `whitebox_result/{op_name}/`。声明方式："结果将输出到 `./whitebox_result/{op_name}/`，如需修改请告知。"

### 平台参数

确认平台后，向用户声明将使用的平台参数：

| 平台 | 默认核数 (AIV) | 默认 UB 大小 |
|------|--------------|-------------|
| ascend910b | 48 | 192 KB |
| ascend950 | 64 | 240 KB |

声明方式："目标平台 ascend950，将使用 64 核 (AIV)、240KB UB。如果实际环境不同请告知。"

用户可以自定义修改核数和 UB 大小。参数写入 dimensions.json：
- `"platform_cores": 64` — 分核相关的重要参考常量。只有源码中直接以 coreNum 作为比较边界时，才作为 branch_split 阈值；多轴联合分核等复杂场景需要 Claude 根据实际 tiling 逻辑判断
- `"platform_ub_kb": 240` — 供分析时判断 UB 切分行为

### 覆盖档位说明

在询问时向用户展示：

| 档位 | 策略 | 组合数量级 | 适用场景 |
|------|------|----------|---------|
| **low** | 每个代码分支的常见网络 shape（如 LLaMA/GPT/Mixtral 等） | 最少（~10-30） | 快速冒烟、验证常见场景 |
| **medium** | Pairwise 组合 + 常见网络 shape | 中等（~100-300） | 日常回归测试 |
| **high** | 全笛卡尔积 + 常见网络 shape | 最多（~1000+） | 全量覆盖、发版前 |

所有档位都包含常见网络 shape（`low_configs`）。low 只跑这些；medium/high 在此基础上叠加组合展开。

### 收集流程

```
IF 用户消息中包含算子路径 + 平台 + 档位:
    直接进入 Step 2
ELSE:
    询问缺失项（一次性问完，不要一个一个问）
    等用户回复后再进入 Step 2

    如果用户明确说"用默认值"或不想选:
        平台 → ascend950
        档位 → medium
```

---

## Step 2：并行分析源码

**执行方式**：派 2-3 个子 agent 并行（用 Agent tool），每个 agent 读一类源码文件，返回结构化分析结果。主 Claude 合并结果生成最终产物。

- Agent A：读 tiling 代码 → 阈值、分支、key 编码
- Agent B：读 kernel 代码 → 内部分支、dtype 处理
- Agent C：读 torch 接口或 _def → dtype 组合、属性、shape
- Agent D：用 WebSearch 搜索该算子常见的网络使用场景和 shape 配置 → low_configs。搜不到则由主 Claude 根据算子语义自行推断

**主 Claude 合并后输出**：`dimensions.json`（含 constraints + low_configs）+ `test_design.md`

**输出后向用户展示 test_design.md**，特别是：
- 第 4 节（测试关注点）的 group 摘要和 shape 范围
- 第 5 节（未确认项）——逐条询问用户是否同意忽略，或提供补充信息

用户确认后才进入 Step 3。如果用户对未确认项有意见，按用户意见调整 dimensions.json 后重新展示。

参考提示词：`references/prompts/code-analyzer.md`

---

## Step 3：交叉验证 + 用户确认

**执行方式**：派 1 个独立子 agent（不复用 Step 2 的 agent，确保独立视角）。将 dimensions.json + test_design.md + 源码路径传给子 agent。

子 agent 输出 `verification_report.json`。

**处理验证结果**：
1. **fail 项**：必须修正，回 Step 2 重新分析，最多 3 轮
2. **warn 项**：逐条判断是否需要修正，将结论写入 test_design.md 的"验证结论"节
3. **pass 项**：无需处理

**修正完成后，将 verification_report 的摘要和处理决定更新到 test_design.md，然后停下来等用户确认**：

> "Step 3 验证完成。verification_report 状态为 {status}。
> - {N} 项 pass，{M} 项 warn（已处理），{K} 项 fail（已修正）。
> 请检视 test_design.md 和 dimensions.json，确认后继续 Step 4。"

**用户确认后才能进入 Step 4。**

参考提示词：`references/prompts/test-design-checker.md`

---

## Step 4：枚举参数组合

**执行方式**：主 Claude 直接调用 Bash 运行脚本。

```bash
python scripts/run.py \
  --dimensions <path>/dimensions.json \
  --output_dir <path>/ \
  --coverage medium --seed 42
```

---

## Step 5：审查参数组合

**执行方式**：派 1 个独立子 agent。将 params.json + dimensions.json + 源码路径传给子 agent。

子 agent 输出 `review_report.json`。fail 时检查 constraints 是否遗漏，回 Step 2 或 Step 4 修正。

参考提示词：`references/prompts/result-checker.md`

---

## Step 6：生成 pytest

**执行方式**：主 Claude 直接执行（需要完整上下文来写代码，不适合子 agent）。

读取 params.json + reference + 接口信息，生成 `test_{op_name}.py`。生成后验证：先 `py_compile` 再 `pytest --collect-only`。

参考提示词：`references/prompts/pytest-generator.md`

---

## dimensions.json 格式

每个 group 代表一个测试关注点，支持两种维度格式和结构化 constraints：

```json
{
  "id": "static_quant_int32",
  "description": "静态量化 + int32 输入的约束组合",
  "based_on": ["quant_mode=static 要求 x=int32"],
  "constraints": [
    {"requires": {"x_dtype": "int32", "quant_mode": "static"}},
    {"if": {"dst_type": [2, 35, 36]}, "then": {"round_mode": ["rint"]}},
    {"if": {"dst_type": [34]}, "then": {"round_mode": ["round"]}}
  ],
  "dimensions": {
    "dst_type": [2, 34, 35, 36, 40, 41],
    "round_mode": ["rint", "round", "floor", "ceil", "trunc"],
    "D": {"thresholds": [{"value": 5120, "type": "branch_split"}], "min": 2, "max": 65536}
  }
}
```

**维度格式**：枚举列表 `[...]` 或阈值定义 `{"thresholds": [...], "min", "max"}`

**constraints 格式**（引擎自动过滤）：
- `{"if": {"dst_type": [2]}, "then": {"round_mode": ["rint"]}}` — 条件约束
- `{"requires": {"x_dtype": "int32", "quant_mode": "static"}}` — 必须同时满足
- 纯文本字符串 — 仅文档用途，引擎跳过

---

## 资源文件加载指引

以下文件按需加载，不要一次全部读入。每个 Step 只读对应的 prompt：

| 文件 | 何时加载 | 用途 |
|------|----------|------|
| `references/workflow.md` | 首次使用 skill 时 | 6 步流程全景 |
| `references/prompts/code-analyzer.md` | Step 2 开始前 | 源码分析提示词 |
| `references/prompts/test-design-checker.md` | Step 3 开始前 | 验证提示词 |
| `references/prompts/result-checker.md` | Step 5 开始前 | 审查提示词 |
| `references/prompts/pytest-generator.md` | Step 6 开始前 | pytest 生成提示词 |
| `scripts/run.py` | Step 4 执行时 | CLI 入口 |
| `scripts/engine/enumerator.py` | 不需要手动读 | 由 run.py 调用 |

---

## 运行前提

- Python 3.10+
- 算子源码（tiling 代码 + kernel 代码，或 torch 接口）
- 无额外 pip 依赖（仅 stdlib）

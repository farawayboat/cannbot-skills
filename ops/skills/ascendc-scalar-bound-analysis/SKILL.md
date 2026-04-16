---
name: ascendc-scalar-bound-analysis
description: >-
  针对判定为"SCALAR BOUND"的算子，按算子类型加载对应的分析方法和优化策略。
  当前支持 conv2d 和 fused_infer_attention_score 算子，其他算子规划中。
  **仅分析 kernel 侧代码**，不涉及 host 侧 tiling 计算。
  当用户提到"scalar bound 分析"、"scalar bound 优化"、"标量瓶颈优化"、"scalar 优化策略"时使用。
---

# Scalar Bound 性能优化分析

接收 `pipeline-bound-analysis` 的报告（判定为"SCALAR BOUND"），根据**算子类型**加载对应的分析方法（`reference/<op_id>/`），结合算子**kernel 侧源码**和报告数据，输出性能优化策略。

**作用域限定**：本 Skill 仅分析 kernel（设备侧）代码，不分析 host 侧 tiling 代码。原因是 host 侧 tiling 只在 kernel 启动前执行一次，而 kernel 侧 scalar 指令在每次迭代中重复执行，是真正的运行时瓶颈。

## 算子分类体系

| `op_id` | 算子类别 | 分析方法 | 状态 |
|---------|---------|---------|------|
| `conv2d` | Convolution 卷积类 | [reference/conv2d/analysis.md](reference/conv2d/analysis.md) | ✅ 已实现 |
| `fused_infer_attention_score` | Attention 融合推理类 | [reference/fused_infer_attention_score/analysis.md](reference/fused_infer_attention_score/analysis.md) | ✅ 已实现 |

## 使用方式

各算子的分析脚本位于 `scripts/` 目录下，按算子类型调用：

**conv2d**：
```bash
python3 scripts/scalar_bound_analyze.py \
    --report <pipeline_bound_report.md> \
    --code-dir <算子源码目录> \
    --operator conv2d \
    [--stdout]
```

**fused_infer_attention_score**：
```bash
python3 scripts/scalar_bound_analyze.py \
    --report <pipeline_bound_report.md> \
    --code-dir <fused_infer_attention_score 根目录> \
    --operator fused_infer_attention_score \
    [--stdout]
```

> FIA 算子会自动**仅扫描 `op_kernel/` 目录**，跳过 `op_host/`、`op_api/`、`op_graph/`。`--code-dir` 传算子根目录即可。

**通用参数**：
- `--report`：`pipeline-bound-analysis` 生成的 Markdown 报告路径
- `--code-dir`：算子源码根目录（含 `.h/.hpp/.cpp/.cc` 文件）
- `--operator`：算子类型（当前支持 `conv2d`、`fused_infer_attention_score`）
- **默认**：在与 report **同目录**生成 `{report_stem}_scalar_optimization.md`
- `--stdout`：将结果打印到标准输出，不写文件

其他算子在补齐 `reference/<op_id>/` 和脚本分析函数后按相同模式调用。

## 工作流程

```
1. 接收算子类型（op_id）和性能分析报告

2. 定位 reference/<op_id>/analysis.md
   ├── 存在 → 加载该算子的分析方法
   └── 不存在 → 返回「该算子 scalar bound 优化分析暂未支持」

3. 运行分析脚本（优先）或按 analysis.md 中定义的流程手动执行：
   a. 分析代码 → 识别 scalar 瓶颈代码模式
   b. 查看报告 → 匹配策略类型
   c. 输出优化策略

4. 返回《Scalar Bound 优化策略》
```

## 通用分析框架

不同算子的 `reference/<op_id>/analysis.md` 都应遵循以下通用框架：

### 第 1 步：分析代码 → 识别 Scalar 瓶颈代码模式

扫描算子源码，识别：
- **指令参数拼接代码**：在 kernel 运行时通过位运算拼接指令参数的代码段
- **运行时地址计算**：在 kernel 中进行的复杂地址偏移计算
- **条件分支与循环**：kernel 中的分支判断和循环控制逻辑
- **标量除法/取模运算**：kernel 中的除法、取模等高开销标量运算

### 第 2 步：查看报告 → 匹配策略类型

从报告中提取 SCALAR 流水线 busy 占比等关键指标，按策略判定条件匹配。

### 第 3 步：输出优化策略

根据匹配到的策略类型，输出具体的优化措施和预期收益。

## 扩展新算子

1. 创建 `reference/<op_id>/` 目录
2. 编写 `analysis.md`，包含：分析流程、策略判定条件、优化措施
3. 在 `scripts/scalar_bound_analyze.py` 中：
   - `OPERATOR_CONFIG` 字典新增算子条目（包含 `tiling_access_patterns`、`known_tiling_fields`、`runtime_var_patterns`、`quasi_const_patterns`、`hot_loop_patterns`、`address_patterns`、可选的 `source_include_paths`/`source_exclude_paths`）
   - 新增 `analyze_<op_id>()` 函数
   - 在 `generate_optimization_report()` 中添加 operator 分派
4. 更新本 SKILL.md 的算子分类体系表

## 依赖

Python 3.6+，仅使用标准库（re、argparse、os、sys），无外部依赖。

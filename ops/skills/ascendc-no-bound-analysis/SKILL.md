---
name: ascendc-no-bound-analysis
description: >-
  针对判定为"无 bound"的算子，按算子类型加载对应的分析方法和优化策略。
  当前支持 matmul_mxfp4 算子，conv 卷积、FA 算子规划中。
  当用户提到"无 bound 分析"、"无 bound 优化"、"no bound 策略"、"流水优化建议"时使用。
---

# 无 Bound 性能优化分析

接收 `pipeline-bound-analysis` 的报告（判定为"无 bound"），根据**算子类型**加载对应的分析方法（`reference/<op_id>/`），结合算子源码和报告数据，输出性能优化策略。

## 算子分类体系

| `op_id` | 算子类别 | 分析方法 | 状态 |
|---------|---------|---------|------|
| `matmul_mxfp4` | MatMul 矩阵乘类 | [reference/matmul_mxfp4/analysis.md](reference/matmul_mxfp4/analysis.md) | ✅ 已实现 |
| `conv` | Convolution 卷积类 | `reference/conv/analysis.md` | 📋 规划中 |
| `flash_attention` | NN 神经网络类（FA） | `reference/flash_attention/analysis.md` | 📋 规划中 |

## 使用方式

各算子的分析脚本位于 `reference/<op_id>/` 目录下，按算子类型调用：

**matmul_mxfp4**：
```bash
python3 reference/matmul_mxfp4/no_bound_analyze.py \
    --report <pipeline_bound_report.md> \
    --code-dir <算子源码目录> \
    --operator matmul_mxfp4 \
    [--stdout]
```

- `--report`：`pipeline-bound-analysis` 生成的 Markdown 报告路径
- `--code-dir`：算子源码根目录（含 `include/` 子目录）
- `--operator`：算子类型
- **默认**：在与 report **同目录** 生成 `{report_stem}_optimization.md`
- `--stdout`：将结果打印到标准输出，不写文件

其他算子在补齐 `reference/<op_id>/` 后按相同模式调用。

## 工作流程

```
1. 接收算子类型（op_id）和性能分析报告

2. 定位 reference/<op_id>/analysis.md
   ├── 存在 → 加载该算子的分析方法
   └── 不存在 → 返回「该算子无 bound 优化分析暂未支持」

3. 按 analysis.md 中定义的流程执行：
   a. 分析代码 → 输出计算流水结构
   b. 查看报告 → 匹配策略类型
   c. 输出优化策略

4. 返回《无 bound 优化策略》
```

## 通用分析框架

不同算子的 `reference/<op_id>/analysis.md` 都应遵循以下通用框架：

### 第 1 步：分析代码 → 输出计算流水结构

扫描算子源码，识别：
- **数据搬运层级**：各级存储间的搬运操作及对应流水线
- **计算层级**：核心计算操作及对应流水线
- **Buffer 使用**：各级 buffer 数量、是否使用双缓冲
- **同步事件**：`SetFlag` / `WaitFlag` 的配对关系，判断流水是否被串行化

### 第 2 步：查看报告 → 匹配策略类型

从报告中提取关键指标（各流水线 busy 占比、头开销占比等），按策略判定条件匹配。

### 第 3 步：输出优化策略

根据匹配到的策略类型，输出具体的优化措施和预期收益。

## 扩展新算子

1. 创建 `reference/<op_id>/` 目录
2. 编写 `analysis.md`，包含：分析流程、策略判定条件、优化措施
3. 编写该算子的分析脚本，放入 `reference/<op_id>/` 目录
4. 更新本 SKILL.md 的算子分类体系表

## 依赖

Python 3.6+，仅使用标准库（re、argparse、os），无外部依赖。

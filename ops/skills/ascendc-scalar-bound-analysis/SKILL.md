---
name: ascendc-scalar-bound-analysis
description: >-
  针对判定为"SCALAR BOUND"的算子，按算子类型加载对应的分析方法和优化策略。
  当前支持 conv2d 算子，其他算子规划中。
  当用户提到"scalar bound 分析"、"scalar bound 优化"、"标量瓶颈优化"、"scalar 优化策略"时使用。
---

# Scalar Bound 性能优化分析

接收 `pipeline-bound-analysis` 的报告（判定为"SCALAR BOUND"），根据**算子类型**加载对应的分析方法（`reference/<op_id>/`），结合算子源码和报告数据，输出性能优化策略。

## 算子分类体系

| `op_id` | 算子类别 | 分析方法 | 状态 |
|---------|---------|---------|------|
| `conv2d` | Convolution 卷积类 | [reference/conv2d/analysis.md](reference/conv2d/analysis.md) | ✅ 已实现 |

## 使用方式

本 Skill 为纯文档驱动，不依赖脚本。按以下流程使用：

1. 确认 `pipeline-bound-analysis` 报告判定为 **SCALAR BOUND**
2. 根据算子类型定位 `reference/<op_id>/analysis.md`
3. 按 `analysis.md` 中定义的流程分析源码并输出优化策略

## 工作流程

```
1. 接收算子类型（op_id）和性能分析报告

2. 定位 reference/<op_id>/analysis.md
   ├── 存在 → 加载该算子的分析方法
   └── 不存在 → 返回「该算子 scalar bound 优化分析暂未支持」

3. 按 analysis.md 中定义的流程执行：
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
3. 更新本 SKILL.md 的算子分类体系表

# AscendC 算子性能优化快速入门指南

## 概述

PerformanceOptimizationAgent 是一套 AscendC 算子性能优化工具，通过 4 个阶段自动化地完成算子性能优化的全流程：

```
理论建模评估 → 性能数据分析 → bound 方案制订 → 性能优化方案实施与验证
```

## 使用方式

在交互界面中提供算子性能优化需求，例如：

```
请帮我优化 matmul_mxfp4 算子的性能：
- 算子名称：matmul_mxfp4
- Shape：M=1024, K=4096, N=2048
- 数据类型：fp4x2_e2m1_t
- 流水图文件：/path/to/trace_core_0.json
- 源码目录：/path/to/0_naive/
```

### 必须提供的信息

| 信息 | 说明 |
|------|------|
| 算子名称 | 如 `matmul_mxfp4` |
| 算子输入参数 | Shape（M、K、N 等）、数据类型 |
| 流水图数据 **或** profiling 数据 | 至少提供一项 |

### 推荐额外提供

| 信息 | 说明 |
|------|------|
| 算子源码目录 | 用于策略制订和方案实施 |
| 当前 TilingData | 用于理论建模对比 |
| 编译仿真指导 | 用于优化方案实施 |

## 工作流程

```
Step 1: 信息审查
  → 检查用户提供的信息是否充足

Step 2: 理论建模（性能建模专家）
  → 匹配建模算法，生成理论计算流程与 TilingData

Step 3: 性能分析（性能分析专家）
  → 分析流水图/profiling 数据，判定 bound 类型

Step 4: 策略制订（性能优化策略专家）
  → 根据 bound 类型制订优化方案

Step 5: 方案实施（性能方案实施专家）
  → 实施代码优化，生成前后对比报告
```

## 可用技能

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `ascendc-theoretical-modeling` | 算子理论建模 | Step 2：理论建模阶段 |
| `ascendc-pipeline-bound-analysis` | 流水图 bound 分析 | Step 3：性能分析阶段 |
| `ascendc-no-bound-analysis` | 无 bound 优化策略 | Step 4：策略制订阶段（无 bound 时） |
| `ascendc-scalar-bound-analysis` | Scalar bound 优化策略 | Step 4：策略制订阶段（SCALAR BOUND 时） |
| `ascendc-perf-tuning-shelf` | 性能优化货架知识 | Step 5：方案实施阶段 |

## 当前支持的算子

| 算子 | 理论建模 | 流水图分析 | 优化策略 | 货架知识 |
|------|---------|-----------|---------|---------|
| `matmul_mxfp4` | ✅ | ✅ | ✅（无 bound → pingpong） | ✅（pingpong 双缓冲） |
| `conv2d` | 📋 | ✅ | ✅（scalar bound → 指令参数预计算） | 📋 |

## 产出物

| 阶段 | 产出物 | 说明 |
|------|--------|------|
| Step 2 | 理论建模结果 | 计算流程 + TilingData + 对比分析 |
| Step 3 | 性能分析报告 | 各流水线统计 + bound 判定 |
| Step 4 | 性能优化方案 | 优化策略 + 具体措施 + 预期收益 |
| Step 5 | 性能对比报告 | 优化前后仿真结果对比 |

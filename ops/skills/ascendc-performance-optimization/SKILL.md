---
name: ascendc-performance-optimization
trigger: query
description: >-
  ascendc性能优化知识库：根据 bound 类型和算子类型查询对应的优化分析知识。
  整合"无 bound"和"SCALAR BOUND"两类场景的优化知识。
  当前支持 matmul_mxfp4（无 bound）、conv2d（scalar bound），其他算子规划中。
  当需要查询 bound 类型对应的优化策略知识时触发。
---

# Pipeline 状态优化知识库

本 Skill 按 **bound 类型** 和 **算子类型** 组织性能优化分析知识，包括分析方法文档（`reference/<bound-type>/<op_id>/`）和分析脚本（`scripts/<bound-type>/<op_id>/`）。工作流程由调用方 `ascendc-perf-strategy-expert` 负责编排，本 Skill 仅作为知识查询入口。

## 支持的 Bound 类型与算子

### 无 Bound（No Bound）场景

| `op_id` | 算子类别 | 知识文档 | 分析脚本 | 状态 |
|---------|---------|---------|---------|------|
| `matmul_mxfp4` | MatMul 矩阵乘类 | [reference/no-bound/matmul_mxfp4/analysis.md](reference/no-bound/matmul_mxfp4/analysis.md) | [scripts/no-bound/matmul_mxfp4/no_bound_analyze.py](scripts/no-bound/matmul_mxfp4/no_bound_analyze.py) | ✅ 已实现 |
| `conv` | Convolution 卷积类 | `reference/no-bound/conv/analysis.md` | — | 📋 规划中 |
| `flash_attention` | NN 神经网络类（FA） | `reference/no-bound/flash_attention/analysis.md` | — | 📋 规划中 |

### Scalar Bound 场景

| `op_id` | 算子类别 | 知识文档 | 分析脚本 | 状态 |
|---------|---------|---------|---------|------|
| `conv2d` | Convolution 卷积类 | [reference/scalar-bound/conv2d/analysis.md](reference/scalar-bound/conv2d/analysis.md) | —（纯文档驱动） | ✅ 已实现 |

## 查询方式

| 输入 | 必需 | 说明 |
|------|------|------|
| Bound 类型 | **是** | 如 `no-bound`、`scalar-bound` |
| 算子名 / `op_id` | **是** | 如 `matmul_mxfp4`、`conv2d` |

## 查询流程

1. 根据 bound 类型和 `op_id` 定位 `reference/<bound-type>/<op_id>/analysis.md`
2. 如不存在 → 返回「该算子在此 bound 状态下的优化知识暂未支持」
3. 返回对应的 `analysis.md` 内容
4. 如有分析脚本，返回 `scripts/<bound-type>/<op_id>/` 下的脚本路径和使用方法

## 知识内容

每个算子的 `analysis.md` 包含：

- **分析方法**：针对该 bound 类型和算子的代码分析方法
- **策略判定条件**：从报告指标匹配优化策略的规则
- **优化措施**：具体的优化方案和实施要点
- **预期收益**：优化后的性能改善预估

### 无 Bound 知识要点

分析关注：数据搬运层级、计算层级、Buffer 使用（是否双缓冲）、同步事件配对关系（流水是否串行化）

### Scalar Bound 知识要点

分析关注：指令参数拼接代码、运行时地址计算、条件分支与循环、标量除法/取模运算

## 分析脚本

| Bound 类型 | 算子 | 脚本路径 | 用法 |
|-----------|------|---------|------|
| no-bound | matmul_mxfp4 | `scripts/no-bound/matmul_mxfp4/no_bound_analyze.py` | `python3 <script> --report <report.md> --code-dir <src_dir> --operator matmul_mxfp4 [--stdout]` |

## 扩展新算子 / 新 Bound 类型

1. 在 `reference/` 下创建 `<bound-type>/<op_id>/` 目录
   - 无 bound 场景：`reference/no-bound/<op_id>/`
   - Scalar bound 场景：`reference/scalar-bound/<op_id>/`
   - 其他 bound 类型：`reference/<bound-type>/<op_id>/`
2. 编写 `analysis.md`，包含：分析方法、策略判定条件、优化措施
3. 编写该算子的分析脚本（如需要），放入 `scripts/<bound-type>/<op_id>/`
4. 更新本 SKILL.md 的支持列表

## 依赖

Python 3.6+，仅使用标准库（re、argparse、os），无外部依赖。

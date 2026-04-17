---
name: ascendc-performance-best-practices
trigger: query
description: >-
  性能优化最佳实践库：按算子类型加载不同的性能优化知识（设计文档、参考代码总结）。
  查询某个算子的优化参考实现时调用。当前支持 matmul_mxfp4 的 pingpong 双缓冲优化。
  当需要查询算子性能优化参考实现时触发。
---

# 性能优化货架知识库

本 Skill 按算子类型组织性能优化知识，每个算子目录包含该算子特有的性能优化设计文档和参考代码总结。工作流程由调用方 `ascendc-perf-impl-expert` 负责编排，本 Skill 仅作为知识查询入口。

## 支持的算子与优化类型

| `op_id` | 优化类型 | 知识文档 | 说明 |
|---------|---------|---------|------|
| `matmul_mxfp4` | pingpong 双缓冲 | [reference/matmul_mxfp4/pingpong_design.md](reference/matmul_mxfp4/pingpong_design.md) | L1/L0 双缓冲 + 事件同步流水化 |

其他算子/优化类型在补齐 `reference/<op_id>/` 目录内容前，返回 **该算子优化知识暂未收录**。

## 查询方式

| 输入 | 必需 | 说明 |
|------|------|------|
| 算子名 / `op_id` | **是** | 如 `matmul_mxfp4`；须与 `reference/<op_id>/` 目录名一致 |
| 优化类型 | **否** | 如 `pingpong`、`tiling_optimization` 等；不提供则加载全部 |

## 查询流程

1. 根据 `op_id` 定位 `reference/<op_id>/` 目录
2. 如目录不存在 → 返回「该算子优化知识暂未收录」
3. 读取该目录下的优化设计文档
4. 根据优化类型筛选相关内容（如指定）
5. 返回设计文档内容

## 知识内容

每个算子的优化知识文档包含：

- **优化目标**：优化要达成的效果和预期收益
- **架构概览**：存储层级、数据流、buffer 布局
- **关键设计**：pingpong 索引、事件同步、Tiling 参数调整等
- **参考代码总结**：关键代码修改点和实现方式

## 扩展新算子

1. 创建 `reference/<op_id>/` 目录
2. 编写优化设计文档（含架构设计、关键代码、修改点）
3. 更新本 SKILL.md 的支持列表

## 依赖

无外部依赖，所有知识以 Markdown 文档形式内置。

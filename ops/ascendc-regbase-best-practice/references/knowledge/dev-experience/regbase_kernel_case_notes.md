---
title: RegBase Kernel 案例笔记
purpose: 指导如何阅读真实 RegBase kernel，提取可复用结构而不是复制实现。
read_when:
  - 已通过 open_source_operator_table 找到候选参考实现。
  - 需要从参考实现中学习写法。
keywords:
  - case
  - 参考实现
  - kernel
next_reads:
  - ../../reference-ops/open_source_operator_table.md
  - regbase_programming_notes.md
  - ../patterns/regbase_kernel_dataflow_patterns.md
depth: practice
topic_type: experience
---

# RegBase Kernel 案例笔记

阅读真实 kernel 时，不要先看数学细节，先看结构。

## 1. 阅读顺序

1. 找 kernel entry，确认 `TILING_KEY_IS(...)` 和 dtype route。
2. 找 `Init`，确认 GM/UB binding 和 buffer 分配。
3. 找 `Process`，确认 tile loop、tail 和 stage 顺序。
4. 找 `CopyIn` / `Compute` / `CopyOut`。
5. 找 `__VEC_SCOPE__` 或 `__simd_vf__`，确认 `RegTensor`、`MaskReg`、`LoadDist`、`StoreDist`。

## 2. 记录模板

| 项 | 记录内容 |
|---|---|
| 参考路径 | 源文件和 header 路径 |
| route | `TILING_KEY`、dtype、shape 范围 |
| UB pipeline | queue/buffer 数量、tile 大小 |
| VF 链 | load、compute、store 顺序 |
| tail | mask 生成和 store 保护 |
| 可借鉴点 | 结构、命名、分层，不是整段复制 |

## 3. 好参考实现的特征

- outer shell 清楚。
- `CopyIn -> Compute -> CopyOut` 可见。
- VF body 展示 `RegTensor`、`MaskReg`、`LoadDist`、`StoreDist`。
- dtype route 和 tail 处理明确。

## 相关文档

- [[../../reference-ops/open_source_operator_table]]
- [[regbase_programming_notes]]
- [[../patterns/regbase_kernel_dataflow_patterns]]

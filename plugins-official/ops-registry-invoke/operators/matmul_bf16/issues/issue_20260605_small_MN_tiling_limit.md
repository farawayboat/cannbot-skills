# Issue: L1_EXT_003 (1,4096)×(4096,1) tiling 失败 — M/N < 16 限制

**日期**: 2026-06-05
**严重程度**: 低（已知约束，Blaze/tensor_api 对齐要求）
**影响范围**: M 或 N < 16 的 shape

## 问题描述

shape (1,4096)×(4096,1) 即 M=1, N=1 时，tiling 函数检查 `M >= 16 && N >= 16` 失败，返回 `ACLNN_ERR_PARAM_INVALID` (161002)。

这是 Blaze/tensor_api 的 BLOCK_CUBE 对齐约束: Cube 计算需要 M/N ≥ 16 (一个 Cube block 大小)。

## 当前处理

- CheckShape 在 L2 API 层拦截 M/N < 16 的请求
- tiling 函数在 op_host 层也检查 M/N >= 16
- spec.yaml extreme_inputs 中定义了 (1,4096)×(4096,1) shape，但当前 kernel 实现不支持

## 可能修复

1. 在 kernel 中添加 1×1 或小 M/N 特殊处理路径（padding 到 16 再计算）
2. 在 spec.yaml 中标注此 shape 为不支持
3. 使用 vector 路径处理 M/N < 16 的场景

## 参考

- L2 API: `op_api/aclnn_matmul_bf16.cpp` CheckShape (line 100-106)
- Tiling: `op_host/arch35/matmul_bf16_tiling.cpp` GetShapeFromContext (line 109-111)
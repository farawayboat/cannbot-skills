# Issue: transB=false 拒截不一致 — CANN runtime 单算子执行 fallback

**日期**: 2026-06-05
**严重程度**: 中（功能缺陷，不影响 transB=true 正常使用）
**影响范围**: 所有 transB=false 调用

## 问题描述

在 L2 API (`aclnnMatmulBf16GetWorkspaceSize`) 中添加了直接的 `if (!transposeB) return ACLNN_ERR_PARAM_INVALID` 检查，但 NPU 测试结果显示部分 transB=false 用例仍被执行并产生错误结果，而非返回参数错误。

## 根本原因

CANN 单算子执行路径存在 fallback 行为：当自定义算子的 L2 API 返回错误时，runtime 可能回退到内置算子或其他执行路径，绕过自定义算子的参数检查。具体表现为：

| 情况 | 行为 | 原因推测 |
|------|------|---------|
| transB=false + 小 shape (16,16) 等 | 执行并产生错误结果 | runtime fallback 到不同执行路径 |
| transB=false + 大 shape (128,256) 等 | "GetWorkspaceSize失败: 161002" | L2 API 拒截生效 |
| transB=false + M/N < 16 | "GetWorkspaceSize失败: 161002" | CheckShape 检查拦截 |

## 修复方案（待评估）

1. **op_api 层双重拦截**: 在 `l0op::MatmulBf16` 调用前再次检查 transB
2. **op_host/tiling 层拦截**: `MatmulBf16TilingFunc` 的 `OP_CHECK_IF(!transB)` 已添加，但 runtime 不总是传播 tiling 失败
3. **op_proto 层限制**: 在算子定义中限定 transpose_b 属性为 REQUIRED Bool(true)，禁止传入 false

## 当前状态

- transB=true (registry-invoke 支持路径): 全部 16 L0 用例 NPU PASS ✅
- transB=false 仅在 kernel-direct-invoke (<<<>>>) 路径下可用
- transB=false 在 registry-invoke 路径下不保证被正确拒绝

## 参考

- 测试日志: `tests/st/build-real/` (最近一次完整运行)
- L2 API: `op_api/aclnn_matmul_bf16.cpp` (line 159-165: 直接 if 检查)
- Tiling: `op_host/arch35/matmul_bf16_tiling.cpp` (line 179-183: OP_CHECK_IF 检查)
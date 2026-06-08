# Issue: L1_SHAPE_007 3D batch matmul 超出 batch 0 后输出全零

**日期**: 2026-06-05
**严重程度**: 高（功能缺陷，transB=true 场景下的 3D batch matmul 失败）
**影响范围**: 3D batch matmul，batch 数 > 1 时

## 问题描述

L1_SHAPE_007 用例: x1=(4,64,128), x2=(4,128,256), y=(4,64,256), transB=true
- batch 0 (前 16384 个元素) 正确计算
- batch 1-3 (第 16384 个元素之后) 输出全零

## 根本原因（推测）

Blaze/tensor_api 的 MatmulKernel/BlockScheduler 可能未正确处理多 batch 维度的数据偏移。当 batch 数 > 1 时:
- tiling 参数中的 `m/n/k` 可能只反映单 batch 的维度
- kernel 未考虑 batch 间的 stride/offset 偏移
- BlockScheduler 可能只调度了 batch 0 的计算任务

## 对比

| 用例 | 结果 | 说明 |
|------|------|------|
| L0_002: (2,16,16)×(2,16,16) | PASS | 小 batch + 小 M/N/K |
| L1_EXT_002_TBF: (32,32)×(32,32) 全零 transB=false | PASS | 2D，无 batch |
| L1_SHAPE_007: (4,64,128)×(4,128,256) | FAIL | 大 batch + 大 M/N/K |

小 batch (2,16,16) 通过可能因为数据量小，batch 间偏移恰好对齐或 kernel 在单核上顺序处理。

## 修复方向

1. 检查 MatmulKernel 的 batch 处理逻辑（`matmul_kernel.h` 中 Params 是否包含 batch stride）
2. 检查 tiling 是否为 batch 维度设置正确的 offset
3. 检查 BlockScheduler 是否支持多 batch 调度

## 参考

- Kernel: `op_kernel/arch35/include/kernel/matmul_kernel.h`
- Scheduler: `op_kernel/arch35/include/block/block_scheduler_policy.h`
- Tiling: `op_host/arch35/matmul_bf16_tiling.cpp`
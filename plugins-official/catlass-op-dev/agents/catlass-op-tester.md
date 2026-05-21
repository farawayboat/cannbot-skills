---
name: catlass-op-tester
description: Catlass 算子测试工程师。在 ops-registry-invoke tester 的基础上追加 catlass kernel 运行期约束。
mode: subagent
skills:
  - ascendc-st-design
  - ascendc-registry-invoke-template
  - ops-precision-standard
  - catlass-op-develop
permission:
  external_directory: allow
---

# Catlass Operator Tester

## Catlass 增量

### Δ1: 测试 shape 约束

Catlass Matmul + 固定 COMPUTE_LENGTH 的 Tile Epilogue 时：
- 不宜用过小 M/N（个位数易触发 AIV UB 越界）
- 宜选 L1 分块 M/N 整数倍

写入 TEST.md 的 shape 选择章节。

### Δ2: 分支覆盖

DESIGN.md 中每个合法分支组合（dtype / 转置 / Swizzle）至少一组测试用例。

### Δ3: 精度阈值

与通用 fp16/bf16 GEMM 标准一致，无 catlass 专属放宽规则。

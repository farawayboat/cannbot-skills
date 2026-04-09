---
type: operator_card
platform: 910b-membase
verified: true
knowledge_refs: []
tags: [template, elementwise, membase]
related_apis: [Adds, Cast, DataCopy, GetBlockIdx, Muls]
note_id: oc_elewise_membase_template
aliases: [oc_elewise_membase_template]
---

# Elementwise Membase 模板卡片

## 概述

ascend910b 平台 membase 范式下的 elementwise/融合 elementwise 算子模板。

## 适用场景

- 单输入或多输入的逐元素计算
- 多步融合 elementwise（clamp + scale + cast 等）
- 输入输出 shape 相同或存在简单变换（如 transpose）

## Tiling 策略

### TilingData 关键字段

- totalLength: 元素总数
- tileNum: 分块数
- tileLength: 每块元素数
- lastTileLength: 最后一块元素数

### 分块逻辑

- UB 192KB，需为输入/输出/临时 buffer 预留空间
- 按行或按元素总数分块，确保对齐到 32B
- full-load: 所有数据一次装入 UB；loop: 多次迭代处理

### 核间分配

- 使用 GetBlockIdx() 实现多核并行
- 按数据量均匀分配到各核

## Kernel 实现模式

### 计算流程

1. CopyIn: GM -> UB (DataCopy)
2. Compute: 逐元素计算（Adds, Muls, Cast 等 Vector API）
3. CopyOut: UB -> GM (DataCopy)

### 关键 API

- DataCopy: 数据搬运
- Adds/Muls: 标量加法/乘法
- Cast: 类型转换
- Duplicate: 标量广播到向量

## 平台支持

| 平台 | kernel_mode | 支持状态 |
|------|-------------|---------|
| ascend910b | membase | 支持 |

## Related

- [[kc_kernel_code_patterns_910b]] — shared: membase, Adds, DataCopy
- [[kc_performance_patterns_910b]] — shared: membase, Adds, Cast, DataCopy, Muls
- [[kc_reduce_kernel_patterns_910b]] — shared: membase, Adds, DataCopy, GetBlockIdx, Muls
- [[kc_reduction_optimization_910b]] — shared: membase, Adds, DataCopy
- [[kc_tiling_pattern_norm_910b]] — shared: membase, DataCopy
- [[api_Adds]] — related_apis references Adds
- [[api_Cast]] — related_apis references Cast
- [[api_DataCopy]] — related_apis references DataCopy
- [[api_GetBlockIdx]] — related_apis references GetBlockIdx
- [[api_Muls]] — related_apis references Muls

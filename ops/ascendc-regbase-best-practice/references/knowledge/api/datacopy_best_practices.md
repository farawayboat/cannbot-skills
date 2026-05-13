---
title: DataCopy 最佳实践
purpose: 说明 RegBase 设计中 GM/UB 搬运与兼容 DataCopy 路径的边界，避免把 copy 问题误写成 VF 问题。
read_when:
  - 需要描述 GM 到 UB 或 UB 到 GM 的搬运。
  - 需要为非对齐、padding 或 fallback copy 路径做设计。
not_for:
  - 纯寄存器级数学选择。
keywords:
  - DataCopy
  - DataCopyPad
  - GM
  - UB
next_reads:
  - pipeline_and_buffer.md
  - regbase_api_sync.md
  - ../patterns/regbase_kernel_dataflow_patterns.md
depth: foundation
topic_type: api
---

# DataCopy 最佳实践

RegBase 的 compute 核心在 VF/寄存器层，但输入输出仍然需要 GM/UB 搬运。设计时必须明确：copy 发生在 UB pipeline 层，VF body 只消费已经准备好的 UB address。

## 1. 默认边界

- `CopyIn` 负责从 GM 准备当前 tile 到 UB。
- `Compute` 负责从 UB address load 到 `RegTensor`，运行 VF chain，再 store 回 UB。
- `CopyOut` 负责把 UB 结果写回 GM。

不要把 GM address 直接带进 VF body 做寄存器计算。

## 2. `DataCopy` 与 `DataCopyPad`

| 场景 | 倾向选择 | 说明 |
|---|---|---|
| 连续且对齐 | `DataCopy` | 记录 blockLen、stride 和对齐假设 |
| 非对齐输入 | `DataCopyPad` 或显式 padding 策略 | 说明 padding 值和有效长度 |
| 非对齐输出 | 按有效长度写回，必要时使用安全 copy 策略 | 避免写出 tail 边界 |
| 兼容 fallback | 可继续使用 `TQue` / `LocalTensor` copy 结构 | 但 compute 层仍应说明是否进入 RegBase VF |

## 3. 长度使用规则

- copy API 的数据长度通常使用有效长度。
- UB buffer 大小和 offset 通常使用对齐长度。
- VF mask 使用 tail 有效通道，而不是对齐后的通道。

## 4. 审查重点

- `CopyIn` 和 `CopyOut` 是否成对处理非对齐。
- padding 是否只影响 UB staging，不污染数学语义。
- tail 写回是否不会越界。
- copy 路径是否与 VF `LoadDist` / `StoreDist` 语义一致。

## 相关文档

- [[pipeline_and_buffer]]
- [[regbase_api_sync]]
- [[../patterns/regbase_kernel_dataflow_patterns]]

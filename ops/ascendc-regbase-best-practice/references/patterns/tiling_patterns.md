---
title: Tiling 模式
purpose: 说明 RegBase 设计中 block、tile、tail、dtype route 和 Host tiling packet 的规划方式。
read_when:
  - 每核数据量、tile 大小或 tail 处理不清楚。
  - 需要把 Host shape 信息传给 kernel route。
not_for:
  - 纯 VF API 查询。
keywords:
  - tiling
  - tail
  - block
next_reads:
  - kernel_design_patterns.md
  - regbase_buffer_partitioning.md
  - ../pitfalls/precision_guide.md
depth: foundation
topic_type: pattern
---

# Tiling 模式

RegBase 的 VF body 只能处理当前 tile 的寄存器通道。Host/tiling 层必须先把全局 shape 拆成可解释的 block、tile 和 tail。

## 1. tiling packet 至少包含

- 总元素数或关键维度。
- 每核处理元素数。
- 每个 tile 的有效长度和对齐长度。
- tile 循环次数。
- tail 元素数。
- dtype route 或 `TILING_KEY`。
- UB buffer 大小或推导所需参数。

## 2. 长度分工

| 用途 | 使用有效长度 | 使用对齐长度 |
|---|---|---|
| mask 生成 | 是 | 否 |
| 数学 API count | 是 | 视 API 而定，必须验证 |
| UB buffer 大小 | 否 | 是 |
| UB offset | 否 | 通常是 |
| GM 写回 | 是 | 不能越界 |

## 3. tail 策略

- 每个 tile 都应能得到当前有效长度 `validCount`。
- VF 内用 `MaskReg` 表示有效通道。
- store 回 UB 和 GM 写回都不能写出有效范围。
- 如果 copy 层使用 padding，必须说明 padding 不参与最终输出语义。

## 4. 多 route 场景

- dtype route：fp16、bf16、fp32 可能需要不同 VF chain。
- shape route：小 shape 可简化 pipeline，大 shape 需要多 tile。
- alignment route：对齐路径和非对齐路径可以不同，但要保持数学一致。

## 5. 参数限制

- 如果 VF 或普通 vector API 的 repeat count 使用 `uint8_t`，单次 repeat 不能超过 255。
- compare-style operation 仍要满足对应 API 的 alignment 约束；不要把未对齐 shape 直接交给 compare API。
- 当 row count、repeat count 或 tile count 可能超过单次接口限制时，在 Host tiling 或 kernel loop 中拆分。
- tiling packet 应保留 logical count、aligned count 和 tail count，避免用 padding 长度参与真实数学。

## 相关文档

- [[kernel_design_patterns]]
- [[regbase_buffer_partitioning]]
- [[../pitfalls/precision_guide]]

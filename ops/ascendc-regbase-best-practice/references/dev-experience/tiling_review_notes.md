---
title: Tiling 审查笔记
purpose: 审查 RegBase tiling 设计时使用的检查项。
read_when:
  - 设计串讲或 review 中需要检查 tiling。
  - 出现 tail、block split 或 UB 大小问题。
keywords:
  - tiling
  - review
  - tail
next_reads:
  - ../patterns/tiling_patterns.md
  - ../pitfalls/precision_guide.md
  - ../pitfalls/common_traps.md
depth: practice
topic_type: experience
---

# Tiling 审查笔记

## 1. 必查项

- blockDim 是否来自 shape、device 或 route 推导，不能无依据写死。
- 每核工作量是否覆盖全部元素且无重叠。
- tile 有效长度和对齐长度是否区分。
- tail count 是否传入 kernel 或可由 kernel 推导。
- UB 总使用量是否包含双缓冲和 scratch。
- `TILING_KEY` 是否与 dtype route 匹配。

## 2. 常见问题

| 问题 | 影响 |
|---|---|
| 用对齐长度参与数学 count | tail 结果错误 |
| 用有效长度计算 UB offset | 下一 tile 地址错 |
| 忽略最后一个 block 的剩余量 | 丢数据或越界 |
| 多 route 使用同一 tiling 字段但语义不同 | 开发者难以实现 |

## 3. 审查输出建议

问题要指向 DESIGN.md 的具体章节，并说明它会影响 API 可行性、内存规划、多核策略、伪代码可实现性还是精度风险。

## 相关文档

- [[../patterns/tiling_patterns]]
- [[../pitfalls/precision_guide]]
- [[../pitfalls/common_traps]]

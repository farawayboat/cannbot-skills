---
title: Kernel 设计模式
purpose: 说明 RegBase 算子的 Host / Kernel / UB / VF 分层和文件职责。
read_when:
  - 需要从需求生成 DESIGN.md。
  - 不清楚 RegBase 代码应该拆到哪些层。
not_for:
  - 单个 API 签名查询。
keywords:
  - kernel
  - route
  - shell
next_reads:
  - ../dev-experience/regbase_programming_notes.md
  - ../dev-experience/tiling_review_notes.md
  - reduction_patterns.md
depth: foundation
topic_type: pattern
---

# Kernel 设计模式

RegBase kernel 不是一个孤立的 VF 函数，而是由 Host/tiling、outer shell、UB pipeline 和 VF body 组成的分层系统。

## 1. 文件职责

| 层 | 典型位置 | 职责 |
|---|---|---|
| Host / tiling | host 代码或 tiling 文件 | shape、dtype route、blockDim、tile、tail |
| kernel entry | `*_apt.cpp` 或 kernel `.cpp` | 解析 tiling，选择 `TILING_KEY_IS(...)` 分支 |
| RegBase body | `arch35/*_regbase.h` | 定义 `Init`、`Process`、`CopyIn`、`Compute`、`CopyOut` |
| VF body | header 内 `__simd_vf__` 或 `__VEC_SCOPE__` | 使用 `RegTensor` / `MaskReg` 运行寄存器级计算 |

## 2. 设计顺序

1. 先确定算子数学和 dtype route。
2. 再确定 Host tiling packet 需要传什么。
3. 再确定 kernel route 和 outer shell。
4. 再设计 UB tile pipeline。
5. 最后写 VF body 的寄存器链。

## 3. 典型 route

- 简单 elementwise：一个 `TILING_KEY` + 一个 dtype route。
- 多 dtype：多个 `TILING_KEY` 或模板实例。
- 融合链路：outer shell 不复杂，VF body 中寄存器临时变量更多。
- 高级 overlap：在 pipeline 层增加显式同步，先找参考实现证明必要性。

## 4. DESIGN.md 必须记录

- 触发 RegBase 的依据。
- Host / Kernel / UB / VF 的职责边界。
- 每条 route 的 dtype、shape 范围和 tail 策略。
- VF body 是否独立成函数或宏，以及 `asc_vf_call` / `__simd_vf__` 的调用关系。

## 相关文档

- [[../dev-experience/regbase_programming_notes]]
- [[../dev-experience/tiling_review_notes]]
- [[reduction_patterns]]

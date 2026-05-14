---
title: RegBase API 参考
purpose: 给出 RegBase 设计中最常见的 API 家族、对象和 VF 边界提醒。
read_when:
  - 需要确认 `RegTensor`、`MaskReg`、`LoadDist`、`StoreDist` 的角色。
  - 需要把数学操作映射到 RegBase API 家族。
not_for:
  - 只做参考算子搜索。
keywords:
  - RegTensor
  - MaskReg
  - LoadDist
next_reads:
  - regbase_api_whitelist.md
  - arithmetic_and_reduce.md
  - ../patterns/regbase_kernel_dataflow_patterns.md
depth: foundation
topic_type: api
---

# RegBase API 参考

该文档提供设计层面的 API 地图。具体签名仍必须以 SDK 文档、真实源码和当前 CANN 版本为准。

## 1. 核心对象

| 对象 | 角色 |
|---|---|
| `RegTensor<T>` | 寄存器级 tensor 存储，用于 VF 内部操作数和中间值 |
| `MaskReg` | VF 有效通道控制，常用于 tail、compare 和 select |
| `LoadDist` | 从 UB address load 到寄存器时的分布策略 |
| `StoreDist` | 从寄存器 store 回 UB address 时的分布策略 |
| `__VEC_SCOPE__` | VF body 的作用域边界 |

## 2. 典型调用链

1. `CopyIn` 把 GM tile 搬到 UB。
2. `Compute` 进入 `__VEC_SCOPE__`。
3. `DataCopy<..., LoadDist::...>` 从 UB load 到 `RegTensor`。
4. 使用 `AscendC::Reg::*` 或 `AscendC::MicroAPI::*` 做算术、比较、select、cast。
5. `DataCopy<..., StoreDist::...>` store 回 UB。
6. `CopyOut` 把 UB 结果写回 GM。

## 3. API 映射表应包含

| 字段 | 要求 |
|---|---|
| 数学操作 | 写清楚公式中的哪个子操作 |
| API 家族 | 写真实 family，不编造函数名 |
| 输入/输出 register | 标明 `RegTensor` 类型和 dtype |
| mask | 标明 `MaskReg` 来源和 tail 处理 |
| 文档依据 | 指向 SDK 文档、白名单或真实参考实现 |

## 4. 不能跳过的验证

- 目标 CANN 版本是否支持该 API。
- header 中是否存在对应 family。
- 参数顺序、模板参数和 dtype 限制是否匹配。
- API 是 VF-safe 还是 MemBase / LocalTensor API。

## 相关文档

- [[regbase_api_whitelist]]
- [[regbase_api_sync]]
- [[datacopy_best_practices]]
- [[pipeline_and_buffer]]
- [[arithmetic_and_reduce]]
- [[precision_and_runtime]]

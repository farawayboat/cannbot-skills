---
title: RegBase API 白名单
purpose: 给出 RegBase 设计中优先考虑的 API 家族，并规定哪些 API 必须通过文档或参考实现验证。
read_when:
  - 设计中出现新的 RegBase API。
  - 审查要判断 API 是否来自可信来源。
not_for:
  - 算子数学公式推导。
keywords:
  - whitelist
  - API
  - header
next_reads:
  - regbase_api_reference.md
  - arithmetic_and_reduce.md
  - ../pitfalls/api_misuse.md
depth: foundation
topic_type: api
---

# RegBase API 白名单

白名单不是完整 SDK 清单，而是 RegBase 设计中可以优先考虑的 API 家族。任何不在这里的 API 也不是绝对禁止，但必须提供 SDK 文档或真实参考实现依据。

## 1. 优先 API 家族

| 类别 | 典型对象或 API 家族 | 说明 |
|---|---|---|
| 寄存器存储 | `RegTensor<T>` | VF 操作数和中间值 |
| 有效通道控制 | `MaskReg`、`UpdateMask` | tail、compare、select 的有效通道 |
| Load/store | `DataCopy` + `LoadDist` / `StoreDist` | UB address 与寄存器间搬运 |
| 算术 | `AscendC::Reg::*`、`AscendC::MicroAPI::*` | VF-safe 算术 helper |
| 比较/选择 | `Compare`、`CompareScalar`、`Select` family | 明确 mask 和 true/false 寄存器 |
| Cast/pack | cast、pack、unpack 相关 family | dtype route 必须显式 |
| 同步 | `SetFlag`、`WaitFlag`、`PipeBarrier`、`SyncAll`、cross-core flag | 仅在分层决策证明需要时使用 |

## 2. 进入设计前必须确认

- header 中能找到 API 或真实参考实现已使用。
- API 属于 VF/寄存器语义，还是 MemBase / LocalTensor 语义。
- 输入输出 dtype 支持当前 route。
- mask 参数和有效长度能覆盖 tail。
- API 与 `__VEC_SCOPE__` 边界一致。

## 3. 白名单外 API 的要求

如果使用白名单外 API，DESIGN.md 必须记录：

- 文档路径或源码路径。
- 参数签名。
- dtype / alignment / shape 限制。
- 为什么白名单 API 不够。
- 如果该 API 不可用，fallback 是什么。

## 4. 审查红线

- API 名称像真实 API，但没有文档或参考实现。
- 把 LocalTensor API 写入 VF/寄存器层。
- 在 `RegTensor`、`MaskReg`、`LoadDist`、`StoreDist` 路径中没有检查 VF-capable header。
- 没有说明 tail mask，却调用 store。

## 相关文档

- [[regbase_api_reference]]
- [[regbase_api_sync]]
- [[datacopy_best_practices]]
- [[arithmetic_and_reduce]]
- [[precision_and_runtime]]
- [[../pitfalls/api_misuse]]

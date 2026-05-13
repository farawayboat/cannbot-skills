---
title: 算术与归约
purpose: 在数学操作已明确但算术、比较、broadcast 或 reduce API 家族不清楚时，帮助选择 RegBase 计算 helper。
read_when:
  - 算子数学已经明确，但不确定该用哪个寄存器级 API 家族。
  - 设计涉及 scalar、broadcast、compare、select、reduce 或混合算术链。
not_for:
  - 纯 Host tiling 设计。
  - 纯 GM/UB copy 问题。
keywords:
  - arithmetic
  - reduce
  - compare
  - broadcast
next_reads:
  - regbase_api_reference.md
  - regbase_api_whitelist.md
  - ../patterns/regbase_kernel_dataflow_patterns.md
depth: foundation
topic_type: api
---

# 算术与归约

RegBase 算术选择先看“数据在哪里”，再看“数学是什么”。如果数据已经进入 `RegTensor`，优先使用 VF-safe 的 `AscendC::Reg::*` 或 `AscendC::MicroAPI::*` 家族；如果数据还在 `LocalTensor`，先不要把 MemBase 写法混进 RegBase 设计。

## 1. 选择顺序

1. 确认输入是否已经通过 `LoadDist` / `DataCopy` 进入 `RegTensor`。
2. 确认有效通道是否由 `MaskReg` 控制。
3. 对 elementwise math，优先选择寄存器级算术 helper。
4. 对 scalar 常量，确认 helper 是否支持 scalar 形态；否则先 `Duplicate` 到寄存器。
5. 对 compare / select，明确 mask 来源和输出寄存器类型。
6. 对 reduce，先确认 reduce 维度是否适合 RegBase VF 内完成；否则回到 tiling/数据流设计。

## 2. 常见 API 家族

| 需求 | 常见 API 家族 | 设计要点 |
|---|---|---|
| 一元 math | `Abs`、`Exp`、`Sqrt`、`Rsqrt` 等 | 输入和输出都应是 `RegTensor`，由 `MaskReg` 控制有效通道 |
| 二元 math | `Add`、`Sub`、`Mul`、`Div` 等 | 明确两个输入寄存器的 dtype 和通道对齐 |
| scalar math | `Duplicate` + arithmetic，或支持 scalar 的 helper | 不要假设所有 helper 都支持立即数或 scalar 重载 |
| compare | `Compare` / `CompareScalar` family | compare 结果通常写入 `MaskReg` 或 mask-like 对象 |
| select | `Select` family | 需要说明 true/false 分支的寄存器来源 |
| reduce | reduce helper 或分阶段 VF reduce | 明确 reduce 维度、partial result 和 tail mask |

## 3. 设计记录要求

在 DESIGN.md 中记录：

- 每个数学操作对应的 RegBase API 家族。
- 输入寄存器、输出寄存器和 mask 来源。
- dtype route：fp16/bf16 是否需要升到 fp32，再 cast 回去。
- tail block 的 mask 生成方式。
- API 来源：来自 RegBase 白名单、SDK 文档或真实参考实现。

## 4. 不要做的事

- 不要把 `LocalTensor` API 伪装成 RegBase VF API。
- 不要在没有文档或参考实现支撑时编造 `AscendC::Reg::*` 签名。
- 不要让 scalar、broadcast 和 reduce 的边界只存在于伪代码中；必须说明可实现路径。
- 不要把 tail mask 留给开发者猜。

## 相关文档

- [[regbase_api_reference]]
- [[regbase_api_whitelist]]
- [[../patterns/regbase_kernel_dataflow_patterns]]
- [[../patterns/reduction_patterns]]

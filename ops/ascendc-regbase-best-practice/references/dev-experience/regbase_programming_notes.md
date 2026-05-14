---
title: RegBase 编程笔记
purpose: 编写 RegBase 代码前的实用提醒，强调分层、VF 边界和伪代码到可编译代码的差异。
read_when:
  - 开发者即将根据 DESIGN.md 实现 RegBase 算子。
  - 需要确认 `__simd_vf__` / `asc_vf_call` 结构。
keywords:
  - programming
  - __simd_vf__
  - asc_vf_call
next_reads:
  - regbase_build_notes.md
  - ../api/regbase_api_reference.md
  - ../patterns/regbase_kernel_dataflow_patterns.md
depth: practice
topic_type: experience
---

# RegBase 编程笔记

## 1. 伪代码不是可编译代码

DESIGN.md 中的 RegBase 伪代码只表达层级、API 家族和数据流。实现时必须按工程模板、真实 API 签名和参考实现调整。

## 2. 推荐结构

- Kernel outer shell 管理 `Init`、`Process`、`CopyIn`、`Compute`、`CopyOut`。
- UB `Compute` 层准备 address、count、mask。
- VF 函数通过 `__simd_vf__` 表达寄存器级 body。
- UB `Compute` 层通过 `asc_vf_call` 调用 VF 函数。
- `AscendC::Reg::*` API 在 SDK header 中常声明为 `__simd_callee__`；这是被 VF body 调用的 primitive / helper 形态，不应替代新算子的 `__simd_vf__` 入口。

## 3. VF 内常见对象

- `RegTensor<T>`：输入、输出和中间寄存器。
- `MaskReg`：tail、compare 和 select mask。
- `LoadDist` / `StoreDist`：UB/寄存器之间的 load/store 分布。
- `AscendC::Reg::*` 或 `AscendC::MicroAPI::*`：VF-safe 算术和辅助 API。
- raw UB pointer 在文档或 SDK 声明里常见为 `__ubuf__ T*`，在部分参考实现里也会看到 `__local_mem__ T*`；后者在 CANN 9.0.0 `reg_compute` 公共头中是 `__ubuf__` 的别名。

## 4. 编码检查

- `RegTensor` 不跨 VF 作用域保存。
- mask 生成与当前 tile 有效长度一致。
- cast 链条和输出 dtype 一致。
- store 回 UB 后再由 `CopyOut` 写 GM。
- 如果 API 参数不确定，先查文档或参考实现，不试错编造。

## 相关文档

- [[regbase_build_notes]]
- [[../api/regbase_api_reference]]
- [[../patterns/regbase_kernel_dataflow_patterns]]

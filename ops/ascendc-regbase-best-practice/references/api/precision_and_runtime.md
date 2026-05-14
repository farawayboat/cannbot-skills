---
title: 精度与运行时
purpose: 合并 RegBase 中的 cast、精度、Host runtime 和 launch-time guardrail，帮助判断实现是否可行。
read_when:
  - 问题涉及 Host launch order、cast placement 或 runtime guardrail。
  - 设计和调试需要同时考虑精度规则和运行时顺序。
not_for:
  - 完整 kernel 结构设计。
  - 现有源码参考选择。
keywords:
  - precision
  - runtime
  - cast
  - host launch
next_reads:
  - ../pitfalls/precision_guide.md
  - regbase_api_sync.md
  - ../regbase_development_guide.md
depth: foundation
topic_type: api
---

# 精度与运行时

本卡片把 RegBase direct-invoke 工作中的精度规则、Host 侧运行时顺序和最重要的 launch-time guardrail 放在一起。很多失败并不是单个 API 错，而是 dtype route、cast 时机、tail mask、Host launch 参数共同作用。

## 精度规则

数值敏感链路尽量在高精度中保持到最终 cast：

- reduce、`exp`、`log`、reciprocal-style、normalization intermediates 使用 fp32。
- 只有输出边界要求 fp16 或 bf16 时才 cast 回窄类型。
- 避免多个 nonlinear operation 串在低精度中间结果上。

## Cast 规则

常用 cast 方向：

- `half -> float`：使用 `CAST_NONE`。
- `float -> half`：使用 `CAST_ROUND`。
- `int32_t -> float`：使用 `CAST_NONE`。
- `half -> int32_t`：根据 quantization rule 选择 rounding mode。

安全规则：尽早升精度，尽晚降精度。

## RegBase Cast 代表接口

CANN 9.0.0 `reg_compute` header 中，VF-side cast 相关接口包括：

这里保留 SDK header 中的 `__simd_callee__` 声明形态。新算子的 VF 入口仍应使用 `__simd_vf__`，并由 `asc_vf_call` 从 `Compute` 层调用。

```cpp
template <typename T = DefaultType, typename U = DefaultType,
          const CastTrait& trait = castTrait, typename S, typename V>
__simd_callee__ inline void Cast(S& dstReg, V& srcReg, MaskReg& mask);

template <typename T = DefaultType, RoundMode roundMode = RoundMode::CAST_NONE,
          MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
__simd_callee__ inline void Truncate(S& dstReg, S& srcReg, MaskReg& mask);
```

使用时必须回查 `kernel_reg_compute_vec_vconv_intf.h` 和当前 `CastTrait` 定义，确认 `RegLayout`、`SatMode`、`MaskMergeMode`、`RoundMode` 是否匹配目标 dtype route。

## Host Runtime 顺序

Host 侧 launch sequence 应确定：

1. 初始化 ACL。
2. 调用 `aclrtSetDevice`。
3. 调用 `aclrtGetDeviceInfo`。
4. 按 operator family 选择 core count attribute。
5. 分配 GM。
6. 计算 tiling。
7. launch kernel。
8. 清理资源。

`aclrtGetDeviceInfo` 必须在 `aclrtSetDevice` 之后。

## Core Count 选择

按 operator 类型选择 resource query：

- pure vector work：`ACL_DEV_ATTR_VECTOR_CORE_NUM`
- matrix work：`ACL_DEV_ATTR_CUBE_CORE_NUM`
- mixed work：`ACL_DEV_ATTR_AICORE_CORE_NUM`

运行时可以查询时，不要硬编码 core count。

## Kernel-Side Guardrail

AI Core kernel 侧避免使用 Host-style facility：

- kernel code 中不使用 `std::` math functions。
- 不做 dynamic memory allocation。
- Host header 与 kernel header 分离。

这些限制常表现为 runtime 或 build failure，应作为 launch contract 的一部分检查。

## 参数限制

- `repeatTime` style repeat counter 如果存储为 `uint8_t`，可能溢出。
- compare-style operation 仍要满足文档中的 alignment 约束。
- row count 或 repeat count 可能超过限制时，在 Host tiling 或 kernel loop 中拆分。

## 非可编译结构示例

```cpp
// half/bf16 输入，fp32 中间计算，最终 cast 回输出 dtype。
__VEC_SCOPE__ {
    RegTensor<half> xHalf;
    RegTensor<float> xFloat;
    RegTensor<float> yFloat;
    RegTensor<half> yHalf;
    MaskReg mask;

    // Cast(xFloat, xHalf, mask);  // half -> float，通常 CAST_NONE
    // ... fp32 nonlinear / reduce chain ...
    // Cast(yHalf, yFloat, mask);  // float -> half，通常 CAST_ROUND
}
```

具体 `CastTrait`、round mode、template 参数必须以 SDK header 和参考实现为准。

## 实用精度检查表

- 关键中间值是否在 fp32。
- 最终 cast 是否发生在输出边界，而不是 nonlinear chain 中间。
- Host 是否在 `aclrtSetDevice` 之后查询 device。
- core count attribute 是否匹配 operator family。
- repeat、alignment、tail mask 是否在 launch 前满足。

## 相关文档

- [[regbase_api_reference]]
- [[regbase_api_whitelist]]
- [[arithmetic_and_reduce]]
- [[datacopy_best_practices]]

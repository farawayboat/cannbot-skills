---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:48"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Relu]
note_id: api_LeakyRelu
---
# LeakyRelu

逐元素 Leaky ReLU 激活。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:48`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void LeakyRelu(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## 相关

- [[Relu]] — 基础版本
- [[Silu]] — 激活函数

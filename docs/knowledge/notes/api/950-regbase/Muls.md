---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:33"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Muls]
note_id: api_Muls
---
# Muls

Tensor 与标量相乘。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void Muls(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## 相关

- [[Mul]] — Tensor 版本
- [[Divs]] — 标量除法

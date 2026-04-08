---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:39"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Mins
---
# Mins

Tensor 与标量逐元素取最小值。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:39`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void Mins(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## 相关

- [[Min]] — Tensor 版本
- [[Maxs]] — 标量取大

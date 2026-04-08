---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:45"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_ShiftRights
---
# ShiftRights

Tensor 与标量逐元素右移。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:45`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void ShiftRights(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## 相关

- [[ShiftRight]] — Tensor 版本
- [[ShiftLefts]] — 方向相反

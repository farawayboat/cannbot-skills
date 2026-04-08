---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:33"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Compares
---
# Compares

Tensor 与标量逐元素比较。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, CMPMODE mode = CMPMODE::EQ, typename U, typename S>
void Compares(MaskReg& dst, U& srcReg, S scalarValue, MaskReg& mask);
```

## 相关

- [[Compare]] — Tensor 比较
- [[CompareScalar]] — 标量比较

---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Compare
---
# Compare

逐元素比较。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, CMPMODE mode = CMPMODE::EQ, typename U>
void Compare(MaskReg& dst, U& srcReg0, U& srcReg1, MaskReg& mask);
```

## 相关

- [[Compares]] — 标量比较
- [[Select]] — 条件选择

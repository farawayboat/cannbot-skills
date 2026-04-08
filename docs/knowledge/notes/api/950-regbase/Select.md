---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:57"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Select
---
# Select

根据条件选择元素。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:57`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void Select(MaskReg& dst, MaskReg& src0, MaskReg& src1, MaskReg& mask);
```

## 相关

- [[Compare]] — 比较操作

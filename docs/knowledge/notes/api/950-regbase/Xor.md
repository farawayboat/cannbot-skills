---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:45"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Xor
---
# Xor

逐元素按位异或。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:45`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void Xor(MaskReg& dst, MaskReg& src0, MaskReg& src1, MaskReg& mask);
```

## 相关

- [[And]] — 位运算
- [[Or]] — 位运算
- [[Not]] — 位运算

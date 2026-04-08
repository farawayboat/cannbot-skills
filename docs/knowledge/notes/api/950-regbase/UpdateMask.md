---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:31"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_UpdateMask
---
# UpdateMask

更新掩码。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:31`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, const RegTrait& regTrait = RegTraitNumOne>
MaskReg UpdateMask(uint32_t& scalarValue);
```

## 相关

- [[SetMaskCount]] — 掩码设置
- [[ResetMask]] — 掩码重置

---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:34"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_CreateMask
---
# CreateMask

创建掩码。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, MaskPattern mode = MaskPattern::ALL, const RegTrait& regTrait = RegTraitNumOne>
MaskReg CreateMask();
```

## 相关

- [[SetMaskCount]] — 设置掩码
- [[GatherMask]] — 掩码收集

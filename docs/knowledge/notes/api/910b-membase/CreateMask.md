---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:34"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_CreateMask
aliases: [api_CreateMask]
---
# CreateMask

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, MaskPattern mode = MaskPattern::ALL, const RegTrait& regTrait = RegTraitNumOne>
MaskReg CreateMask();
```

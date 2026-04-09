---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_vconv_intf.h:36"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Truncate
aliases: [api_Truncate]
---
# Truncate

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_vconv_intf.h:36`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void Truncate(S& dstReg, S& srcReg, MaskReg& mask);
```

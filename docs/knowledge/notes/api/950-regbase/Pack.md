---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:60"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Pack
---
# Pack

数据打包。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:60`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <HighLowPart part = HighLowPart::LOWEST>
void Pack(MaskReg& dst, MaskReg& src);
```

## 相关

- [[UnPack]] — 逆操作

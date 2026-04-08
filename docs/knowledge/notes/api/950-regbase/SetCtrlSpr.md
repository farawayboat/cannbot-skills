---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:73"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_SetCtrlSpr
---
# SetCtrlSpr

写入控制特殊寄存器。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:73`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <int8_t startBit, int8_t endBit>
static void SetCtrlSpr(int64_t value);
```

## 相关

- [[GetCtrlSpr]] — 逆操作

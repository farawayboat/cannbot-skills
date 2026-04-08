---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:76"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_GetCtrlSpr
---
# GetCtrlSpr

读取控制特殊寄存器。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:76`
- **验证状态**: confirmed (2026-04-07)

## §C Mask 操作

## 签名

```cpp
template <int8_t startBit, int8_t endBit>
static int64_t GetCtrlSpr();
```

## 相关

- [[SetCtrlSpr]] — 逆操作

---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_math_intf.h:19"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_UintDiv
aliases: [api_UintDiv]
---
# UintDiv

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_math_intf.h:19`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T UintDiv(T dividend, T magic, T shift);
```

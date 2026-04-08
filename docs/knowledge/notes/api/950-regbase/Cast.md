---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_scalar_intf.h:59"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Cast]
note_id: api_Cast
---
# Cast

类型转换。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_scalar_intf.h:59`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, RoundMode roundMode>
U Cast(T valueIn);
```

## 相关

- [[ReinterpretCast]] — 内存重解释
- [[CastTrait]] — 转换特性

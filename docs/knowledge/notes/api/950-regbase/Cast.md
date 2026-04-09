---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_scalar_intf.h:59"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Cast]
note_id: api_Cast
aliases: [api_Cast]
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

## Related

- [[kc_performance_patterns_910b]] — related_apis references Cast
- [[kc_transpose_small_c_910b]] — related_apis references Cast
- [[oc_elewise_membase_template]] — related_apis references Cast
- [[pit_p027-membase-bf16-必须使用独立-cast-类]] — related_apis references Cast

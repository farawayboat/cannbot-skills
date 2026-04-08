---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:492"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Subs
aliases: [api_Subs]
---
# Subs

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:492`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void Subs(const U& dst, const S& src0, const V& src1, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
void Subs(const U& dst, const S& src0, const V& src1,
    uint64_t mask, const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
void Subs(const U& dst, const S& src0, const V& src1, const int32_t& count);
```

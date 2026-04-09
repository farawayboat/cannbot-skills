---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:568"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Ands
aliases: [api_Ands]
---
# Ands

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:568`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void Ands(const U& dst, const S& src0, const V& src1, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
void Ands(const U& dst, const S& src0, const V& src1,
    uint64_t mask, const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
void Ands(const U& dst, const S& src0, const V& src1, const int32_t& count);
```

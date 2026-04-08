---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_arange_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Arange
---
# Arange

生成等差序列。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_arange_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, IndexOrder order = IndexOrder::INCREASE_ORDER, typename U, typename S>
void Arange(S& dstReg, U scalarValue);
```

## 相关

- [[CreateVecIndex]] — 索引生成

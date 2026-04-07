---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_unary_intf.h:49"
verified_date: "2026-04-07"
tags: [api, verified]
---
# Log

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_unary_intf.h:49`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, auto mode = MaskMergeMode::ZEROING, typename U>
void Log(U& dstReg, U& srcReg, MaskReg& mask);
```

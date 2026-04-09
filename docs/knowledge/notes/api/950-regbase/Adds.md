---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Adds]
note_id: api_Adds
aliases: [api_Adds]
---
# Adds

Tensor 与标量相加。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void Adds(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## Related

- [[kc_kernel_code_patterns_910b]] — related_apis references Adds
- [[kc_performance_patterns_910b]] — related_apis references Adds
- [[kc_reduce_kernel_patterns_910b]] — related_apis references Adds
- [[kc_reduction_optimization_910b]] — related_apis references Adds
- [[oc_elewise_membase_template]] — related_apis references Adds

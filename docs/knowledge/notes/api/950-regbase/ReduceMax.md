---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_reduce_intf.h:221"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [ReduceMax, ReduceMin]
note_id: api_ReduceMax
aliases: [api_ReduceMax]
---
# ReduceMax

对指定维度求最大值。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_reduce_intf.h:221`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void ReduceMax(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<T>& sharedTmpBuffer, const int32_t mask, const int32_t repeatTime, const int32_t srcRepStride,
    bool calIndex = 0);

// 重载 2
template <typename T>
void ReduceMax(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<T>& sharedTmpBuffer, const uint64_t mask[], const int32_t repeatTime, const int32_t srcRepStride,
    bool calIndex = 0);

// 重载 3
template <typename T>
void ReduceMax(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<T>& sharedTmpBuffer, const int32_t count, bool calIndex = 0);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| sharedTmpBuffer | in | LocalTensor to store the intermediate results |
| repeat | in | repeat times |
| srcRepStride | in | src repeat stride |
| calIndex | in | Specify whether to get the index with the highest value |
| count | in | Number of data involved in calculation |

## Related

- [[kc_performance_patterns_950]] — related_apis references ReduceMax
- [[kc_reduction_optimization_950]] — related_apis references ReduceMax
- [[oc_dynamic_mx_quant]] — related_apis references ReduceMax
- [[pit_p018-禁止为自定义算子手写-op_api-目录]] — related_apis references ReduceMax

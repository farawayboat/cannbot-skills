---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_reduce_intf.h:252"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [ReduceSum]
note_id: api_ReduceSum
aliases: [api_ReduceSum]
---
# ReduceSum

对指定维度求和。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_reduce_intf.h:252`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void ReduceSum(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<T>& sharedTmpBuffer, const int32_t mask, const int32_t repeatTime, const int32_t srcRepStride);

// 重载 2
template <typename T>
void ReduceSum(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<T>& sharedTmpBuffer, const uint64_t mask[], const int32_t repeatTime, const int32_t srcRepStride);

// 重载 3
template <typename T, bool isSetMask = true>
void ReduceSum(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<T>& sharedTmpBuffer, const int32_t count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| sharedTmpBuffer | in | LocalTensor to store the intermediate results |
| repeat | in | repeat times |
| srcRepStride | in | src repeat stride |
| count | in | Number of data involved in calculation |

## Related

- [[kc_performance_patterns_950]] — related_apis references ReduceSum
- [[kc_reduction_optimization_950]] — related_apis references ReduceSum
- [[pit_p014-binary-add-归约对小尺寸输入零次迭代]] — related_apis references ReduceSum

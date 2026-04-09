---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:38"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy, DataCopyCO12DstParams, DataCopyEnhancedParams, DataCopyPad, DataCopyParams]
note_id: api_DataCopy
aliases: [api_DataCopy]
---
# DataCopy

数据搬运。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:38`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool enableSmallC0 = false>
__inout_pipe__(MTE2) void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src,
                                                     const Nd2NzParams& intriParams);

// 重载 2
template <typename T>
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                     const Nd2NzParams& intriParams);

// 重载 3
template <typename T, bool enableSmallC0 = false>
__inout_pipe__(MTE2) void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src,
    const Dn2NzParams& intriParams);

// 重载 4
template <typename T>
__inout_pipe__(MTE3) void DataCopy(const GlobalTensor<T>& dst, const LocalTensor<T>& src,
                                                     const DataCopyParams& repeatParams);

// 重载 5
template <typename T>
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                const DataCopyParams& repeatParams);

// 重载 6
template <typename T, typename U>
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<U>& src,
                                const DataCopyParams& repeatParams);

// 重载 7
template <typename T>
__inout_pipe__(MTE2) void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src,
                                                     const SliceInfo dstSliceInfo[], const SliceInfo srcSliceInfo[],
                                                     const uint32_t dimValue = 1);

// 重载 8
template <typename T>
__inout_pipe__(MTE3) void DataCopy(const GlobalTensor<T>& dst, const LocalTensor<T>& src,
                                                     const SliceInfo dstSliceInfo[], const SliceInfo srcSliceInfo[],
                                                     const uint32_t dimValue = 1);

// 重载 9
template <typename T>
__inout_pipe__(MTE2) void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src,
                                                     const uint32_t count);

// 重载 10
template <typename T>
__inout_pipe__(MTE3) void DataCopy(const GlobalTensor<T>& dst, const LocalTensor<T>& src,
                                                     const uint32_t count);

// 重载 11
template <typename T>
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                const uint32_t count);

// 重载 12
template <typename T>
__inout_pipe__(MTE3) void DataCopy(const GlobalTensor<T>& dst, const LocalTensor<T>& src,
                                                     const Nz2NdParamsFull& intriParams);

// 重载 13
template <typename T>
__inout_pipe__(MTE2) void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src,
                                                     const DataCopyParams& intriParams,
                                                     const DataCopyEnhancedParams& enhancedParams);

// 重载 14
template <typename T>
__inout_pipe__(MTE3) void DataCopy(const GlobalTensor<T>& dst, const LocalTensor<T>& src,
                                                     const DataCopyParams& intriParams,
                                                     const DataCopyEnhancedParams& enhancedParams);

// 重载 15
template <typename T>
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                const DataCopyParams& intriParams, const DataCopyEnhancedParams& enhancedParams);

// 重载 16
template <typename T, typename U>
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<U>& src,
                                const DataCopyCO12DstParams& intriParams);

// 重载 17
template <typename T, typename U>
void DataCopy(const GlobalTensor<T>& dst, const LocalTensor<U>& src,
                                const DataCopyCO12DstParams& intriParams);

// 重载 18
void DataCopy(const LocalTensor<T>& dst, const LocalTensor<U>& src,
                                const DataCopyParams& intriParams, const DataCopyEnhancedParams& enhancedParams);

// 重载 19
__inout_pipe__(V) void DataCopy(const LocalTensor<T>& dst, const LocalTensor<U>& src,
                                                  const DataCopyParams& intriParams,
                                                  const DataCopyEnhancedParams& enhancedParams);

// 重载 20
template <typename T, uint8_t dim, const NdDmaConfig &config = kDefaultNdDmaConfig>
void DataCopy(const LocalTensor<T> &dst, const GlobalTensor<T> &src,
    const MultiCopyParams<T, dim> &params);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| SliceInfo | in | dstSliceInfo[] ub |
| dimValue | in | dim value also for length for dstSliceInfo[] and srcSliceInfo[] |
| count | in | Number of operands |

## Related

- [[kc_kernel_code_patterns_910b]] — related_apis references DataCopy
- [[kc_performance_patterns_910b]] — related_apis references DataCopy
- [[kc_performance_patterns_common]] — related_apis references DataCopy
- [[kc_reduce_kernel_patterns_910b]] — related_apis references DataCopy
- [[kc_reduction_optimization_910b]] — related_apis references DataCopy
- [[kc_tiling_pattern_norm_910b]] — related_apis references DataCopy
- [[oc_elewise_membase_template]] — related_apis references DataCopy

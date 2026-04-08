---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:359"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy, DataCopyExtParams, DataCopyPad, DataCopyPadExtParams, DataCopyPadParams, DataCopyParams]
note_id: api_DataCopyPad
aliases: [api_DataCopyPad]
---
# DataCopyPad

带 Padding 的数据搬运。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:359`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, PaddingMode mode = PaddingMode::Normal>
__inout_pipe__(MTE2) void DataCopyPad(const LocalTensor<T>& dst,
                                                        const GlobalTensor<T>& src,
                                                        const DataCopyParams& dataCopyParams,
                                                        const DataCopyPadParams& padParams);

// 重载 2
template <typename T, PaddingMode mode = PaddingMode::Normal>
__inout_pipe__(MTE3) void DataCopyPad(const GlobalTensor<T>& dst,
                                                        const LocalTensor<T>& src,
                                                        const DataCopyParams& dataCopyParams);

// 重载 3
template <typename T>
void DataCopyPad(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                        const DataCopyParams& dataCopyParams, const Nd2NzParams& nd2nzParams);

// 重载 4
template <typename T, PaddingMode mode = PaddingMode::Normal>
__inout_pipe__(MTE2) void DataCopyPad(const LocalTensor<T>& dst,
                                                        const GlobalTensor<T>& src,
                                                        const DataCopyExtParams& dataCopyParams,
                                                        const DataCopyPadExtParams<T>& padParams);

// 重载 5
__inout_pipe__(MTE2) void DataCopyPad(const LocalTensor<T>& dst,
                                                        const GlobalTensor<T>& src,
                                                        const DataCopyExtParams& dataCopyParams,
                                                        const DataCopyPadExtParams<U>& padParams);

// 重载 6
template <typename T, PaddingMode mode = PaddingMode::Normal>
__inout_pipe__(MTE3) void DataCopyPad(const GlobalTensor<T>& dst,
                                                        const LocalTensor<T>& src,
                                                        const DataCopyExtParams& dataCopyParams);

// 重载 7
template <typename T>
void DataCopyPad(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                        const DataCopyExtParams& dataCopyParams, const Nd2NzParams& nd2nzParams);
```

## Related

- [[kc_double_buffer_tque_910b]] — related_apis references DataCopyPad
- [[kc_performance_patterns_common]] — related_apis references DataCopyPad
- [[kc_transpose_small_c_910b]] — related_apis references DataCopyPad
- [[pit_p034-localtensor-非对齐偏移访问-未定义行为]] — related_apis references DataCopyPad

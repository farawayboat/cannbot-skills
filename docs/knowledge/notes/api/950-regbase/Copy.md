---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:172"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_Copy
---
# Copy

数据拷贝。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:172`
- **验证状态**: confirmed (2026-04-07)

## §A+ 高阶计算 API

## 签名

```cpp
template <typename T, bool isSetMask = true>
__inout_pipe__(V) void Copy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                              const uint64_t mask[], const uint8_t repeatTime,
                                              const CopyRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
__inout_pipe__(V) void Copy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
                                              const uint64_t mask, const uint8_t repeatTime,
                                              const CopyRepeatParams& repeatParams);

// 重载 3
template <typename T, bool isSetMask = true>
__inout_pipe__(V) void Copy(const LocalTensor<T> &dst, const LocalTensor<T> &src,
    const uint32_t count);
```

## 相关

- [[DataCopy]] — 数据搬运
- [[Move]] — 数据移动

---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_createvecindex_intf.h:34"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_CreateVecIndex
aliases: [api_CreateVecIndex]
---
# CreateVecIndex

创建向量索引。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_createvecindex_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
__in_pipe__(S) __out_pipe__(V) void CreateVecIndex(LocalTensor<T> &dst, const T &firstValue,
    uint64_t mask, uint8_t repeatTime, uint16_t dstBlkStride, uint8_t dstRepStride);

// 重载 2
template <typename T>
__in_pipe__(S) __out_pipe__(V) void CreateVecIndex(LocalTensor<T> &dst, const T &firstValue,
    uint64_t mask[], uint8_t repeatTime, uint16_t dstBlkStride, uint8_t dstRepStride);

// 重载 3
template <typename T>
__in_pipe__(S) __out_pipe__(V) void CreateVecIndex(LocalTensor<T> dst, const T &firstValue,
    uint32_t count);
```

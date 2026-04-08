---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:47"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Duplicate
---
# Duplicate

广播标量填充 Tensor。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:47`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Duplicate(const LocalTensor<T>& dst, const T& scalarValue, uint64_t mask,
    const uint8_t repeatTime, const uint16_t dstBlockStride, const uint8_t dstRepeatStride);

// 重载 2
template <typename T, bool isSetMask = true>
void Duplicate(const LocalTensor<T>& dst, const T& scalarValue, uint64_t mask[],
    const uint8_t repeatTime, const uint16_t dstBlockStride, const uint8_t dstRepeatStride);

// 重载 3
template <typename T>
void Duplicate(const LocalTensor<T>& dst, const T& scalarValue, const int32_t& count);

// 重载 4
template <typename T>
void Duplicate(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| scalar | in | input scalar number |
| repeatTime | in | repeat times |
| dstBlockStride | in | dst block stride |
| dstRepeatStride | in | dst repeat stride |
| count | in | number Number of data involved in calculation |
| src | in | input LocalTensor |

## 相关

- [[Fill]] — 类似操作
- [[Broadcast]] — 广播

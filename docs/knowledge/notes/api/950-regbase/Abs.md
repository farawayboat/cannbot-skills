---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:174"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Abs, Relu]
note_id: api_Abs
---
# Abs

逐元素取绝对值。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:174`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Abs(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void Abs(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void Abs(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);

// 重载 4
template <typename T, typename U>
void Abs(const LocalTensor<T>& dst, const LocalTensor<U>& src, const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| repeatTime | in | repeat times |
| count | in | number Number of data involved in calculation |

## 相关

- [[Relu]] — 同为逐元素一元操作
- [[Sign]] — 符号相关

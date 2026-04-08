---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:276"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [ReduceMax]
note_id: api_Max
---
# Max

逐元素取最大值。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:276`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Max(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void Max(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void Max(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src0 | in | input LocalTensor |
| src1 | in | input LocalTensor |
| repeatTime | in | repeat times |
| count | in | number Number of data involved in calculation |

## 相关

- [[Min]] — 对偶操作
- [[Maxs]] — 标量版本
- [[ReduceMax]] — 归约版本

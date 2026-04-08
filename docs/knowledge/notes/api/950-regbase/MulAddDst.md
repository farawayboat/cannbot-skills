---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:236"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_MulAddDst
---
# MulAddDst

逐元素乘加（dst = src0 * src1 + dst）。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:236`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, bool isSetMask = true>
void MulAddDst(const LocalTensor<T>& dst, const LocalTensor<U>& src0,
                                 const LocalTensor<U>& src1, const uint64_t mask[], const uint8_t repeatTime,
                                 const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, typename U, bool isSetMask = true>
void MulAddDst(const LocalTensor<T>& dst, const LocalTensor<U>& src0,
                                 const LocalTensor<U>& src1, uint64_t mask, const uint8_t repeatTime,
                                 const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T, typename U>
void MulAddDst(const LocalTensor<T>& dst, const LocalTensor<U>& src0,
                                 const LocalTensor<U>& src1, const int32_t& count);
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

- [[Mul]] — 乘法
- [[Add]] — 加法
- [[FusedMulAdd]] — 融合乘加

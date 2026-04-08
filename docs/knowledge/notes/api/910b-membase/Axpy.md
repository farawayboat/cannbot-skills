---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_ternary_scalar_intf.h:48"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Muls]
note_id: api_Axpy
---
# Axpy

向量乘标量加法运算

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_ternary_scalar_intf.h:48`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, bool isSetMask = true>
void Axpy(const LocalTensor<T>& dst, const LocalTensor<U>& src, const U& scalarValue,
    uint64_t mask, const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, typename U, bool isSetMask = true>
void Axpy(const LocalTensor<T>& dst, const LocalTensor<U>& src, const U& scalarValue,
    uint64_t mask[], const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, typename U>
void Axpy(const LocalTensor<T>& dst, const LocalTensor<U>& src, const U& scalarValue,
    const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| scalarValue | in | input scalar number |
| repeatTime | in | repeat times |
| count | in | number Number of data involved in calculation |

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Add]] -- 加法运算
- [[Muls]] -- 标量乘法
- [[FusedMulAdd]] -- 融合乘加

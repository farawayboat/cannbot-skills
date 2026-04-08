---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:468"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Relu]
note_id: api_AddRelu
---
# AddRelu

逐元素相加后 ReLU 激活。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:468`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void AddRelu(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                               const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                               const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void AddRelu(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                               const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                               const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void AddRelu(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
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

- [[Add]] — 基础版本
- [[Relu]] — 激活函数
- [[SubRelu]] — 类似融合

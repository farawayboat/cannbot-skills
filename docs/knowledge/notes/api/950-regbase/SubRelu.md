---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:657"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Relu]
note_id: api_SubRelu
---
# SubRelu

逐元素相减后 ReLU 激活。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:657`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void SubRelu(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                               const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                               const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void SubRelu(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                               const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                               const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void SubRelu(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                               const LocalTensor<T>& src1, const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src0 | in | input LocalTensor |
| src1 | in | input LocalTensor |
| repeatTime | in | repeat times |

## 相关

- [[Sub]] — 基础版本
- [[Relu]] — 激活函数
- [[AddRelu]] — 类似融合

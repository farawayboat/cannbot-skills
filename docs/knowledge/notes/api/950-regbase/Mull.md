---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:700"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Mull
---
# Mull

逐元素相乘（长精度输出）。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:700`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void Mull(const LocalTensor<T>& dst0, const LocalTensor<T>& dst1,
    const LocalTensor<T>& src0, const LocalTensor<T>& src1, const uint32_t count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst0 | out | output LocalTensor |
| dst1 | out | output LocalTensor |
| src0 | in | input LocalTensor |
| src1 | in | input LocalTensor |
| count | in | number Number of data involved in calculation |

## 相关

- [[Mul]] — 常规精度版本

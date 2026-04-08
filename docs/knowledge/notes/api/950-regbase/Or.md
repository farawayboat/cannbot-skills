---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:396"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Or
---
# Or

逐元素按位或。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:396`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Or(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                          const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                          const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void Or(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                          const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                          const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void Or(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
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

- [[And]] — 位运算
- [[Xor]] — 位运算
- [[Not]] — 位运算

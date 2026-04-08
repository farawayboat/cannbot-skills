---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:77"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Interleave
---
# Interleave

数据交织。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:77`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void Interleave(const LocalTensor<T>& dst0, const LocalTensor<T>& dst1,
    const LocalTensor<T>& src0, const LocalTensor<T>& src1, const int32_t count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst0 | out | output0 LocalTensor |
| dst1 | out | output1 LocalTensor |
| src0 | in | input0 LocalTensor |
| src1 | in | input1 LocalTensor |
| count | count | number of data calculation, must be even number |

## 相关

- [[DeInterleave]] — 逆操作

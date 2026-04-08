---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:430"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_ShiftLeft
---
# ShiftLeft

逐元素左移。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:430`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U>
void ShiftLeft(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
    const LocalTensor<U>& src1, const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src0 | in | input LocalTensor |
| src1 | in | input LocalTensor |
| count | in | number Number of data involved in calculation |

## 相关

- [[ShiftRight]] — 方向相反
- [[ShiftLefts]] — 标量版本

---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_transpose_intf.h:44"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Transpose
---
# Transpose

转置数据。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_transpose_intf.h:44`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T> void Transpose(const LocalTensor<T>& dst, const LocalTensor<T>& src);

// 重载 2
template <typename T>
void Transpose(const LocalTensor<T> &dst, const LocalTensor<T> &src,
    const LocalTensor<uint8_t> &sharedTmpBuffer, const TransposeParamsExt &transposeParams);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |

## 相关

- [[TransData]] — 格式转换搬运

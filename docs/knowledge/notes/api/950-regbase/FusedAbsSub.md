---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:720"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Abs]
note_id: api_FusedAbsSub
---
# FusedAbsSub

逐元素先相减再取绝对值。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:720`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void FusedAbsSub(const LocalTensor<T> &dst, const LocalTensor<T> &src0, 
    const LocalTensor<T> &src1, const uint32_t count);
```

## 相关

- [[Sub]] — 基础减法
- [[Abs]] — 基础绝对值

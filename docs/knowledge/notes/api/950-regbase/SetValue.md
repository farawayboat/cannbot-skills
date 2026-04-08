---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_tensor.h:149"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_SetValue
---
# SetValue

设置 Tensor 指定位置的值。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:149`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename U> __aicore__ inline LocalTensor<U> ReinterpretCast() const;
template <typename S> __inout_pipe__(S) void SetValue(const uint32_t index, const S value) const;

// 重载 2
template <typename S> __aicore__ inline __inout_pipe__(S)
void SetValue(const uint32_t index, const S value) const;

// 重载 3
void SetValue(const uint64_t offset, PrimType value);
```

## 相关

- [[GetValue]] — 逆操作

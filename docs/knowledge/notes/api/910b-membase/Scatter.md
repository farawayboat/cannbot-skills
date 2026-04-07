---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_scatter_intf.h:44"
verified_date: "2026-04-07"
tags: [api, verified]
---
# Scatter

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_scatter_intf.h:44`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void Scatter(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<uint32_t>& dstOffset, const uint32_t dstBaseAddr, const uint64_t mask,
    const uint8_t repeatTime, const uint8_t srcRepStride);

// 重载 2
template <typename T>
void Scatter(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<uint32_t>& dstOffset, const uint32_t dstBaseAddr, const uint64_t mask[],
    const uint8_t repeatTime, const uint8_t srcRepStride);

// 重载 3
template <typename T>
void Scatter(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<uint32_t>& dstOffset, const uint32_t dstBaseAddr, const uint32_t count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| dstOffset | in | input LocalTensor |
| mask | in | valid element count |
| repeatTime | in | repeat times |
| srcRepStride | in | src repeat stride |
| count | in | element count |

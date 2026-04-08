---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_scatter_intf.h:44"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_Scatter
---
# Scatter

根据索引将数据分发到目标tensor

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

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- dstOffset中的偏移地址不能有相同值，如果存在2个或者多个偏移重复的情况，行为是不可预期的。

## 相关

- [[Gather]] -- 数据收集
- [[DataCopy]] -- 数据搬运

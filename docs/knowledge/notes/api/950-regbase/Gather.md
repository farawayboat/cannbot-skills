---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_intf.h:62"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Gather
---
# Gather

按索引收集数据。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_intf.h:62`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void Gather(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseAddr, const uint64_t mask,
    const uint8_t repeatTime, const uint16_t dstRepStride);

// 重载 2
template <typename T>
void Gather(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseAddr, const uint64_t mask[],
    const uint8_t repeatTime, const uint16_t dstRepStride);

// 重载 3
template <typename T>
void Gather(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseAddr, const uint32_t count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| srcOffset | in | input LocalTensor |
| srcBaseAddr | in | base address of src |
| mask | in | valid element count |
| repeatTime | in | repeat times |
| dstRepStride | in | dst repeat stride |
| count | in | element count |

## 相关

- [[GatherMask]] — 掩码版本
- [[Select]] — 条件选择

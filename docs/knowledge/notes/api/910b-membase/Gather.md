---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_intf.h:62"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_Gather
---
# Gather

根据索引从源tensor中收集数据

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

## 使用说明

- Atlas A2 支持的数据类型：int16_t/uint16_t/int32_t/uint32_t/float/half/bfloat16_tAtlas200I/500A2推理产品，支持的数据类型为：uint8_t/int8_t/uint16_t/int16_t/half/uint32_t/int32_t/floatAtlas推理系列产品AICore，支持的数据类型为：int16_t/uint16_t/int32_t/uint32_t/float/half表4-236参数说明参数名称输入/输出含义dst输出目的操作数

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Scatter]] -- 数据分发
- [[GatherMask]] -- 带mask的gather
- [[DataCopy]] -- 数据搬运

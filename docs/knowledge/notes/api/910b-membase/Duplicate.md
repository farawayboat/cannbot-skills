---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:47"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [AscendC::Duplicate, Cast, DataCopy]
note_id: api_Duplicate
---
# Duplicate

将标量值复制填充到目标tensor

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:47`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Duplicate(const LocalTensor<T>& dst, const T& scalarValue, uint64_t mask,
    const uint8_t repeatTime, const uint16_t dstBlockStride, const uint8_t dstRepeatStride);

// 重载 2
template <typename T, bool isSetMask = true>
void Duplicate(const LocalTensor<T>& dst, const T& scalarValue, uint64_t mask[],
    const uint8_t repeatTime, const uint16_t dstBlockStride, const uint8_t dstRepeatStride);

// 重载 3
template <typename T>
void Duplicate(const LocalTensor<T>& dst, const T& scalarValue, const int32_t& count);

// 重载 4
template <typename T>
void Duplicate(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| scalar | in | input scalar number |
| repeatTime | in | repeat times |
| dstBlockStride | in | dst block stride |
| dstRepeatStride | in | dst repeat stride |
| count | in | number Number of data involved in calculation |
| src | in | input LocalTensor |

## 使用说明

- Atlas A2 支持的数据类型：int16_t、uint16_t、half、bfloat16_t、int32_t、uint32_t、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 返回值说明无调用示例本示例仅展示Compute流程的部分代码。如需运行，请将代码段复制并粘贴到样例模板中的Compute函数对应位置。
- tensor高维切分计算样例-mask连续模式uint64_t mask = 128;half scalar = 18.0;// repeatTime = 2, 128 elements one repeat, 256 elements total// dstBlkStride = 1, no gap between blocks in one repeat// dstRepStride = 8, no gap between repeatsAscendC::Duplicate(dstLocal, scalar, mask, 2, 1, 8 );
- tensor高维切分计算样例-mask逐bit模式
- uint64_t mask[2] = { UINT64_MAX, UINT64_MAX };half scalar = 18.0;// repeatTime = 2, 128 elements one repeat, 256 elements total// dstBlkStride = 1, no gap between blocks in one repeat// dstRepStride = 8, no gap between repeatsAscendC::Duplicate(dstLocal, scalar, mask, 2, 1, 8 );
- tensor前n个数据计算样例，源操作数为标量half inputVal(18.0);AscendC::Duplicate<half>(dstLocal, inputVal, srcDataSize);结果示例如下：
- scalar: 18.0dstLocal: [18.0 18.0 18.0 ... 18.0 18.0]更多样例您可以参考以下样例，了解如何使用Duplicate指令的tensor高维切分计算接口，进行更灵活的操作、实现更高级的功能。本示例仅展示Compute流程的部分代码。如需运行，请将代码段复制并粘贴到样例模板中的Compute函数对应位置。
- 通过tensor高维切分计算接口中的mask连续模式，实现数据非连续计算。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Cast]] -- 类型转换
- [[DataCopy]] -- 数据搬运

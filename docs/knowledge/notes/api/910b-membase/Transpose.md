---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_transpose_intf.h:44"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_Transpose
---
# Transpose

数据转置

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

## 使用说明

- Atlas A2 支持的数据类型：uint16_t/int16_t/halfAtlas200I/500A2推理产品，支持的数据类型为：uint16_t/int16_t/halfAtlas推理系列产品AICore，支持的数据类型为：uint16_t/int16_t/halfAtlas训练系列产品，支持的数据类型为：uint16_t/int16_t/half●增强转置:–transposeType为TRANSPOSE_ND2ND_B16：AtlasA3训练系列产品/AtlasA3推理系列产品，支持的数据类型为：uint16_tAtlasA2训练系列产品/AtlasA2推理系列产品，支持的数据类型为：uint16_tAtlas200I/500A2推理产品，支持的数据类型为：uint16_tAtlas推理系列产品AICore，支持的数据类型为：uint16_t–transposeType为TRANSPOSE_NCHW2NHWC或TRANSPOSE_NHWC2NCHW：AtlasA3训练系列产品/AtlasA3推理系列产品，支持的数据类型为：int8_t/uint8_t/int16_t/uint16_t/half/int32_t/uint32_t/floatAtlasA2训练系列产品/AtlasA2推理系列产品，支持的数据类型为：int8_t/uint8_t/int16_t/uint16_t/half/int32_t/uint32_t/floatAtlas推理系列产品AICore，支持的数据类型为：int8_t/uint8_t/int16_t/uint16_t/half/int32_t/uint32_t/float表4-205接口参数说明参数名称输入/输出含义dst输出目的操作数
- 支持以下调用方式：
  - 普通接口调用示例，该示例对[16,16]的half类型矩阵进行转置。
  - 增强接口调用示例，完成half类型的[N,C,H,W]->[N,H,W,C]转置。

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 普通转置接口支持src和dst复用。
- 增强转置接口，transposeType为TRANSPOSE_ND2ND_B16时支持src和dst复用，transposeType为TRANSPOSE_NCHW2NHWC、TRANSPOSE_NHWC2NCHW时不支持src和dst复用。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[DataCopy]] -- 数据搬运
- [[Gather]] -- 数据收集

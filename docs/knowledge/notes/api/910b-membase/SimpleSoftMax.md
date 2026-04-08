---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/activation/simplesoftmax.h:51"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [SoftMax]
note_id: api_SimpleSoftMax
---
# SimpleSoftMax

对输入tensor按行做简化版SoftMax归一化计算

- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/simplesoftmax.h:51`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- srcTensor和dstTensor的Tensor空间可以复用。
- inSumTensor和inMaxTensor为输入，并且last轴长度必须固定32Byte。
- inSumTensor和inMaxTensor的数据类型需要保持一致。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 当参数softmaxShapeInfo中srcM != oriSrcM 或者 srcK != oriSrcK时，开发者需要对GM上的原始输入(oriSrcM, oriSrcK)在M或K方向补齐数据到(srcM, srcK)，补齐的数据会参与部分运算，在输入输出复用的场景下，API的计算结果会覆盖srcTensor中补齐的原始数据，在输入输出不复用的场景下，API的计算结果会覆盖dstTensor中对应srcTensor补齐位置的数据。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[SoftMax]] -- 标准版本
- [[LogSoftMax]] -- Log版本

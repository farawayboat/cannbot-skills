---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/activation/softmax.h:51"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [SoftMax]
note_id: api_SoftMax
---
# SoftMax

对输入tensor按行做SoftMax归一化计算

- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/softmax.h:51`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- src和dst的Tensor空间可以复用。
- sumTensor和maxTensor为输出，并且last轴长度必须固定32Byte，非last轴大小需要和src以及dst保持一致。
- sumTensor和maxTensor的数据类型需要保持一致。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[SimpleSoftMax]] -- 简化版本
- [[LogSoftMax]] -- Log版本
- [[SoftmaxGrad]] -- 反向

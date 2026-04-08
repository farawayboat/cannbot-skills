---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/activation/gelu.h:79"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Gelu, Relu]
note_id: api_FasterGelu
---
# FasterGelu

GELU激活函数的快速近似实现

- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/gelu.h:79`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 源操作数和目的操作数的Tensor空间可以复用。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 当前仅支持ND格式的输入，不支持其他格式。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Gelu]] -- 标准版本
- [[Relu]] -- 激活函数
- [[Silu]] -- 激活函数

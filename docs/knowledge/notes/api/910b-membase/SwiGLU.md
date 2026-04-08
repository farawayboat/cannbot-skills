---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/activation/swiglu.h:46"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_SwiGLU
---
# SwiGLU

SwiGLU门控线性单元

- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/swiglu.h:46`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 不支持源操作数与目的操作数地址重叠。
- 当前仅支持ND格式的输入，不支持其他格式。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[GeGLU]] -- GLU变体
- [[ReGlu]] -- GLU变体
- [[Swish]] -- 激活函数

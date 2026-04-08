---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/activation/silu.h:43"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Gelu, Sigmoid]
note_id: api_Silu
---
# Silu

SiLU激活函数，计算x*Sigmoid(x)

- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/silu.h:43`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 操作数地址偏移对齐要求请参见4.2 通用说明和约束。
- 不支持源操作数与目的操作数地址重叠。
- 当前仅支持ND格式的输入，不支持其他格式。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Sigmoid]] -- Silu=x*Sigmoid(x)
- [[Swish]] -- 类似激活
- [[Gelu]] -- 激活函数

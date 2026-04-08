---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/math/power.h:13"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Exp, Sqrt]
note_id: api_Power
---
# Power

按元素求幂运算

- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/power.h:13`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float、int32_t

## 注意事项

- 不支持源操作数与目的操作数地址重叠。
- 对于Atlas 推理系列产品AI Core，幂运算的指数必须小于231-1。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Exp]] -- 幂运算
- [[Log]] -- 对数
- [[Sqrt]] -- 开方

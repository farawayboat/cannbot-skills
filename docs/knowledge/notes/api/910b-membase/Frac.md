---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/math/frac_tiling.h:35"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Frac
---
# Frac

按元素做取小数计算

- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/frac_tiling.h:35`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 针对Atlas 推理系列产品AI Core，输入数据限制在[-2147483647.0,
- 不支持源操作数与目的操作数地址重叠。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Floor]] -- 取整函数
- [[Trunc]] -- 取整函数
- [[Fmod]] -- 取模

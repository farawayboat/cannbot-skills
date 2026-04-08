---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/activation/logsoftmax.h:47"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [SoftMax]
note_id: api_LogSoftMax
---
# LogSoftMax

对输入tensor按行做LogSoftMax计算

- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/logsoftmax.h:47`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 输入源数据需保持值域在[-2147483647.0, 2147483647.0]。若输入不在范围内，输出结果无效。
- 不支持源操作数与目的操作数地址重叠。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[SoftMax]] -- 标准版本
- [[SimpleSoftMax]] -- 简化版本

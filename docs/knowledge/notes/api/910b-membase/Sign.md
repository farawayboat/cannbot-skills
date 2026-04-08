---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/math/sign.h:50"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Abs]
note_id: api_Sign
---
# Sign

按元素执行Sign操作，Sign是指返回输入数据的符号，如果为0则返回0，如果为正数则返回1，如果为负数则返回-1

- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/sign.h:50`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 不支持源操作数与目的操作数地址重叠。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Abs]] -- 绝对值
- [[Compare]] -- 比较运算

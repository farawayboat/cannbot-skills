---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:68"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Acos
---
# Acos

按元素做反余弦函数计算

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:68`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Acos(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 输入源数据需保持值域在[-1, 1]。若输入不在范围内，输出结果无效。
- 不支持源操作数与目的操作数地址重叠。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Asin]] -- 反三角函数
- [[Atan]] -- 反三角函数
- [[Cos]] -- 三角函数

---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:33"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Trunc
---
# Trunc

按元素做浮点数截断，即向零取整操作

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Trunc(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 针对Atlas 推理系列产品AI Core，输入数据限制在[-2147483647.0,
- 支持源操作数与目的操作数地址重叠。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Ceil]] -- 取整函数
- [[Floor]] -- 取整函数
- [[Round]] -- 取整函数

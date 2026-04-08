---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Ceil
---
# Ceil

获取大于或等于x的最小的整数值，即向正无穷取整操作

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Ceil(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 针对Atlas 推理系列产品AI Core，输入数据限制在[-2147483647.0,
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Floor]] -- 取整函数
- [[Round]] -- 取整函数
- [[Trunc]] -- 取整函数

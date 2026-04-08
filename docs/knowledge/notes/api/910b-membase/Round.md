---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:21"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Round
---
# Round

将输入的元素四舍五入到最接近的整数

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:21`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Round(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Ceil]] -- 取整函数
- [[Floor]] -- 取整函数
- [[Trunc]] -- 取整函数

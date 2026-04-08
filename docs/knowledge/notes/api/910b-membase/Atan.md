---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:37"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Atan
---
# Atan

按元素做三角函数反正切运算

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:37`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Atan(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 当前Log接口（包括Log2/Log10）不需要extraBuf。maxLiveNodeCount当前仅Log2接口src类型为half时需要。
- 当extraBuf反推出的currentShapeSize * typeSize < 256B时，currentShapeSize按照256B/typeSize的值向上取整。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Acos]] -- 反三角函数
- [[Asin]] -- 反三角函数
- [[Tan]] -- 三角函数

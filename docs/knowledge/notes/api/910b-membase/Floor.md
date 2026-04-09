---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:27"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Floor
aliases: [api_Floor]
---
# Floor

获取小于或等于x的最小的整数值，即向负无穷取整操作

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:27`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Floor(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 产品支持：Atlas A2、Atlas A3

## Related

- [[pit_p027-membase-bf16-必须使用独立-cast-类]] — related_apis references Floor

---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/op_frame/elemwise_frame.h:71"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_CopyIn
---
# CopyIn

输入数据搬入。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/op_frame/elemwise_frame.h:71`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
bool CopyIn(int32_t progress);
```

## 相关

- [[CopyOut]] — 方向相反
- [[DataCopy]] — 底层搬运

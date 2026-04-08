---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/op_frame/elemwise_frame.h:73"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_CopyOut
---
# CopyOut

输出数据搬出。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/op_frame/elemwise_frame.h:73`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
bool CopyOut(int32_t progress);
```

## 相关

- [[CopyIn]] — 方向相反
- [[DataCopy]] — 底层搬运

---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_tpipe.h:59"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [FreeTensor]
note_id: api_FreeTensor
aliases: [api_FreeTensor]
---
# FreeTensor

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:59`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T> void FreeTensor(LocalTensor<T>& tensor);
```

## Related

- [[kc_double_buffer_tque_910b]] — related_apis references FreeTensor

---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_tpipe.h:53"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [AllocTensor, DeQue, FreeTensor]
note_id: api_AllocTensor
aliases: [api_AllocTensor]
---
# AllocTensor

分配 Tensor 缓冲区。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:53`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T> __aicore__ inline __sync_noalias__ LocalTensor<T> AllocTensor();
template <typename T> __sync_noalias__ void AllocTensor(LocalTensor<T>& tensor);

// 重载 2
template <typename T> __aicore__ inline __sync_alias__ LocalTensor<T> AllocTensor();
template <typename T> __sync_alias__ void AllocTensor(LocalTensor<T>& tensor);

// 重载 3
template <typename T> __aicore__ inline LocalTensor<T> DeQue();
template <typename T> LocalTensor<T> AllocTensor();
```

## Related

- [[kc_double_buffer_tque_910b]] — related_apis references AllocTensor
- [[kc_kernel_code_patterns_910b]] — related_apis references AllocTensor

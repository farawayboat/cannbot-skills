---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_tpipe.h:229"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [AllocTensor, FreeTensor]
note_id: api_InitBuffer
---
# InitBuffer

初始化缓冲区。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:229`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <class T> bool InitBuffer(T& que, uint8_t num, uint32_t len);

// 重载 2
template <class T> __aicore__ inline bool InitBuffer(T& que, uint8_t num, uint32_t len);
template <TPosition bufPos> bool InitBuffer(TBuf<bufPos>& buf, uint32_t len);

// 重载 3
template <class T, class U, class V, class... Addrs>
bool InitBuffer(T& que, const Std::tuple<U, V>& addr0, const Addrs&... addrs);

// 重载 4
template <TPosition pos> bool InitBuffer(TBuf<pos>& buf, uint32_t len);
```

## 相关

- [[AllocTensor]] — 分配
- [[FreeTensor]] — 释放

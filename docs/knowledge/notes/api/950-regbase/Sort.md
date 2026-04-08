---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_proposal_intf.h:53"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Sort
---
# Sort

排序。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_proposal_intf.h:53`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isFullSort>
void Sort(const LocalTensor<T> &dst, const LocalTensor<T> &concat,
    const LocalTensor<uint32_t> &index, LocalTensor<T> &tmp, const int32_t repeatTime);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| concat | in | input LocalTensor |
| index | in | input LocalTensor |
| tmp | in | tmp buffer |
| repeatTime | in | repeat times |

## 相关

- [[TopK]] — 取前K

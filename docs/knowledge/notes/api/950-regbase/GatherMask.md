---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_mask_intf.h:35"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_GatherMask
---
# GatherMask

按掩码收集数据。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_mask_intf.h:35`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, GatherMaskMode mode = defaultGatherMaskMode>
void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
    const LocalTensor<U>& src1Pattern, const bool reduceMode, const uint32_t mask,
    const GatherMaskParams& gatherMaskParams, uint64_t& rsvdCnt);

// 重载 2
template <typename T, GatherMaskMode mode = defaultGatherMaskMode>
void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
    const uint8_t src1Pattern, const bool reduceMode, const uint32_t mask, const GatherMaskParams& gatherMaskParams,
    uint64_t& rsvdCnt);
```

## 相关

- [[Gather]] — 收集操作
- [[CreateMask]] — 创建掩码

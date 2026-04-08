---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_mask_intf.h:35"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_GatherMask
---
# GatherMask

带mask的数据收集操作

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

## 使用说明

- Atlas A2 支持的数据类型：half/bfloat16_t/uint16_t/int16_t/float/uint32_t/int32_tAtlas200I/500A2推理产品，支持的数据类型为：half/uint16_t/int16_t/float/uint32_t/int32_tAtlas推理系列产品AICore，支持的数据类型为：half/uint16_t/int16_t/float/uint32_t/int32_tU用户自定义模式下src1Pattern的数据类型
- 支持以下调用方式：
  - 用户自定义Tensor样例
  - 内置固定模式

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 若调用该接口前为Counter模式，在调用该接口后需要显式设置回Counter模式（接口内部执行结束后会设置为Normal模式）。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Gather]] -- 标准gather
- [[Scatter]] -- 数据分发

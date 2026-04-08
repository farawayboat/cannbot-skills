---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:33"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Adds, Muls]
note_id: api_Muls
aliases: [api_Muls]
---
# Muls

矢量内每个元素与标量求积

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void Muls(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## 使用说明

- Atlas A2 支持的数据类型：half/int16_t/float/int32_tAtlasA3训练系列产品/AtlasA3推理系列产品，支持的数据类型为：half/int16_t/float/int32_tAtlas200I/500A2推理产品，支持的数据类型为：half/int16_t/float/int32_tUscalarValue数据类型

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## Related

- [[oc_elewise_membase_template]] — related_apis references Muls

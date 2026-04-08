---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:36"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Maxs
---
# Maxs

源操作数矢量内每个元素与标量相比，如果比标量大，则取源操作数值，比标量的值小，则取标量值

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:36`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, typename U, MaskMergeMode mode = MaskMergeMode::ZEROING, typename S>
void Maxs(S& dstReg, S& srcReg, U scalarValue, MaskReg& mask);
```

## 使用说明

- Atlas A2 支持的数据类型：half、int16_t、float、int32_t

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Max]] -- 向量极值
- [[Mins]] -- 标量极值

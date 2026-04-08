---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Compare
---
# Compare

按元素比较两个tensor

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, CMPMODE mode = CMPMODE::EQ, typename U>
void Compare(MaskReg& dst, U& srcReg0, U& srcReg1, MaskReg& mask);
```

## 使用说明

- Atlas A2 支持的数据类型：half（所有CMPMODE都支持）、float（所有CMPMODE都支持）、int32_t（只支持CMPMODE::EQ）

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- dst按照小端顺序排序成二进制结果，对应src中相应位置的数据比较结果。
- 使用整个tensor参与计算的运算符重载功能，src0和src1需满足256字节对齐；使用tensor前n个数据参与计算的接口，设置count时，需要保证count个元素所占空间256字节对齐。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Select]] -- 条件选择
- [[Max]] -- 极值
- [[Min]] -- 极值

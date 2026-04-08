---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_unary_intf.h:49"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Exp, Sqrt]
note_id: api_Log
---
# Log

按元素以e、2、10为底做对数运算

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_unary_intf.h:49`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, auto mode = MaskMergeMode::ZEROING, typename U>
void Log(U& dstReg, U& srcReg, MaskReg& mask);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 不支持源操作数与目的操作数地址重叠。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Exp]] -- 指数/对数互逆
- [[Sqrt]] -- 常见数学函数

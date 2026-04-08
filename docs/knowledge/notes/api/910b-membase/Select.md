---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:57"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Select
---
# Select

根据条件选择对应元素

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:57`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void Select(MaskReg& dst, MaskReg& src0, MaskReg& src1, MaskReg& mask);
```

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 针对Atlas A2 训练系列产品/Atlas A2 推理系列产品，对于模式1和模式2，使用时需要预留8K的Unified Buffer空间，作为接口的临时数据存放区。
- 针对Atlas A3 训练系列产品/Atlas A3 推理系列产品，对于模式1和模式2，使用时需要预留8K的Unified Buffer空间，作为接口的临时数据存放区。
- 针对Atlas 推理系列产品AI Core，对于模式1和模式2，使用时需要预留8K的Unified Buffer空间，作为接口的临时数据存放区。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Compare]] -- 比较运算
- [[Max]] -- 极值
- [[Min]] -- 极值

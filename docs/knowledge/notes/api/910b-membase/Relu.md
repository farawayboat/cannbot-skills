---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:454"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Gelu, Relu, Sigmoid]
note_id: api_Relu
---
# Relu

按元素做线性整流Relu

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:454`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half/int32_t/floatAtlasA3训练系列产品/AtlasA3推理系列产品，支持的数据类型为：half/int32_t/floatAtlas200I/500A2推理产品，支持的数据类型为：half/int32_t/floatisSetMask是否在接口内部设置mask

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[LeakyRelu]] -- 带泄漏的ReLU
- [[Gelu]] -- 激活函数
- [[Sigmoid]] -- 激活函数

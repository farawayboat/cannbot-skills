---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/reduce/mean.h:54"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [ReduceSum以及WholeReduceSum的内部的相加方式一致]
note_id: api_Mean
---
# Mean

根据最后一轴的方向对各元素求平均值

- **SDK 来源**: `$INCLUDE_DIR/adv_api/reduce/mean.h:54`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float
- 支持以下调用方式：
  - kernel侧调用示例
  - host侧tiling定义如下：
  - host侧tiling实现如下：

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 不支持源操作数与目的操作数地址重叠。
- 不支持sharedTmpBuffer与源操作数和目的操作数地址重叠。
- 当前仅支持ND格式的输入，不支持其他格式。
- 对于mean，采用的方式为先求和再做除法，其求和时内部使用的底层相加方式与Sum、ReduceSum以及WholeReduceSum的内部的相加方式一致，采用二叉树方式，两两相加，可参考Sum。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Sum]] -- 求和
- [[ReduceMean]] -- 多维归约均值

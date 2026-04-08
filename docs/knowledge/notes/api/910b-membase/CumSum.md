---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/adv_api/math/cumsum.h:58"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_CumSum
---
# CumSum

沿指定维度做累加求和

- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/cumsum.h:58`
- **验证状态**: confirmed (2026-04-07)

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 输入input只支持二维结构。
- cumSumInfo.inner * sizeof(T)必须是32字节的整数倍。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Sum]] -- 求和
- [[Add]] -- 加法

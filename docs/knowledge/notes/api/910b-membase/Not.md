---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:350"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Not
---
# Not

按元素做按位取反

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:350`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Not(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void Not(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void Not(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| repeatTime | in | repeat times |
| count | in | number Number of data involved in calculation |

## 使用说明

- Atlas A2 支持的数据类型：int16_t/uint16_tAtlasA3训练系列产品/AtlasA3推理系列产品，支持的数据类型为：int16_t/uint16_tAtlas200I/500A2推理产品，支持的数据类型为：int16_t/uint16_tisSetMask是否在接口内部设置mask

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[And]] -- 逻辑运算
- [[Or]] -- 逻辑运算

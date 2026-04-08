---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:57"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Adds]
note_id: api_Add
---
# Add

按元素求和

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:57`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void Add(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void Add(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void Add(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src0 | in | input LocalTensor |
| src1 | in | input LocalTensor |
| repeatTime | in | repeat times |
| count | in | number Number of data involved in calculation |

## 使用说明

- Atlas A2 支持的数据类型：half、int16_t、int32_t、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 使用整个tensor参与计算接口进行符号重载时，运算量为目的LocalTensor的长度。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Sub]] -- 算术运算
- [[Mul]] -- 算术运算
- [[Adds]] -- 标量加法

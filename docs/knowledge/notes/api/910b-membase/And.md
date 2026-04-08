---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:356"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_And
---
# And

每对elements按位与运算，公式表达如下

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:356`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void And(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void And(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void And(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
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

- Atlas A2 支持的数据类型：int16_t、uint16_t

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 使用整个tensor参与计算接口符号重载时，运算量为目的LocalTensor的总长度。
- 特别地，针对uint32_t/int32_t类型的And操作，支持通过ReinterpretCast的方式来实现：使用Local Tensor的ReinterpretCast转换成uint16_t/int16_t后再调用And进行计算。直接传入uint32_t/int32_t类型的数据，在不同版本型号上表现会有所差异，考虑到算子在各个版本中的兼容性，不建议使用这种直接传入的方式：
- –整个tensor参与计算和tensor前n个数据计算接口支持传入uint32_t/int32_t类型，但是tensor前n个数据计算的count需要设置为期望计算个数的2倍才能精
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Or]] -- 逻辑运算
- [[Not]] -- 逻辑运算

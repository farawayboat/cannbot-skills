---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:560"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [AscendC::FusedMulAdd]
note_id: api_FusedMulAdd
---
# FusedMulAdd

融合乘加运算

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:560`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true>
void FusedMulAdd(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                                   const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                                   const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true>
void FusedMulAdd(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                                   const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                                   const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T>
void FusedMulAdd(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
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

- Atlas A2 支持的数据类型：half、float
- 支持以下调用方式：
  - 高维切分计算接口样例-mask连续模式（half类型输入）uint64_t mask = 128;// repeatTime = 2，一次迭代计算128个数，共计算256个数// dstBlkStride, src0BlkStride, src1BlkStride = 1，单次迭代内数据连续读取和写入// dstRepStride, src0RepStride, src1RepStride = 8，相邻迭代间数据连续读取和写入AscendC::FusedMulAdd(dstLocal, src0Local, src1Local, mask, 2, { 1, 1, 1, 8, 8, 8 });
  - 高维切分计算接口样例-mask逐bit模式（half类型输入）uint64_t mask[2] = { UINT64_MAX, UINT64_MAX };// repeatTime = 2，一次迭代计算128个数，共计算256个数// dstBlkStride, src0BlkStride, src1BlkStride = 1，单次迭代内数据连续读取和写入// dstRepStride, src0RepStride, src1RepStride = 8，相邻迭代间数据连续读取和写入AscendC::FusedMulAdd(dstLocal, src0Local, src1Local, mask, 2, { 1, 1, 1, 8, 8, 8 });
  - tensor前n个数据计算样例（half类型输入）AscendC::FusedMulAdd(dstLocal, src0Local, src1Local, 256);结果示例如下：

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Mul]] -- 乘法
- [[Add]] -- 加法
- [[Axpy]] -- 乘加

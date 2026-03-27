# 自定义 Vf 开发指南

## 何时需要自定义 Vf

当以下条件都不满足时，需要自定义 Vf：
1. `vec.h` 中没有对应的 Vec 操作
2. `AscendC adv_api` 中有对应 API，但需要临时 buffer

## 自定义 Vf 模板

参考 `ops-math/math/sign/op_kernel/arch35/sign.h` 的 SignCustom 写法：

```cpp
#include "atvoss/util/dag.h"
#include "atvoss/util/vec.h"
#include "atvoss/util/placeholder.h"
#include "kernel_operator.h"

namespace {OpName}Dag {
using namespace Ops::Base;

template <class T>
struct {Op}Custom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline {Op}Custom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        using MicroAPI = AscendC::MicroAPI;
        using RegTrait = AscendC::MicroAPI::RegTraitNumOne;

        uint32_t dtypeSize = sizeof(T);
        uint32_t VL = AscendC::VECTOR_REG_WIDTH / dtypeSize;
        uint16_t loopNum = CeilDiv(count, VL);
        uint32_t vlSize = VL;

        __VEC_SCOPE__() {
            __ubuf__ T* srcAddr = (__ubuf__ T*)src.GetPhyAddr();
            __ubuf__ T* dstAddr = (__ubuf__ T*)dst.GetPhyAddr();

            MicroAPI::RegTensor<T, RegTrait> vregInput;
            MicroAPI::RegTensor<T, RegTrait> vregOutput;
            MicroAPI::MaskReg mask;

            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = MicroAPI::UpdateMask<T, RegTrait>(count);
                MicroAPI::DataCopy(vregInput, (__ubuf__ T*)(srcAddr + loopIdx * vlSize));

                // 实现计算逻辑
                // ...

                MicroAPI::DataCopy((__ubuf__ T*)(dstAddr + loopIdx * vlSize), vregOutput, mask);
            }
        }
#endif
    }
};
}  // namespace {OpName}Dag
```

## 常用 AscendC 微指令

### 数据传输
```cpp
MicroAPI::DataCopy(dst, src, count);                    // 复制
MicroAPI::DataCopy(dst, (__ubuf__ T*)(addr), mask);     // 从地址复制
```

### 算术运算
```cpp
MicroAPI::Add(dst, src1, src2, mask);      // 加法
MicroAPI::Sub(dst, src1, src2, mask);      // 减法
MicroAPI::Mul(dst, src1, src2, mask);      // 乘法
MicroAPI::Div(dst, src1, src2, mask);      // 除法
MicroAPI::Muls(dst, src, scalar, mask);   // 标量乘法
MicroAPI::Adds(dst, src, scalar, mask);   // 标量加法
```

### 一元运算
```cpp
MicroAPI::Abs(dst, src, mask);            // 绝对值
MicroAPI::Sqrt(dst, src, mask);           // 平方根
MicroAPI::Neg(dst, src, mask);           // 取负
MicroAPI::Reciprocal(dst, src, mask);    // 倒数
```

### 比较与选择
```cpp
MicroAPI::CompareScalar(mask, src, scalar, CMPMODE::GT);  // 比较
MicroAPI::Select(dst, src1, src2, condMask);               // 条件选择
```

### 常量
```cpp
MicroAPI::Duplicate(reg, value, mask);   // 复制常量到寄存器
```

### Cast
```cpp
MicroAPI::Cast<dstType, srcType>(dst, src, RoundMode::CAST_NONE, mask);
```

## 注册类型
```cpp
MicroAPI::RegTensor<T, RegTrait> reg;    // 注册类型
MicroAPI::MaskReg mask;                   // Mask 类型
```

### RegTrait 类型
```cpp
AscendC::MicroAPI::RegTraitNumOne   // 单寄存器（用于 half/float）
AscendC::MicroAPI::RegTraitNumTwo   // 双寄存器（用于 int64）
```

## SignCustom 完整示例

```cpp
template <class T>
struct SignCustom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline SignCustom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        uint32_t dtypeSize = sizeof(T);
        uint32_t VL = AscendC::VECTOR_REG_WIDTH / dtypeSize;
        uint16_t loopNum = CeilDivision(count, VL);
        uint32_t vlSize = VL;
        __VEC_SCOPE__() {
            __ubuf__ T* srcAddr = (__ubuf__ T*)src.GetPhyAddr();
            __ubuf__ T* dstAddr = (__ubuf__ T*)dst.GetPhyAddr();

            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregInput;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregZeros;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregOnes;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregLeft;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregRight;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregOutput;

            AscendC::MicroAPI::MaskReg vregLeftMask;
            AscendC::MicroAPI::MaskReg vregRightMask;
            AscendC::MicroAPI::MaskReg mask;

            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = AscendC::MicroAPI::UpdateMask<T, AscendC::MicroAPI::RegTraitNumOne>(count);
                // OpCopyIn0
                AscendC::MicroAPI::DataCopy(vregInput, (__ubuf__ T*)(srcAddr + loopIdx * vlSize));
                // compute sign
                AscendC::MicroAPI::CompareScalar<
                    T, AscendC::CMPMODE::GT, AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne>, T>(
                    vregLeftMask, vregInput, (T)0.0, mask);
                AscendC::MicroAPI::CompareScalar<
                    T, AscendC::CMPMODE::LT, AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne>, T>(
                    vregRightMask, vregInput, (T)0.0, mask);

                AscendC::MicroAPI::Duplicate(vregOnes, (T)1.0, mask);
                AscendC::MicroAPI::Duplicate(vregZeros, (T)0.0, mask);
                AscendC::MicroAPI::Select<T>(vregLeft, vregOnes, vregZeros, vregLeftMask);
                AscendC::MicroAPI::Select<T>(vregRight, vregOnes, vregZeros, vregRightMask);

                AscendC::MicroAPI::Sub(vregOutput, vregLeft, vregRight, mask);
                // OpCopyOut
                AscendC::MicroAPI::DataCopy((__ubuf__ T*)(dstAddr + loopIdx * vlSize), vregOutput, mask);
            }
        }
#endif
    }
};
```

## DAG 定义中使用自定义 Vf

```cpp
template <typename T>
struct SignOp {
    using OpCopyIn = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using OpSign = Bind<SignDag::SignCustom<T>, OpCopyIn>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, OpSign>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

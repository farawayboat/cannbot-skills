# atvoss API 参考

## 核心头文件

| 头文件 | 路径 | 用途 |
|--------|------|------|
| dag.h | `atvoss/util/dag.h` | DAGSch 计算图框架 |
| vec.h | `atvoss/util/vec.h` | Vec 向量操作（封装层） |
| placeholder.h | `atvoss/util/placeholder.h` | 输入输出占位符 |
| elewise_sch.h | `atvoss/elewise/elewise_sch.h` | ElementwiseSch 调度器 |
| broadcast_sch.h | `atvoss/broadcast/broadcast_sch.h` | BroadcastSch 调度器 |
| reduce_sch.h | `atvoss/reduce/reduce_sch.h` | ReduceSch 调度器 |
| reduce_operator.h | `atvoss/reduce/reduce_operator.h` | Reduce 算子实现 |
| elewise_base_struct.h | `atvoss/elewise/elewise_base_struct.h` | EleBaseTilingData |
| elewise_tiling.h | `atvoss/elewise/elewise_tiling.h` | ElewiseBaseTiling |

## 实现决策流程

```
生成算子代码时：
  │
  ├─→ vec.h 是否有对应操作？
  │     ├─ 是 → 使用 Vec::{Op} → DAGSch + ElementwiseSch
  │     │
  │     └─ 否 → AscendC adv_api 是否有？
  │            ├─ 是，但需要临时 buffer → 使用简化版 TPipe + AscendC::Op
  │            │
  │            └─ 是，不需要临时 buffer → 自定义 Vf（参考 sign.h SignCustom）
  │            │
  │            └─ 否 → 自定义 Vf，使用 AscendC 微指令实现
```

## Vec 操作列表（vec.h 中有 ✅）

### Elementwise 一元操作

| 操作 | Vec 函数 | 说明 |
|------|----------|------|
| 绝对值 | `Vec::Abs<T>` | `y = \|x\|` |
| 倒数 | `Vec::Reciprocal<T>` | `y = 1/x` |
| 平方根 | `Vec::Sqrt<T>` | `y = √x` |
| 指数 | `Vec::Exp<T>` | `y = eˣ |
| 对数 | `Vec::Log<T>` | `y = ln(x)` |
| 正弦 | `Vec::Sin<T>` | `y = sin(x)` |
| 余弦 | `Vec::Cos<T>` | `y = cos(x)` |

### Elementwise 二元操作（Scalar 变量）

| 操作 | Vec 函数 | 说明 |
|------|----------|------|
| 标量加法 | `Vec::Adds<T>` | `y = x + scalar` |
| 标量减法 | `Vec::Subs<T>` | `y = x - scalar` |
| 标量乘法 | `Vec::Muls<T>` | `y = x * scalar` |
| 标量除法 | `Vec::Divs<T>` | `y = x / scalar` |

### 二元广播操作

| 操作 | Vec 函数 | 说明 |
|------|----------|------|
| Add | `Vec::Add<T>` | `y = a + b` |
| Sub | `Vec::Sub<T>` | `y = a - b` |
| Mul | `Vec::Mul<T>` | `y = a * b` |
| Div | `Vec::Div<T>` | `y = a / b` |
| Max | `Vec::Max<T>` | `y = max(a, b)` |
| Min | `Vec::Min<T>` | `y = min(a, b)` |
| 幂 | `Vec::Power<T>` | `y = a^b` |

### Reduce 操作

| 操作 | 类名 | 说明 |
|------|------|------|
| Sum | `ReduceSumOp<T>` | 沿轴求和 |
| Max | `ReduceMaxOp<T>` | 沿轴取最大 |
| Min | `ReduceMinOp<T>` | 沿轴取最小 |

## vec.h 中没有的操作 ❌

这些算子需要**自定义 Vf**实现（参考 sign.h 的 SignCustom 写法）：

| 操作 | 说明 | 参考 |
|------|------|------|
| Asin | 反正弦 | 需要自定义 Vf |
| Acos | 反余弦 | 需要自定义 Vf |
| Atan | 反正切 | 需要自定义 Vf |
| Sign | 符号函数 | ✅ sign.h 已实现 |
| Neg | 取负 | 需要自定义 Vf |
| Square | 平方 | 需要自定义 Vf |
| Sinh | 双曲正弦 | 需要自定义 Vf |
| Cosh | 双曲余弦 | 需要自定义 Vf |
| Tanh | 双曲正切 | 需要自定义 Vf |

## 自定义 Vf 写法

参考 `ops-math/math/sign/op_kernel/arch35/sign.h`

```cpp
struct SignCustom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline SignCustom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        using MicroAPI = AscendC::MicroAPI;
        using RegTrait = AscendC::MicroAPI::RegTraitNumOne;

        uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(T);
        uint16_t loopNum = CeilDiv(count, VL);

        __VEC_SCOPE__() {
            MicroAPI::RegTensor<T, RegTrait> vregInput;
            MicroAPI::RegTensor<T, RegTrait> vregOutput;
            MicroAPI::MaskReg mask;

            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = MicroAPI::UpdateMask<T, RegTrait>(count);
                MicroAPI::DataCopy(vregInput, ...);

                // 使用 AscendC 微指令实现计算
                // ...

                MicroAPI::DataCopy(..., vregOutput, mask);
            }
        }
#endif
    }
};
```

## 快速查询表

| 算子 | vec.h 有 | AscendC API 有 | 实现方式 |
|------|---------|----------------|---------|
| Sin/Cos/Exp/Log/Sqrt/Abs | ✅ | - | DAGSch + Vec |
| Adds/Muls/Subs/Divs | ✅ | - | DAGSch + Vec |
| Add/Sub/Mul/Div/Max/Min | ✅ | - | DAGSch + Vec |
| Asin/Acos/Atan | ❌ | ❌ | 自定义 Vf |
| Sign | ❌ | ❌ | ✅ sign.h 已实现 |
| ReduceSum/Max/Min | ❌ | ✅ | ReduceSch |

# 自定义向量函数 API 参考

## 使用场景

当内置 `Vec::*` 操作无法满足需求时，使用自定义向量函数。

| 场景 | 内置 Vec::* | 自定义 VF |
|------|-------------|-----------|
| 简单一元/二元操作 | 优先使用 | - |
| 需要类型提升 (Cast) | 支持 | - |
| 复杂公式 (>10步) | 可组合 | 推荐 |
| 包含特殊运算 (多项式、特殊舍入) | - | 必须 |
| 需要高精度除法 | - | 必须 |

---

## 基类层次

按输入数量选择基类：

| 输入数量 | 基类 |
|---------|------|
| 1 | `Vec::ElemwiseUnaryOP<R, T>` |
| 2 | `Vec::ElemwiseBinaryOP<R, T1, T2>` |
| 3 | `Vec::ElemwiseTernaryOP<R, T1, T2, T3>` |
| 4 | `Vec::ElemwiseQuaternaryOP<R, T1, T2, T3, T4>` |
| 5 | `Vec::ElemwiseQuinaryOP<R, T1, T2, T3, T4, T5>` |
| 6-11 | `Vec::Elemwise6OP` ~ `Vec::Elemwise11OP<...>` |

---

## MicroAPI 操作

### 算术操作

| 操作 | 函数签名 | 说明 |
|------|---------|------|
| 加标量 | `Adds(dst, src, scalar, mask)` | 向量 + 标量 |
| 乘标量 | `Muls(dst, src, scalar, mask)` | 向量 x 标量 |
| 除法 | `Div<T, &mode>(dst, dividend, divisor, mask)` | 向量 / 向量 |
| 指数 | `Exp(dst, src, mask)` | e^x |
| 对数 | `Log(dst, src, mask)` | ln(x) |
| 最大值 | `Max(dst, src1, src2, mask)` | 逐元素取最大 |
| 最小值 | `Min(dst, src1, src2, mask)` | 逐元素取最小 |

### 数据操作

| 操作 | 函数签名 | 说明 |
|------|---------|------|
| 加载 | `DataCopy(regDst, ubufSrc)` | 从 UB 内存加载到寄存器 |
| 存储 | `DataCopy(ubufDst, regSrc, mask)` | 从寄存器存储到 UB 内存 |

### Mask 操作

| 操作 | 函数签名 | 说明 |
|------|---------|------|
| 更新 | `UpdateMask<T, RegTraitNumOne>(count)` | 每次循环**必须**更新 mask |

---

## 寄存器类型

| 类型 | 说明 |
|------|------|
| `AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne>` | 向量寄存器 |
| `AscendC::MicroAPI::MaskReg` | Mask 寄存器 |

---

## DivSpecificMode

除法精度模式配置：

```cpp
static constexpr AscendC::MicroAPI::DivSpecificMode divMode = {
    AscendC::MicroAPI::MaskMergeMode::ZEROING,
    true   // highPrecision: true=高精度, false=普通精度
};
AscendC::MicroAPI::Div<T, &divMode>(dst, dividend, divisor, mask);
```

| 模式 | highPrecision | 精度 | 性能 | 适用场景 |
|------|--------------|------|------|----------|
| 高精度 | `true` | 高 | 较慢 | 激活函数、归一化等精度敏感计算 |
| 普通精度 | `false` | 普通 | 较快 | 对精度要求不高的计算 |

---

## 实现骨架模板

```cpp
template <typename T>
struct MyCustomOp : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline MyCustomOp(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        uint32_t dtypeSize = sizeof(T);
        uint32_t VL = AscendC::VECTOR_REG_WIDTH / dtypeSize;
        uint16_t loopNum = CeilDivision(count, VL);
        uint32_t vlSize = VL;

        __VEC_SCOPE__
        {
            __ubuf__ T* srcAddr = (__ubuf__ T*)src.GetPhyAddr();
            __ubuf__ T* dstAddr = (__ubuf__ T*)dst.GetPhyAddr();

            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> x;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> result;
            AscendC::MicroAPI::MaskReg mask;

            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = AscendC::MicroAPI::UpdateMask<T, AscendC::MicroAPI::RegTraitNumOne>(count);
                AscendC::MicroAPI::DataCopy(x, (__ubuf__ T*)(srcAddr + loopIdx * vlSize));

                // === 在这里实现计算逻辑 ===

                AscendC::MicroAPI::DataCopy((__ubuf__ T*)(dstAddr + loopIdx * vlSize), result, mask);
            }
        }
#endif
    }
};
```

---

## DAG 集成

在 DAG 中使用自定义 VF，与内置 Vec:: 操作完全相同：

```cpp
template <typename T>
struct MyDag {
    using OpCopyIn = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using OpCustom = Bind<MyCustomOp<T>, OpCopyIn>;       // 使用自定义 VF
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, OpCustom>;

    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

---

## 注意事项

| 项目 | 说明 |
|------|------|
| **宏保护** | 所有代码必须在 `#ifdef __CCE_AICORE__` 内 |
| **向量作用域** | 使用 `__VEC_SCOPE__` 包裹核心代码 |
| **Mask 更新** | 每次循环都要 `UpdateMask` |
| **数据类型** | 自定义 VF 内部通常使用 float 计算，外部通过 Cast 处理 dtype |
| **Div 指令** | 如果使用除法，**必须明确使用高精度还是普通精度** |
| **寄存器限制** | 注意寄存器数量限制，避免定义过多中间变量 |

---

## 官方参考

```bash
# 查阅官方自定义 VF 实现（FastGelu）
${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_nn/ascendc/fast_gelu/op_kernel/arch35/fast_gelu_dag.h
```

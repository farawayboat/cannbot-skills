# 多 dtype 设计指南

## 问题背景

一个算子通常需要支持多种数据类型（float、half、bf16、int32 等）。不同 dtype 可能需要不同的计算策略：
- float 直接计算即可
- half/bf16 精度不够，需要 Cast 到 float 再计算再 Cast 回来
- int 类型不支持某些浮点操作
- bool 需要特殊映射（如 int8）
- 混合 dtype（两个输入类型不同）需要统一到高精度

这些决策在设计阶段确定，影响 DAG 变体数量、Kernel 入口分发逻辑和 Tiling 实例化方式。

---

## 设计决策流程

```
算子支持哪些 dtype？
    │
    ├─ 所有 dtype 计算逻辑相同（如 Add<float> 和 Add<int32> 都直接算）
    │   → 单 DAG 变体，用 DTYPE_X1 模板参数即可
    │
    ├─ 低精度 dtype 需要 Cast 提升（如 half → float 计算 → half）
    │   → 两个 DAG 变体：WithCast + WithoutCast
    │
    ├─ 支持混合 dtype 输入（如 x1=half, x2=float）
    │   → 额外 DAG 变体：MixDtype（两个输入分别 Cast）
    │
    └─ 特殊 dtype 处理（如 bool → int8 映射）
        → 额外 DAG 变体：特殊处理
```

---

## DAG 变体设计

### 单变体（最简场景）

所有 dtype 用同一个 DAG，通过模板参数 `T` 泛化：

```
DAG: CopyIn<T> → 计算<T> → CopyOut<T>
```

适用：所有 dtype 的计算逻辑完全相同，精度无需提升。

### 双变体：WithCast + WithoutCast

低精度 dtype（half/bf16）提升到 float 计算：

```
WithoutCast: CopyIn<T> → 计算<T> → CopyOut<T>
WithCast:    CopyIn<T> → Cast<float,T,0> → 计算<float> → Cast<T,float,1> → CopyOut<T>
```

设计要点：
- Cast Mode 0 (NONE) 用于提升，Cast Mode 1 (RINT) 用于还原
- **Cast 对称性**：有入口 Cast 就必须有出口 Cast

### 混合 dtype 变体

两个输入 dtype 不同时（如 half + float），都 Cast 到 float：

```
MixDtype: CopyIn<T1> → Cast<float,T1,0> ─┐
                                          ├→ 计算<float> → CopyOut<float>
          CopyIn<T2> → Cast<float,T2,0> ─┘
```

设计要点：
- 输出 dtype 通常是高精度类型（float）
- DAG 模板需要两个类型参数：`template <typename T1, typename T2>`

### 特殊 dtype 变体（Bool）

Bool 通常映射为 int8，计算后截断：

```
BoolCompute: CopyIn<int8> → Add<int8> → Mins(result, 1) → CopyOut<int8>
```

---

## Kernel 入口分发

使用构建系统自动生成的 `DTYPE_X1`/`DTYPE_X2` 宏，在 Kernel 入口用 `if constexpr` 选择 DAG 变体：

```cpp
template <uint64_t schMode>
__global__ __aicore__ void my_op(GM_ADDR x1, GM_ADDR x2, GM_ADDR y,
                                  GM_ADDR workspace, GM_ADDR tiling)
{
    // DTYPE_X1 / DTYPE_X2 由构建系统根据 _def.cpp 中的 dtype 列表自动注入
    constexpr bool isMixDtype = !std::is_same<DTYPE_X1, DTYPE_X2>::value;
    constexpr bool isNeedCast = std::is_same<DTYPE_X1, half>::value ||
                                 std::is_same<DTYPE_X1, bfloat16_t>::value;

    if constexpr (std::is_same<DTYPE_X1, bool>::value) {
        using OpDag = NsMyOp::BoolCompute<int8_t>::OpDag;
        // ...
    } else if constexpr (isMixDtype) {
        using OpDag = NsMyOp::MixDtypeCompute<DTYPE_X1, DTYPE_X2>::OpDag;
        // ...
    } else if constexpr (isNeedCast) {
        using OpDag = NsMyOp::WithCastCompute<DTYPE_X1>::OpDag;
        // ...
    } else {
        using OpDag = NsMyOp::WithoutCastCompute<DTYPE_X1>::OpDag;
        // ...
    }
}
```

---

## Tiling 多 dtype 实例化

Host Tiling 中需要根据输入 dtype 选择对应 DAG 实例化 BaseTiling：

```cpp
auto inputDesc = context->GetInputDesc(0);
ge::DataType dtype = inputDesc->GetDataType();

if (dtype == ge::DT_FLOAT16) {
    BroadcastBaseTiling<NsMyOp::WithCastCompute<half>::OpDag> tiling(context);
    ret = tiling.DoTiling();
    // ...
} else if (dtype == ge::DT_FLOAT) {
    BroadcastBaseTiling<NsMyOp::WithoutCastCompute<float>::OpDag> tiling(context);
    ret = tiling.DoTiling();
    // ...
} else if (dtype == ge::DT_INT32) {
    BroadcastBaseTiling<NsMyOp::WithoutCastCompute<int32_t>::OpDag> tiling(context);
    ret = tiling.DoTiling();
    // ...
}
```

**每种 dtype 对应的 DAG 模板参数不同**，因此需要分别实例化 BaseTiling。

---

## 设计 checklist

- [ ] 列出算子支持的所有 dtype
- [ ] 判断哪些 dtype 需要 Cast 提升精度
- [ ] 判断是否支持混合 dtype 输入
- [ ] 判断是否有特殊 dtype 处理（bool 等）
- [ ] 确定 DAG 变体数量和命名
- [ ] 确认 `_def.cpp` 中的 dtype 列表与 DAG 变体覆盖一致
- [ ] 确认 Kernel 入口的 `if constexpr` 分支覆盖所有 dtype
- [ ] 确认 Tiling 的 dtype 分发与 Kernel 一致

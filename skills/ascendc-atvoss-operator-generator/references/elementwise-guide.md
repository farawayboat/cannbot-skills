# Elementwise 算子开发指南

## 定义

Elementwise（逐元素）算子的输入输出 shape 完全相同，每个输出元素仅依赖对应位置的输入元素。

**数学表达**：`output[i] = f(input[i])`

## atvoss 框架结构

```
┌─────────────────────────────────────────────────────────────┐
│                     ElementwiseSch                          │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐  │
│  │ CopyIn  │ -> │  VecOp  │ -> │  ...    │ -> │ CopyOut │  │
│  └─────────┘    └─────────┘    └─────────┘    └─────────┘  │
│       │              │                            │         │
│       v              v                            v         │
│  Placeholder::In0  Placeholder::Out0                       │
└─────────────────────────────────────────────────────────────┘
```

## DAG 定义模板

```cpp
// 单输入单输出算子（如 Abs, Neg）
template <typename T>
struct AbsOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::Abs<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};

// 带 cast 的算子
template <typename T, int castMode1, int castMode2>
struct TypeOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using CastX = Bind<Vec::Cast<float, T, castMode1>, InputX>;
    using Y = Bind<Vec::Op<float>, CastX>;
    using CastY = Bind<Vec::Cast<T, float, castMode2>, Y>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, CastY>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

## 典型算子实现

### Abs（绝对值）

```cpp
template <typename T>
struct AbsOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::Abs<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### Adds（标量加法）

```cpp
template <typename T>
struct AddsOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::Adds<T>, InputX, Placeholder::Var<T, 0>>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### Muls（标量乘法）

```cpp
template <typename T>
struct MulsOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::Muls<T>, InputX, Placeholder::Var<T, 0>>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

## Kernel 调用

```cpp
__global__ __aicore__ void abs(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AbsTilingData);
    GET_TILING_DATA(tilingData, tiling);
    TPipe pipe;

    ElementwiseSch<0UL, AbsOp<DTYPE_X>::OpDag> sch(&(tilingData.baseTiling), &pipe);
    sch.Init(x, y);
    sch.Process();
}

// 带变量的算子
__global__ __aicore__ void adds(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddsTilingData);
    GET_TILING_DATA(tilingData, tiling);
    TPipe pipe;

    ElementwiseSch<0UL, AddsOp<DTYPE_X>::OpDag> sch(&(tilingData.baseTiling), &pipe);
    sch.SetVar<DTYPE_X, 0>(tilingData.scalarValue);
    sch.Init(x, y);
    sch.Process();
}
```

## Tiling 数据结构

```cpp
struct AbsTilingData {
    EleBaseTilingData baseTiling;
    // Abs 无额外参数
};

struct AddsTilingData {
    EleBaseTilingData baseTiling;
    DTYPE scalarValue;  // 标量值
};
```

## Host 端 Tiling

```cpp
ge::graphStatus AbsTiling::RunTiling()
{
    ElewiseBaseTiling elewiseBaseTiling(tilingContext);
    tiling = tilingContext->GetTilingData<AbsTilingData>();

    ge::graphStatus res;
    if (this->outputDtype == ge::DT_FLOAT16) {
        res = elewiseBaseTiling.DoTiling<AbsOp<half>::OpDag>(tiling->baseTiling);
    } else if (this->outputDtype == ge::DT_FLOAT) {
        res = elewiseBaseTiling.DoTiling<AbsOp<float>::OpDag>(tiling->baseTiling);
    }
    return res;
}
```

## 支持的 Elementwise 算子

| 算子 | Vec 函数 | 公式 |
|------|----------|------|
| Abs | `Vec::Abs<T>` | `y = \|x\|` |
| Neg | `Vec::Neg<T>` | `y = -x` |
| Exp | `Vec::Exp<T>` | `y = eˣ` |
| Log | `Vec::Log<T>` | `y = ln(x)` |
| Sin | `Vec::Sin<T>` | `y = sin(x)` |
| Cos | `Vec::Cos<T>` | `y = cos(x)` |
| Sqrt | `Vec::Sqrt<T>` | `y = √x` |
| Square | `Vec::Square<T>` | `y = x²` |
| Adds | `Vec::Adds<T>` | `y = x + scalar` |
| Muls | `Vec::Muls<T>` | `y = x * scalar` |
| Subs | `Vec::Subs<T>` | `y = x - scalar` |
| Divs | `Vec::Divs<T>` | `y = x / scalar` |

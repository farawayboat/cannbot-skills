# Broadcast 算子开发指南

## 定义

Broadcast（广播）算子将不同 shape 的输入对齐后逐元素计算。广播从右向左对齐，短 shape 补 1 扩展。

## Shape 广播规则

**广播规则**：
1. 从右向左比较两个 shape
2. 若维度不同，较短的 shape 左边补 1
3. 若维度大小不同且不为 1，则无法广播
4. 扩展后维度相等的 shape 可以广播

**数学表达**：`output[i,j,k] = input1[i,j,k] op input2[i,j,k]`（广播后）

## 典型示例

| input1 | input2 | broadcast result |
|--------|--------|------------------|
| (3, 4) | (4,) | (3, 4) |
| (3, 4) | (3, 1) | (3, 4) |
| (3, 1, 4) | (1, 2, 4) | (3, 2, 4) |
| (2, 3, 4) | (4,) | (2, 3, 4) |

## atvoss BroadcastSch 结构

```
┌─────────────────────────────────────────────────────────────┐
│                     BroadcastSch                            │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐  │
│  │ CopyIn1 │ -> │ CopyIn2 │ -> │  VecOp  │ -> │ CopyOut │  │
│  └─────────┘    └─────────┘    └─────────┘    └─────────┘  │
│       │              │              │                       │
│       v              v              v                       │
│  Placeholder::In0 Placeholder::In1 Placeholder::Out0       │
└─────────────────────────────────────────────────────────────┘
```

## DAG 定义模板

```cpp
// 双输入广播算子
template <typename T>
struct AddOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using InputY = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    using Y = Bind<Vec::Add<T>, InputX, InputY>;  // 注意：不是 Adds，是 Add
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

## 典型 Broadcast 算子实现

### Add（加法）

```cpp
template <typename T>
struct AddOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using InputY = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    using Y = Bind<Vec::Add<T>, InputX, InputY>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### Mul（逐元素乘法）

```cpp
template <typename T>
struct MulOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using InputY = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    using Y = Bind<Vec::Mul<T>, InputX, InputY>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### Sub（减法）

```cpp
template <typename T>
struct SubOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using InputY = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    using Y = Bind<Vec::Sub<T>, InputX, InputY>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### Div（除法）

```cpp
template <typename T>
struct DivOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using InputY = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    using Y = Bind<Vec::Div<T>, InputX, InputY>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

## BroadcastSch 调度模式

```cpp
template <uint64_t schMode, class BrcDag>
class BroadcastSch;
```

| schMode | 说明 | 适用场景 |
|---------|------|---------|
| 1 | NDDMA 基本模式 | 连续内存广播 |
| 2 | NDDMA 优化模式 | 连续内存广播 |
| 101~104 | UB 广播模式 | 非连续内存 |
| 109 | UB 广播自动模式 | 非连续内存 |
| 201 | 单维广播 | 简单广播 |
| 301~305 | 转置广播 | 复杂广播 |

## Kernel 调用

```cpp
__global__ __aicore__ void add(GM_ADDR x, GM_ADDR y, GM_ADDR z, GM_ADDR workspace, GM_ADDR tiling)
// 注意：add 有三个参数：x, y 是输入，z 是输出
{
    REGISTER_TILING_DEFAULT(AddTilingData);
    GET_TILING_DATA(tilingData, tiling);
    TPipe pipe;

    if constexpr (std::is_same<DTYPE_X, float>::value) {
        BroadcastSch<1, AddOp<float>::OpDag> sch(tiling);
        sch.Init(x, y, z);  // 两个输入，一个输出
        sch.Process();
    }
}
```

## Tiling 数据结构

```cpp
struct BroadcastBaseTilingData {
    int64_t shape[MAX_DIM];      // broadcast 后的 shape
    int64_t xShape[MAX_DIM];     // 输入 x 的 shape
    int64_t yShape[MAX_DIM];     // 输入 y 的 shape
    int32_t coreNum;             // 核数
    int32_t ubFormer;           // UB 块大小
    // ... 更多字段
};
```

## Host 端 Tiling

```cpp
ge::graphStatus AddTiling::RunTiling()
{
    BroadcastBaseTiling brcTiling(tilingContext);
    tiling = tilingContext->GetTilingData<AddTilingData>();

    // 计算 broadcast shape
    // ...

    ge::graphStatus res;
    if (this->outputDtype == ge::DT_FLOAT16) {
        res = brcTiling.DoTiling<AddOp<half>::OpDag>(tiling->baseTiling);
    }
    return res;
}
```

## 支持的 Broadcast 算子

| 算子 | Vec 函数 | 公式 |
|------|----------|------|
| Add | `Vec::Add<T>` | `y = a + b` |
| Sub | `Vec::Sub<T>` | `y = a - b` |
| Mul | `Vec::Mul<T>` | `y = a * b` |
| Div | `Vec::Div<T>` | `y = a / b` |
| Max | `Vec::Max<T>` | `y = max(a, b)` |
| Min | `Vec::Min<T>` | `y = min(a, b)` |
| Pow | `Vec::Pow<T>` | `y = a^b` |
| Fmod | `Vec::Fmod<T>` | `y = a % b` |

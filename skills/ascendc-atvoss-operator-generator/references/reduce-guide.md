# Reduce 算子开发指南

## 定义

Reduce（归约）算子沿指定轴（axis）对输入张量进行聚合操作，输出维度在指定轴上变为 1 或消失。

## Shape 归约规则

**归约规则**：
- 沿 axis 归约后，该维度变为 1（或被移除）
- 其他维度保持不变

**数学表达**：`output[*, j, *] = reduce_op(input[*, j, *])` （沿 axis=1 归约）

## 典型示例

| 输入 Shape | axis | 操作 | 输出 Shape |
|-----------|------|------|-----------|
| (3, 4, 5) | 0 | ReduceSum | (1, 4, 5) 或 (4, 5) |
| (3, 4, 5) | 1 | ReduceSum | (3, 1, 5) 或 (3, 5) |
| (3, 4, 5) | 2 | ReduceSum | (3, 4, 1) 或 (3, 4) |
| (3, 4, 5) | [0,2] | ReduceSum | (1, 4, 1) 或 (4,) |

## atvoss ReduceSch 结构

```
┌─────────────────────────────────────────────────────────────┐
│                       ReduceSch                             │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐  │
│  │ CopyIn  │ -> │ ReduceOp│ -> │ ReduceOp│ -> │ CopyOut │  │
│  │         │    │ (UB内)  │    │ (跨核)  │    │         │  │
│  └─────────┘    └─────────┘    └─────────┘    └─────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## DAG 定义模板

```cpp
// Reduce 算子 DAG 定义
template <typename T>
struct ReduceSumOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::ReduceSum<T>, InputX>;  // 归约操作
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

## 典型 Reduce 算子实现

### ReduceSum（沿轴求和）

```cpp
template <typename T>
struct ReduceSumOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::ReduceSum<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### ReduceMax（沿轴取最大）

```cpp
template <typename T>
struct ReduceMaxOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::ReduceMax<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### ReduceMean（沿轴求平均）

```cpp
template <typename T>
struct ReduceMeanOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::ReduceMean<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

## ReduceSch 模板参数

```cpp
template <uint32_t PatternID, uint32_t LoopARCount, uint32_t LoopInnerARCount, class OpDag>
class ReduceSch;
```

### PatternID 模式

| PatternID | 说明 |
|-----------|------|
| 0 | 纯归约 |
| 1 | 归约+归约 |
| 2 | 归约+逐元素 |

## ReduceOpTilingData

```cpp
struct ReduceOpTilingData {
    int64_t shape[MAX_DIM];       // 输入 shape
    int64_t outSize;             // 输出元素数
    int64_t basicBlock;          // 基本块大小
    int64_t resultBlock;          // 结果块大小
    int32_t coreNum;              // 核数
    int32_t axis;                 // 归约轴
    int32_t axisSize;             // 归约轴大小
    int32_t ubFactorA;            // UB 因子 A
    int32_t ubFactorR;            // UB 因子 R
    int64_t stride[MAX_DIM];      // stride 信息
    int64_t dstStride[MAX_DIM];   // 目标 stride
    int32_t sliceNum[MAX_DIM];    // 切分数
    int32_t sliceShape[MAX_DIM];  // 切分后 shape
    // ...
};
```

## Kernel 调用

```cpp
__global__ __aicore__ void reduce_sum(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(ReduceSumTilingData);
    GET_TILING_DATA(tilingData, tiling);

    TPipe pipe;
    ReduceSch<0, 0, 0, ReduceSumOp<DTYPE_X>::OpDag> sch(&(tilingData));
    sch.Init(&pipe, x, y);
    sch.Process();
}
```

## Host 端 Tiling

```cpp
ge::graphStatus ReduceSumTiling::RunTiling()
{
    ReduceBaseTiling reduceBaseTiling(tilingContext);
    tiling = tilingContext->GetTilingData<ReduceSumTilingData>();

    // 设置归约轴和 shape 信息
    // ...

    ge::graphStatus res;
    if (this->outputDtype == ge::DT_FLOAT16) {
        res = reduceBaseTiling.DoTiling<ReduceSumOp<half>::OpDag>(tiling->tilingData);
    }
    return res;
}
```

## 支持的 Reduce 算子

| 算子 | Vec 函数 | 公式 |
|------|----------|------|
| ReduceSum | `Vec::ReduceSum<T>` | `y = Σx` |
| ReduceMax | `Vec::ReduceMax<T>` | `y = max(x)` |
| ReduceMin | `Vec::ReduceMin<T>` | `y = min(x)` |
| ReduceMean | `Vec::ReduceMean<T>` | `y = mean(x)` |
| ReduceProd | `Vec::ReduceProd<T>` | `y = Πx` |

## Reduce 与 Elementwise 的区别

| 特性 | Elementwise | Reduce |
|------|-------------|--------|
| 输入输出 Shape | 相同 | 归约轴变为1或消失 |
| 多核切分 | 均匀切分数据 | 沿归约轴切分 |
| 跨核归约 | 无需 | 最后需要多核结果合并 |
| Workspace | 通常不需要 | 可能需要 |
| Tiling 数据 | `EleBaseTilingData` | `ReduceOpTilingData` |
| 调度器 | `ElementwiseSch` | `ReduceSch` |

## 多轴归约

```cpp
// 多轴归约需要分别处理
template <typename T>
struct ReduceSumMultiAxisOp {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::ReduceSum<T>, InputX>;
    using Z = Bind<Vec::ReduceSum<T>, Y>;  // 第二个轴
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Z>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

# 调度器 API 参考

## 调度器选择对比表

| 调度器 | 需要 GET_TILING_DATA | 构造参数 | Init/Process | REGISTER_TILING_DEFAULT |
|--------|---------------------|----------|-------------|----------------------|
| **BroadcastSch** | 否（内部处理） | `GM_ADDR tiling` | `Process()` 一次性完成 | 不需要 |
| **ElementwiseSch** | 是 | `&baseTilingData, &pipe` | 手动调用 Init + Process | 自定义 TilingData 时需要 |
| **ReduceSch** | 是 | `&tilingData` | 手动调用 Init + Process | 需要 |

---

## BroadcastSch

> 头文件：`atvoss/broadcast/broadcast_sch.h`

**适用场景**：两输入 shape 不同或需要广播对齐的算子。输入 shape 相同的简单两输入算子也可使用。

**模板签名**：
```cpp
BroadcastSch<uint64_t schMode, typename OpDag>
```

| 项目 | 说明 |
|------|------|
| 模板参数 | `schMode`（uint64_t）：调度模式，由 Host TilingKey 传入 |
| 构造函数 | `BroadcastSch(GM_ADDR tiling)` — 裸传 tiling 地址 |
| 方法 | `Process(GM_ADDR in0, GM_ADDR in1, GM_ADDR out)` — 一次性完成 |
| 特殊要求 | 无需手动 GET_TILING_DATA，无需 TPipe |

**最小用法**：
```cpp
template <uint64_t schMode>
__global__ __aicore__ void my_op(GM_ADDR x1, GM_ADDR x2, GM_ADDR y,
                                  GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    using OpDag = MyCompute<float>::OpDag;
    BroadcastSch<schMode, OpDag> sch(tiling);
    sch.Process(x1, x2, y);
}
```

---

## ElementwiseSch

> 头文件：`atvoss/elewise/elewise_sch.h`

**适用场景**：单输入 Elewise 算子、需要额外运行时参数的算子（使用 SetVar 注入）、输入 shape 相同的两输入算子。

**模板签名**：
```cpp
ElementwiseSch<uint64_t schMode, typename OpDag>
```

| 项目 | 说明 |
|------|------|
| 模板参数 | `schMode`（uint64_t）：调度模式 |
| 构造函数 | `ElementwiseSch(&baseTilingData, &pipe)` — 需要 EleBaseTilingData 指针和 TPipe 指针 |
| 方法 | `Init(GM_ADDR in, GM_ADDR out)` / `Init(GM_ADDR in0, GM_ADDR in1, GM_ADDR out)` |
| 方法 | `Process()` |
| 方法 | `template SetVar<T, N>(value)` — 注入运行时参数 |
| 特殊要求 | 必须 `REGISTER_TILING_DEFAULT`、`GET_TILING_DATA`、使用 `TPipe`（非 Pipe） |

**最小用法**（无额外参数）：
```cpp
template <uint64_t schMode>
__global__ __aicore__ void my_op(GM_ADDR x, GM_ADDR y,
                                  GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(MyOpTilingData);
    GET_TILING_DATA(tilingData, tiling);
    TPipe pipe;
    ElementwiseSch<schMode, MyCompute<float>::OpDag> sch(&(tilingData.baseTiling), &pipe);
    sch.Init(x, y);
    sch.Process();
}
```

**带运行时参数**：
```cpp
// DAG 中使用 Placeholder::Var<float, 0> 占位
sch.template SetVar<float, 0>(tilingData.myValue);  // Init 前注入
sch.Init(x, y);
sch.Process();
```

---

## ReduceSch

> 头文件：`atvoss/reduce/reduce_sch.h`

**适用场景**：所有 Reduction 类算子。

**模板签名**：
```cpp
ReduceSch<REDUCE_TPL_VALUE, typename OpDag>
// REDUCE_TPL_VALUE 展开为: PatternID, LoopARCount, LoopInnerARCount
```

| 项目 | 说明 |
|------|------|
| 模板参数 | `REDUCE_TPL_VALUE`（三个 uint32_t）：PatternID, LoopARCount, LoopInnerARCount |
| 构造函数 | `ReduceSch(&tilingData)` — 需要完整 ReduceOpTilingData 指针 |
| 方法 | `Init(&pipe, GM_ADDR x, GM_ADDR y, GM_ADDR userWS)` — 需要 workspace |
| 方法 | `Process()` |
| 特殊要求 | 必须 `REGISTER_TILING_DEFAULT(ReduceOpTilingData)`、`GET_TILING_DATA_WITH_STRUCT`、使用 `TPipe` |

**最小用法**：
```cpp
template <REDUCE_TPL_PARAM>  // 展开为: template <uint32_t PatternID, uint32_t LoopARCount, uint32_t LoopInnerARCount>
__global__ __aicore__ void my_op(GM_ADDR x, GM_ADDR axes, GM_ADDR y,
                                  GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(ReduceOpTilingData);
    GET_TILING_DATA_WITH_STRUCT(ReduceOpTilingData, tilingData, tiling);
    TPipe pipe;
    GM_ADDR userWS = GetUserWorkspace(workspace);
    using Op = ReduceSch<REDUCE_TPL_VALUE, MyReduceDag<float, float>::OpDag>;
    Op op(&tilingData);
    op.Init(&pipe, x, y, userWS);
    op.Process();
}
```

---

## 通用注意事项

| 项目 | 说明 |
|------|------|
| **TPipe** | 必须使用 `TPipe pipe;`，不是 `Pipe` |
| **KERNEL_TASK_TYPE** | 所有 Kernel 入口必须 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);` |
| **模板参数来源** | 由 Host 侧 `SetTilingKey()` 传递，详见 [tiling-key.md](tiling-key.md) |

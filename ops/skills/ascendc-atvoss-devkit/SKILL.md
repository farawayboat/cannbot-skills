---
name: ascendc-atvoss-devkit
description: atvoss 框架 API 参考手册（仅限 DAV_3510 / A5 / Ascend950 芯片）。当用户提到 atvoss 并查询 Vec 操作、DAG 组件、调度器、Tiling API、TilingKey、TilingData、自定义向量/VF函数等相关内容时使用。
---

# atvoss 框架 API 参考手册

> 本 skill 是 atvoss DAG 框架的 **API 参考**，仅适用于 DAV_3510 (A5) 芯片。

---

## API 分类索引

| API 领域 | 关键类/函数 | 参考文档 | 典型查询场景 |
|---------|-----------|---------|------------|
| **DAG 组件** | `Bind`, `Placeholder`, `Elems`, `DAGSch`, `MemOptCfg` | [dag-components.md](references/dag-components.md) | 编写 DAG 时查询组件用法、CopyIn vs CopyInBrc 选择、MemLevel 取值、DAG 设计规则 |
| **Vec 操作** | `Vec::Add<T>`, `Vec::Abs<T>`, `Vec::Cast<>`, `Vec::ReduceSumOp<T>`... | [vec-operations.md](references/vec-operations.md) | 确认某个计算是否有内置 Vec 操作、查询 Cast Mode / Compare MODE 枚举值 |
| **调度器** | `ElementwiseSch`, `BroadcastSch`, `ReduceSch` | [schedulers.md](references/schedulers.md) | 确定用哪个调度器、查询构造函数传参方式、理解三种调度器在 TilingData 获取上的差异 |
| **Tiling API** | `ElewiseBaseTiling`, `BroadcastBaseTiling`, `Tiling4ReduceOp` | [tiling-api.md](references/tiling-api.md) | 编写 Host Tiling 时查询 DoTiling 调用方式、TilingKey 生成流程、IMPL_OP_OPTILING 注册模式 |
| **TilingKey 机制** | `GET_TPL_TILING_KEY`, `ASCENDC_TPL_ARGS_DECL`, `REDUCE_TPL_PARAM` | [tiling-key.md](references/tiling-key.md) | 编写 *_struct.h 时查询宏声明方式、理解 Host→Kernel 模板参数传递、查询 schMode / PatternID 取值含义 |
| **TilingData 结构** | `EleBaseTilingData`, `ReduceOpTilingData`, `REGISTER_TILING_DEFAULT` | [tiling-data.md](references/tiling-data.md) | 判断是否需要自定义 TilingData、查询包装结构体写法、确认 GET_TILING_DATA vs GET_TILING_DATA_WITH_STRUCT 用哪个 |
| **自定义向量函数** | `ElemwiseUnaryOP`, MicroAPI, `DivSpecificMode` | [custom-vf-api.md](references/custom-vf-api.md) | Vec:: 操作不满足或有特殊处理需求时，查询基类选择、MicroAPI 操作表、高精度除法配置、实现骨架模板 |

---

## 快速查阅

### 调度器对比

| 调度器 | 需要 GET_TILING_DATA | 构造参数 | Init/Process | REGISTER_TILING_DEFAULT |
|--------|---------------------|----------|-------------|----------------------|
| **BroadcastSch** | 否（内部处理） | `GM_ADDR tiling` | `Process()` 一次性 | 不需要 |
| **ElementwiseSch** | 是 | `&baseTilingData, &pipe` | 手动 Init + Process | 自定义 TilingData 时需要 |
| **ReduceSch** | 是 | `&tilingData` | 手动 Init + Process | 需要 |

### Vec 操作分类速览

| 分类 | 操作 |
|------|------|
| 搬运 | `CopyIn<T>`, `CopyInBrc<T>`, `CopyOut<T>` |
| 算术 | `Add<T>`, `Sub<T>`, `Mul<T>`, `Div<T>`, `Adds<T>`, `Muls<T>`, `FusedMulAdd<T>` |
| 极值 | `Max<T>`, `Min<T>`, `Maxs<T>`, `Mins<T>` |
| 数学 | `Abs<T>`, `Exp<T>`, `Log<T>`, `Sqrt<T>`, `Sin<T>`, `Cos<T>`, `Tanh<T>`, `Neg<T>` |
| 类型转换 | `Cast<DstT, SrcT, Mode>` |
| 归约 | `ReduceSumOp<T>`, `ReduceMaxOp<T>`, `ReduceMinOp<T>` |
| 比较 | `Compare<uint8_t, T, MODE>` |
| 选择 | `Select<uint8_t, T, MODE>` |
| 其他 | `Duplicate<T>`, `Relu<T>` |

> 完整说明见 [vec-operations.md](references/vec-operations.md)，内置操作不满足时见 [custom-vf-api.md](references/custom-vf-api.md)

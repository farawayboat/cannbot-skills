# DAG 组件参考

> 查什么看这里：
> - [组件一览](#组件一览) — 所有 DAG 组件速查表
> - [DAG 设计规则](#dag-设计规则) — 7 条必须遵守的规则
> - [MAKE_CONST 用法](#make_const-用法) — 编译期常量的正确写法和反模式
> - [Placeholder::Var 多索引](#placeholdervar-多索引用法) — 运行时参数注入
> - [DAGSch 参数说明](#dagsch-参数说明) — DAG 组装的参数含义
> - [头文件位置](#头文件位置) — 框架头文件目录树
> - [示例](#示例) — Abs / AbsWithCast 最小 DAG

---

## 组件一览

| 组件 | 说明 |
|------|------|
| `Bind<Op, Args...>` | 将一个 Vec:: 操作与其输入依赖绑定 |
| `Placeholder::In0<T>` / `In1<T>` | 输入占位符（In0 = 第一个输入，In1 = 第二个输入） |
| `Placeholder::Out0<T>` | 输出占位符 |
| `Placeholder::Var<T, N>` | 运行时参数占位符，N 为索引（从 0 开始），通过 `SetVar<T, N>(value)` 注入 |
| `Vec::CopyIn<T>` | GM → UB 普通搬入（Elewise / Reduction） |
| `Vec::CopyInBrc<T>` | GM → UB 广播搬入（Broadcast） |
| `Vec::CopyOut<T>` | UB → GM 搬出 |
| `MAKE_CONST(T, val)` | 编译期常量（必须先 `using` 定义再使用，不能内联在 Bind 中） |
| `Elems<Node1, Node2, ...>` | 输出节点列表 |
| `DAGSch<Outputs, ComputeOrder, MemCfg>` | DAG 组装（ComputeOrder 通常为 `void`，MemCfg 可省略使用默认值） |
| `MemOptCfg<MemLevel::LEVEL_N>` | 内存优化配置 |

### MemLevel 说明

| 级别 | 说明 | 推荐场景 |
|------|------|----------|
| `LEVEL_0` | 最少优化，Buffer 数量少 | DAG 节点多（>32 Buffer 限制） |
| `LEVEL_1` | 中等优化 | 节点数较多时折中 |
| `LEVEL_2` | 最大优化，推荐默认值 | 大多数场景 |

---

## DAG 设计规则

1. **每个 DAG 必须以 CopyOut 结尾** — 定义数据从 UB 搬出到 GM
2. **CopyIn / CopyInBrc 选择** — 单输入或 shape 相同用 `CopyIn`，多输入广播用 `CopyInBrc`
3. **Outputs = Elems<...>** — 声明所有输出节点
4. **MemCfg 可选** — 指定内存优化级别（`LEVEL_2` 推荐）
5. **Cast 对称性** — 如果入口 Cast 了，出口也要 Cast 回来
6. **CAST_MODE_RINT = 1** — 整数 Cast 使用舍入模式
7. **数据流完整性** — 确保 Bind 链从输入到输出完整连接

---

## MAKE_CONST 用法

`MAKE_CONST(T, val)` 用于在 DAG 中引入编译期常量。**必须先用 `using` 定义为类型别名，再传给 `Bind`**。

```cpp
// ✅ 正确：先 using 定义，再在 Bind 中引用
using ConstTwo = MAKE_CONST(T, 2);
using OpMulRes = Bind<Vec::Muls<T>, OpInput, ConstTwo>;

// ❌ 编译失败：不能内联在 Bind 模板参数中
// 原因：MAKE_CONST 展开为 struct 定义，C++ 不允许在模板参数中定义类型
using OpMulRes = Bind<Vec::Muls<T>, OpInput, MAKE_CONST(T, 2)>;
// error: types may not be defined in template arguments
```

**多个常量**时，每个常量用独立的 `using`：
```cpp
using ConstNegOne = MAKE_CONST(T, -1);
using ConstZero = MAKE_CONST(T, 0);
using ConstOne = MAKE_CONST(T, 1);
```

**常量可用于 Compare / Select / Mins / Maxs 等操作**：
```cpp
// 示例：Bool Add — 加法后截断到 [0, 1]
using ConstOne = MAKE_CONST(T, 1);
using OpAddRes = Bind<Vec::Add<T>, OpInputX1, OpInputX2>;
using OpMinsRes = Bind<Vec::Mins<T>, OpAddRes, ConstOne>;  // min(result, 1)

// 示例：判断是否为正无穷
using ConstPosInf = MAKE_CONST(float, std::numeric_limits<float>::infinity());
using CompareMask = Bind<Vec::Compare<uint8_t, float, 2>, OpInput, ConstPosInf>;  // MODE 2 = EQ
```

---

## Placeholder::Var 多索引用法

一个 DAG 中可使用多个 `Placeholder::Var`，每个用不同的索引 N（从 0 开始）。Kernel 侧通过对应索引的 `SetVar<T, N>()` 注入值。

```cpp
// DAG 中声明多个运行时参数
using OpMuls1 = Bind<Vec::Muls<T>, OpInput, Placeholder::Var<T, 0>>;   // 第 1 个参数
using OpMaxs  = Bind<Vec::Maxs<T>, OpMuls1, Placeholder::Var<T, 1>>;   // 第 2 个参数
using OpMins  = Bind<Vec::Mins<T>, OpMaxs,  Placeholder::Var<T, 2>>;   // 第 3 个参数
```

```cpp
// Kernel 侧注入（索引必须与 DAG 中的 Var<T, N> 一一对应）
sch.template SetVar<float, 0>(tilingData.param0);
sch.template SetVar<float, 1>(tilingData.param1);
sch.template SetVar<float, 2>(tilingData.param2);
sch.Init(x, y);
sch.Process();
```

**注意事项**：
- 索引从 0 开始，连续递增
- DAG 中的 `Var<T, N>` 索引与 Kernel 中的 `SetVar<T, N>` 索引必须一一对应
- 每个 Var 对应 TilingData struct 中的一个自定义字段

---

## DAGSch 参数说明

```cpp
using OpDag = DAGSch<Outputs, void, MemCfg>;  // 完整写法（推荐）
using OpDag = DAGSch<Outputs>;                  // 简写（省略 ComputeOrder 和 MemCfg，使用默认值）
```

- `Outputs`：`Elems<CopyOut0, CopyOut1, ...>` — 所有输出节点列表
- `ComputeOrder`：通常为 `void`（框架自动推导计算顺序）
- `MemCfg`：`MemOptCfg<MemLevel::LEVEL_N>` — 可省略，省略时使用默认配置

---

## 头文件位置

```bash
${ASCEND_HOME_PATH}/opp/built-in/op_proto/inc/ops/atvoss/
├── util/
│   ├── dag.h          # DAG 模板定义（Bind, DAGSch, Elems, MemOptCfg）
│   ├── vec.h          # 所有 Vec:: 操作定义
│   ├── placeholder.h  # Placeholder 定义（In0, In1, Out0, Var）
│   └── elems.h        # Elems 等辅助定义
├── elewise/
│   ├── elewise_sch.h      # ElementwiseSch 调度器
│   └── elewise_tiling.h   # Elewise Tiling API
├── broadcast/
│   ├── broadcast_sch.h    # BroadcastSch 调度器
│   └── broadcast_tiling.h # Broadcast Tiling API
└── reduce/
    ├── reduce_sch.h       # ReduceSch 调度器
    └── reduce_tiling.h    # Reduce Tiling API
```

### 框架组件 - 头文件映射

| 组件 | 功能 | 头文件路径 |
|------|------|-----------|
| **DAG DSL** | 声明式计算图定义 | `atvoss/util/dag.h`, `atvoss/util/vec.h` |
| **ElementwiseSch** | 单输入逐元素调度器 | `atvoss/elewise/elewise_sch.h` |
| **BroadcastSch** | 多输入广播调度器 | `atvoss/broadcast/broadcast_sch.h` |
| **ReduceSch** | 归约调度器 | `atvoss/reduce/reduce_sch.h` |
| **ElewiseBaseTiling** | 逐元素切分策略 | `atvoss/elewise/elewise_tiling.h` |
| **BroadcastBaseTiling** | 广播切分策略 | `atvoss/broadcast/broadcast_tiling.h` |
| **Placeholder** | 输入/输出/变量占位符 | `atvoss/util/placeholder.h` |
| **Vec** | 向量操作原语 | `atvoss/util/vec.h` |

---

## 示例

### 最小 DAG（Abs 算子）

```cpp
#include "atvoss/util/dag.h"
#include "atvoss/util/vec.h"
#include "atvoss/util/placeholder.h"

using namespace Ops::Base;

template <typename T>
struct AbsDag {
    using OpInputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;      // GM → UB
    using OpAbs = Bind<Vec::Abs<T>, OpInputX>;                       // 计算绝对值
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, OpAbs>;  // UB → GM

    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

### 带 Cast 的 DAG（低精度提升）

```cpp
template <typename T, typename PromoteT>
struct AbsWithCastDag {
    using OpCopyIn = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;           // GM → UB (fp16)
    using Cast0 = Bind<Vec::Cast<PromoteT, T, 0>, OpCopyIn>;              // fp16 → fp32
    using OpAbs = Bind<Vec::Abs<PromoteT>, Cast0>;                         // fp32 计算
    using Cast1 = Bind<Vec::Cast<T, PromoteT, 1>, OpAbs>;                  // fp32 → fp16
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Cast1>;   // UB → GM

    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

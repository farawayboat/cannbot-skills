<!-- @file: api_reference.md
     @topic: api, kernel, dag, ascend950
     @agents: implementer, compile_debugger
     @platform: ascend950 -->
# ascend950 DAG Framework API Reference

> 本文件覆盖 DAG 框架的 Vec:: 操作白名单、compute struct 模板、dtype 限制及编程模式。
> 消费者：implementer（ascend950 DAG 算子）、compile_debugger
> 触发条件：design.md 中出现 DAG 或 Vec::

---

<!-- @keywords: Vec白名单, Abs, Add, Cast, Compare, Copy, CopyIn, CopyOut, Div, Duplicate, Exp, Erf, Log, Mul, Muls, Relu, Select, Sqrt, Sub, ReduceSumOp, ReduceMaxOp, DAG, atvoss, vec.h -->
## §1 Vec:: 操作完整白名单

DAG 框架（`atvoss/util/vec.h`）提供的 `Vec::` 操作节点。**不在此列表中的操作名会直接导致编译失败**。

生成 DAG 文件前，必须逐个核对所使用的 `Vec::XXX` 是否在下面的白名单中。

**Vec:: 可用操作完整列表**：
```
Abs, Add, Adds, And, Ands, AtanPolyApprox, Axpy, Brc, Cast, Compare,
Copy, CopyIn, CopyInBrc, CopyOut, Cos, Div, DivHighPrecision, Divs,
Duplicate, Erf, Exp, Fmod, FmodHighPrecision, FusedMulAdd, LeakyRelu,
Log, Max, Maxs, Min, Mins, Mul, Muls, Not, Or, Ors, Power, Reciprocal,
ReduceAllOp, ReduceAnyOp, ReduceMaxOp, ReduceMinOp, ReduceOp, ReduceProdOp, ReduceSumOp,
Relu, Select, Sin, Sqrt, Sqrt0ULP, Sub, Subs, Truncate
```

<!-- @keywords: Vec幻觉, Vec::Neg, Vec::Ln, Vec::Sign, Vec::Round, Vec::Tanh, Vec::Sigmoid, 替代方案, Log, Muls, Compare, Select, 不存在操作 -->
## §2 常见幻觉操作及替代方案

| 不存在的操作 | 替代方案 | 说明 |
|-------------|---------|------|
| `Vec::Neg<T>` | `Vec::Muls<T>` + scalar(-1) | 用乘以 -1 实现取反，或自定义 compute struct |
| `Vec::Ln<T>` | `Vec::Log<T>` | `Vec::Log` 就是自然对数 ln |
| `Vec::Sign<T>` | 自定义 struct | 用 `Compare` + `Select` 组合实现 |
| `Vec::Round<T>` | `Vec::Truncate<T>` | 配合适当的 RoundMode |
| `Vec::Tanh<T>` | 自定义 struct | 用 `Exp` + `Add` + `Div` 组合 |
| `Vec::Sigmoid<T>` | 自定义 struct | 用 `Exp` + `Add` + `Reciprocal` 组合 |

<!-- @keywords: 自定义compute struct, ElemwiseUnaryOP, Bind, DAG组合, NegCompute, IsInfCompute, LocalTensor, MicroAPI::Muls, 自定义操作, 白名单缺失 -->
## §3 自定义 compute struct 模板

当所需操作不在白名单中时，使用自定义 compute struct：

```cpp
// 方法 1：继承 ElemwiseUnaryOP（推荐）
template <typename T>
struct NegCompute : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline NegCompute(LocalTensor<T>& dst,
                                  LocalTensor<T>& src,
                                  uint32_t count) {
        AscendC::MicroAPI::Muls(dst, src, static_cast<T>(-1), count);
    }
};

// 在 DAG 中使用：
using OpResult = Bind<NegCompute<T>, OpCopyIn0Cast>;
```

参考成功案例：`is_inf_dag.h` 中的 `IsInfCompute`。

<!-- @keywords: dtype支持, Duplicate, Compare, CompareScalar, uint8_t, int8_t, half, float, bfloat16_t, bool输出, Pack, Cast, dtype限制 -->
## §4 Vec:: 操作的 dtype 支持限制

并非所有 `Vec::` 操作支持所有 dtype。使用前必须确认：

| API | 不支持的类型 | 说明 |
|-----|------------|------|
| `Duplicate` | `uint8_t`, `int8_t` | 仅支持 half, bfloat16_t, int16_t, uint16_t, int32_t, uint32_t, float |
| `Compare` | `uint8_t`, `int8_t`（部分平台） | 需要浮点类型操作数（half/float/bfloat16） |
| `CompareScalar` | `int8_t` | 第 2 参数需要 `__ubuf__ half *` 类型 |

**对于 bool/uint8_t 输出算子**（如 IsFinite, IsInf, LogicalNot）：先 Cast 到 float 域计算，再将结果 Pack 到 uint8_t。

<!-- @keywords: DAG编程模式, CMPMODE, ElementwiseSch, DAGSch, MAKE_CONST, Select, Compare, Bind, CopyOut, Subs, holder数量, atvoss头文件, dag.h, vec.h, placeholder.h -->
## §5 DAG 编程模式参考

### §5.1 MicroAPI / Vec:: 名称速查

| 错误写法 | 正确写法 | 说明 |
|---------|---------|------|
| `CMP_MODE` | `CMPMODE` | 比较模式枚举，无下划线 |
| `CompareMode` | `CMPMODE` | 比较模式枚举，用 CMPMODE |
| `OpMul2` | `Mul` 或 `Muls` | 两输入乘法用 Mul，标量乘法用 Muls |
| `OpExp` | `Exp` | 去掉 Op 前缀 |
| `OpNegX` | `Muls(x, -1)` | 无 Neg MicroAPI，用 Muls 乘以 -1 |
| `Const(val)` | `Duplicate(dst, val)` | 常量填充用 Duplicate |

**常见正确名称澄清**（以下均为合法可用，不要替换）：
- `Subs(dst, src, scalar, mask)`：MicroAPI、basic API、Vec:: 层均可用
- `ElementwiseSch`：CANN 头文件 `elewise_sch.h` 中定义的正确类名（`ElewiseSch` 不存在）
- `DAGSch`：DAG 编译期声明结构（定义在 `dag.h`），与 `ElementwiseSch`（运行时调度器）是不同类型，两者均合法
- `Bind`：DAG 框架核心组合工具，始终可用（非 Vec:: 操作）
- `CopyOut`：在 §1 Vec:: 白名单中（注意无 `Op` 前缀）

### §5.2 Select 函数参数顺序

`Select(dst, cmpMask, trueVal, falseVal, dataCount)` — 注意参数顺序：先比较结果 mask，然后 true 值，再 false 值，最后数据数量。

### §5.3 DAG 条件分支实现模式

在 DAG 中实现条件分支（如 x > 0 ? a : b），必须用 Compare + Select 两步完成：
```cpp
// Step 1: Compare 得到比较结果
auto cmpResult = Vec::Compare<T>(src1, src2, CMPMODE::GT);
// Step 2: Select 做条件赋值
auto result = Vec::Select<T>(dst, cmpResult, trueVal, falseVal, dataCount);
```
不要试图用 if-else 控制流实现条件逻辑。

### §5.4 ElementwiseSch holder 数量

`ElementwiseSch` 模板参数中的 holder 数量必须与 DAG 中实际使用的 tensor 数量一致。holder 不足会导致编译错误或运行时越界。

### §5.5 DAG 常量定义方式

```cpp
// 错误：Const<-1.0f>、Const<T>(-1.0f) 均不存在
auto neg = Const<-1.0f>;          // 编译错误
auto neg = Const<T>(-1.0f);       // 编译错误

// 正确：使用 MAKE_CONST 宏
auto neg = MAKE_CONST(T, -1.0f);  // 正确
```

### §5.6 atvoss 头文件白名单

合法 include 路径：
- `atvoss/util/dag.h` — DAG 框架核心
- `atvoss/util/vec.h` — Vec:: 操作定义
- `atvoss/util/placeholder.h` — Placeholder 定义

不存在的路径（LLM 常见幻觉）：
- `atvoss/util/dag_tool.h` — 不存在
- `atvoss/util/cast.h` — 不存在
- `atvoss/util/const.h` — 不存在

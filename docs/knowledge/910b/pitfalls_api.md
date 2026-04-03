# API 陷阱 — ascend910b (membase)

<!-- @platform: ascend910b -->
<!-- @topic: api, kernel, hallucination -->
<!-- @source: extracted from common_pitfalls.md §4, §22, §26, §28, §29, §33 -->

---

<!-- @keywords: Vec::, membase, LocalTensor, Abs, Exp, Log, Sin, Cos, Sqrt, Cast, Duplicate, DataCopy, ReduceMax, ReduceSum, workBuf, 4参数 -->
## 4. Kernel 陷阱

### 4.0 C 标准库数学函数在 Ascend C 中不可用

Ascend C 的 bisheng/ccec 编译器**不支持** C 标准库中带 `f` 后缀的数学函数。必须使用 Ascend C 内置的不带后缀版本（已为 float 重载）。

```cpp
// 错误：ccec 编译器会报 "use of undeclared identifier 'sqrtf'"
float val = sqrtf(x);
float val = fabsf(x);
float val = expf(x);

// 正确：使用 Ascend C 内置函数（float 重载）
float val = sqrt(x);
float val = fabs(x);
float val = exp(x);
```

**禁止在 kernel 代码中使用的函数**：

| 禁止使用 | 替代方案 |
|----------|---------|
| `sqrtf()` | `sqrt()` |
| `fabsf()` | `fabs()` |
| `expf()` | `exp()` |
| `logf()` | `log()` |
| `powf()` | `pow()` |
| `ceilf()` | `ceil()` |
| `floorf()` | `floor()` |
| `roundf()` | `round()` |

**原因**：ccec 编译器运行在 AI Core 上，不链接 C 标准库 (libm)。Ascend C 运行时提供了同名但无 `f` 后缀的函数作为内置实现。

> **重要**：上述标量函数（`sqrt()` 等）虽可编译通过，但**只处理单个标量值**。当数据在 LocalTensor 或向量寄存器中时（包括 ReduceSum 的输出结果），**必须使用向量级 API**（如 `Sqrt()`、`Div()`、`Abs()`、`Exp()` 等，见 `api_whitelist.md`）。典型错误：ReduceSum 归约后误用标量 `sqrt()` 计算 rstd，应使用向量 `Sqrt()` + `Div()`。

### 4.1 TilingKey 不匹配

Kernel 中的 `TILING_KEY_IS()` 必须与 Tiling 端 `SetTilingKey()` 的值完全对应：

```cpp
// Tiling 端
tilingContext->SetTilingKey(101);  // BF16 路径
tilingContext->SetTilingKey(102);  // 其他路径

// Kernel 端必须处理所有可能的 key
if (TILING_KEY_IS(101UL)) {
    // BF16 路径
} else if (TILING_KEY_IS(102UL)) {
    // 其他路径
}
// 如果 tiling 发了 103 但 kernel 没处理 → 静默失败
```

### 4.2 DTYPE_X 的 constexpr 检查

使用 `DTYPE_X` 等编译时类型时，必须用 `if constexpr`（非 `if`）：

```cpp
// 正确：constexpr 条件编译
if constexpr (std::is_same<DTYPE_X, half>::value) {
    // ...
} else if constexpr (std::is_same<DTYPE_X, float>::value) {
    // ...
}

// 错误：运行时 if 无法正确处理模板特化
if (std::is_same<DTYPE_X, half>::value) {  // 编译可能报错或产生未使用的实例化
    // ...
}
```

### 4.3 属性传递必须与 TilingData 字段一致

```cpp
// TilingData 结构体
struct XxxTilingData {
    EleBaseTilingData baseTiling;
    float alpha;    // 属性值
    float scale;    // 属性值
};

// tiling.cpp 中写入
tiling->alpha = *alphaPtr;
tiling->scale = *scalePtr;

// Kernel 中读取
float alpha = tilingData.alpha;  // 字段名必须一致
float scale = tilingData.scale;
```

### 4.4 Binary-Add 归约对小尺寸输入的零次迭代（致命陷阱）

Binary-Add 归约算法（用于行求和、均值等）将向量两两相加、长度减半，直到收敛为标量。当输入列数 `numColAlign` 小于 `4 * V_LENGTH`（V_LENGTH = VECTOR_REG_WIDTH / sizeof(float) = 64）即 256 时，所有归约循环的迭代次数为 0，**不执行任何计算**。结果是使用 UB 中的**未初始化残值**作为归约输出。

**现象**：不崩溃、不报错，但输出数值完全错误（与预期值无任何关联）。这是最难调试的 bug 类型。

**修复方案**：在 Binary-Add 归约之前添加 fallback 路径：
```cpp
if (numColAlign < 4 * V_LENGTH) {
    // Fallback：使用 ReduceSum(dst, src, workBuf, count) 单步完成
    ScalarReduceFallback(inAddr, outAddr, numColAlign);
    return;
}
```

### 4.5 未初始化 UB 内存

UB（Unified Buffer）内存**不会自动清零**。如果计算流程中某些步骤因条件判断被跳过（如 §4.4 的零次迭代），UB 中残留的是上一次使用留下的任意值。

**常见场景**：
1. 归约循环不执行（§4.4），归约目标地址含残值
2. 条件分支跳过了某个 buffer 的初始化，但后续步骤读取了该 buffer
3. 分片计算中最后一个 tile 未满，尾部元素含残值

**防范措施**：任何被读取的 UB 地址，都必须在之前被显式写入过。不要假设 UB 有默认值。

尾部填充（有效数据量 < 对齐后 buffer 大小时）的常见做法见 §4.5.1 中的"正确做法"。

### 4.5.1 LocalTensor 非对齐偏移访问（重要）

**所有向量 API 要求操作的 LocalTensor 起始地址 32B 对齐。** `LocalTensor[offset]` 产生一个从第 `offset` 个元素开始的新 LocalTensor，其字节地址 = 原始地址 + offset × sizeof(T)。如果该字节地址不是 32B 的倍数，后续在此 LocalTensor 上的向量 API 调用行为**未定义**（可能静默产生错误结果或硬件异常）。

**对齐要求**：

| dtype | sizeof(T) | offset 需为几的倍数 | 示例 |
|-------|-----------|-------------------|------|
| fp16/bf16 | 2B | 16 | `tensor[17]` → 34B，34%32≠0，**非对齐** |
| fp32 | 4B | 8 | `tensor[10]` → 40B，40%32≠0，**非对齐** |
| int8 | 1B | 32 | `tensor[17]` → 17B，**非对齐** |

**反模式**：
```cpp
// 当 N 不满足上表对齐要求时，以下操作均为未定义行为：
Duplicate(buf[N], float(0), count);
Add(dst[N], src1[N], src2[N], count);
Cast(dst[N], src[N], mode, count);
DataCopy(dst[N], srcGm[N], count);
// ... 以及任何其他接受 LocalTensor 的向量 API
```

**正确做法**（按场景选择，不限于以下方式）：
1. **搬运阶段填充**：使用 `DataCopyPad`（rightPadding 参数）在 GM→UB 搬运时自动填充指定值
2. **整块预填充**：先 `Duplicate(buf, 0, alignedCount)` 填充整个 buffer，再 `DataCopy` 覆盖有效部分
3. **保证对齐**：tiling 阶段确保分片大小满足对齐要求，避免产生非对齐的尾部偏移

**核心原则**：对 `LocalTensor[offset]` 做向量操作前，必须确认 `offset * sizeof(T)` 是 32B 的倍数。如果 offset 来自运行时变量（如实际数据维度），需要在设计阶段考虑对齐处理方案。

**检测方法**：代码审查中搜索 `LocalTensor` 的下标访问（`buf[变量]`、`tensor[expr]`），检查 offset 是否保证满足对齐要求。

### 4.6 ReduceMax / ReduceSum 的 workBuffer 参数

**严重级别**：编译错误

ascend910b membase 范式中的 `ReduceMax` 和 `ReduceSum` API 需要 4 个参数：

| 参数 | 类型 | 说明 |
|------|------|------|
| dst | LocalTensor<T> | 输出（标量或小 tensor） |
| src | LocalTensor<T> | 输入数据 |
| workBuf | LocalTensor<T> | 工作缓冲区，大小 >= src |
| count | int32_t | 参与归约的元素数量 |

```cpp
// 错误写法：编译报错
ReduceMax(dst, src, count, false);

// 正确写法：
ReduceMax(dst, src, workBuf, count);
```

UB 内存规划必须为 workBuf 额外分配空间。

注意：regbase 范式（ascend950）中的 MicroAPI `ReduceSum` / `ReduceMax` 签名不同，
使用 `ReduceSum(regDst, regSrc, mask)` 三参数形式。

### 4.12 禁止为自定义算子手写 op_api/ 目录（致命陷阱）

**严重级别**：编译错误（100% 复现）

自定义算子**绝对不能**手写 `op_api/` 目录。`op_api/` 是 CANN 内置算子的 API 适配层，使用了 `l0op::` 命名空间中的内部符号（如 `l0op::ReduceMax`），这些符号对自定义算子不可用。

**正确做法**：在 CMakeLists.txt 中设置 `ACLNNTYPE aclnn`，框架会**自动生成** aclnn 接口。

```cmake
# 正确：让框架自动生成 aclnn 接口
add_all_modules_sources(OPTYPE my_op ACLNNTYPE aclnn ...)

# 错误：手写 op_api/ 目录并使用 l0op:: 符号
# op_api/my_op.cpp — 包含 l0op::ReduceMax 等 → 编译失败！
```

**唯一例外**：仅当 `ACLNNTYPE aclnn_exclude` 且确实需要自定义 API 适配时才手写 op_api/，这只适用于 CANN 内置算子。

### 4.13 CMakeLists 只列有实际实现的平台

**严重级别**：编译错误

CMakeLists.txt 的 `SUPPORT_COMPUTE_UNIT` 和 `SUPPORT_TILING_DIR` 只能包含有实际代码实现的平台。

```cmake
# 错误：列了 ascend950 但没有 arch35 kernel 实现
set(SUPPORT_COMPUTE_UNIT "ascend950" "ascend910b")
set(SUPPORT_TILING_DIR "arch35" "pipeline")
# → ascend950 编译时找不到 arch35/ 下的文件 → 报错

# 正确：只列有实现的平台
set(SUPPORT_COMPUTE_UNIT "ascend910b")
set(SUPPORT_TILING_DIR "pipeline")
```

**检查规则**：
- 列了 `"ascend910b"` → 必须有 `op_kernel/<op>.cpp` + `op_kernel/<op>.h` 和 `op_host/pipeline/` 目录
- 列了 `"ascend950"` → 必须有 `op_kernel/arch35/` 和 `op_host/arch35/` 目录

<!-- /§4 -->

---

<!-- @keywords: API不存在, 幻觉, hallucination, Ascend C, LeakyRelu, PRelu, Clamp -->
## 22. 不存在的 Ascend C API 补充

**严重级别**：编译错误

以下 API 在当前 CANN 版本中**不存在**，不要使用（SetVar 已在 common_pitfalls.md §14.6 记录）：

| 错误 API | 正确替代 |
|---------|--------|
| `SetWaitFlag(...)` | `PipeBarrier<PIPE_X>()` 或 `PipeBarrier<PIPE_V>()` |
| `CAST_RINT`（作为独立函数） | 使用 `Cast()` 函数配合 `RoundMode::CAST_RINT` 枚举 |
| `Compares(tensor, scalar)` | ascend910b 上不可用，使用 `Duplicate` 创建标量 tensor 后用 `Compare(tensor, tensor)` |

使用前请查阅 `api_whitelist.md` 确认 API 是否存在，再查阅对应的 `api_reference_membase.md` 了解正确用法。

<!-- /§22 -->

---

<!-- @keywords: 硬件不支持, unsupported, 静默降级, silently, 拒绝 -->
## 26. 硬件不支持的功能：应拒绝而非静默降级

当硬件不支持某个参数值时，正确做法是在 **host tiling 阶段校验并返回错误**，而非在 kernel 侧保留参数但静默忽略。

**反面教训**：保留参数但内部使用固定值，导致：
- 调用者传入不支持的参数值时无任何报错，看似正常执行
- 实际输出与预期不符但难以察觉

**正确模式**：
```cpp
// host tiling 阶段
if (unsupportedParamValue) {
    OP_LOGE(context, "Parameter value not supported on ascend910b");
    return ge::GRAPH_FAILED;
}
```

这样调用者能立即知道参数不受支持，而不是产出看似正确但精度不符预期的静默错误。

<!-- /§26 -->

---

<!-- @keywords: ValueDepend, DataType, 交叉排列, interleave, OPTIONAL, 致命 -->
## 28. ValueDepend 输入的 DataType 数组必须交叉排列（致命陷阱）

### 28.1 现象

`_def.cpp` 中有 `ValueDepend(OPTIONAL)` 标记的输入（如 `orig_input_shape`）时，`bash build.sh` 在 `gen_aclnn` 阶段报错：

```
One combination of input and output dtypes of op XxxGrad is [orig_input_shape: ge::DT_INT32, grads: ge::DT_FLOAT16, y: ge::DT_FLOAT16],
the combinations of input and output dtypes should add [orig_input_shape: ge::DT_INT64, grads: ge::DT_FLOAT16, y: ge::DT_FLOAT16],
because of the ValueDepend input orig_input_shape.
make[3]: *** [autogen/aclnn_xxx.cpp] Error 1
```

### 28.2 根因

gen_aclnn 工具在生成 aclnn 接口时，要求 ValueDepend 输入的 INT32 和 INT64 两种变体必须**相邻排列**。按类型分组排列会导致找不到配对。

### 28.3 错误写法

```cpp
// 错误：INT32 全部在前，INT64 全部在后（分组排列）
this->Input("orig_input_shape")
    .DataType({ge::DT_INT32, ge::DT_INT32, ge::DT_INT32,
               ge::DT_INT64, ge::DT_INT64, ge::DT_INT64});
this->Input("grads")
    .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16,
               ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16});
```

### 28.4 正确写法

```cpp
// 正确：每种 compute dtype 的 INT32/INT64 变体交替排列
this->Input("orig_input_shape")
    .DataType({ge::DT_INT32, ge::DT_INT64,
               ge::DT_INT32, ge::DT_INT64,
               ge::DT_INT32, ge::DT_INT64});
this->Input("grads")
    .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16,
               ge::DT_FLOAT, ge::DT_FLOAT,
               ge::DT_BF16, ge::DT_BF16});
```

### 28.5 规则

当 `_def.cpp` 中使用 `SetValueDependInput("xxx", ge::VALUE_DEPEND_OPTIONAL)` 时，DataType 数组中 INT32 和 INT64 必须交替出现（每对相邻），不能将同类型集中排列。影响算子：所有含 shape/size 类 ValueDepend 输入的算子（pooling grad、resize grad、pad 等）。

<!-- /§28 -->

---

<!-- @keywords: ValueDepend, OPTIONAL, BF16, bf16, bfloat16, 致命 -->
## 29. ValueDepend(OPTIONAL) 不支持 BF16 输入（致命陷阱）

### 29.1 现象

对 BF16 输入调用 `SetValueDependInput` 时，`gen_aclnn` 工具在生成 aclnn 接口阶段报错：

```
Error: ValueDepend input '<name>' type DT_BF16 is not supported.
Supported types: DT_FLOAT, DT_FLOAT16, DT_DOUBLE, DT_BOOL, DT_INT8, DT_INT16, DT_INT32, DT_INT64, DT_UINT8, DT_UINT16, DT_UINT32, DT_UINT64
```

### 29.2 根因

`ValueDepend` 机制仅支持以下类型集（用于在 tiling 阶段读取 tensor 的运行时值）：
- **float 组**：DT_FLOAT（fp32）、DT_FLOAT16、DT_DOUBLE
- **bool 组**：DT_BOOL
- **整数组**：DT_INT8、DT_INT16、DT_INT32、DT_INT64、DT_UINT8、DT_UINT16、DT_UINT32、DT_UINT64

**不支持**：DT_BF16（不属于任何支持集）。

### 29.3 错误与修复

```cpp
// 错误：对 BF16 输入声明 ValueDepend → gen_aclnn 报错
this->Input("scale_factor")
    .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})
    .SetValueDependInput(ge::VALUE_DEPEND_OPTIONAL);  // BF16 不支持！

// 正确：ValueDepend 仅用于整数类 shape/size 输入
this->Input("output_size")
    .DataType({ge::DT_INT32, ge::DT_INT64})
    .SetValueDependInput(ge::VALUE_DEPEND_OPTIONAL);  // INT32/INT64

// 如果 BF16 输入需要 ValueDepend 语义，去掉 ValueDepend 声明
this->Input("scale_factor")
    .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT});  // 去掉 SetValueDependInput
```

### 29.4 排查方法

```bash
# 搜索 _def.cpp 中对非整数/非 float 类型设置 ValueDepend 的模式
grep -n "SetValueDependInput\|VALUE_DEPEND" op_host/*_def.cpp
# 确认 DataType 数组中只有整数或 float/fp16/double，不含 BF16
```

### 29.5 规则

**禁止**：对包含 DT_BF16 的输入声明 `SetValueDependInput`（无论 OPTIONAL 还是 REQUIRED）。
**ValueDepend 使用场景**：仅限于需要在 tiling 时读取值的整数类输入（shape/size），如 `output_size`、`dims`、`pads` 等。

<!-- /§29 -->

---

<!-- @keywords: membase, regbase, LocalTensor, RegTensor, 范式混淆 -->
## 33. membase / regbase 范式混淆（系统性隐患）

> **ascend910b 视角**：以下是 regbase（ascend950）的 API，**禁止在 membase 代码中使用**。

### 33.1 现象

AI agent 从参考代码或知识库查到某个 API 的约束或签名，但直接套用到了**错误的编程范式**。典型症状：
- 在 membase 代码中使用 `CastTrait` 结构体（不存在于 membase API）
- 在 membase 代码中使用 `MaskReg`（应为 `count` 整数）
- 在 membase 代码中使用 `MicroAPI::` 命名空间前缀
- 在 membase 代码中使用 `RegTensor` 类型

### 33.2 根因

CANN 官方文档 100% 覆盖 membase，0% 覆盖 regbase。但项目知识库中大量 regbase 参考代码可能被错误套用到 membase 场景。

### 33.3 禁止在 membase 代码中使用的 regbase API

| API | regbase 签名（禁止使用） | membase 正确替代 |
|-----|------------------------|-----------------|
| **Cast** | `Cast<DstT,SrcT,CastTrait>(dst, src, mask)` — RegTensor + CastTrait constexpr + MaskReg | `Cast(dst, src, RoundMode, count)` — LocalTensor + RoundMode 枚举 + count 整数 |
| **DataCopy** | `MicroAPI::DataCopy<T>(reg, ubAddr)` — Reg↔UB 传输 | `DataCopy(localDst, localSrc, count)` — LocalTensor 间或 GM↔UB 传输 |
| **元素控制** | `MaskReg`（硬件掩码寄存器，via `UpdateMask<T>(count)`） | `uint32_t count`（直接元素计数） |
| **ReduceMax/Sum** | `ReduceSum(regDst, regSrc, mask)` — 3 参数 RegTensor 版 | `ReduceMax(dst, src, workBuf, count)` — 4 参数 LocalTensor 版 |
| **内存屏障** | `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()` — 模板参数 | 通过 TQue 的 EnQue/DeQue 隐式同步；或 `PipeBarrier<PIPE_V>()` |
| **VF/callee 约定** | `__simd_vf__` / `__simd_callee__` 函数修饰 | 不使用；membase 函数用 `__aicore__` 修饰 |
| **DAG/Vec::前缀** | `Vec::Abs<T>`、`Vec::Muls<T>` 等 DAG 声明式操作 | 直接调用 `Abs(dst, src, count)`、`Muls(dst, src, scalar, count)` |

### 33.4 防混淆规则

1. **查 API 约束时，先确认范式**：如果目标是 ascend910b（membase），可直接引用 CANN 官方 `04_API参考/`，**不要**引用 `api_reference_regbase.md` 的约束
2. **membase 可信来源优先级**：`api_reference_membase.md` > CANN 官方 `04_API参考/` > `ops-*/` membase 实际代码
3. **同名不同义**：Cast、DataCopy、PipeBarrier 在两种范式下签名和行为**完全不同**，不可混用
4. **sync API 按标签选用**：`api_reference_sync.md` 中每节标注了 [MR]/[M*]/[R*]，按标签判断适用性

<!-- /§33 -->

---

<!-- @keywords: DataCopy, pipeline, 同步, VECIN, VECOUT, MTE2, MTE3, TQueBind, 全零, 纯搬运 -->
## 34. DataCopy Pipeline 同步规则（910b membase）

### 34.1 现象

在 910b membase 范式下，从 VECIN buffer 直接 DataCopy 到 GM 输出全零（或残值），无报错。

### 34.2 根因

DataCopy(UB→GM) 必须从 **VECOUT** buffer 发起。membase 的 pipeline 同步机制中，MTE3（UB→GM 搬出）只与 VECOUT 队列同步。从 VECIN buffer 直接搬出到 GM 时，MTE2（GM→UB 搬入）和 MTE3 之间没有隐式同步屏障，导致 MTE3 在 MTE2 完成前就发起搬运，读到未初始化的 UB 内存。

### 34.3 三种合法的纯搬运模式

当 kernel 只需要搬运数据（不做任何 Vec 计算），有三种正确方式：

**方式 1：3-stage pipeline（推荐大 case）**

通过 DataCopy(UB→UB) 从 VECIN 搬到 VECOUT，触发 Vec pipeline 同步：

```cpp
// Init
inQueue.Init(&pipe, BUFFER_NUM, tileBytes);   // VECIN
outQueue.Init(&pipe, BUFFER_NUM, tileBytes);   // VECOUT

// Process
LocalTensor<T> inLocal = inQueue.DeQue<T>();
LocalTensor<T> outLocal = outQueue.AllocTensor<T>();
DataCopy(outLocal, inLocal, tileLength);       // UB→UB, 经过 Vec pipeline
outQueue.EnQue(outLocal);
inQueue.FreeTensor(inLocal);

// CopyOut
LocalTensor<T> outLocal = outQueue.DeQue<T>();
DataCopy(outGm[offset], outLocal, tileLength); // VECOUT→GM, 有同步保障
outQueue.FreeTensor(outLocal);
```

**方式 2：TQueBind 零拷贝（推荐小 case）**

使用 `TQueBind<VECIN, VECOUT>` 让 VECIN 和 VECOUT 共享同一块 UB 内存，框架自动处理同步：

```cpp
// Init
TQue<QuePosition::VECIN, BUFFER_NUM> inQueue;
TQue<QuePosition::VECOUT, BUFFER_NUM> outQueue;
pipe.InitBuffer(inQueue, BUFFER_NUM, tileBytes);
pipe.InitBind(inQueue, outQueue);  // 绑定 VECIN 和 VECOUT

// CopyIn
LocalTensor<T> inLocal = inQueue.AllocTensor<T>();
DataCopy(inLocal, inputGm[offset], tileLength);
// EnQue 带类型参数：同时入队 VECIN 和 VECOUT
inQueue.EnQue<QuePosition::VECIN, QuePosition::VECOUT, T>(inLocal);

// CopyOut（跳过 Process 阶段）
LocalTensor<T> outLocal = outQueue.DeQue<T>();
DataCopy(outputGm[offset], outLocal, tileLength);
outQueue.FreeTensor(outLocal);
```

**方式 3：HardEvent 手动同步（高级用法）**

使用 VECIN buffer + 手动设置 HardEvent 做 MTE2→MTE3 同步：

```cpp
LocalTensor<T> inLocal = inQueue.DeQue<T>();
SetFlag<HardEvent::V_MTE3>(eventId);      // Vec→MTE3 同步
WaitFlag<HardEvent::MTE3_MTE2>(eventId);  // MTE3 等待 MTE2
DataCopy(outGm[offset], inLocal, tileLength);
inQueue.FreeTensor(inLocal);
```

### 34.4 性能对比

| 方式 | 大 case（>1MB） | 小 case（<1KB） | 说明 |
|------|---------------|---------------|------|
| 3-stage | 略快 | 略慢 | 批量搬运效率高，但有额外 UB→UB 拷贝开销 |
| TQueBind | 略慢 | 略快 | 零拷贝省 Vec 时间，但绑定开销在大数据量下相对小 |
| HardEvent | 中等 | 中等 | 手动控制最灵活，但代码复杂度高 |

### 34.5 典型错误代码

```cpp
// 错误：VECIN 直接搬出到 GM → 输出全零
LocalTensor<T> inLocal = inQueue.DeQue<T>();
DataCopy(outGm[offset], inLocal, tileLength);  // MTE2→MTE3 无同步！
inQueue.FreeTensor(inLocal);
```

### 34.6 规则

**禁止**：从 VECIN buffer 直接 DataCopy 到 GM。
**必须**：经过 VECOUT buffer（3-stage 或 TQueBind）或使用 HardEvent 手动同步后再搬出。

<!-- /§34 -->

---

<!-- @keywords: PRINTF, DumpTensor, 调试, debug, SetValue, ReinterpretCast, vendor, nnopbase -->
## 35. Kernel 调试方法（910b membase）

### 35.1 现象

在 nnopbase vendor 算子路径下，`PRINTF` 和 `DumpTensor` 可能不输出任何内容（静默失败），无法用于调试。

### 35.2 可靠的调试方法：SetValue 写 output buffer

将调试值写到 output buffer 的指定位置，通过宿主端读取 output tensor 来查看：

```cpp
// 在 kernel 中，将调试值写到 output GM
GlobalTensor<uint32_t> debugOut;
debugOut.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(y));

// 写入标量调试值
debugOut.SetValue(0, tilingData.totalLength);  // 位置 0: 验证 tiling data
debugOut.SetValue(1, tilingData.tileNum);      // 位置 1: 验证 tile 数量
debugOut.SetValue(2, static_cast<uint32_t>(blockIdx));  // 位置 2: block index

// 读取 UB 中的 float 值（AICore 不允许 float→uint32 的 static_cast）
LocalTensor<float> ubFloat = ...;
LocalTensor<uint32_t> ubAsUint = ubFloat.ReinterpretCast<uint32_t>();
debugOut.SetValue(3, ubAsUint.GetValue(0));    // 位置 3: UB 中第一个 float 的 bit pattern

return;  // early return，只看调试值
```

### 35.3 关键注意事项

1. **AICore 不支持 float↔uint32 的 static_cast**：会触发 OPC 编译失败（§6.0 静默失败）。必须使用 `ReinterpretCast<uint32_t>()` 读取 float 值的 bit pattern
2. **early return 逐步验证**：配合 `return` 语句可以逐步验证 tiling data → GM 地址 → UB 数据 → 计算结果，每次只前进一步
3. **宿主端解读**：output tensor 中的 uint32 值如果是 float 的 bit pattern，宿主端用 `reinterpret_cast<float*>` 或 Python `struct.unpack('f', struct.pack('I', val))` 解读

### 35.4 调试流程

```
Step 1: SetValue 写 tiling data 字段 → 验证 tiling 传递正确
Step 2: SetValue 写 GM 地址偏移/长度 → 验证 GM 寻址正确
Step 3: SetValue 写 DataCopy 后的 UB 数据 → 验证搬入正确
Step 4: SetValue 写计算后的 UB 数据 → 验证计算正确
Step 5: 去掉 early return → 运行完整流程
```

### 35.5 核心原则：不要猜测

**遇到精度问题时，严禁基于假设推断根因。** 每个假设必须有打印数据支撑。

反面案例（PadBlock 开发中的教训）：
- ❌ 猜测 "DataCopy 有大小限制" → 浪费时间改 DataCopyParams，实际不是原因
- ❌ 猜测 "nnopbase tiling cache 问题" → 拆分进程反复测试，实际不是原因
- ❌ 猜测 "CANN 版本 bug" → 怀疑 GET_TILING_DATA_WITH_STRUCT 坏了，实际是 OPC 编译静默失败导致跑的旧 binary
- ✅ 用 SetValue 逐步验证 → 确认 tiling 正确、GM 地址正确、UB 数据正确、DataCopy(UB→GM) 未执行 → 定位到 VECIN→GM 缺同步

### 35.6 规则

当 PRINTF/DumpTensor 在 vendor 算子路径下无输出时，使用 `GlobalTensor.SetValue()` + early return 作为替代调试手段。调试完成后务必删除所有调试代码。每次修改 kernel 后必须确认 `Build binary success`（见 §35 OPC 编译静默失败）。

<!-- /§35 -->

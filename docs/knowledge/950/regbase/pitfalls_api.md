# API 陷阱 — ascend950 (regbase)

<!-- @platform: ascend950 -->
<!-- @topic: api, kernel, hallucination -->
<!-- @source: extracted from common_pitfalls.md §4, §12, §22, §25, §26, §28, §29, §31, §33 -->

> **交叉引用**：DAG 特有问题见 `950/dag/pitfalls_dag.md`。

---

<!-- @keywords: Vec::, MicroAPI, RegTensor, Abs, Exp, Log, Sin, Cos, Sqrt, Cast, Duplicate, DataCopy, ReduceMax, ReduceSum, workBuf, 4参数 -->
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

> **注意**：上述标量函数可编译通过，但只处理单个值。当数据已在向量寄存器中时，应优先使用对应的向量指令（如 `Sqrt`、`Rsqrt`、`Abs`、`Exp` 等，见 `api_whitelist.md`），避免不必要的标量回退。

### 4.0a 优先使用向量操作，避免标量操作

Ascend AI Core 的 Vector 单元每周期可处理一整个向量（64 个 float 或 128 个 half），
而标量操作（`GetValue`/`SetValue` 逐元素访问、C 数学函数、`for` 循环逐元素计算）
每次只处理一个元素，性能差距可达 **1~2 个数量级**。

**原则**：
1. **计算逻辑优先用向量 API 实现**（`Mul`/`Add`/`Abs`/`Exp`/`Cast`/`ReduceMax` 等），
   避免用 `for` 循环 + `GetValue()`/`SetValue()` 逐元素处理
2. **条件分支用 `Compare` + `Select` 替代 `if-else` 逐元素判断**
3. **归约用 `ReduceMax`/`ReduceSum`**，禁止 `for` 循环累加（见规则 65）
4. **常量填充用 `Duplicate`**，不要循环 `SetValue`
5. **类型转换用 `Cast`**，不要逐元素 `static_cast`

标量操作的合理使用场景仅限于：
- 读取归约结果（`ReduceMax` 输出的单个值）
- 设置 tiling 参数、索引计算等控制流
- `__VEC_SCOPE__` 外的数据准备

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

**根因**：归约循环的终止条件通常是 `loopNum = (count / 2 - VL) / VL`，当 count < 2*VL 时 loopNum 为 0（或下溢到极大值，但 uint16_t 会 wrap），导致循环体从不执行。

**修复方案**：在 Binary-Add 归约之前添加 fallback 路径：
```cpp
if (numColAlign < 4 * V_LENGTH) {
    // Fallback：使用标量循环或 ReduceSum 单步完成
    // 不进入 Binary-Add 多步归约
    ScalarReduceFallback(inAddr, outAddr, numColAlign);
    return;
}
```

**影响范围**：所有使用 Binary-Add 归约模式的算子（rms_norm、layer_norm、softmax 等的 regbase 实现），当 hidden_size 较小时（如 hidden_size < 256 for float）会触发。

### 4.5 未初始化 UB 内存

UB（Unified Buffer）内存**不会自动清零**。如果计算流程中某些步骤因条件判断被跳过（如 §4.4 的零次迭代），UB 中残留的是上一次使用留下的任意值。

**常见场景**：
1. 归约循环不执行（§4.4），归约目标地址含残值
2. 条件分支跳过了某个 buffer 的初始化，但后续步骤读取了该 buffer
3. 分片计算中最后一个 tile 未满，尾部元素含残值

**防范措施**：
```cpp
// 关键 buffer 在使用前显式清零（仅在确认需要时）
Duplicate<float>(clearReg, float(0.0), mask);
DataCopy(targetAddr, clearReg, clearMask);

// 或者在归约前确保输入数据已正确填充
```

**原则**：任何被读取的 UB 地址，都必须在之前被显式写入过。不要假设 UB 有默认值。

### 4.7 regbase kernel 缺少 platform_util.h

**严重级别**：编译错误

arch35/ 目录下的 regbase kernel 头文件如果使用了 `GetVRegSize()` 或 `GetUbBlockSize()`
等平台查询函数，必须包含：

```cpp
#include "op_kernel/platform_util.h"

using namespace Ops::Base;
```

这两行通常写在 kernel 基类头文件（如 `<op>_base.h`）的开头。
参考：`softmax_v2/op_kernel/arch35/softmax_v2_base.h` 第 22-24 行。

遗漏此 include 会导致 `use of undeclared identifier 'GetVRegSize'` 编译错误。

### 4.8 Vec:: / MicroAPI 操作白名单

> **完整白名单已迁移**：
> - MicroAPI 函数白名单 → `api_reference_regbase.md` §6
> - DAG 框架 Vec:: 操作白名单 → `api_reference_dag.md` §1
> - DAG 编程模式参考（名称速查、Select 参数、MAKE_CONST、atvoss 头文件）→ `api_reference_dag.md` §5
>
> 生成代码前**必须**核对白名单，不在列表中的操作名会直接导致编译失败。

### 4.8A API 层次混淆：白名单名称 ≠ 可用于 RegTensor（致命陷阱）

**严重级别**：逻辑错误 / 编译错误

**规则**：`api_whitelist.md` 只确认"API 名称存在"，**不**确认"能用在什么数据结构上"。同名 API 可能有 LocalTensor 版本和 RegTensor（MicroAPI）版本，签名和行为完全不同。推荐 RegTensor 相关 API 前，**必须先搜索 ops-\* 仓库中 arch35/regbase 代码的实际调用**，确认该 API 确实被用于 RegTensor 操作。

**已知混淆对**：

| 白名单名称 | LocalTensor 版本（UB 级） | MicroAPI/RegTensor 版本 |
|-----------|-------------------------|------------------------|
| `CreateVecIndex` | `CreateVecIndex(LocalTensor<T>, ...)` | **不存在**，用 `Arange(RegTensor, startVal)` |
| `Gather` | `Gather(LocalTensor, ...)` | **不存在**纯 Reg→Reg 版本，用 `DataCopyGather(regDst, ubAddr, regIdx, mask)` |

**验证方法**：
```bash
# 在 arch35/regbase 代码中搜索 API 实际用法
Grep "APIName" {workspace_root}/ops-nn/ --glob "*regbase*"
Grep "APIName" {workspace_root}/ops-math/ --glob "*arch35*"
```

**实际案例**（concat 算子 `GenGatherIndex`）：
```cpp
// 正确：MicroAPI 层用 Arange 生成 RegTensor 顺序索引
AscendC::MicroAPI::Arange(tmp, 0);           // [0, 1, 2, ..., VL-1]
// 正确：通过 UB 中转 + DataCopyGather 做元素重排
AscendC::MicroAPI::DataCopy(dstAddr, vd10, p0);       // RegTensor → UB
AscendC::MicroAPI::DataCopy(vd0, indexAddr);           // UB → RegTensor
AscendC::MicroAPI::DataCopyGather(vd2, srcAddr, vd1, p0); // UB gather → RegTensor
```

**教训**：不要因为白名单有某个名字就假设它能操作 RegTensor。白名单确认的是"名字存在"，不是"签名兼容"。

### 4.9 ElewiseBaseTiling::DoTiling 需要显式 OpDag 模板参数

**严重级别**：编译错误

arch35 平台的 `ElewiseBaseTiling::DoTiling` 是模板函数，必须显式传入 OpDag 类型参数，不能依赖自动推导：

```cpp
// 错误：模板参数推导失败
elewiseTiling.DoTiling(tilingData);

// 正确：显式指定 OpDag 类型
elewiseTiling.DoTiling<MyOpDag<half, float>::OpDag>(tilingData);
```

**DAG 定义**：每个 elementwise 算子需要在 `op_kernel/arch35/` 下定义自己的 DAG 头文件（如 `<op>_dag.h`），声明计算图结构：
```cpp
template <typename U, typename T>
struct MyOpDag {
    using OpDag = /* ... DAG definition ... */;
};
```

**Tiling 代码中的 dtype 分发**：需要为每种支持的 dtype 调用对应的模板特化：
```cpp
if (dtype == ge::DT_FLOAT16) {
    elewiseTiling.DoTiling<MyOpDag<half, float>::OpDag>(tilingData);
} else if (dtype == ge::DT_FLOAT) {
    elewiseTiling.DoTiling<MyOpDag<float, float>::OpDag>(tilingData);
} else if (dtype == ge::DT_BF16) {
    elewiseTiling.DoTiling<MyOpDag<bfloat16_t, float>::OpDag>(tilingData);
}
```

**影响范围**：所有 arch35/regbase 平台的 elementwise 算子。

### 4.10 LocalMemBar 必须指定 MemType 模板参数

**严重级别**：编译错误

regbase (arch35) kernel 中的 `LocalMemBar` 是模板函数，**不能**无参数调用。必须显式指定两个 `MemType` 模板参数（表示屏障的源和目标内存操作类型）。

```cpp
// 错误：无模板参数，编译报 "no matching function for call to 'LocalMemBar'"
LocalMemBar();

// 正确：指定 MemType 模板参数
using AscendC::MicroAPI::LocalMemBar;
using AscendC::MicroAPI::MemType;
LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>();   // Store→Load 屏障
LocalMemBar<MemType::VEC_LOAD, MemType::VEC_STORE>();   // Load→Store 屏障
LocalMemBar<MemType::VEC_STORE, MemType::SCALAR_LOAD>(); // Vec→Scalar 屏障
```

**常用 MemType 组合**：

| 场景 | 模板参数 | 说明 |
|------|---------|------|
| 写完数据后再读取 | `VEC_STORE, VEC_LOAD` | 确保写入完成后再读取 |
| 读完数据后再写入 | `VEC_LOAD, VEC_STORE` | 确保读取完成后再写入 |
| 向量写后标量读 | `VEC_STORE, SCALAR_LOAD` | 跨执行单元同步 |

**影响范围**：所有 arch35/regbase kernel 中使用内存屏障的算子。

### 4.11 regbase 双平台算子的 namespace 一致性

**严重级别**：编译错误

双平台算子有两套 struct/tiling 文件，namespace 命名规范不同：
- `op_kernel/<op>_struct.h`（membase/pipeline 平台）：使用 `<Op>Ns` 命名空间
- `op_kernel/arch35/<op>_struct.h`（regbase 平台）：使用 `<Op>Op` 命名空间

`_regbase.h` 和 `_apt.cpp` 必须引用**同一个 namespace** 中的 TilingData 类型。如果 `_struct.h` 只有一份且在 `<Op>Ns` 命名空间下，但 `_regbase.h` 中使用 `<Op>Op::TilingData`，会导致 `no type named 'XXXTilingData' in namespace 'XXXOp'` 编译错误。

```cpp
// 错误：_struct.h 声明 namespace BiasAddGradNs，_regbase.h 引用 BiasAddGradOp
// _struct.h
namespace BiasAddGradNs { struct BiasAddGradTilingData { ... }; }
// _regbase.h
BiasAddGradOp::BiasAddGradTilingData* tiling;  // 编译错误！

// 正确方案 1：为 arch35 创建单独的 struct 文件
// op_kernel/arch35/<op>_struct.h
namespace BiasAddGradOp { struct BiasAddGradTilingData { ... }; }

// 正确方案 2：_regbase.h 中引用正确的 namespace
BiasAddGradNs::BiasAddGradTilingData* tiling;
```

**检查规则**：`_regbase.h` 中所有 `::TilingData` 引用的 namespace 必须与 `#include` 的 struct 头文件中实际声明的 namespace 一致。

### 4.12 禁止为自定义算子手写 op_api/ 目录（致命陷阱）

**严重级别**：编译错误（100% 复现）
**统计**：超级迭代第一轮 4 个算子因此失败（含 1 个连带失败）。

自定义算子**绝对不能**手写 `op_api/` 目录。`op_api/` 是 CANN 内置算子的 API 适配层，使用了 `l0op::` 命名空间中的内部符号（如 `l0op::ReduceMax`），这些符号对自定义算子不可用。

**正确做法**：在 CMakeLists.txt 中设置 `ACLNNTYPE aclnn`，框架会**自动生成** aclnn 接口。

```cmake
# 正确：让框架自动生成 aclnn 接口
add_all_modules_sources(OPTYPE my_op ACLNNTYPE aclnn ...)

# 错误：手写 op_api/ 目录并使用 l0op:: 符号
# op_api/my_op.cpp — 包含 l0op::ReduceMax 等 → 编译失败！
```

**连带影响**：一个算子的 op_api 编译错误会导致同仓库其他算子编译失败（因为 ophost_math_opapi_obj 目标一起编译）。

**唯一例外**：仅当 `ACLNNTYPE aclnn_exclude` 且确实需要自定义 API 适配时才手写 op_api/，这只适用于 CANN 内置算子。

### 4.13 CMakeLists 只列有实际实现的平台

**严重级别**：编译错误

CMakeLists.txt 的 `SUPPORT_COMPUTE_UNIT` 和 `SUPPORT_TILING_DIR` 只能包含有实际代码实现的平台。

```cmake
# 错误：列了 ascend910b 但没有 pipeline kernel 实现
set(SUPPORT_COMPUTE_UNIT "ascend950" "ascend910b")
set(SUPPORT_TILING_DIR "arch35" "pipeline")
# → ascend910b 编译时找不到 pipeline/ 下的 tiling 文件 → 报错

# 正确：只列有实现的平台
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")
```

**检查规则**：
- 列了 `"ascend950"` → 必须有 `op_kernel/arch35/` 和 `op_host/arch35/` 目录
- 列了 `"ascend910b"` → 必须有 `op_kernel/<op>.cpp` + `op_kernel/<op>.h` 和 `op_host/pipeline/` 目录

<!-- /§4 -->

---

<!-- @keywords: MicroAPI, Vec::, ReduceMax, ReduceSum, ReduceMin, workBuf, 4参数, API速查 -->
## 12. MicroAPI / Vec:: 名称速查

> **完整内容已迁移至 `api_reference_dag.md` §5**。包括名称对照表、Select 参数顺序、DAG 条件分支模式、ElementwiseSch holder 数量、MAKE_CONST 常量定义、atvoss 头文件白名单。

<!-- /§12 -->

---

<!-- @keywords: API不存在, 幻觉, hallucination, Ascend C, LeakyRelu, PRelu, Clamp -->
## 22. 不存在的 Ascend C API 补充

**严重级别**：编译错误

以下 API 在当前 CANN 版本中**不存在**，不要使用（SetVar 已在 common_pitfalls.md §14.6 记录）：

| 错误 API | 正确替代 |
|---------|--------|
| `SetWaitFlag(...)` | `PipeBarrier<PIPE_X>()` 或 `PipeBarrier<PIPE_V>()` |
| `CAST_RINT`（作为独立函数） | 使用 `Cast()` 函数配合 `RoundMode::CAST_RINT` 枚举 |
| `Compares(tensor, scalar)` | regbase 上使用 `MicroAPI::Compare` 配合 mask |

使用前请查阅 `api_whitelist.md` 确认 API 是否存在，再查阅对应的 `api_reference_regbase.md` 了解正确用法。

<!-- /§22 -->

---

<!-- @keywords: __simd_vf__, __simd_callee__, 调用约定, calling convention, SEGV -->
## 25. `__simd_vf__` 与 `__simd_callee__` 调用约定

### 25.1 VF 函数不能调用 VF 函数

`__simd_vf__` 函数内部**只能调用 `__simd_callee__` 函数**，不能调用另一个 `__simd_vf__` 函数。违反时 ccec 编译器报错：

```
error: simd_vf function can only call simd_callee function
```

**错误示例**：
```cpp
__simd_vf__ inline void HelperFunc(__ubuf__ float* addr) { ... }

__simd_vf__ inline void MainVF(__ubuf__ float* addr) {
    HelperFunc(addr);  // ERROR: VF 调用 VF
}
```

**正确示例**：
```cpp
__simd_callee__ inline void HelperFunc(__ubuf__ float* addr) { ... }

__simd_vf__ inline void MainVF(__ubuf__ float* addr) {
    HelperFunc(addr);  // OK: VF 调用 callee
}
```

### 25.2 VF 函数参数必须使用 `__ubuf__` 地址空间

`__simd_vf__` 函数的指针参数必须声明为 `__ubuf__` 地址空间，否则编译器报：

```
error: pointer arguments to simd_vf functions must reside in '__ubuf__' address space
```

<!-- /§25 -->

---

<!-- @agents: impl,comp,val @topic: vf_block_performance @platform: ascend950 -->
<!-- @keywords: VF block, __VEC_SCOPE__, 融合, 性能, 流水, pipeline, 指令调度 -->
## 25a. VF block 融合与性能

### 25a.1 VF block 是 regbase 性能的基本单元

`__VEC_SCOPE__` 会被 ccec 编译器打包成一个 **VF block**（Vector Function block）。
硬件对 VF block 内的向量指令做**流水调度**（pipeline scheduling），
指令间的数据依赖由硬件自动管理，可以充分利用 Vector 单元的吞吐。

**跨 VF block 有额外的调度开销**：每次进出 VF block 需要保存/恢复寄存器状态、
刷新流水线。因此，多个小 VF block 的总耗时 > 一个融合的大 VF block。

### 25a.2 实践原则

1. **尽量把计算逻辑融合在同一个 `__VEC_SCOPE__` 内**。
   避免将一个逻辑上连续的计算拆成多个 `__VEC_SCOPE__` 块。

2. **CopyIn → Compute → CopyOut 的计算部分应在一个 VF block 内完成**。
   如果中间需要 DMA 同步（如多 pass 需要写回再读取），
   才需要拆分 VF block。

3. **辅助计算函数用 `__simd_callee__`，不要用独立的 `__VEC_SCOPE__`**。
   `__simd_callee__` 函数会被内联到调用者的 VF block 中，不产生额外开销。

```cpp
// 不推荐：两个 VF block，有调度开销
__VEC_SCOPE__ {
    // 第一段计算：load + abs + reduceMax
}
__VEC_SCOPE__ {
    // 第二段计算：scale + quantize + store
}

// 推荐：一个 VF block，流水效率最高
__VEC_SCOPE__ {
    // load + abs + reduceMax + scale + quantize + store
}
```

4. **VF block 内的指令数有上限**（硬件相关，通常数百条）。
   极端情况下编译器会自动拆分，无需手动干预。
   正常算子不会触及此上限。

5. **VF 函数禁止访问外部类成员变量**。
   `__VEC_SCOPE__` block 内部不能通过 `this` 指针访问类成员变量，否则编译器无法优化 VF 内部流水，可能产生寄存器溢出。

   **反模式**：
   ```cpp
   class MyKernel {
       uint32_t numCol_;
       void Compute() {
           __VEC_SCOPE__ {
               DoSomething(numCol_);  // 隐式 this-> 访问
           }
       }
   };
   ```

   **正确写法**：先提取到局部变量，或通过 `__simd_callee__` 函数入参传递：
   ```cpp
   void Compute() {
       uint32_t numCol = numCol_;  // 提取到局部变量
       __VEC_SCOPE__ {
           DoSomething(numCol);    // 局部变量访问
       }
   }
   ```

   **检测方法**：
   - @detection_type: manual
   - @description: 隐式 this-> 访问无法 grep 可靠检测，需人工审查
   - @scope: op_kernel/**/*.h
   - @severity: error
   - @keywords: VEC_SCOPE, class_member, this_pointer

<!-- /§25a -->

---

<!-- @keywords: 硬件不支持, unsupported, 静默降级, silently, 拒绝 -->
## 26. 硬件不支持的功能：应拒绝而非静默降级

当硬件不支持某个参数值时（如 FP8 的 round_mode=floor），正确做法是在 **host tiling 阶段校验并返回错误**，而非在 kernel 侧保留参数但静默忽略。

**反面教训**：保留 `roundMode` 参数但所有 Cast 路径都用固定的 `traitB32ToB8Layout0`（rint），导致：
- 调用者传入 `round_mode="floor"` 时无任何报错，看似正常执行
- 实际输出使用的是 rint 舍入，结果与预期不符但难以察觉

**正确模式**：
```cpp
// host tiling 阶段
if (isFp8 && roundMode != ROUND_MODE_RINT) {
    OP_LOGE(context, "FP8 output only supports round_mode='rint' on Ascend950");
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

ValueDepend 主要用于 shape/size 类整数输入（如 `output_size`），这些输入的值在 tiling 阶段需要被读取用于计算输出 shape。BF16 类型在语义上不适合此用途。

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

// 如果 BF16 输入需要 ValueDepend 语义，改为 REQUIRED 或去掉 ValueDepend 声明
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

<!-- @keywords: DAG, MicroAPI, 禁止直接调用, dag_context, 编译错误 -->
## 31. DAG 中禁止直接调用 MicroAPI（编译错误）

> **详细 DAG 陷阱见** `950/dag/pitfalls_dag.md`。

### 31.1 现象

`_dag.h` 中使用 `MicroAPI::Abs`、`MicroAPI::Muls` 等直接调用，编译报
`error: 'MicroAPI' is not a class, namespace, or enumeration` 或
`error: no member named 'Abs' in namespace 'MicroAPI'`。

### 31.2 根因

DAG 编程模型使用声明式计算图（`Bind<Op, Input...>`），操作通过 `Vec::` 前缀引用。
`MicroAPI::` 是 regbase 命令式编程模型的直接函数调用接口，在 DAG 上下文中不存在。

### 31.3 对照表

| DAG 模式（正确） | regbase 模式（仅命令式） | 说明 |
|------------------|------------------------|------|
| `Vec::Abs<T>` | `MicroAPI::Abs(...)` | 绝对值 |
| `Vec::Muls<T>` | `MicroAPI::Muls(...)` | 标量乘 |
| `Vec::Adds<T>` | `MicroAPI::Adds(...)` | 标量加 |
| `Vec::Exp<T>` | `MicroAPI::Exp(...)` | 指数 |
| `Vec::Reciprocal<T>` | `MicroAPI::Reciprocal(...)` | 倒数 |
| `Vec::Cast<T,U,mode>` | `MicroAPI::Cast(...)` | 类型转换 |
| `Vec::CopyIn<T>` | `DataCopy(...)` | 数据加载 |
| `Vec::CopyOut<T>` | `DataCopy(...)` | 数据存储 |
| `Vec::Compare<T>` | `Compare(...)` | 比较 |
| `Vec::Select<T>` | `Select(...)` | 条件选择 |

### 31.4 规则

**禁止**：在 `_dag.h` 文件中使用 `MicroAPI::` 前缀。
**必须**：使用 `Vec::` 前缀引用所有 DAG 操作。每个 `Vec::` 操作使用前必须在 `api_whitelist.md` §4.8 白名单中确认存在。

<!-- /§31 -->

---

<!-- @keywords: membase, regbase, LocalTensor, RegTensor, 范式混淆 -->
## 33. membase / regbase 范式混淆（系统性隐患）

> **ascend950 视角**：以下是 membase（ascend910b）的 API，**禁止在 regbase 代码中使用**。

### 33.1 现象

AI agent 从 CANN 官方文档查到某个 API 的约束或签名，但直接套用到了**错误的编程范式**。典型症状：
- 引用 `Cast(LocalTensor<T>& dst, LocalTensor<U>& src, RoundMode, count)` 的地址重叠约束，声称 regbase Cast 也不支持原地操作
- 在 regbase 代码中使用 `count` 参数（应为 `MaskReg`）
- 将 `PIPE_MTE1`/`PIPE_M`（AIC 侧专用）用于纯 AIV 算子

### 33.2 根因

**CANN 官方文档（`ascendc_dev_guide/`）100% 覆盖 membase，0% 覆盖 regbase**：
- `04_API参考/04_基础API.md`：1435 次 `LocalTensor`，0 次 `RegTensor`
- `04_API参考/05_高阶API.md`：1354 次 `LocalTensor`，0 次 `RegTensor`
- 所有 9 个 `04_API参考/` 子文件：0 次 `MicroAPI`，0 次 `RegTensor`

regbase 接口的唯一可靠来源是 `api_reference_regbase.md`（从 ops-*/arch35/ 实际代码归纳）。

### 33.3 禁止在 regbase 代码中使用的 membase API

| API | membase 签名（禁止使用） | regbase 正确替代 |
|-----|------------------------|-----------------|
| **Cast** | `Cast(dst, src, RoundMode, count)` — LocalTensor + count 整数 | `Cast<DstT,SrcT,CastTrait>(dst, src, mask)` — RegTensor + CastTrait constexpr + MaskReg |
| **DataCopy** | `DataCopy(localDst, localSrc, count)` — LocalTensor 间或 GM↔UB | `MicroAPI::DataCopy<T>(reg, ubAddr)` / `DataCopy<T,LoadDist>(reg, ubAddr)` — Reg↔UB |
| **元素控制** | `uint32_t count`（直接元素计数） | `MaskReg`（硬件掩码寄存器，via `UpdateMask<T>(count)`） |
| **ReduceMax/Sum** | `ReduceMax(dst, src, workBuf, count)` — 4 参数 LocalTensor 版 | `ReduceSum(regDst, regSrc, mask)` — 3 参数 RegTensor 版 |
| **TPipe/TQue/TBuf** | membase 中 TQue 的 EnQue/DeQue 驱动自动同步 | regbase 中 TPipe/TQue/TBuf **可以使用**（用于 UB 内存分配和 DataCopy 管理），但 VEC 计算通过 `__VEC_SCOPE__` + `RegTensor` 执行，不依赖 TQue 的同步语义 |

### 33.4 防混淆规则

1. **查 API 约束时，先确认范式**：ascend950 目标代码**不要**引用 CANN 官方 `04_API参考/` 的约束——那是 membase 的
2. **regbase 可信来源优先级**：`api_reference_regbase.md` > `ops-*/arch35/` 实际代码 > CANN 官方文档（仅在 regbase 文件未覆盖时参考）
3. **同名不同义**：Cast、DataCopy、PipeBarrier 在两种范式下签名和行为**完全不同**，不可混用
4. **sync API 按标签选用**：`api_reference_sync.md` 中每节标注了 [MR]/[M*]/[R*]，按标签判断适用性

<!-- /§33 -->

---

<!-- @keywords: UpdateMask, sreg, 外层循环, 多行, 尾块, tailReminder, mask重置, uint32下溢 -->
## 34. UpdateMask 计数器在外层循环中未重置（致命陷阱）

### 34.1 现象

多行处理时，第一行结果正确，第二行起输出数据全错或越界写入。

### 34.2 根因

`UpdateMask<T>(sreg)` 会**原地修改** sreg（自动 `sreg -= VL`）。如果 sreg（或 tailReminder 等计数变量）在外层循环（如行循环）**外部**初始化，第二次迭代起值已被污染。对 `uint32_t` 变量，减为负值会下溢为极大值（如 4294967276），导致 mask 变为满掩码，越界处理数据。

### 34.3 错误写法

```cpp
uint32_t tailRem = totalCount - (loopCount - 1) * VL_FP32;  // ← 循环外，只算一次
for (uint16_t row = 0; row < numRows; row++) {
    // 主循环中 sreg 有重置（uint32_t sreg = sregNum;）没问题
    uint32_t sreg = sregNum;
    for (...) { pregLoop = UpdateMask<float>(sreg); ... }
    // 尾块
    pregLoop = UpdateMask<float>(tailRem);  // ← 第二行起 tailRem 已被改坏
    ...
}
```

### 34.4 正确写法

```cpp
const uint32_t tailRemConst = totalCount - (loopCount - 1) * VL_FP32;
for (uint16_t row = 0; row < numRows; row++) {
    uint32_t sreg = sregNum;  // ✓ 每行重置
    for (...) { pregLoop = UpdateMask<float>(sreg); ... }
    // 尾块 — 同样每行重置
    uint32_t tailRem = tailRemConst;  // ✓ 每行重置
    pregLoop = UpdateMask<float>(tailRem);
    ...
}
```

### 34.5 规则

1. **所有传给 `UpdateMask` 的计数变量，必须在每次外层迭代开始时重新赋值**
2. 典型漏洞位置：尾块处理的 `tailReminder` —— 主循环的 `sreg` 通常有重置（`uint32_t sreg = sregNum`），但尾块计数常被遗忘
3. 对比参考：`VFProcessDynamicMxFP8Quant` 在尾块内使用局部变量 `uint32_t tailRem = quantColNum - jT * VL_FP32` 每次重算，避免此问题

<!-- /§34 -->

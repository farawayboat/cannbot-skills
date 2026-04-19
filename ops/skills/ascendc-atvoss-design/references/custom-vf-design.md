# 自定义向量函数（Custom VF）设计指南

## 何时需要自定义 VF

```
算子计算公式能否用内置 Vec:: 操作的 Bind 链实现？
├─ YES → 直接用 Vec:: 操作
│
└─ NO → 为什么不能？
         ├─ 需要多项式近似（Log、Exp、Rsqrt）→ Tier 2 自定义 VF
         ├─ 需要特殊舍入（Round、Ceil、Trunc）→ Tier 2 自定义 VF
         ├─ 需要高精度除法 → Tier 1 自定义 VF
         ├─ 公式步骤过多（>10 步 Bind 链）→ Tier 2 自定义 VF
         ├─ 需要条件分支/位操作（MicroAPI 可表达）→ Tier 3 自定义 VF
         └─ 需要循环/标量分支/SIMT 指令（MicroAPI 无法表达）→ Tier 4 SIMT VF
```

---

## 复杂度分级

### Tier 1：简单替换（单操作 + 精度控制）

**特征**：只需要替换一个 Vec 操作为更精确的版本。

**典型场景**：
- 高精度除法（`DivSpecificMode{ZEROING, true}`）
- 高精度平方根（`Sqrt0ULP`）

**设计复杂度**：低。自定义 VF 内部只有 1-2 个 MicroAPI 调用。

### Tier 2：多步计算（代数组合）

**特征**：需要多个 MicroAPI 操作组合实现一个数学函数。

**典型场景**：
- FastGelu：`x / (Exp(-1.702 * x) + 1)`
- SwishGrad：`x * sigmoid(scale*x) * (1 + scale*x*(1-sigmoid(scale*x)))`
- Round：截断 + 条件修正

**设计复杂度**：中。需要规划寄存器使用、循环结构、mask 管理。

**设计要点**：
- 规划中间变量数量（受寄存器限制）
- 确定是否需要标量参数（如 SwishGrad 的 scale）
- 确定是否需要类型提升（VF 内部通常用 float 计算）

### Tier 3：复杂控制流

**特征**：包含条件分支、位操作、多级 Select/Compare 链。

**典型场景**：
- Round 的负数小数位处理（级联 Compare → Select 链）
- Sign 函数（多分支条件判断）

**设计复杂度**：高。需要理解 MicroAPI 的 mask 机制和条件执行模型。

### Tier 4：SIMT 向量函数（__simt_vf__）

**特征**：MicroAPI 完全无法表达的逐元素逻辑，需要使用硬件 SIMT 线程并行模式。

**何时需要 SIMT VF**：
- 需要调用 SIMT 专用硬件指令（如 `Simt::Cos()`、`Simt::Sin()`）
- 计算包含数据依赖的循环（如 GCD 的辗转相除）
- 逐元素标量条件分支（如 `%` 取模后符号修正）
- 需要 union 位操作（如 double 的 subnormal 处理）

**典型算子**：

| 算子 | 原因 |
|------|------|
| Cos / Sin | `Simt::Cos()` / `Simt::Sin()` 硬件 SIMT 指令 |
| Gcd | while 循环迭代，MicroAPI 不支持数据依赖循环 |
| FloorMod / Mod | `%` 取模 + 符号条件分支 |
| FloorDiv | 整除 + 符号修正 |
| Mul (double) | double 类型 subnormal 的 union 位操作 |

**实现骨架**：

```cpp
#ifdef __CCE_AICORE__
template <typename T>
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) inline void MySimtCompute(
    __ubuf__ T* dst, __ubuf__ T* src, int count)
{
    // 每个线程处理一个元素，像写普通 C++ 标量代码一样
    for (int i = Simt::GetThreadIdx(); i < count; i += Simt::GetThreadNum()) {
        dst[i] = /* 标量计算 */;
    }
}
#endif

template <class T>
struct MySimtOp : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline MySimtOp(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count) {
#ifdef __CCE_AICORE__
        __ubuf__ T* srcAddr = (__ubuf__ T*)src.GetPhyAddr();
        __ubuf__ T* dstAddr = (__ubuf__ T*)dst.GetPhyAddr();
        Simt::VF_CALL<MySimtCompute<T>>(Simt::Dim3(1024), srcAddr, dstAddr, count);
#endif
    }
};
```

**与 MicroAPI VF 的核心区别**：

| | MicroAPI VF (Tier 1-3) | SIMT VF (Tier 4) |
|---|---|---|
| 编程模型 | **向量编程**：一条指令处理整个向量 | **标量编程**：每个线程处理一个元素 |
| 循环 | 按向量长度分批，手动 mask | 按元素遍历，像普通 C++ |
| 分支 | 通过 Compare→Select 模拟 | 直接用 if/else |
| 可用操作 | MicroAPI（Adds/Muls/Exp/Div...） | 普通 C++ 运算 + `Simt::` 硬件指令 |
| 数据 | RegTensor（向量寄存器） | 普通标量变量 |

**示例对比** — 实现 `y = cos(x)`：

```cpp
// Tier 2 MicroAPI 方式（需要多项式展开，非常复杂）
// 无法直接调用 cos()，需要手写泰勒级数或查表

// Tier 4 SIMT 方式（直接调用硬件指令）
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) inline void CosSimtCompute(
    __ubuf__ float* dst, __ubuf__ float* src, int count)
{
    for (int i = Simt::GetThreadIdx(); i < count; i += Simt::GetThreadNum()) {
        dst[i] = Simt::Cos(src[i]);  // 一行搞定
    }
}
```

**示例对比** — 实现 `y = gcd(a, b)`：

```cpp
// MicroAPI 方式：无法实现（需要 while 循环和数据依赖分支）

// SIMT 方式：像写普通 C++ 一样
__simt_vf__ __aicore__ LAUNCH_BOUND(512) inline void GcdCompute(
    __ubuf__ int32_t* dst, __ubuf__ int32_t* src1, __ubuf__ int32_t* src2, int count)
{
    for (int i = Simt::GetThreadIdx(); i < count; i += Simt::GetThreadNum()) {
        int a = src1[i] < 0 ? -src1[i] : src1[i];
        int b = src2[i] < 0 ? -src2[i] : src2[i];
        while (b != 0) {          // 数据依赖循环 — MicroAPI 做不到
            int temp = b;
            b = a % b;            // 标量取模 — MicroAPI 做不到
            a = temp;
        }
        dst[i] = a;
    }
}
```
```

**关键要素**：
- `__simt_vf__`：标记为 SIMT 向量函数
- `LAUNCH_BOUND(N)`：指定线程数（常用 512 或 1024）
- `Simt::GetThreadIdx()` / `Simt::GetThreadNum()`：获取当前线程索引和总线程数
- `Simt::VF_CALL<Func>(Dim3(N), args...)`：从自定义 VF 中发起 SIMT 调用
- 仅在 `#ifdef __CCE_AICORE__` 下编译

**设计复杂度**：非常高。仅在 MicroAPI 无法表达时使用。

**设计决策**：
```
公式能否用内置 Vec:: 操作？ → YES → 直接用
                              → NO → 能否用 MicroAPI？ → YES → Tier 1/2/3
                                                        → NO → Tier 4 SIMT VF
```

---

## 基类选择

按**输入 tensor 数量**选择继承的基类：

| 输入数量 | 基类 | 典型算子 |
|---------|------|---------|
| 1 | `ElemwiseUnaryOP<R, T>` | Exp, Log, Round, FastGelu |
| 2 | `ElemwiseBinaryOP<R, T1, T2>` | SwishGrad, LeakyReluGrad |
| 3 | `ElemwiseTernaryOP<R, T1, T2, T3>` | — |
| 4+ | `ElemwiseQuaternaryOP` ~ `Elemwise11OP` | — |

> 注意：基类选择与 tensor 输入数量相关，与标量参数数量无关。标量参数通过 SetVar 注入，不算输入。

---

## 设计决策流程

### 1. 公式分解

将算子数学公式分解为 MicroAPI 操作序列：

```
公式: y = x / (exp(-1.702 * x) + 1)

分解:
  step1: temp = x * (-1.702)     → Muls
  step2: temp = exp(temp)        → Exp
  step3: temp = temp + 1.0       → Adds
  step4: y = x / temp            → Div (高精度)
```

### 2. 确定精度策略

| 数据类型 | 策略 |
|---------|------|
| float | VF 内部直接计算 |
| half / bf16 | VF 外部 Cast 到 float → VF 用 float 计算 → Cast 回原类型 |

**推荐**：VF 内部始终用 float 计算，由 DAG 层面的 Cast 处理类型提升/还原。

### 3. 确定除法精度

如果公式包含除法，必须明确精度要求：

| 场景 | 选择 |
|------|------|
| 激活函数、归一化 | 高精度（`highPrecision = true`） |
| 一般计算 | 普通精度（`highPrecision = false`） |

### 4. 评估寄存器使用

MicroAPI 的 `RegTensor` 数量有限。设计时需要：
- 统计中间变量数量
- 复用寄存器（计算完后覆盖）
- 避免过多同时存活的中间变量

---

## 与 DAG 的集成

自定义 VF 在 DAG 中的位置与内置 Vec 操作完全相同：

```
CopyIn → [Cast(提升)] → MyCustomVF → [Cast(还原)] → CopyOut
```

**设计原则**：
- VF 只负责计算，不负责搬运和类型转换
- 搬运（CopyIn/CopyOut）和类型转换（Cast）由 DAG 层面处理
- VF 接收的是 UB 中的 LocalTensor，输出也是 LocalTensor

---

## 官方参考

查阅已有 atvoss 算子中的自定义 VF 实现：

```bash
# FastGelu - 高精度除法 + 多步计算
${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_nn/ascendc/fast_gelu/op_kernel/arch35/fast_gelu_dag.h

# Round - 条件分支 + 级联 Select
${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_math/ascendc/round/op_kernel/arch35/round_dag.h

# Log - 多项式近似
${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_math/ascendc/log/op_kernel/arch35/log_dag.h
```

> VF 的 API 详情请查阅 **ascendc-atvoss-devkit** → `custom-vf-api.md`

---

## 设计 checklist

- [ ] 分解公式为 MicroAPI 操作序列
- [ ] 确定 VF 复杂度分级（Tier 1/2/3）
- [ ] 确定输入 tensor 数量 → 选择基类
- [ ] 确定是否需要标量参数（Var + SetVar）
- [ ] 确定精度策略（VF 内部用 float，Cast 在 DAG 层面）
- [ ] 如有除法，确定高精度/普通精度
- [ ] 评估中间变量数量（寄存器限制）
- [ ] 查阅官方相似算子参考实现

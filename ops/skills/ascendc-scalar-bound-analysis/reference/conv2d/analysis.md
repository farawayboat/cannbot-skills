# conv2d Scalar Bound 优化分析

## 概述

本文档定义 `conv2d` 算子在"SCALAR BOUND"场景下的分析流程和优化策略。

conv2d 卷积算子在 kernel 执行过程中，SCALAR 流水线需要完成大量的指令参数拼接、地址计算和循环控制工作。当 SCALAR 成为瓶颈时，意味着标量计算的开销已经超过了数据搬运和 CUBE 计算的时间，优化重点应放在减少 kernel 运行时的标量计算量。

## 第 1 步：分析代码 → 识别 Scalar 瓶颈代码模式

扫描 conv2d 源码，识别以下关键代码模式：

| 分析项 | 关键代码模式 | 说明 |
|--------|-------------|------|
| 指令参数拼接 | 位移 `<<`、掩码 `& MASK_*`、按位或 `\|` 组合拼接 `xt_`、`xm_`、`xmtmp_` 等 | SCALAR 流水线开销的主要来源 |
| Load3D 参数构造 | `SetConfig0`、`SetConfig1`、`Load3DBitModeParam` | 每次 LoadAL0 调用前都需要重新拼接参数 |
| Fixpipe 参数构造 | `FixpipeParamsC310`、`SetFixpipeIntriParams` | CopyOut 阶段的参数构造 |
| 地址偏移计算 | `CalcFixpipeOffset`、各种 `*Iter * *L0 + *Iter * *L1` 组合 | 运行时的多级地址计算 |
| 循环控制 | `mL0Iter`、`kAL0Iter`、`nL0Iter`、`mAL1Iter` 等迭代变量 | 多层嵌套循环的控制开销 |

**重点关注**：指令参数拼接代码。典型示例如下（来自 `conv_instr_m_mode_impl.h` 的 `LoadAL0` 函数）：

```cpp
// xt_ 参数拼接：将 strideW、kernelW、kernelH、strideH、dilationW、dilationH、channelSize
// 通过位运算拼接成一个 64-bit 指令参数
xt_ = ((static_cast<uint64_t>(self_->ctx.convTiling->strideW) & MASK_6) << 0) |
      ((static_cast<uint64_t>(self_->ctx.kernelW) & MASK_8) << KERNELW_OFFSET) |
      ((static_cast<uint64_t>(self_->ctx.kernelH) & MASK_8) << KERNELH_OFFSET) |
      ((static_cast<uint64_t>(self_->ctx.convTiling->strideH) & MASK_6) << STRIDEH_OFFSET) |
      ((static_cast<uint64_t>(self_->ctx.kernelW) & NINTH_BIT_MASK) << KERNELW_HIGHEST_BIT_OFFSET) |
      ((static_cast<uint64_t>(self_->ctx.kernelH) & NINTH_BIT_MASK) << KERNELH_HIGHEST_BIT_OFFSET) |
      ((static_cast<uint64_t>(self_->ctx.convTiling->dilationW) & MASK_8) << DILATIONW_OFFSET) |
      ((static_cast<uint64_t>(self_->ctx.convTiling->dilationH) & MASK_8) << DILATIONH_OFFSET) |
      ((static_cast<uint64_t>(channelSize_) & MASK_16) << CIN_OFFSET);

// xmtmp_ 参数拼接：将 currentML0_ 和 posM 拼接
xmtmp_ = ((currentML0_ & MASK_16) << MSTEP_OFFSET) | ((posM & MASK_16) << POSM_OFFSET);
```

这些参数中，`strideW`、`kernelW`、`kernelH`、`strideH`、`dilationW`、`dilationH` 等字段来自 `convTiling`（TilingData），在整个 kernel 执行过程中**不会改变**。`channelSize_` 虽然依赖 `kAL1Iter`，但在同一个 kAL1 迭代内也是固定的。这意味着 `xt_` 的值在很多情况下可以在 Host 侧预计算。

**输出**：
1. 识别到的指令参数拼接代码位置和涉及的字段
2. 各字段的来源分析（TilingData 常量 vs 运行时变量）
3. 可预计算字段与必须运行时计算字段的分类

## 第 2 步：查看报告 → 匹配策略类型

从 `pipeline-bound-analysis` 报告中提取 SCALAR 流水线 busy 占比，按以下条件匹配策略：

| 策略类型 | 判定条件 | 优先级 |
|----------|----------|--------|
| **指令参数预计算** | SCALAR busy 占比为最高（即判定为 SCALAR BOUND），且源码中存在指令参数拼接代码，拼接所用字段在计算前已知 | 1 |
| **地址计算外移** | SCALAR busy 占比为最高，且源码中存在可在 Host 侧预计算的地址偏移 | 2 |
| 其它（待扩展） | SCALAR BOUND 但无明显可优化的标量计算模式 | — |

> **注意**：一个算子可能同时命中多个策略，此时应**全部列出**并标注各自的预期收益。

## 第 3 步：输出优化策略

### 策略 1：指令参数预计算（Host 侧拼接，TilingData 传入）

**判定条件**：源码中存在指令参数拼接代码，且拼接所用字段在 kernel 计算前已知（来自 TilingData 或可在 Host 侧确定）

**核心思路**：

找到"指令参数拼接代码"，如果拼接指令参数相关的逻辑都是在计算前已知的，那可以把这些参数拼接的结果放到 TilingData 中的一个字段中，减少 kernel 运行过程中的计算量。

**分析方法**：

对每个指令参数拼接表达式，逐字段判断其来源：

| 字段分类 | 特征 | 示例 |
|----------|------|------|
| **TilingData 常量** | 来自 `convTiling->xxx`，整个 kernel 执行期间不变 | `strideW`、`strideH`、`kernelW`、`kernelH`、`dilationW`、`dilationH` |
| **编译期常量** | 来自模板参数或 `constexpr` | `MASK_6`、`KERNELW_OFFSET` 等位偏移常量 |
| **准常量** | 依赖外层循环迭代变量，但在内层循环中不变 | `channelSize_`（依赖 `kAL1Iter`，但同一 kAL1 迭代内固定） |
| **运行时变量** | 每次调用都可能不同 | `posM`（依赖 `mL0Iter`）、`currentML0_`、`posK`（依赖 `kAL0Iter`） |

**优化措施**：

1. **完全预计算**：如果一个拼接表达式的所有字段都是 TilingData 常量或编译期常量，则整个表达式可以在 Host 侧预计算，结果作为一个新字段存入 TilingData。

   以 `xt_` 为例：

   ```
   xt_ 中的字段来源分析：
   - strideW       → convTiling->strideW      → TilingData 常量 ✅
   - kernelW       → self_->ctx.kernelW        → 来自 TilingData ✅
   - kernelH       → self_->ctx.kernelH        → 来自 TilingData ✅
   - strideH       → convTiling->strideH       → TilingData 常量 ✅
   - dilationW     → convTiling->dilationW     → TilingData 常量 ✅
   - dilationH     → convTiling->dilationH     → TilingData 常量 ✅
   - channelSize_  → 依赖 kAL1Iter            → 准常量 ⚠️
   ```

   当 `channelSize_` 在整个 kernel 中只有一个值（非 tail 场景），或者可以枚举少量值时，`xt_` 可以完全预计算。

   **具体做法**：
   - 在 TilingData 结构体中新增字段（如 `xtPrecomputed`），类型为 `uint64_t`
   - 在 Host 侧 Tiling 计算阶段，用相同的位运算逻辑拼接好 `xt_` 的值，写入 `xtPrecomputed`
   - Kernel 中直接读取 `self_->ctx.convTiling->xtPrecomputed`，替换原来的多行位运算拼接代码
   - 如果 `channelSize_` 有 normal/tail 两种取值，可以预计算两个值（`xtNormal` 和 `xtTail`），kernel 中根据迭代位置选择

2. **部分预计算**：如果拼接表达式中混合了常量字段和运行时变量字段，可以将常量部分预计算为一个"基础值"，kernel 中只需与运行时变量部分做一次按位或。

   以 `xmtmp_` 为例：

   ```
   xmtmp_ 中的字段来源分析：
   - currentML0_  → 运行时变量（依赖 mL0Iter）  ❌
   - posM         → 运行时变量（依赖 mL0Iter 和 mAL1Iter）  ❌
   ```

   `xmtmp_` 的两个字段都是运行时变量，无法预计算。但如果在特定场景下 `currentML0_` 是固定值，则可以部分预计算。

3. **循环不变量外提**：即使不能移到 Host 侧，也应确保不变量被提到循环外部。
   - 例如 `xt_` 只在 `isFirst == true` 时计算，已经做了一定程度的优化
   - 但如果 `channelSize_` 在内层循环中不变，`xt_` 的计算可以进一步提到外层循环的开头

**预期收益**：

- 每次 `LoadAL0` 调用减少 ~10 条标量位运算指令（`xt_` 拼接）
- 在多层嵌套循环中，累计减少的标量指令数 = 减少的指令数 × 循环次数
- SCALAR 流水线 busy 时间预期下降 **10%–30%**（取决于参数拼接在总标量计算中的占比）

### 策略 2：地址计算外移

**判定条件**：源码中存在可在 Host 侧预计算的地址偏移计算

**优化措施**：

1. 将固定的地址偏移计算（如 batch stride、channel stride 等）预计算到 TilingData 中
2. 减少 kernel 中的乘法和除法运算

**预期收益**：SCALAR busy 时间预期下降 **5%–15%**

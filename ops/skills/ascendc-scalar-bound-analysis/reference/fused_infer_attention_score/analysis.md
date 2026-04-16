# fused_infer_attention_score (FIA) Scalar Bound 优化分析

## 概述

本文档定义 `fused_infer_attention_score`（简称 FIA）算子在"SCALAR BOUND"场景下的分析流程和优化策略。

FIA 是典型的 Flash Attention 融合推理算子，kernel 执行过程中 SCALAR 流水线需要完成：
- softmax 掩码位运算拼接
- KV 缓存多级地址偏移计算（含 paged cache 索引）
- 工作空间偏移计算（含模运算）
- 多层嵌套热循环（batch/head/seq/kv-seq）中的条件分支
- 热路径标量除法/取模运算

**作用域限定**：本 Skill 仅分析 `op_kernel/` 目录下的 kernel 代码，不分析 `op_host/` 目录的 host 侧 tiling 代码。host 侧 tiling 只在 kernel 启动前执行一次，而 kernel 侧 scalar 指令在每次迭代中重复执行，是真正的运行时瓶颈。

## 第 1 步：分析代码 → 识别 Scalar 瓶颈代码模式

扫描 FIA `op_kernel/` 下源码，识别以下关键代码模式：

| 分析项 | 关键代码模式 | 典型位置 |
|--------|-------------|---------|
| softmax 掩码位运算 | `mask \|= one << i`、`(subMask << 48) + (subMask << 32) + ...` 多项叠加 | `attn_infra/epilogue/block/block_epilogue_online_softmax.hpp` 的 `SetVecMask` / `SetBlockReduceMask` |
| KV 偏移计算（非 paged） | `nIdx * maxKVStackLen * strideKV + nowNIdx * l1NDynamic * strideKV` | `attn_infra/gemm/block/block_mmad_qk.hpp:170-187`、`block_mmad_pv.hpp:139-150` |
| KV 偏移计算（paged cache） | `blockTableId * blockSize * strideKV + startOffset * strideKV` | `block_mmad_qk.hpp:176-181`、`block_mmad_pv.hpp:145-150` |
| 工作空间偏移（含模） | `coreIdx * WORKSPACE_BLOCK_SIZE_DB * (PRE_LAUNCH + 1U) + curStackTileMod * WORKSPACE_BLOCK_SIZE_DB` | `flash_attention_regular.h:634-636, 903-906` |
| 热循环模运算 | `stackSeqCount % (PRE_LAUNCH + 1U)`、`kvStart * maxKVStackLen % pagedBlockSize` | `flash_attention_regular.h:633`、`block_mmad_qk.hpp:186` |
| 热循环除法 | `nIdx * maxKVStackLen / blockSize`、`kvSeqlen / MAX_KV_STACK_LEN` | `block_mmad_qk.hpp:236`、`flash_attention_regular.h:557` |
| TilingData 嵌套字段访问 | `fATilingData->coreInfo.startBIdx[coreIdx]` | `flash_attention_regular.h:247-256` |
| 热循环条件分支 | `kvSIdx` 循环内多层嵌套 `if/else` | `flash_attention_regular.h:625-726, 896-902` |

**重点关注**：

1. **KV 偏移计算**：`getKVOffset` 系列函数在每次 L1 块加载前调用，其 stride 乘法（`maxKVStackLen * strideKV`、`blockSize * strideKV`）是 kernel 侧最频繁的标量乘法。这些乘数都是 TilingData 派生的循环不变量，**可预计算为成员变量**。

2. **softmax 掩码位运算**：`(subMask << 48) + (subMask << 32) + ... + (subMask << 8)` 这类表达式若 `subMask` 来源于 tiling 常量，可整体预计算为 `uint64_t` 常量。

3. **热循环条件分支**：`kvSIdx` 主循环中的嵌套 `if (kvSIdx < kvEnd)`、`if (kvSIdx + 1 > kvSLoopNumTotal - 1U)` 等判断，在循环次数较大时会引入显著的分支预测开销。

**输出**：
1. 识别到的 scalar 瓶颈代码位置、涉及的变量及上下文
2. 各变量的来源分析（TilingData 常量 / 循环不变量 / 运行时变量）
3. 可预计算 vs 必须运行时计算的分类

## 第 2 步：查看报告 → 匹配策略类型

从 `pipeline-bound-analysis` 报告中提取 SCALAR 流水线 busy 占比，按以下条件匹配策略：

| 策略类型 | 判定条件 | 优先级 |
|----------|---------|--------|
| **指令参数预计算** | SCALAR BOUND + softmax 掩码位运算存在 + 掩码源字段在计算前已知 | 1 |
| **KV 偏移预计算** | SCALAR BOUND + `getKVOffset` 中 stride 乘积仅依赖 TilingData/循环不变量 | 2 |
| **热循环条件分支外提** | SCALAR BOUND + 热循环内条件仅依赖外层变量或循环不变量 | 3 |
| **2 的幂除法/取模优化** | SCALAR BOUND + 除数/模数是 2 的幂（如 `PRE_LAUNCH + 1U` 若为 2/4/8） | 4 |
| **循环不变量外提** | SCALAR BOUND + 热循环内除法操作数在外层不变 | 5 |

> 一个算子可能同时命中多个策略，应**全部列出**并标注各自的预期收益。

## 第 3 步：输出优化策略

### 策略 1：指令参数预计算（softmax 掩码场景）

**判定条件**：kernel 中存在 softmax 掩码位运算拼接代码，掩码源字段在 kernel 计算前已知

**核心思路**：

将 `SetVecMask` 前的位运算掩码（如 `(subMask << 48) + ... + subMask + (subMask << 56) + ... + (subMask << 8)`）预计算为 `uint64_t` 常量，直接作为掩码使用。

**具体做法**：
1. 在 kernel 类中新增私有成员（如 `uint64_t scalarSoftmaxMask_;`）
2. 在 kernel 初始化阶段（`operator()` 开头）用相同的位运算逻辑算出 mask 值一次
3. softmax 执行阶段直接读取 `scalarSoftmaxMask_`，替换原位运算代码
4. 若 `subMask` 来自 TilingData 字段，可将整个掩码值通过 TilingData 传入

**预期收益**：每次 softmax 前减少约 8 条标量位运算指令；SCALAR 流水线 busy 时间预期下降 **5%-15%**

### 策略 2：KV 偏移预计算

**判定条件**：`getKVOffset` 中的 stride 乘积（如 `maxKVStackLen * strideKV`、`blockSize * strideKV`）仅依赖 TilingData 字段或循环不变量（如 `strideKV`、`maxKVStackLen`、`l1NDynamic`）

**核心思路**：

将循环不变的 stride 乘积预计算到成员变量，kernel 中 `getKVOffset` 直接使用预乘结果，减少每次 L1 块加载时的乘法指令。

**分析方法**：

以 `block_mmad_qk.hpp:170-173` 的 `getKVOffset` 为例：

```cpp
void getKVOffset(uint32_t &kOffset, uint32_t nIdx, uint32_t nowNIdx, uint32_t strideKV) {
    kOffset = nIdx * maxKVStackLen * strideKV + nowNIdx * l1NDynamic * strideKV;
}
```

各因子来源分析：
- `nIdx`, `nowNIdx` → 运行时迭代变量 ❌
- `strideKV` → TilingData 派生常量（kernel 启动后不变）✅
- `maxKVStackLen` → 编译期常量或模板参数 ✅
- `l1NDynamic` → 循环不变量（kernel 初始化时确定）✅

**优化措施**：

1. **完全预计算乘积**：
   - 新增成员 `maxKVStackStride_` 存 `maxKVStackLen * strideKV`
   - 新增成员 `l1NDynStride_` 存 `l1NDynamic * strideKV`
   - Kernel 中改为：
     ```cpp
     kOffset = nIdx * maxKVStackStride_ + nowNIdx * l1NDynStride_;
     ```
   - 每次调用从 2 次乘法减少到 2 次（但每次乘法的操作数变为直接常量，更便于指令调度）

2. **paged cache 场景**：
   - 新增 `pagedBlockStride_` 存 `blockSize * strideKV`
   - Kernel 中：`kOffset = blockTableId * pagedBlockStride_ + startOffset * strideKV;`

**预期收益**：每次 `getKVOffset` 减少 1-2 条乘法指令；在多层嵌套 GEMM 循环中累计下降 **5%-15%** SCALAR busy 时间。

### 策略 3：热循环条件分支外提

**判定条件**：热循环（如 `kvSIdx` 主循环）内存在仅依赖外层变量的条件分支

**核心思路**：

将循环不变的条件判断提到循环外，或将循环体拆分为两个特化版本，减少分支预测失败。

**具体做法**：

以 `flash_attention_regular.h:625-630` 的 `kvSIdx` 循环为例：

```cpp
for (uint32_t kvSIdx = kvStart; kvSIdx < kvEnd + preKVNum; kvSIdx++) {
    if (kvSIdx < kvEnd) { ... } else { ... }
}
```

可拆分为：
```cpp
for (uint32_t kvSIdx = kvStart; kvSIdx < kvEnd; kvSIdx++) {
    // 前半段特化版本（kvSIdx < kvEnd 分支）
}
for (uint32_t kvSIdx = kvEnd; kvSIdx < kvEnd + preKVNum; kvSIdx++) {
    // 后半段特化版本（kvSIdx >= kvEnd 分支）
}
```

**预期收益**：减少热循环分支指令，改善指令调度；SCALAR busy 时间预期下降 **3%-10%**

### 策略 4：2 的幂除法/取模优化

**判定条件**：模数或除数是 2 的幂（编译期可确定或 TilingData 约束为 2 的幂）

**核心思路**：

`x % (2^n)` 可替换为 `x & (2^n - 1)`，`x / (2^n)` 可替换为 `x >> n`。

**典型案例**：
- `stackSeqCount % (PRE_LAUNCH + 1U)`（flash_attention_regular.h:633）：若 `PRE_LAUNCH + 1U` 恒为 2/4/8，改写为 `stackSeqCount & POW2_MASK`
- `n1Idx % qNBlockNumPerGroupTmp`：若 `qNBlockNumPerGroupTmp` 由 TilingData 保证为 2 的幂，改写为按位与

**预期收益**：每次取模/除法从数十周期延迟降为 1-2 周期（视硬件而定）；SCALAR busy 时间预期下降 **3%-10%**

### 策略 5：循环不变量外提

**判定条件**：热循环内的除法/乘法操作数在当前外层迭代内不变

**核心思路**：

将只依赖外层循环变量的表达式提到外层循环开头计算，避免内层重复计算。

**典型案例**：
- `kvSeqlen / MAX_KV_STACK_LEN + 1`（flash_attention_regular.h:557）：若 `kvSeqlen` 在 batch 循环内不变，可提到 batch 循环开头
- `qHeads / kvHeads`（flash_attention_regular.h:242）：若两者都是 TilingData 常量，应在 kernel 初始化时计算一次

**预期收益**：累计减少除法指令次数；SCALAR busy 时间预期下降 **2%-8%**

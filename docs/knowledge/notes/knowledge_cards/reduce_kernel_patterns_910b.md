---
type: knowledge_card
platform: 910b-membase
verified: false
patterns: [reduction]
tags: [reduction, ReduceSum, ReduceMax, kernel, rsqrt, membase]
related_apis: [Adds, DataCopy, GetBlockIdx, LayerNorm, Muls, PipeBarrier, ReduceMax, ReduceSum, ReduceSumHalfInterval, RmsNorm, Sqrt]
note_id: kc_reduce_kernel_patterns_910b
aliases: [kc_reduce_kernel_patterns_910b]
---
# 归约类算子 Kernel 实现模式 — ascend910b (membase)

本文档聚焦 kernel 实现层面的模式、陷阱和最佳实践。
API 签名和 work buffer 规则见 `reduction_optimization.md`，tiling 策略见 `tiling_pattern_reduction.md`。

---

## 1. 归约后续计算：必须向量化

### 核心原则

ReduceSum / ReduceMax 的输出在 LocalTensor（向量寄存器）中，后续计算**必须使用向量 API**，禁止标量 C 函数。即使语义上是"一个标量"，硬件上仍是向量操作。

### 常见后续计算模式

| 场景 | 公式 | 向量化实现 |
|------|------|-----------|
| RmsNorm rstd | `1/sqrt(mean(x²)+ε)` | `Muls → Adds → Sqrt → Duplicate(1.0) + Div` |
| LayerNorm variance | `mean(x²) - mean(x)²` | `Muls → Mul → Sub` |
| Softmax 归一化 | `x / sum(exp(x))` | `Muls(x, 1/sum, count)` |
| 数值缩放 | `x * (1/max)` | `Div → Muls` |
| 损失函数 mean | `sum / N` | `Muls(result, 1.0f/N, mask)` |

### 示例：rsqrt 计算（标准做法）

适用于 RmsNorm、GroupNorm 等需要 `1/sqrt(variance)` 的场景：

```cpp
// ReduceSum 输出在 reduceLocal 中
// scaleFactor = 1.0f / elementCount, stabilizer = epsilon 或 0

// Step 1: scaled = sum * scaleFactor（向量 Muls）
Muls(varLocal, reduceLocal, scaleFactor, mask);

// Step 2: stabilized = scaled + stabilizer（向量 Adds）
Adds(varLocal, varLocal, stabilizer, mask);

// Step 3: root = sqrt(stabilized)（向量 Sqrt）
Sqrt(rootLocal, varLocal, mask);

// Step 4: reciprocal = 1.0 / root（向量 Div）
Duplicate(oneLocal, 1.0f, mask);
Div(recipLocal, oneLocal, rootLocal, mask);
```

### 示例：高精度 rsqrt（Newton-Raphson 迭代）

精度要求高时（如训练场景），在标准 Sqrt+Div 基础上增加牛顿迭代：

```cpp
// 初始估计
Div(r, one, var, mask);              // r = 1/var
Sqrt(y, r, mask);                    // y ≈ rsqrt(var)

// 牛顿迭代: y_new = y * (1.5 - 0.5 * var * y²)
Muls(t, var, -0.5f, mask);
Mul(t, t, y, mask);
Mula(t1, t, y, mask);               // t1 = 1.5 + (-0.5*var*y)*y
Mul(result, y, t1, mask);           // result = y * t1
```

参考：`bm_rms_norm` 的 `ComputeRstd`（第 330-392 行）。

### 反模式（禁止）

```cpp
// 错误 1: 标量 C 函数（禁止）
float val = reduceLocal.GetValue(0);
float result = 1.0f / sqrt(val * scale + eps);  // 禁止！

// 错误 2: sqrtf（编译报错且逻辑错误）
float result = sqrtf(variance);

// 错误 3: GetValue 取出标量再标量计算
// 即使能编译通过，也浪费了向量化机会，且可能引入精度问题
```

---

## 2. 二分折叠归约实现（ReduceSumHalfInterval）

### 适用场景

当 `numColAlign` 较大（>= 256）且需要高效向量化归约时，使用二分折叠（half-interval）模式替代四参数 `ReduceSum`。此模式无需额外 work buffer。

### 实现模式

参考 `add_rms_norm_dynamic_quant/op_kernel/reduce_common.h`：

```cpp
// 前提: 数据在 srcLocal[0..count-1]，count 已对齐到 8（fp32）
// 归约结果在 srcLocal[0..7] 中（inplace）

// Step 1: 处理非 2 的幂次尾部
uint32_t bodyCount = findPowerOfTwo(count);  // 最大的 2^k <= count
uint32_t tailCount = count - bodyCount;
if (tailCount > 0) {
    Add(srcLocal[0], srcLocal[0], srcLocal[bodyCount], tailCount);
}

// Step 2: 二分折叠循环
while (bodyCount > 64) {  // 64 = 一个 repeat 的 fp32 元素数
    bodyCount /= 2;
    Add(srcLocal[0], srcLocal[0], srcLocal[bodyCount], bodyCount);
}

// Step 3: WholeReduceSum 收尾（处理最后 <= 64 个元素）
WholeReduceSum(srcLocal[0], srcLocal[0], MASK, 1, 1, 1, 8);
// 结果在 srcLocal[0]
```

### 小尺寸 fallback（致命陷阱 — pitfalls_api.md §4.4）

当 `count < 256`（fp32 下 4 × 64）时，二分折叠循环**迭代次数为 0**，不执行任何计算，结果是 UB 残值。

**必须**在二分折叠前加分支：

```cpp
if (count < 256) {
    // 直接用四参数 ReduceSum（需要 work buffer）
    ReduceSum(dstLocal, srcLocal, workBuf, count);
} else {
    // 二分折叠路径
    ...
}
```

**注意**：work buffer 不能与 srcLocal 相同（会覆盖源数据）。选择一个不再需要的 buffer 作为 work buffer。

---

## 3. 归约结果广播乘法

归约后通常需要将标量结果广播到整行做 elementwise 乘法（如 x * rstd、x * (1/sum)）。

### 正确模式：Duplicate + Mul

```cpp
// 归约结果在 resultLocal[0]（单个 float）
// 需要广播乘到 dataLocal[0..count-1]

// Step 1: 提取标量值
float scalarVal = resultLocal.GetValue(0);

// Step 2: 广播填充到临时 buffer
Duplicate(broadcastLocal, scalarVal, count);
PipeBarrier<PIPE_V>();

// Step 3: 向量乘法
Mul(dataLocal, dataLocal, broadcastLocal, count);
```

### 可接受模式：Muls（标量广播乘）

```cpp
// Muls 直接用标量值做广播乘，无需 Duplicate
float scalarVal = resultLocal.GetValue(0);
Muls(dataLocal, dataLocal, scalarVal, count);
```

Muls 需要 V_S + S_V 同步（GetValue 是 vector→scalar 传输），有少量开销但代码更简洁。
对性能敏感的场景优先用 Duplicate + Mul。

---

## 4. 多核归约输出的 DMA 对齐问题

### 问题描述

归约类算子通常将每行的归约结果（如 rstd、max、sum）写回 GM。多核并行时，每核只写少量元素（可能 < 8 个 float），但 **DataCopy 最小传输粒度为 32 字节**（8 个 fp32），会覆盖相邻核的 GM 数据。

### 典型症状

- 部分核的输出完全正确，部分核的输出偏差极大（如 10000+）
- 错误的核是连续的（如 row 18-25），且数量恰好是 8 的倍数
- 单核（batch=1）时完全正确，多核时出错

### 解决方案：Tiling 保证 blockFactor >= 8

在 tiling 中保证每核分配的行数 `blockFactor >= 8`（fp32 32B 对齐），这样每核的归约输出 DataCopy 至少 32 字节，不会越界覆盖。

```cpp
// tiling.cpp 中：
static constexpr uint64_t MIN_BLOCK_FACTOR = 8; // fp32 32B = 8 elements
uint64_t blockFactor = CeilDiv(numRow, coreNum);
if (blockFactor < MIN_BLOCK_FACTOR && numRow >= MIN_BLOCK_FACTOR) {
    blockFactor = MIN_BLOCK_FACTOR;  // 减少核数，增大每核行数
} else if (numRow < MIN_BLOCK_FACTOR) {
    blockFactor = numRow;  // 单核处理全部
}
uint64_t useCoreNum = CeilDiv(numRow, blockFactor);
```

同时 kernel 侧需处理空闲核：

```cpp
// kernel Init() 中：
blockIdx_ = GetBlockIdx();
if (blockIdx_ >= useCoreNum) {
    rowWork = 0;
    return;  // 此核无工作
}
```

### 最后一核的尾部对齐

最后一核的 `lastBlockFactor` 可能 < 8。DataCopy 使用 `AlignUp(rowCount, 8)` 会多写几个 float，但这些 float 超出 rstd tensor 的有效范围，不会影响其他有用数据（前提是 GM 内存布局有足够的 padding）。

```cpp
// kernel CopyOutRstd() 中：
uint32_t alignedCount = AlignUp(rowCount, 8);
DataCopy(rstdGm[offset], rstdLocal, alignedCount);
```

---

## 5. Non-Full-Load 跨片归约累加

### 场景

当 hidden_size 超出 UB 容量（Non-Full-Load / Split-D），每行需要分多片归约，片间需要累加 sum。

### 正确模式：向量 Add 累加

```cpp
// sumBuf 初始化为 0（8 个 fp32）
Duplicate(sumBuf, 0.0f, ELEM_PER_BLK_FP32);

for (uint32_t slice = 0; slice < colLoopNum; ++slice) {
    // ... CopyIn + Mul(x²) + ReduceSum ...
    // 片段归约结果在 sliceResult[0..7]

    // 向量累加（8 个 float 一起加，只有 [0] 有意义）
    Add(sumBuf, sumBuf, sliceResult, ELEM_PER_BLK_FP32);
    PipeBarrier<PIPE_V>();
}
// 最终 sum 在 sumBuf[0]
```

### 避免的模式：标量 GetValue + SetValue 循环

```cpp
// 不推荐：每片都做 V_S + S_V 同步
float accum = 0.0f;
for (...) {
    ReduceSum(result, src, work, count);
    float segSum = result.GetValue(0);  // V_S 同步
    accum += segSum;
}
sumBuf.SetValue(0, accum);  // S_V 同步
```

标量累加功能正确，但每片两次 V↔S 同步有不必要的流水线停顿。向量 Add 累加只在最终取值时需要一次 GetValue。

---

## 6. 参考实现索引

| 算子 | 文件 | 关键函数/模式 | 要点 |
|------|------|-------------|------|
| bm_add_rms_norm | `arch35/bm_add_rms_norm_regbase.h` | `CalculateRstd` | 标准 rsqrt：Muls+Adds+Sqrt+Div |
| bm_rms_norm | `arch35/bm_rms_norm_regbase.h` | `ComputeRstd` | 高精度 Newton-Raphson rsqrt |
| add_layer_norm | `add_layer_norm_normal_special_reduce.h` | `PrecisionCompute` | 向量 Sqrt+Div |
| add_layer_norm | `arch35/add_layer_norm_regbase_common.h` | `CalRstdByHighPrecision` | 高精度 Newton-Raphson |
| add_rms_norm_dynamic_quant | `op_kernel/reduce_common.h` | `ReduceSumHalfInterval` | 二分折叠归约，无 work buffer |
| softmax_v2 | `op_kernel/softmax_v2_*.h` | `ReduceMax + ReduceSum` | 两阶段归约 + 跨片聚合 |

## Related

- [[kc_kernel_code_patterns_910b]] — shared: kernel, membase, Adds, DataCopy, ReduceMax
- [[kc_operator_classification_common]] — shared: DataCopy, LayerNorm, ReduceMax, ReduceSum, RmsNorm
- [[kc_performance_patterns_910b]] — shared: membase, reduction, Adds, DataCopy, Muls
- [[kc_reduction_optimization_910b]] — shared: ReduceMax, ReduceSum, membase, reduction, Adds
- [[oc_elewise_membase_template]] — shared: membase, Adds, DataCopy, GetBlockIdx, Muls
- [[pit_p025-reducemax-reducesum-需要-4-参数形式（含-workbuf）]] — shared: ReduceMax, ReduceSum
- [[api_Adds]] — related_apis references Adds
- [[api_DataCopy]] — related_apis references DataCopy
- [[api_GetBlockIdx]] — related_apis references GetBlockIdx
- [[api_LayerNorm]] — related_apis references LayerNorm

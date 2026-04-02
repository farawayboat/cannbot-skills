<!-- @file: performance_patterns.md
     @topic: performance, optimization, full-load, double-buffer, reduction
     @agents: master_agent, implementer
     @platform: ascend950 -->
# 性能优化模式 (ascend950)

本文档定义算子开发的性能优化策略和模式。所有归约类/normalization 类算子必须参考本文档。

---

<!-- @keywords: Full-Load, Non-Full-Load, UB容量, ubFactor, TilingKey, workspace, 单行驻留, 分段加载 -->
## 1. Full-Load vs Non-Full-Load 决策

### 1.1 决策流程

判定条件: 单行数据是否可以完全装入 UB（Unified Buffer）。

```
计算公式:
  所需 UB = numCol * elemByte              (input buffer)
           + numCol * sizeof(float)        (fp32 compute buffer)
           + numCol * sizeof(float)        (work/output buffer)
           + RESERVED_BYTES (1024~4096)

  UB 可用量参考 (hardware_spec.md):
    ascend950: 约 248KB UB (248 * 1024 = 253952 bytes)
    注意: 以 hardware_spec.md 为准，不要硬编码，应通过 PlatformAscendC 动态获取

  if 所需 UB <= ubSize:
    -> full_load: 整行驻留 UB, 所有 pass 在 UB 内完成, 无需 workspace
  else:
    -> non_full_load: 按 ubFactor 列分段, 需 workspace 存中间结果

  如果用户未指定数据规模, 设计时必须同时实现两条路径:
    - full_load 路径: TilingKey 201/202/203 (或其他未占用范围)
    - non_full_load 路径: TilingKey 101/102/103
    - tiling 阶段根据实际 shape 选择路径
```

### 1.2 Full-Load 优势

- 零 workspace: 中间数据 (exp, max, sum) 全在 UB, 无 GM 写回
- 单 pass 内完成多步计算: 无需多次扫描 GM
- 无 PipeBarrier 同步开销（或仅需最少同步）
- 通常性能可达 non-full-load 路径的 2-5 倍

### 1.3 Non-Full-Load 必须项

- 需要 workspace GM 存储中间结果 (如 exp 值)
- Pass 间 `PipeBarrier<PIPE_ALL>()` 同步
- workspace 大小上限检查 (256MB cap)
- ubFactor 计算: `ubFactor = ubSize / (numBuffers * sizeof(float))` 向下对齐到 32 字节

### 1.4 Tiling 中 Full-Load 判定示例 (host 侧代码)

```cpp
// In tiling code (host side)
static inline int64_t CeilDiv(int64_t a, int64_t b) {
    return (a + b - 1) / b;
}
static inline int64_t AlignUp(int64_t value, int64_t align) {
    return CeilDiv(value, align) * align;
}

int64_t numColAlign = AlignUp(numCol, 8);  // fp32: 32-byte = 8 elements
int64_t neededUB = numColAlign * elemByte       // input
                 + numColAlign * sizeof(float)  // fp32 compute
                 + numColAlign * sizeof(float)  // work buffer
                 + 4096;                        // reserved

if (neededUB <= ubSize) {
    // Full-load path: TilingKey 201/202/203
    tilingKey = 200 + dtypeKey;
    // No workspace needed
} else {
    // Non-full-load path: TilingKey 101/102/103
    tilingKey = 100 + dtypeKey;
    int64_t ubFactor = (ubSize - 4096) / (3 * sizeof(float));
    ubFactor = ubFactor / 8 * 8;  // align down to 8
    // Allocate workspace
    int64_t wsPerCore = blockFactor * numColAlign * sizeof(float);
    // ...
}
```

---

<!-- @keywords: ReduceMax, ReduceSum, workBuf, GetValue禁止, 标量归约禁止, 向量化, Binary-Add tree -->
## 2. 向量化归约（硬规则）

### 2.1 禁止标量归约

**硬规则**: 归约操作 (max, sum, min, mean) 必须使用硬件向量化 API。
禁止 for 循环 + `GetValue()` 标量逐元素处理。

违反此规则的代码必须在 code review 中被拒绝。

### 2.2 regbase 归约 API (ascend950)

ReduceMax / ReduceSum 需要 work buffer:

```cpp
// 分配 work buffer (与 src 同大小, count 个元素)
LocalTensor<float> workBuf = ubBuf.Get<float>(workBufOffset);

// 向量化求最大值 -- 结果在 maxLocal[0]
ReduceMax(maxLocal, srcLocal, workBuf, count);
float maxVal = maxLocal.GetValue(0);

// 向量化求和 -- 结果在 sumLocal[0]
ReduceSum(sumLocal, srcLocal, workBuf, count);
float sumVal = sumLocal.GetValue(0);
```

**注意:**
- `count` 必须 >= 8 且为 8 的倍数 (fp32, 因为 32 字节对齐 = 8 个 float)
- work buffer 大小 = `count * sizeof(float)` bytes
- `maxLocal`/`sumLocal` 可以和 `srcLocal` 不同空间
- work buffer 内容在调用后是 undefined
- 参考: `api_reference_regbase.md` 归约 API 章节

### 2.3 反模式（禁止）

```cpp
// WRONG -- 性能极差: O(N) 标量读取, 无法利用向量单元
float maxVal = -3.4028235e+38f;  // -FLT_MAX
for (int j = 0; j < count; j++) {
    float v = srcLocal.GetValue(j);  // 每次调用是一次标量读取
    if (v > maxVal) maxVal = v;
}
// 同样禁止用于 sum:
float sum = 0.0f;
for (int j = 0; j < count; j++) {
    sum += srcLocal.GetValue(j);
}
```

**为什么禁止:**
- `GetValue(j)` 是标量操作, 每次只读 1 个元素
- 向量单元闲置, 无法利用 SIMD 并行
- ReduceMax/ReduceSum 使用 Binary-Add tree 归约, 复杂度 O(log N) 硬件周期
- 性能差距: 标量 ~N cycles vs 向量 ~log(N) cycles

### 2.4 跨 Segment 归约聚合

non-full-load 模式下, 每段各自归约后需要标量聚合:

```cpp
float globalMax = -3.4028235e+38f;  // -FLT_MAX
for (uint32_t seg = 0; seg < numSegments; seg++) {
    uint32_t segOffset = seg * ubFactor;
    uint32_t segCount = min(ubFactor, numCol - segOffset);
    segCount = AlignUp(segCount, 8);  // must be 8-aligned

    // Load segment from GM to UB
    DataCopy(srcLocal, gmX[rowOffset + segOffset], segCount);
    PipeBarrier<PIPE_ALL>();

    // Vectorized reduce within segment -- O(log segCount)
    ReduceMax(maxLocal, srcLocal, workBuf, segCount);
    float segMax = maxLocal.GetValue(0);

    // Scalar aggregation across segments
    // (这里用标量是正确的, 因为只有 numSegments 个值, 通常 < 100)
    if (segMax > globalMax) globalMax = segMax;
}
```

---

<!-- @keywords: Double-Buffer, Ping-Pong, 双缓冲, DataCopy, PipeBarrier, UB预算, 搬运掩盖 -->
## 3. Double-Buffer 实现模式

### 3.1 适用条件

- 数据搬运量 >= 计算量 (搬运受限算子)
- 多行处理, 每行处理时间足够掩盖下一行搬运延迟
- UB 空间足够容纳两组 buffer

**不适用:**
- 计算受限算子 (如 MatMul): 搬运延迟已被计算掩盖
- UB 空间不足以放两组 buffer
- 单行 full-load 场景 (行间处理已足够快)

### 3.2 Ping-Pong 模板

```cpp
// UB 分为 ping/pong 两组
constexpr int PING = 0, PONG = 1;
LocalTensor<T> xBuf[2];  // 输入 double buffer
LocalTensor<T> yBuf[2];  // 输出 double buffer

// 预加载第一行到 ping buffer
DataCopy(xBuf[PING], gmX[0], count);
PipeBarrier<PIPE_MTE2>();

for (int row = 0; row < numRow; row++) {
    int cur = row % 2;
    int nxt = 1 - cur;

    // 异步加载下一行到 nxt buffer (与当前行计算重叠)
    if (row + 1 < numRow) {
        DataCopy(xBuf[nxt], gmX[row + 1], count);
    }

    // 计算当前行 (在 cur buffer 上操作)
    PipeBarrier<PIPE_V>();
    Compute(xBuf[cur], yBuf[cur]);

    // 写回当前行结果
    PipeBarrier<PIPE_V>();
    DataCopy(gmY[row], yBuf[cur], count);

    // 等搬运完成再进下一轮
    PipeBarrier<PIPE_MTE2>();
}
```

### 3.3 UB 预算计算

Double-buffer 需要 2x 空间:

```
singleBufSize = ubFactor * elemByte
doubleBufTotal = singleBufSize * 2 * numBuffers
需满足: doubleBufTotal + RESERVED <= ubSize

示例 (fp32 softmax, ascend950):
  singleBufSize = 8192 * 4 = 32768 bytes
  numBuffers = 3 (input + compute + work)
  doubleBufTotal = 32768 * 2 * 3 = 196608 bytes
  ubSize = 248KB (ascend950) = 253952, 有余量约 57KB
```

---

<!-- @keywords: MTE2, MTE3, Cache Line, 128B, 256B, 512B, 16KB, blockCount, DataCopyPad, GM对齐, 搬运效率 -->
## 3a. MTE 数据搬运效率

### 3a.1 Cache Line 与搬运粒度

MTE2（GM→UB）和 MTE3（UB→GM）通过 Cache Line 粒度访问 GM。
硬件按 Cache Line 对齐的块读取/写入，即使只需要其中几个字节也会搬运整条 Cache Line。

| 搬运引擎 | Cache Line 大小 | 说明 |
|---------|---------------|------|
| MTE2 (GM→UB) | 128B / 256B / 512B | 取决于数据量和地址对齐 |
| MTE3 (UB→GM) | 128B / 256B / 512B | 同上 |

**性能影响**：
- **搬运量 >= 16KB 时效率最优**（硬件流水满载）
- 小块多次搬运（如逐元素或几十字节一次）效率远低于大块一次搬运
- GM 地址未对齐到 Cache Line 边界时，硬件需要额外的 read-modify-write 周期

### 3a.2 实践原则

1. **尽量大块搬运**：将多行/多 tile 的数据合并为一次 DataCopy，
   而不是在循环中逐行逐 tile 小块搬运。
   `DataCopyExtParams.blockCount` > 1 可实现多行一次搬运。

2. **GM 地址对齐**：确保 GM 端的起始地址尽量对齐到 512B（理想）或至少 32B。
   tiling 阶段计算偏移时，优先选择对齐的切分点。

3. **避免碎片化搬运**：如果输出是多段拼接（如量化值 + scale + padding），
   尽量在 UB 内完成拼接后一次搬出，而不是分段多次搬出。

4. **blockLen 对齐到 32B**：DataCopy/DataCopyPad 的 blockLen（字节）
   对齐到 32B 时 DMA 效率最高。非对齐 blockLen 硬件可处理但有额外开销。

```cpp
// 不推荐：循环中逐行小块搬运
for (int row = 0; row < nRows; row++) {
    DataCopy(ubLocal[row * stride], gmSrc[row * gmStride], colLen);
}

// 推荐：利用 blockCount 一次搬多行
DataCopyExtParams params;
params.blockCount = nRows;
params.blockLen = colLen * sizeof(T);
params.srcStride = (gmStride - colLen) * sizeof(T);
params.dstStride = (stride - colLen) * sizeof(T);
DataCopyPad(ubLocal, gmSrc, params, padParams);
```

---

<!-- @keywords: workspace, recompute, 256MB上限, GetWorkspaceSizes, wsBytesPerCore, 重计算, workspace分配 -->
## 4. Workspace vs Recompute 决策

### 4.1 决策矩阵

| 条件 | 选择 | 理由 |
|------|------|------|
| 中间数据量 <= workspace cap (256MB) 且 GM 带宽充足 | Workspace | 避免重复计算, 总体更快 |
| 中间数据量 > workspace cap 或 GM 带宽受限 | Recompute | 重读原始数据重算, 节省 workspace |
| Full-load 路径 (中间数据全在 UB) | 都不需要 | UB 内直接访问 |

### 4.2 Workspace 分配模式 (Host Tiling 侧)

```cpp
// 计算 workspace 大小
uint64_t wsBytesPerCore = blockFactor * numColAlign * sizeof(float);
uint64_t totalWs = coreNum * wsBytesPerCore;

// 上限保护 (256 MB)
constexpr uint64_t WS_CAP = 268435456ULL;  // 256 * 1024 * 1024
if (totalWs > WS_CAP) {
    // 方案 A: 缩减 blockFactor
    blockFactor = WS_CAP / (coreNum * numColAlign * sizeof(float));
    totalWs = coreNum * blockFactor * numColAlign * sizeof(float);
    // 方案 B: 切换到 recompute 策略
}

size_t* ws = context->GetWorkspaceSizes(1);
ws[0] = totalWs;
```

### 4.3 Recompute 模式

```cpp
// Non-full-load 3-pass, recompute strategy:
// Pass 2 不存中间 exp 到 workspace, Pass 3 重新计算

// Pass 3 (recompute):
for (uint32_t seg = 0; seg < numSegments; seg++) {
    uint32_t segOffset = seg * ubFactor;
    uint32_t segCount = min(ubFactor, numCol - segOffset);
    segCount = AlignUp(segCount, 8);

    // 重新从 GM 读取原始 x
    DataCopy(xLocal, gmX[rowOffset + segOffset], segCount);
    PipeBarrier<PIPE_ALL>();

    // 重新计算 exp(x - max)
    Cast(fp32Local, xLocal, castParams);
    Adds(fp32Local, fp32Local, -globalMax, mask);
    Exp(expLocal, fp32Local, mask);

    // 直接归一化并输出
    Muls(expLocal, expLocal, recipSum, mask);
    Cast(yLocal, expLocal, castBackParams);
    DataCopy(gmY[rowOffset + segOffset], yLocal, segCount);
}
```

**优势**: 零 workspace, 适合超大中间数据场景
**劣势**: Pass 3 需要额外 GM 读取 + 重算 exp (计算量增加约 30-50%)

---

<!-- @keywords: 3-Pass, softmax, log_softmax, rms_norm, layer_norm, ReduceMax, ReduceSum, Exp, Cast, Full-Load, Non-Full-Load -->
## 5. 3-Pass 归约算子标准模板

### 5.1 适用算子

softmax, log_softmax, rms_norm, layer_norm (需行级全局归约的算子)

### 5.2 Full-Load 路径骨架

```cpp
// 适用: 单行数据完全装入 UB (numCol * 12 + RESERVED <= 248KB)
// 特点: 无 workspace, 无多段处理, 无 PipeBarrier 开销

template <typename T>
__aicore__ void ProcessRowFullLoad(uint32_t row) {
    uint64_t gmOffset = (uint64_t)row * numCol;

    // 一次性加载整行到 UB
    DataCopy(xLocal, gmX[gmOffset], numColAlign);
    PipeBarrier<PIPE_ALL>();

    // Cast to fp32 if needed
    if constexpr (!std::is_same_v<T, float>) {
        Cast(fp32Local, xLocal, RoundMode::CAST_NONE, numColAlign);
    }

    // Pass 1: ReduceMax (向量化, 非标量循环!)
    ReduceMax(maxLocal, fp32Local, workBuf, numColAlign);
    float rowMax = maxLocal.GetValue(0);

    // Pass 2: exp(x - max) + ReduceSum (原地计算, 无 GM roundtrip)
    Adds(fp32Local, fp32Local, -rowMax, numColAlign);
    Exp(fp32Local, fp32Local, numColAlign);
    ReduceSum(sumLocal, fp32Local, workBuf, numColAlign);
    float recipSum = 1.0f / sumLocal.GetValue(0);

    // Pass 3: normalize
    Muls(fp32Local, fp32Local, recipSum, numColAlign);

    // Cast back if needed + store
    if constexpr (!std::is_same_v<T, float>) {
        Cast(yLocal, fp32Local, RoundMode::CAST_RINT, numColAlign);
    }
    DataCopy(gmY[gmOffset], yLocal, numColAlign);
    PipeBarrier<PIPE_ALL>();
}
```

### 5.3 Non-Full-Load 路径骨架

```cpp
// 适用: 单行数据无法完全装入 UB
// 特点: 分段处理, workspace 存中间 exp 值, Pass 间 PipeBarrier 同步

template <typename T>
__aicore__ void ProcessRowNonFullLoad(uint32_t row) {
    uint64_t rowOffset = (uint64_t)row * numCol;

    // ====== Pass 1: Segment-wise ReduceMax ======
    float globalMax = -3.4028235e+38f;
    for (uint32_t seg = 0; seg < numSegments; seg++) {
        uint32_t segOff = seg * ubFactor;
        uint32_t segCount = AlignUp(min(ubFactor, numCol - segOff), 8);

        DataCopy(xLocal, gmX[rowOffset + segOff], segCount);
        PipeBarrier<PIPE_ALL>();
        Cast(fp32Local, xLocal, RoundMode::CAST_NONE, segCount);

        ReduceMax(maxLocal, fp32Local, workBuf, segCount);
        float segMax = maxLocal.GetValue(0);
        if (segMax > globalMax) globalMax = segMax;
    }

    // ====== Pass 2: exp(x - max) + ReduceSum, store exp to workspace ======
    float globalSum = 0.0f;
    for (uint32_t seg = 0; seg < numSegments; seg++) {
        uint32_t segOff = seg * ubFactor;
        uint32_t segCount = AlignUp(min(ubFactor, numCol - segOff), 8);

        DataCopy(xLocal, gmX[rowOffset + segOff], segCount);
        PipeBarrier<PIPE_ALL>();
        Cast(fp32Local, xLocal, RoundMode::CAST_NONE, segCount);

        Adds(fp32Local, fp32Local, -globalMax, segCount);
        Exp(fp32Local, fp32Local, segCount);

        // Store exp to workspace for Pass 3
        DataCopy(wsGM[rowOffset + segOff], fp32Local, segCount);

        ReduceSum(sumLocal, fp32Local, workBuf, segCount);
        globalSum += sumLocal.GetValue(0);
    }
    float recipSum = 1.0f / globalSum;
    PipeBarrier<PIPE_ALL>();  // <-- 必须! 同步 workspace 写回完成

    // ====== Pass 3: Load exp from workspace, normalize, write back ======
    for (uint32_t seg = 0; seg < numSegments; seg++) {
        uint32_t segOff = seg * ubFactor;
        uint32_t segCount = AlignUp(min(ubFactor, numCol - segOff), 8);

        DataCopy(fp32Local, wsGM[rowOffset + segOff], segCount);
        PipeBarrier<PIPE_ALL>();

        Muls(fp32Local, fp32Local, recipSum, segCount);

        Cast(yLocal, fp32Local, RoundMode::CAST_RINT, segCount);
        DataCopy(gmY[rowOffset + segOff], yLocal, segCount);
    }
}
```

### 5.4 关键差异总结

| 特性 | Full-Load | Non-Full-Load |
|------|----------|---------------|
| Workspace | 不需要 | 需要 (存 exp 中间值) |
| GM 访问次数 | 1 读 + 1 写 / 行 | 3N 读 + N 写 / 行 (N=段数) |
| PipeBarrier | 最少 | Pass 2->3 必须 PIPE_ALL |
| 性能 | 最优 | 取决于段数和 GM 带宽 |
| 实现复杂度 | 低 | 中-高 |
| TilingKey 范围 | 201-299 | 101-199 |

---

## 6. VEC_SCOPE 作用域放置规则

<!-- @keywords: VEC_SCOPE, loop, performance, VF_block -->

### 6.1 禁止在循环内部声明 __VEC_SCOPE__

每个 `__VEC_SCOPE__` 对应一个 VF block，跨 VF block 有指令/寄存器上下文保存恢复开销。

**反模式**：
```cpp
for (uint32_t i = 0; i < loopCount; i++) {
    __VEC_SCOPE__ {           // 每次循环启动一个新 VF block
        vec_op(src, dst, count);
    }
}
// loopCount=100 → 启动 100 个 VF block，实测慢 10x 以上
```

**正确写法**：
```cpp
__VEC_SCOPE__ {               // 循环外声明，整个循环在同一个 VF block 内
    for (uint32_t i = 0; i < loopCount; i++) {
        vec_op(src, dst, count);
    }
}
```

**检测方法**：
- @detection_type: grep
- @pattern: 统计文件中 `__VEC_SCOPE__` 出现次数，>2 次需人工确认是否在循环内
- @scope: op_kernel/**/*.h
- @severity: error
- @keywords: VEC_SCOPE, loop, performance

---

## 7. ReduceSum 数据级二分折叠（regbase）

<!-- @keywords: ReduceSum, binary_fold, colFlodFactor, performance, reduce -->

### 7.1 正确模式：数据级折叠（参考 rms_norm_regbase_perf.h）

核心思路：先把列维度折半（`colFlodNum = numColAlign / 2`），在向量级 Add 两半数据，再 ReduceSum。只需两级。

```cpp
// 第一级：数据级折叠 + ReduceSum
for (uint16_t j = 0; j < flodAddLoops; j++) {
    LoadTensorForDtypeTIn(xAddr, xReg1, pregFull, offset + j * VL);              // 前半
    Mul(squareReg1, xReg1, xReg1, pregFull);
    LoadTensorForDtypeTIn(xAddr + colFlodNum, xReg2, pregFull, offset + j * VL); // 后半
    Mul(squareReg2, xReg2, xReg2, pregLoop);
    Add(addReg, squareReg1, squareReg2, pregFull);   // 向量级折叠：前半 + 后半
    ReduceSum(sumReg, addReg, pregFull);              // 对折叠后的完整向量 reduce
    DataCopy<StoreDist::DIST_FIRST_ELEMENT_B32>(tmpAddr + j, sumReg, pregOne);
}

// 第二级：对 partial sums 做最终 ReduceSum（只需一次 LocalMemBar + 一次 ReduceSum）
LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>();
DataCopy(xReg1, tmpAddr);
ReduceSum(sumReg, xReg1, pregLast);
```

**参考实现**：`$CANN/opp/built-in/.../rms_norm/arch35/rms_norm_regbase_perf.h` → `CalculateSquareReduceSumRCommon`

### 7.2 反模式：powerSplit 多级 merge

```cpp
// 每个 chunk 独立 ReduceSum → 存 partial sum 到 workAddr
for (i...) {
    ReduceSum(vSum, mainA, pregLoop);
    DataCopy<StoreDist::DIST_FIRST_ELEMENT_B32>(workAddr + i, vSum, pregMerge);
}
// 多级 merge：从 workAddr 取一对，Add + ReduceSum，再存回
LocalMemBar<VEC_STORE, VEC_LOAD>();
for (mergeRepeats...) {
    LoadTwoCloseRegVF(mainA, mainB, workAddr, offset);
    Add(mainA, mainA, mainB, pregLoop);
    ReduceSum(vSum, mainA, pregLoop);
    DataCopy<StoreDist::DIST_FIRST_ELEMENT_B32>(workAddr + i, vSum, pregMerge);
}
LocalMemBar<VEC_STORE, VEC_LOAD>();
// ... 可能还有更多 merge 级 ...
```

### 7.3 对比

| | 数据级折叠（正确） | powerSplit 多级 merge（低效） |
|---|---|---|
| 折叠层级 | 向量数据级（Add 两个 VL 寄存器） | 标量 partial sum 级 merge |
| ReduceSum 输入 | 完整向量（VL 个有效元素） | merge 阶段是稀疏标量 |
| LocalMemBar 次数 | 1 次 | 多次（每级一次） |
| 精度 | 同量级数据相加 | 累积标量可能漂移 |
| 代码复杂度 | 简洁 | 复杂（powerSplit + remainTile + masterTile） |

**性能参考实现**：
- `$CANN/opp/built-in/.../rms_norm/arch35/rms_norm_regbase_perf.h` → `CalculateSquareReduceSumRCommon`
- `$CANN/opp/built-in/.../add_rms_norm_dynamic_quant/arch35/add_rms_norm_dynamic_quant_regbase_perf.h` → `CalculateSquareReduceSumCommon`

Implementer 在实现归约操作时，应 Read 上述文件学习数据级二分折叠的完整写法。

**检测方法**：
- @detection_type: grep
- @pattern: 同一函数内 `ReduceSum` 出现 3 次以上，且中间有 `LocalMemBar`
- @scope: op_kernel/**/*.h
- @severity: warning
- @keywords: ReduceSum, binary_fold, colFlodFactor, performance

---

## 8. 多行批处理（ascend950 regbase）

<!-- @keywords: multi_row, batch, baseM, MTE_efficiency, performance, VF_block -->

### 8.1 原则

将 baseM 行数据一次搬入 UB，在一个 VF block 中用 `curAloops` 循环处理多行，减少 VF block 启动开销和 MTE 搬运次数。

### 8.2 反模式：逐行处理

```cpp
// 每行一次 MTE2 搬运 + 一个 VF block
pipe_->InitBuffer(inQueueX_, 1, baseNDtypeAlign * sizeof(T_X));  // 单行 buffer
for (uint64_t row = 0; row < mCore; row++) {
    CopyInX(row * numN, numN);   // 每行一次 MTE2
    __VEC_SCOPE__ { ... }         // 每行一个 VF block
    CopyOutY(row * numN, numN);   // 每行一次 MTE3
}
// VF block 启动开销 × mCore 次
```

### 8.3 正确写法：多行批处理

```cpp
// baseM 行一次搬运，一个 VF block 处理多行
pipe_->InitBuffer(inQueueX_, 1, baseM * baseNDtypeAlign * sizeof(T_X));  // 多行 buffer

for (uint64_t batch = 0; batch < mOuterCnt; batch++) {
    uint64_t realM = (batch == mOuterCnt - 1) ? tailM : baseM;

    // 一次 MTE2 搬 baseM 行
    DataCopyExtParams extParams{
        static_cast<uint16_t>(realM),                // blockCount = baseM 行
        static_cast<uint32_t>(baseN * sizeof(T_X)),  // blockLen
        0, 0, 0
    };
    DataCopyPad(xLocal, xGm[batchOffset], extParams);

    __VEC_SCOPE__ {
        for (uint16_t row = 0; row < (uint16_t)realM; row++) {
            // 同一 VF block 内处理多行
            // 每行从 xLocal 的 row * baseNDtypeAlign 偏移读取
        }
    }

    // 一次 MTE3 写 baseM 行
    DataCopyPad(yGm[batchOffset], yLocal, extParams);
}
```

### 8.4 性能影响

| | 逐行处理 | 多行批处理 (baseM=4) |
|---|---|---|
| VF block 启动次数 | N 次 | N/4 次 |
| MTE2 搬运次数 | N 次（每次 1 行） | N/4 次（每次 4 行） |
| MTE cache line 利用率 | 低（小块搬运） | 高（大块搬运 ≥16KB） |

**性能参考实现**：
- `$CANN/opp/built-in/.../add_rms_norm_dynamic_quant/arch35/add_rms_norm_dynamic_quant_regbase_perf.h`
- 关键函数：`CopyInXMutiMoveAlign`（多行搬运）、`Process`（batch 循环 + 多行 VF）

通用原则另见 `docs/knowledge/common/performance_patterns_shared.md` §2。

**检测方法**：
- @detection_type: structural
- @pattern: buffer 分配大小只有 `baseNDtypeAlign * sizeof(T)` 而非 `baseM * baseNDtypeAlign * sizeof(T)`，且主循环逐行调用 CopyIn
- @scope: op_kernel/**/*.h
- @severity: warning
- @keywords: multi_row, batch, baseM, MTE_efficiency, performance

---

## 9. Newton-Raphson rsqrt 迭代（仅 ascend950）

<!-- @keywords: rsqrt, Newton_Raphson, rstd, variance, performance, ascend950 -->

### 9.1 原则

对 variance 的 rsqrt（1/sqrt(x)）使用 Newton-Raphson 2 次迭代替代直接 Sqrt+Div，获得更好的精度收敛和特殊值处理。

### 9.2 反模式：Sqrt + Div

```cpp
// 精度较低，且 Div 指令延迟高
Sqrt(vSum, vSum, pregMerge);
Duplicate(vDupReg, 1.0f, pregMerge);
Div(vSum, vDupReg, vSum, pregMerge);
```

### 9.3 正确写法：Newton-Raphson 迭代

```cpp
// 初始估计
Div(r, one, var, pregLoop);
Sqrt(y, r, pregLoop);

// 第 1 次迭代：y1 = y0 * (1.5 - 0.5 * x * y0^2)
Muls(t, var, -0.5f, pregLoop);
Mul(t, t, y, pregLoop);
Mula(t1, t, y, pregLoop);          // t1 = 1.5 + (-0.5 * x * y) * y
Mul(rstd, y, t1, pregLoop);

// 第 2 次迭代（精度修正）
Muls(t3, var, -1.0f, pregLoop);
Mula(s, t3, r, pregLoop);          // s = 1 + (-1) * x * r
Muls(t4, rstd, -1.0f, pregLoop);
Mula(r, t4, rstd, pregLoop);       // r = r + (-1) * y * y
Mula(s, var, r, pregLoop);         // s = s + x * t
Mul(s, s, rstd, pregLoop);         // e * y
Mula(rstd, s, 0.5f, pregLoop);     // y + y * e * 0.5

// 特殊值处理（必须）
CompareScalar(cmpRegZero, var, POS_INF, pregLoop);
Select(rstd, scalarZero, rstd, cmpRegZero);   // var=inf → rstd=0
CompareScalar(cmpRegInf, var, 0.0f, pregLoop);
Select(rstd, scalarInf, rstd, cmpRegInf);     // var=0 → rstd=inf
```

### 9.4 适用条件

- 算子涉及 RmsNorm / LayerNorm 等需要计算 1/sqrt(variance + epsilon) 的场景
- 仅 ascend950 regbase（910b 使用不同的指令集，rsqrt 实现方式不同）

**性能参考实现**：
- `/mnt/workspace/backup/add_rms_norm_dynamic_quant/op_kernel/arch35/add_rms_norm_dynamic_quant_regbase_perf.h` → `CalculateRstd`

**检测方法**：
- @detection_type: grep
- @pattern: 同一函数内出现 `Sqrt` 紧跟 `Div`（或 `Reciprocal`），且上下文涉及 rstd/variance/epsilon
- @scope: op_kernel/**/*.h
- @severity: warning
- @keywords: rsqrt, Newton_Raphson, rstd, variance, performance, ascend950

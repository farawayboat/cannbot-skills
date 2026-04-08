---
type: knowledge_card
platform: 910b-membase
verified: false
patterns: [tiling, double_buffer]
tags: [performance, full_load, double_buffer, reduction, workspace, membase]
related_apis: [Adds, Cast, DataCopy, Exp, Muls, PipeBarrier, ReduceMax, ReduceSum]
note_id: kc_performance_patterns_910b
aliases: [kc_performance_patterns_910b]
---
# 性能优化模式 (ascend910b)

本文档定义算子开发的性能优化策略和模式。所有归约类/normalization 类算子必须参考本文档。

---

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
    ascend910b: 约 192KB UB (192 * 1024 = 196608 bytes)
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

## 2. 向量化归约（硬规则）

### 2.1 禁止标量归约

**硬规则**: 归约操作 (max, sum, min, mean) 必须使用硬件向量化 API。
禁止 for 循环 + `GetValue()` 标量逐元素处理。

违反此规则的代码必须在 code review 中被拒绝。

### 2.2 membase 归约 API (ascend910b)

membase 下 ReduceMax/ReduceSum 签名:

```cpp
// membase: 使用 pipe 和 repeatTimes 参数
ReduceMax(dstLocal, srcLocal, workLocal, count);
```

**注意:**
- `count` 必须 >= 8 且为 8 的倍数 (fp32, 因为 32 字节对齐 = 8 个 float)
- work buffer 大小 = `count * sizeof(float)` bytes
- work buffer 内容在调用后是 undefined
- 不要在 membase 代码中使用 regbase API 签名（参见 `common_pitfalls.md` S33）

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

示例 (fp32 softmax, ascend910b):
  singleBufSize = 8192 * 4 = 32768 bytes
  numBuffers = 3 (input + compute + work)
  doubleBufTotal = 32768 * 2 * 3 = 196608 bytes
  ubSize = 192KB (ascend910b) = 196608, 刚好装下但无 RESERVED 余量
  -> 余量不足时需要减小 ubFactor 或放弃 double-buffer
```

---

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

## 5. 3-Pass 归约算子标准模板

### 5.1 适用算子

softmax, log_softmax, rms_norm, layer_norm (需行级全局归约的算子)

### 5.2 Full-Load 路径骨架

```cpp
// 适用: 单行数据完全装入 UB (numCol * 12 + RESERVED <= 192KB)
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

## Related

- [[kc_kernel_code_patterns_910b]] — shared: membase, Adds, DataCopy, ReduceMax, ReduceSum
- [[kc_operator_classification_common]] — shared: DataCopy, Exp, ReduceMax, ReduceSum, tiling
- [[kc_performance_patterns_common]] — shared: double_buffer, performance, DataCopy, double_buffer, tiling
- [[kc_reduce_kernel_patterns_910b]] — shared: membase, reduction, Adds, DataCopy, Muls
- [[kc_reduction_optimization_910b]] — shared: membase, reduction, Adds, DataCopy, Exp
- [[oc_elewise_membase_template]] — shared: membase, Adds, Cast, DataCopy, Muls
- [[pit_p025-reducemax-reducesum-需要-4-参数形式（含-workbuf）]] — shared: ReduceMax, ReduceSum
- [[api_Adds]] — related_apis references Adds
- [[api_Cast]] — related_apis references Cast
- [[api_DataCopy]] — related_apis references DataCopy

<!-- @file: reduction_optimization.md
     @topic: reduction, ReduceMax, ReduceSum, Binary-Add, workspace
     @agents: master_agent, implementer
     @platform: ascend950 -->
# 归约操作优化指南 (ascend950)

本文档详解 Ascend C 归约 API 的正确用法、内部原理、以及常见错误。
归约操作是 softmax、layer_norm、rms_norm 等算子的核心组件。

---

<!-- @keywords: Binary-Add Tree, ReduceMax, ReduceSum, work buffer, 对齐要求, log2(N), fp32, fp16 -->
## 1. Binary-Add 归约原理

### 1.1 ReduceMax/ReduceSum 内部机制

ReduceMax 和 ReduceSum 使用 **Binary-Add Tree** 归约算法:
- 第 1 轮: 相邻元素两两比较/相加, N->N/2
- 第 2 轮: N/2->N/4
- ...
- 第 k 轮: 2->1, 结果在 dst[0]

硬件实现利用向量单元并行处理, 一条指令处理多对元素。
总共需要 log2(N) 轮, 每轮一条向量指令。

### 1.2 Work Buffer 大小规则

ReduceMax/ReduceSum 需要额外的 work buffer 来存储中间归约结果:

```
workBufSize = count * sizeof(T)
```

其中:
- `count` = 参与归约的元素数量
- `T` = 数据类型 (通常为 float)
- work buffer 必须与 src/dst 不重叠
- work buffer 内容在调用后是 undefined, 不可依赖

### 1.3 对齐要求

| 数据类型 | 元素大小 | 32 字节对齐 = ? 元素 | count 最小值 |
|---------|---------|-------------------|------------|
| float (fp32) | 4 bytes | 8 elements | 8 |
| half (fp16) | 2 bytes | 16 elements | 16 |
| bfloat16 | 2 bytes | 16 elements | 16 |

`count` 必须:
1. >= 最小值 (8 for fp32, 16 for fp16)
2. 是对齐元素数的整数倍

如果实际数据量不是对齐倍数, 需要 pad 到对齐边界:
```cpp
int64_t countAlign = (actualCount + 7) / 8 * 8;  // fp32: align to 8
// 确保 pad 区域初始化 (对 ReduceMax 用 -FLT_MAX, 对 ReduceSum 用 0)
```

---

<!-- @keywords: ReduceMax, ReduceSum, ReduceMin, WholeReduceMax, WholeReduceSum, workBuf, LocalTensor, count, 归约API -->
## 2. regbase API 签名 (ascend950, arch35)

regbase 归约 API 使用 work buffer, 需要显式传入 count:

```cpp
// ReduceMax -- 求最大值
// dst[0] = max(src[0], src[1], ..., src[count-1])
void ReduceMax(
    LocalTensor<float>& dst,      // 结果 tensor, dst[0] 存结果
    LocalTensor<float>& src,      // 源数据
    LocalTensor<float>& workBuf,  // work buffer, count 个元素
    uint32_t count                // 参与归约的元素数
);

// ReduceSum -- 求和
// dst[0] = src[0] + src[1] + ... + src[count-1]
void ReduceSum(
    LocalTensor<float>& dst,
    LocalTensor<float>& src,
    LocalTensor<float>& workBuf,
    uint32_t count
);

// ReduceMin -- 求最小值
void ReduceMin(
    LocalTensor<float>& dst,
    LocalTensor<float>& src,
    LocalTensor<float>& workBuf,
    uint32_t count
);
```

**使用示例:**
```cpp
// UB buffer 分配
LocalTensor<float> srcLocal = ubBuf.Get<float>(srcOffset);
LocalTensor<float> maxLocal = ubBuf.Get<float>(maxOffset);
LocalTensor<float> workBuf  = ubBuf.Get<float>(workOffset);

// 向量化求最大值
ReduceMax(maxLocal, srcLocal, workBuf, numColAlign);
float maxVal = maxLocal.GetValue(0);

// 向量化求和
ReduceSum(maxLocal, srcLocal, workBuf, numColAlign);  // 可复用 maxLocal
float sumVal = maxLocal.GetValue(0);
```

### 2.1 WholeReduceMax / WholeReduceSum

某些场景下可使用 WholeReduceMax/WholeReduceSum (全局归约):

```cpp
// WholeReduceMax -- 对整个 tensor 求最大值
// 注意: 不是所有平台都支持, 使用前检查 API 可用性
WholeReduceMax(dst, src, count);
```

**建议:** 优先使用 ReduceMax/ReduceSum + work buffer, 兼容性更好。

---

<!-- @keywords: 跨段归约, non-full-load, globalMax, globalSum, Duplicate, padding, 段间聚合 -->
## 3. 跨 Segment 归约聚合

### 3.1 场景说明

当数据无法全部装入 UB (non-full-load) 时, 需要分段 (segment) 处理。
每段在 UB 内做向量化归约, 然后标量聚合跨段结果。

### 3.2 跨段 ReduceMax 聚合

```cpp
// 对一行数据分段求全局最大值
float globalMax = -3.4028235e+38f;  // -FLT_MAX
uint32_t numSegments = CeilDiv(numCol, ubFactor);

for (uint32_t seg = 0; seg < numSegments; seg++) {
    uint32_t segOffset = seg * ubFactor;
    uint32_t actualCount = min(ubFactor, numCol - segOffset);
    uint32_t segCount = AlignUp(actualCount, 8);  // 对齐到 8

    // 如果 segCount > actualCount, pad 区域需要填充 -FLT_MAX
    if (segCount > actualCount) {
        // 用 Duplicate 填充 pad 区域
        float padVal = -3.4028235e+38f;
        Duplicate(srcLocal[actualCount], padVal, segCount - actualCount);
    }

    // 从 GM 加载数据到 UB
    DataCopy(srcLocal, gmX[rowOffset + segOffset], segCount);
    PipeBarrier<PIPE_ALL>();

    // 段内向量化归约
    ReduceMax(maxLocal, srcLocal, workBuf, segCount);
    float segMax = maxLocal.GetValue(0);

    // 段间标量聚合 (正确: numSegments 通常很小, < 100)
    if (segMax > globalMax) globalMax = segMax;
}
```

### 3.3 跨段 ReduceSum 聚合

```cpp
float globalSum = 0.0f;

for (uint32_t seg = 0; seg < numSegments; seg++) {
    uint32_t segOffset = seg * ubFactor;
    uint32_t actualCount = min(ubFactor, numCol - segOffset);
    uint32_t segCount = AlignUp(actualCount, 8);

    // 如果 segCount > actualCount, pad 区域需要填充 0.0f (对 sum 中性)
    if (segCount > actualCount) {
        Duplicate(srcLocal[actualCount], 0.0f, segCount - actualCount);
    }

    DataCopy(srcLocal, gmX[rowOffset + segOffset], segCount);
    PipeBarrier<PIPE_ALL>();

    // 注意: sum 前需要先做 exp(x - globalMax)
    Adds(fp32Local, srcLocal, -globalMax, segCount);
    Exp(fp32Local, fp32Local, segCount);

    ReduceSum(sumLocal, fp32Local, workBuf, segCount);
    float segSum = sumLocal.GetValue(0);
    globalSum += segSum;  // 标量累加
}

float recipSum = 1.0f / globalSum;
```

### 3.4 段间聚合正确性说明

段间用标量聚合（`if (segMax > globalMax)` 或 `globalSum += segSum`）是**正确**的:
- 段间只有 `numSegments` 个值 (通常 < 100)
- 向量化段间聚合需要先收集所有段结果, 复杂且收益极小
- 标量聚合的开销相对段内向量化归约可忽略不计

---

<!-- @keywords: 动态长度, pad, Duplicate, FLT_MAX, 对齐, countAlign, 未对齐count -->
## 4. 动态长度归约

### 4.1 问题场景

当实际数据长度不是向量长度 (VL) 整数倍时:

```
实际元素数: actualCount = 1000
对齐要求: fp32 需要 8 对齐
对齐后: countAlign = 1000 -> 1000 (已是 8 倍数? 1000/8=125, 是)
         如果 actualCount = 1003 -> countAlign = 1008
```

### 4.2 Pad 处理策略

对于 ReduceMax, pad 区域应填 `-FLT_MAX` (不影响最大值):
```cpp
if (countAlign > actualCount) {
    // 方法 1: Duplicate 标量填充
    Duplicate(srcLocal[actualCount], -3.4028235e+38f, countAlign - actualCount);

    // 方法 2: 清零后填充 (仅适用于 ReduceSum)
    // Duplicate(srcLocal[actualCount], 0.0f, countAlign - actualCount);
}
```

对于 ReduceSum, pad 区域应填 `0.0f` (不影响求和):
```cpp
if (countAlign > actualCount) {
    Duplicate(srcLocal[actualCount], 0.0f, countAlign - actualCount);
}
```

### 4.3 注意事项

- pad 操作必须在归约调用**之前**完成
- 如果 src 数据已经从 GM 加载, pad 区域内容是 undefined, 必须显式填充
- 不能跳过 pad 直接用未对齐的 count 调用 ReduceMax/ReduceSum -- 会导致未定义行为

---

<!-- @keywords: UB预算, work buffer, 复用, Full-Load, Non-Full-Load, ubFactor, 最小buffer, 248KB -->
## 5. Work Buffer 分配模式

### 5.1 UB 预算分配

典型 3-pass 归约算子的 UB 分配:

```cpp
// UB 总大小 (from hardware_spec.md, 以实际值为准)
// ascend950: ~248KB
// 注意: 实际代码中应通过 PlatformAscendC 动态获取, 不要硬编码
constexpr uint32_t UB_SIZE = 248 * 1024;  // ascend950, 253952 bytes

// Non-full-load: 按 ubFactor 分配
// 每段需要的 buffer:
//   srcLocal:   ubFactor * elemByte   (输入, 可能是 fp16/bf16)
//   fp32Local:  ubFactor * 4          (fp32 计算 buffer)
//   workBuf:    ubFactor * 4          (归约 work buffer)
//   maxLocal:   8 * 4 = 32            (归约结果, 最少 1 个 block)
//
// 总计: ubFactor * (elemByte + 8) + 32 + RESERVED

uint32_t RESERVED = 4096;
uint32_t elemByte = sizeof(T);  // 2 for fp16/bf16, 4 for fp32

// 计算 ubFactor
uint32_t bytesPerElem = elemByte + 4 + 4;  // input + fp32 + work
uint32_t ubFactor = (UB_SIZE - RESERVED - 32) / bytesPerElem;
ubFactor = ubFactor / 8 * 8;  // 向下对齐到 8 (fp32 对齐要求)
```

### 5.2 Work Buffer 复用

同一个 kernel 中多次归约调用可以**复用**同一个 work buffer:

```cpp
// 分配一次 work buffer
LocalTensor<float> workBuf = ubBuf.Get<float>(workOffset);

// 第一次归约: ReduceMax
ReduceMax(maxLocal, fp32Local, workBuf, count);
float maxVal = maxLocal.GetValue(0);

// 修改 fp32Local (exp(x - max))
Adds(fp32Local, fp32Local, -maxVal, count);
Exp(fp32Local, fp32Local, count);

// 第二次归约: ReduceSum (复用同一个 workBuf)
ReduceSum(sumLocal, fp32Local, workBuf, count);
float sumVal = sumLocal.GetValue(0);
```

Work buffer 在每次调用后内容是 undefined, 所以复用是安全的。

### 5.3 Full-Load 场景的 Buffer 分配

Full-load 场景下, 整行驻留 UB, 需要的 buffer 更大但更简单:

```cpp
// Full-load: 一次性分配整行大小的 buffer
uint32_t numColAlign = AlignUp(numCol, 8);

// Buffer 分配:
//   xLocal:     numColAlign * elemByte     (输入)
//   fp32Local:  numColAlign * 4            (fp32 compute)
//   workBuf:    numColAlign * 4            (work buffer)
//   yLocal:     numColAlign * elemByte     (输出, 如果需要 cast back)
//
// Full-load 判定:
//   totalNeeded = numColAlign * (elemByte + 4 + 4 + elemByte) + RESERVED
//   if totalNeeded <= UB_SIZE -> full-load 可行

uint32_t totalNeeded = numColAlign * (elemByte + 4 + 4) + RESERVED;
// 注意: 如果输出需要 cast back, 再加 numColAlign * elemByte
```

### 5.4 最小 Work Buffer 大小

即使数据量很小, work buffer 也必须满足最小大小:

```
最小 work buffer = max(count, 8) * sizeof(float)  // fp32
                 = max(count, 16) * sizeof(half)   // fp16

永远不要分配小于 32 bytes 的 work buffer (8 个 fp32)
```

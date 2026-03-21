# ReduceNansum 详细设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本 | 2026-03-18 | CANNBot |

---

## 目录

- [1. 设计概述](#1-设计概述)
- [2. Kernel 模板选择](#2-kernel-模板选择)
- [3. 数据流设计](#3-数据流设计)
- [4. API 映射方案](#4-api-映射方案)
- [5. Tiling 策略](#5-tiling-策略)
- [6. 内存管理策略](#6-内存管理策略)
- [7. TilingData 与 TilingKey 设计](#7-tilingdata-与-tilingkey-设计)
- [8. 代码组织结构](#8-代码组织结构)
- [9. 迭代规划](#9-迭代规划)
- [10. 风险与缓解](#10-风险与缓解)

---

## 1. 设计概述

### 1.1 算子定位

ReduceNansum 是一个 **Reduction 归约类**算子，核心计算流程为：

```
IsNan(x) → Select(x, 0) → ReduceSum
```

即先将输入张量中的 NaN 值替换为 0，再执行标准归约求和。

### 1.2 设计基础

- **目标平台**：Ascend910B (910B3)，`__NPU_ARCH__` = 2201（arch32）
- **CANN 版本**：9.0.0
- **UB 容量**：192 KB
- **AI Core 数量**：动态获取（`GetCoreNumAiv()`）
- **支持 dtype**：float16, float32, bfloat16
- **调用方式**：ACLNN 单算子调用

### 1.3 核心设计决策

| 决策项 | 方案 | 理由 |
|-------|------|------|
| Reduce 模板 | 基于 Reduction 类 AR/ARA 双模板 | 支持任意轴归约 |
| NaN 处理 | IsNan + Select 组合 | 语义清晰，API 可用 |
| 中间精度 | fp16/bf16 提升为 fp32 计算 | 避免累加溢出和精度损失 |
| 数据搬运 | 统一使用 DataCopyPad | 处理非对齐场景 |
| TilingKey 分支 | 至少 4 个 TilingKey（AR/ARA x 全载/分载） | 覆盖所有场景 |

---

## 2. Kernel 模板选择

### 2.1 3D 抽象

遵循 Reduction 类算子方法论，将任意维度输入和归约轴抽象为 3D 表示 `(A1, R, A0)`：

```
输入 Tensor: (d0, d1, ..., d_{axis}, ..., d_{n-1})

抽象为 3D: (A1, R, A0)
  - A1 = d0 × d1 × ... × d_{axis-1}     (归约轴前的维度乘积)
  - R  = d_{axis}                         (归约维度大小)
  - A0 = d_{axis+1} × ... × d_{n-1}      (归约轴后的维度乘积)
```

**多轴归约处理**：当 `dim` 包含多个轴时，在 Host 侧将多轴合并为等价的单轴归约。当 `dim=None` 时，等价于对所有轴归约，flatten 后执行 AR 模板（A1=1, R=totalElements, A0=1）。

### 2.2 模板分类

| A0 值 | 模板名称 | Shape 抽象 | 说明 | 典型场景 |
|------|---------|-----------|------|---------|
| A0=1 | **AR 模板** | (A1, R) | 每行 R 个元素连续，归约为标量 | axis=-1 或 dim=None |
| A0>1 | **ARA 模板** | (A1, R, A0) | 每列不连续（间隔 A0），归约为向量 | axis=0, 1, ..., n-2 |

### 2.3 载入模式

每个模板进一步分为全载和分载两种模式：

| 分支 | 条件 | 载入模式 | 切分方向 |
|-----|------|---------|---------|
| **AR-全载** | A0=1, R <= fullLoadThreshold | 全载 | - |
| **AR-ColSplit** | A0=1, R > fullLoadThreshold | 分载 | 沿 R（列）分 chunk |
| **ARA-全载** | A0>1, R <= R_max | 全载 | - |
| **ARA-RowSplit** | A0>1, R > R_max | 分载 | 沿 R（行）分 chunk |

### 2.4 分支决策流程

```
输入: shape, dtype, axis
        |
        v
3D 抽象: (A1, R, A0)
        |
        v
   A0 == 1 ?
    /       \
  YES        NO
   |          |
 AR 模板    ARA 模板
   |          |
 R <= fullLoadThreshold?    R <= R_max?
  /       \                 /       \
YES       NO              YES       NO
 |         |               |         |
AR-全载   AR-ColSplit    ARA-全载   ARA-RowSplit
```

---

## 3. 数据流设计

### 3.1 核心计算管线

ReduceNansum 的计算逻辑在 UB 上分为三步：

```
Step 1: NaN 检测       IsNan(xLocal) → maskLocal (bool/half tensor)
Step 2: NaN 替换为 0   Select(resultLocal, maskLocal, zeroLocal, xLocal)
                        即：result[i] = isnan(x[i]) ? 0 : x[i]
Step 3: 归约求和       ReduceSum(dstLocal, resultLocal, tmpLocal, ...)
```

**注意 Select 语义**：`Select(dst, sel, src0, src1)` 的含义是：当 `sel[i]` 为 true 时选择 `src0[i]`，否则选择 `src1[i]`。因此对于 ReduceNansum：
- `sel` = IsNan 结果（NaN 位置为 true）
- `src0` = 零向量（NaN 替换为 0）
- `src1` = 原始数据（非 NaN 保留原值）

### 3.2 AR 模板数据流（A0=1）

#### AR-全载（R <= threshold）

```
GM (A1, R)
    | DataCopyPad (逐行/批量搬入)
    v
UB xLocal (rows × rLengthAlign)
    | [可选] Cast(fp16/bf16 → fp32)
    v
UB xFp32 (rows × rLengthAlign)    -- 如果输入非 fp32
    | IsNan → maskLocal
    | Duplicate(0.0f) → zeroLocal
    | Select(cleanLocal, maskLocal, zeroLocal, xFp32)
    v
UB cleanLocal (rows × rLengthAlign)  -- NaN 已替换为 0
    | 逐行 ReduceSum<float>(dstLocal, cleanLocal[rowOffset], tmpLocal, rLength)
    v
UB dstLocal (1 个标量/行)
    | [可选] Cast(fp32 → fp16/bf16)
    | DataCopyPad (写回 GM)
    v
GM (A1,) -- 每行归约为一个标量
```

#### AR-ColSplit（R > threshold，分 chunk 处理）

```
对每一行:
  globalSum = 0.0f
  for chunkIdx in 0..numChunks-1:
      GM[row, chunkStart:chunkEnd]
          | DataCopyPad
          v
      UB xLocal (chunkSize)
          | [Cast] → xFp32
          | IsNan → maskLocal
          | Select(cleanLocal, maskLocal, zeroLocal, xFp32)
          | ReduceSum<float>(chunkResult, cleanLocal, tmpLocal, chunkSize)
          v
      globalSum += chunkResult

  result[row] = globalSum (可选 Cast 回原 dtype)
  DataCopyPad 写回 GM
```

### 3.3 ARA 模板数据流（A0>1）

#### ARA-全载（R <= R_max）

```
GM (A1, R, A0)
    | DataCopyPad (blockCount=R, blockLen=tileA0Len*sizeof(T), srcStride=(A0-tileA0Len)*sizeof(T))
    v
UB xLocal (R × alignedCols)     -- alignedCols = 32B 对齐的 tileA0Len
    | [Cast] → xFp32
    | IsNan → maskLocal
    | Select(cleanLocal, maskLocal, zeroLocal, xFp32)
    | ReduceSum<float, Pattern::Reduce::RA>(dstLocal, cleanLocal, tmpLocal, {R, alignedCols}, true)
    v
UB dstLocal (alignedCols)       -- R 行归约为 1 行
    | [Cast] → 原 dtype
    | DataCopyPad 写回 GM
    v
GM (A1, A0)
```

#### ARA-RowSplit（R > R_max，沿 R 分 chunk）

```
对每个 tile (a1, a0_outer):
  Duplicate(globalResult, 0.0f, alignedCols)
  for chunkIdx in 0..R_chunks-1:
      GM[a1, rStart:rEnd, a0Start:a0End]
          | DataCopyPad (blockCount=rCount, ...)
          v
      UB xLocal (rCount × alignedCols)
          | [Cast] → xFp32
          | IsNan → maskLocal
          | Select(cleanLocal, maskLocal, zeroLocal, xFp32)
          | ReduceSum<float, Pattern::RA>(chunkResult, cleanLocal, tmpLocal, {rCount, alignedCols}, true)
          v
      Add<float>(globalResult, globalResult, chunkResult, alignedCols)  -- 逐元素累加

  [Cast] 回原 dtype
  DataCopyPad 写回 GM
```

### 3.4 混合精度流程

当输入为 fp16 或 bf16 时，需要在 UB 上提升为 fp32 进行中间计算：

```
fp16/bf16 输入 → Cast(CAST_NONE) → fp32 → [NaN检测 + Select + ReduceSum] → fp32 结果 → Cast(CAST_ROUND) → fp16/bf16 输出
```

| 转换方向 | RoundMode | 说明 |
|---------|-----------|------|
| half → float | `CAST_NONE` | 低精度到高精度，无损 |
| bfloat16 → float | `CAST_NONE` | 低精度到高精度，无损 |
| float → half | `CAST_ROUND` | 高精度到低精度，需舍入 |
| float → bfloat16 | `CAST_ROUND` | 高精度到低精度，需舍入 |

---

## 4. API 映射方案

### 4.1 核心 API 列表

| 功能 | API | 参数要点 | 备注 |
|------|-----|---------|------|
| **NaN 检测** | `AscendC::IsNan<T>(dst, src, count)` | dst: half tensor（非 bool），count: 有效元素数 | NaN 位置输出非零值 |
| **条件选择** | `AscendC::Select<T>(dst, sel, src0, src1, count)` | sel: 由 IsNan 生成，src0=0（NaN替换），src1=原数据 | sel 为 true 选 src0 |
| **归约求和(L2)** | `AscendC::ReduceSum<T>(dst, src, tmp, count)` | 逐行处理，无对齐要求 | AR 模板使用 |
| **归约求和(Pattern)** | `AscendC::ReduceSum<T, Pattern::Reduce::RA>(dst, src, tmp, srcShape, isInit)` | srcShape[1] 须 32B 对齐 | ARA 模板使用 |
| **类型转换** | `AscendC::Cast<DstT, SrcT>(dst, src, roundMode, count)` | 见 3.4 节 RoundMode 选择 | 混合精度 |
| **标量填充** | `AscendC::Duplicate<T>(dst, scalar, count)` | 填充零向量用于 Select | |
| **逐元素加** | `AscendC::Add<T>(dst, src0, src1, count)` | 分 chunk 时跨 chunk 累加 | ARA-RowSplit |
| **数据搬运** | `AscendC::DataCopyPad(dst, src, copyParams, padParams)` | 统一使用，禁用 DataCopy | GM <-> UB |

### 4.2 禁止使用的 API

| API | 禁止原因 |
|-----|---------|
| `WholeReduce*` / `BlockReduce*` / `PairReduce*` / `RepeatReduce*` | 已废弃 |
| `DataCopy`（GM <-> UB） | 不支持非对齐数据 |
| `GlobalTensor::SetValue` / `GetValue` | 效率极低，仅调试可用 |
| `std::*` 计算函数（`std::isnan` 等） | Kernel 侧不支持 C++ 标准库 |
| `BEGIN_TILING_DATA_DEF` 宏 | 已废弃，使用标准 C++ struct |
| `TILING_KEY_IS` 宏 | 已废弃，使用模板编程 + `if constexpr` |

### 4.3 IsNan + Select 使用细节

**IsNan API 输出说明**：
- `IsNan<half>(dst, src, count)` — dst 类型为 half，NaN 位置输出非零值（可用作 Select 的 sel 参数）
- 在 fp32 计算路径中，若输入已 Cast 为 fp32，需在 Cast 前执行 IsNan（因为 IsNan 需要检测原始数据中的 NaN）

**推荐计算顺序**：
1. 如果输入是 fp16/bf16，先在原始精度上执行 IsNan，再 Cast 到 fp32
2. 如果输入是 fp32，直接执行 IsNan

```
方案A（fp16/bf16 输入）:
  IsNan<half>(mask, xHalf, count)    -- 在原始精度上检测 NaN
  Cast<float, half>(xFp32, xHalf, CAST_NONE, count)
  Duplicate<float>(zeroFp32, 0.0f, count)
  Select<float>(clean, mask, zeroFp32, xFp32, count)  -- mask 来自 half 域
  ReduceSum<float>(...)

方案B（fp32 输入）:
  IsNan<float>(mask, xFp32, count)   -- 注意：IsNan<float> 输出 half 类型
  Duplicate<float>(zeroFp32, 0.0f, count)
  Select<float>(clean, mask, zeroFp32, xFp32, count)
  ReduceSum<float>(...)
```

**Select 与 IsNan 的配合**：Select 的 sel 参数接受 IsNan 的输出（half 类型），非零值视为 true。因此 IsNan 为 true（NaN）的位置选择 src0（零向量），其余位置选择 src1（原始数据），语义正确。

---

## 5. Tiling 策略

### 5.1 Host 侧总体流程

```
输入: inputShape, dim[], keepdim, dtype
         |
         v
1. 参数规范化
   - 负索引转正索引
   - dim=None 等价于 dim=[0,1,...,n-1]
   - 排序 + 去重 dim
         |
         v
2. 3D 抽象
   - 计算 A1, R, A0
   - 判断多轴是否可合并（连续轴可合并为单轴）
         |
         v
3. 分支选择
   - A0==1 → AR，A0>1 → ARA
   - 根据 UB 容量判断全载/分载
         |
         v
4. 多核切分
   - AR: 按 A1 切分
   - ARA: 按 A1 × A0Outer 切分
         |
         v
5. 设置 TilingData + TilingKey + BlockDim
```

### 5.2 多核切分策略

#### AR 模板（按 A1 行切分）

```cpp
// 总任务数 = A1（每行是一个独立的归约任务）
uint32_t rowsPerCore = CeilDiv(A1, blockDim);
uint32_t usedCoreNum = CeilDiv(A1, rowsPerCore);
uint32_t tailCoreRows = A1 - (usedCoreNum - 1) * rowsPerCore;
```

#### ARA 模板（按 A1 x A0Outer 切分）

```cpp
// A0 维度按 tileA0Len 切分为 A0Outer 块
uint32_t a0Outer = CeilDiv(A0, tileA0Len);
uint32_t totalTiles = A1 * a0Outer;

// 按 tile 切分给多核
uint32_t tilesPerCore = CeilDiv(totalTiles, blockDim);
uint32_t usedCoreNum = CeilDiv(totalTiles, tilesPerCore);
uint32_t tailCoreTiles = totalTiles - (usedCoreNum - 1) * tilesPerCore;
```

### 5.3 UB 切分策略

#### 5.3.1 UB 空间预算

UB 总容量：192 KB = 196608 字节

**ReduceNansum 在 UB 中需要的 Buffer**（以 fp32 计算精度为例）：

| Buffer | 用途 | 大小（AR-全载） | 大小（ARA-全载） |
|--------|------|----------------|-----------------|
| inQueueX | 输入数据搬入 | depth × R × sizeof(T) | depth × R × alignedCols × sizeof(T) |
| outQueueY | 输出数据搬出 | depth × 32 | depth × alignedCols × sizeof(T) |
| maskBuf | IsNan 结果 | rLengthAlign × sizeof(half) | R × alignedCols × sizeof(half) |
| zeroBuf | 零向量 | rLengthAlign × sizeof(float) | alignedCols × sizeof(float) |
| cleanBuf | Select 输出（NaN替换后） | rLengthAlign × sizeof(float) | R × alignedCols × sizeof(float) |
| castBuf | fp16/bf16 → fp32（仅混合精度） | rLengthAlign × sizeof(float) | R × alignedCols × sizeof(float) |
| tmpBuf | ReduceSum 临时空间 | >= 4096 | >= 4096 |

**Buffer 复用优化**：
- `cleanBuf` 可复用 `inQueueX`（如果计算类型与输入类型相同）或复用 `castBuf`（如果已 Cast 后不再需要原始 fp32 数据）
- `zeroBuf` 仅需 1 行大小（ARA 模板中 alignedCols 个元素），可复用

#### 5.3.2 AR 全载阈值

```cpp
// AR 模板，fp32 直接计算，depth=2
// 需要: inQueueX(2 × rLengthAlign × 4) + outQueueY(2 × 32)
//       + maskBuf(rLengthAlign × 2) + zeroBuf(rLengthAlign × 4)
//       + cleanBuf(rLengthAlign × 4) + tmpBuf(4096)
// 其中 cleanBuf 可复用 inQueueX 中已处理完的 buffer
// 简化后: 2 × rLengthAlign × 4 + 64 + rLengthAlign × 2 + rLengthAlign × 4 + 4096
// = rLengthAlign × (8 + 2 + 4) + 4160 = rLengthAlign × 14 + 4160

constexpr uint64_t UB_SIZE = 192 * 1024;
uint32_t fullLoadThreshold_fp32 = (UB_SIZE - 4160) / 14;
// 约 13,747 个 fp32 元素

// fp16/bf16 混合精度额外需要 castBuf(rLengthAlign × 4)
// = rLengthAlign × (4 + 2 + 4 + 4 + 4) + 4160 = rLengthAlign × 18 + 4160
uint32_t fullLoadThreshold_fp16 = (UB_SIZE - 4160) / 18;
// 约 10,688 个元素
```

**实际计算时取保守值**，并限制 `fullLoadThreshold <= 12000`。

#### 5.3.3 ARA 全载阈值（R_max）

```cpp
constexpr uint32_t a0TileBase = 64;  // fp32: 256 / sizeof(float)

// ARA 模板需要:
// inQueueX: 2 × R × a0TileBase × 4
// outQueueY: 2 × a0TileBase × 4
// maskBuf: R × a0TileBase × 2  (half)
// zeroBuf: a0TileBase × 4  (可复用)
// cleanBuf: R × a0TileBase × 4  (可复用 inQueueX)
// tmpBuf: >= 4096
// 简化（复用后）: R × a0TileBase × (8 + 2) + 2 × a0TileBase × 4 + a0TileBase × 4 + 4096
// = R × a0TileBase × 10 + a0TileBase × 12 + 4096

uint32_t overhead = a0TileBase * 12 * sizeof(float) + 4096;
// overhead = 64 × 12 × 4 + 4096 = 3072 + 4096 = 7168
uint32_t R_max = (UB_SIZE - overhead) / (a0TileBase * 10 * sizeof(float));
// = (196608 - 7168) / (64 × 10 × 4) = 189440 / 2560 = 74

R_max = min(R_max, 255u);  // API repeatTimes <= 255 限制
R_max = max(R_max, 1u);
// R_max 约 74（fp32）
```

**注意**：fp16/bf16 混合精度路径增加 castBuf 后，R_max 会进一步降低。实际值需在 Tiling 代码中精确计算。

#### 5.3.4 ARA A0Inner 计算（三约束取最小）

```cpp
// 约束1: UB 容量限制
uint64_t ubPerTileBase = R * a0TileBase * 10 * sizeof(float);
int64_t factorMax = (UB_SIZE - overhead) / ubPerTileBase;
if (factorMax < 1) factorMax = 1;

// 约束2: A0 维度限制
int64_t a0FactorMax = CeilDiv(A0, a0TileBase);

// 约束3: 多核负载均衡限制
int64_t totalTilesMax = A1 * a0FactorMax;
int64_t a0InnerMax = CeilDiv(totalTilesMax, blockDim);

// 取最小值
int64_t a0Inner = min({a0InnerMax, factorMax, a0FactorMax});
a0Inner = max(a0Inner, 1L);
uint32_t tileA0Len = a0Inner * a0TileBase;
```

### 5.4 TilingKey 分支总览

| TilingKey | 条件 | 模板 | 载入模式 | 说明 |
|-----------|------|------|---------|------|
| `TILING_KEY_AR_FULLLOAD` (0) | A0=1, R <= threshold | AR | 全载 | 最简单分支 |
| `TILING_KEY_AR_COLSPLIT` (1) | A0=1, R > threshold | AR | 分载 | 沿 R 分 chunk |
| `TILING_KEY_ARA_FULLLOAD` (2) | A0>1, R <= R_max | ARA | 全载 | Pattern::RA 归约 |
| `TILING_KEY_ARA_ROWSPLIT` (3) | A0>1, R > R_max | ARA | 分载 | 沿 R 分 chunk + Pattern::RA |

---

## 6. 内存管理策略

### 6.1 Buffer 规划（AR-全载，fp32）

```cpp
// Double Buffer 模式
pipe->InitBuffer(inQueueX, 2, rLengthAlign * sizeof(float));    // 输入
pipe->InitBuffer(outQueueY, 2, 32);                              // 输出（1 个标量）
pipe->InitBuffer(maskBuf, rLengthAlign * sizeof(half));           // IsNan 结果
pipe->InitBuffer(zeroBuf, rLengthAlign * sizeof(float));          // 零向量
pipe->InitBuffer(tmpBuf, tmpBufSize);                             // ReduceSum 临时

// cleanBuf 复用 zeroBuf（Select 写入 zeroBuf 覆盖零向量，因零向量可在每次使用前重新 Duplicate）
// 或分配独立 cleanBuf:
pipe->InitBuffer(cleanBuf, rLengthAlign * sizeof(float));         // Select 输出
```

### 6.2 Buffer 规划（AR-全载，fp16/bf16 混合精度）

```cpp
// Double Buffer 模式
pipe->InitBuffer(inQueueX, 2, rLengthAlign * sizeof(half));      // 原始精度输入
pipe->InitBuffer(outQueueY, 2, 32);                               // 输出（原始精度标量）
pipe->InitBuffer(maskBuf, rLengthAlign * sizeof(half));            // IsNan 结果（在原始精度上执行）
pipe->InitBuffer(castBuf, rLengthAlign * sizeof(float));           // Cast 后的 fp32 数据
pipe->InitBuffer(zeroBuf, rLengthAlign * sizeof(float));           // fp32 零向量
pipe->InitBuffer(cleanBuf, rLengthAlign * sizeof(float));          // Select 输出（fp32）
pipe->InitBuffer(tmpBuf, tmpBufSize);                              // ReduceSum 临时
```

### 6.3 Buffer 规划（ARA-全载，fp32）

```cpp
constexpr uint32_t a0TileBase = 64;
uint32_t alignedCols = ((tileA0Len * sizeof(float) + 31) / 32) * 32 / sizeof(float);

// Double Buffer 模式
pipe->InitBuffer(inQueueX, 2, R * alignedCols * sizeof(float));   // 输入 (R × alignedCols)
pipe->InitBuffer(outQueueY, 2, alignedCols * sizeof(float));      // 输出 (alignedCols)
pipe->InitBuffer(maskBuf, R * alignedCols * sizeof(half));         // IsNan 结果
pipe->InitBuffer(zeroBuf, alignedCols * sizeof(float));            // 零向量（1 行）
pipe->InitBuffer(cleanBuf, R * alignedCols * sizeof(float));       // Select 输出
pipe->InitBuffer(tmpBuf, tmpBufSize);                              // ReduceSum 临时
```

### 6.4 Buffer 规划（ARA-RowSplit，fp32）

```cpp
// Single Buffer 模式（分 chunk）
pipe->InitBuffer(inQueueX, 1, R_chunk * alignedCols * sizeof(float));
pipe->InitBuffer(outQueueY, 1, alignedCols * sizeof(float));
pipe->InitBuffer(globalResultBuf, alignedCols * sizeof(float));    // 全局累加结果
pipe->InitBuffer(maskBuf, R_chunk * alignedCols * sizeof(half));
pipe->InitBuffer(zeroBuf, alignedCols * sizeof(float));
pipe->InitBuffer(cleanBuf, R_chunk * alignedCols * sizeof(float));
pipe->InitBuffer(tmpBuf, tmpBufSize);
```

### 6.5 tmpBufSize 计算

```cpp
uint32_t ComputeReduceTmpBufSize(uint32_t totalElements) {
    constexpr uint32_t VECTOR_REG_WIDTH = 256;
    uint32_t perRepeat = VECTOR_REG_WIDTH / sizeof(float);  // 64
    uint32_t perBlock = 32 / sizeof(float);                  // 8
    uint32_t repeats = CeilDiv(totalElements, perRepeat);
    uint32_t tmpBufSize = CeilDiv(repeats, perBlock) * perBlock * sizeof(float);
    return max(tmpBufSize, 4096u);  // 最小 4KB
}
```

### 6.6 Buffer 生命周期与复用分析

```
CopyIn阶段:   inQueueX [写入]
Compute阶段:  inQueueX [读取] → maskBuf [写入] → castBuf [写入]
              zeroBuf [写入] → cleanBuf [写入] → tmpBuf [使用]
              → outQueueY [写入]
CopyOut阶段:  outQueueY [读取]
```

可复用关系：
- `cleanBuf` 和 `castBuf` 生命周期重叠（Cast 和 Select 可串行执行），可复用同一块内存（先 Cast 到 castBuf，再 Select 输出覆盖 castBuf）
- 这样在混合精度路径中可节省 1 个 rLengthAlign × sizeof(float) 的 buffer

---

## 7. TilingData 与 TilingKey 设计

### 7.1 TilingData 结构体

```cpp
// op_kernel/arch32/reduce_nansum_tiling_data.h
struct ReduceNansumTilingData {
    // 3D 抽象参数
    int64_t a1Count = 0;          // A1 维度大小
    int64_t rCount = 0;           // R（归约）维度大小
    int64_t a0Count = 0;          // A0 维度大小

    // 多核切分参数
    int64_t usedCoreNum = 0;      // 使用的核数
    int64_t tilesPerCore = 0;     // 每核处理的 tile 数（AR: 行数; ARA: tile数）
    int64_t tailCoreTiles = 0;    // 尾核处理的 tile 数

    // UB 切分参数
    int64_t tileA0Len = 0;        // ARA 模板：每个 tile 处理的 A0 个数
    int64_t rChunkSize = 0;       // 分载模式：每个 chunk 处理的 R 行数
    int64_t numChunks = 0;        // 分载模式：chunk 总数
    int64_t lastChunkSize = 0;    // 分载模式：最后一个 chunk 的 R 行数

    // 对齐参数
    int64_t rLengthAlign = 0;     // AR 模板：R 对齐到 32 字节后的长度
    int64_t alignedCols = 0;      // ARA 模板：tileA0Len 对齐到 32 字节后的长度
    int64_t a0Outer = 0;          // ARA 模板：A0 方向的 tile 数

    // 数据类型信息
    int64_t originalA0 = 0;       // 原始 A0 大小（用于 stride 计算）
    int64_t tmpBufSize = 0;       // ReduceSum 临时 buffer 大小
};
```

### 7.2 TilingKey 定义

```cpp
// op_kernel/arch32/reduce_nansum_tiling_key.h
#ifndef __REDUCE_NANSUM_TILING_KEY_H__
#define __REDUCE_NANSUM_TILING_KEY_H__

#include "ascendc/host_api/tiling/template_argument.h"

// 模板参数:
//   D_T_X: 输入数据类型 (float, half, bfloat16)
//   SCH_MODE: 调度模式 (0=AR全载, 1=AR-ColSplit, 2=ARA全载, 3=ARA-RowSplit)
ASCENDC_TPL_ARGS_DECL(ReduceNansum,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT, C_DT_FLOAT16, C_DT_BF16, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_UINT_DECL(SCH_MODE, 8, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3)
);

ASCENDC_TPL_SEL(
    // float + 4 种调度模式
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(SCH_MODE, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3)
    ),
    // float16 + 4 种调度模式
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT16),
        ASCENDC_TPL_UINT_SEL(SCH_MODE, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3)
    ),
    // bfloat16 + 4 种调度模式
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_BF16),
        ASCENDC_TPL_UINT_SEL(SCH_MODE, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3)
    ),
);

#endif
```

### 7.3 Kernel 入口分发

```cpp
// op_kernel/reduce_nansum_arch32.cpp
#include "arch32/reduce_nansum.h"

template <typename D_T_X, int SCH_MODE>
__global__ __aicore__ void reduce_nansum(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(ReduceNansumTilingData);
    GET_TILING_DATA_WITH_STRUCT(ReduceNansumTilingData, tilingData, tiling);

    if constexpr (SCH_MODE == 0) {
        // AR 全载
        NsReduceNansum::ReduceNansumArFullload<D_T_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    } else if constexpr (SCH_MODE == 1) {
        // AR ColSplit
        NsReduceNansum::ReduceNansumArColsplit<D_T_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    } else if constexpr (SCH_MODE == 2) {
        // ARA 全载
        NsReduceNansum::ReduceNansumAraFullload<D_T_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    } else if constexpr (SCH_MODE == 3) {
        // ARA RowSplit
        NsReduceNansum::ReduceNansumAraRowsplit<D_T_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    }
}
```

---

## 8. 代码组织结构

```
ops/reduce_nansum/
├── CMakeLists.txt                           # 自定义算子包 CMake 配置
├── build.sh                                 # 编译脚本
├── op_host/
│   ├── CMakeLists.txt
│   ├── reduce_nansum_def.cpp                # 算子原型定义（OpDef）
│   ├── reduce_nansum_infershape.cpp         # InferShape 实现
│   └── arch32/
│       └── reduce_nansum_tiling.cpp         # Tiling 实现（910B arch32）
├── op_kernel/
│   ├── CMakeLists.txt
│   ├── reduce_nansum_arch32.cpp             # Kernel 入口（模板分发）
│   └── arch32/
│       ├── reduce_nansum_tiling_data.h      # TilingData 结构体
│       ├── reduce_nansum_tiling_key.h       # TilingKey 定义
│       ├── reduce_nansum.h                  # 主头文件（公共基类/工具）
│       ├── reduce_nansum_ar_fullload.h      # AR 全载 Kernel 实现
│       ├── reduce_nansum_ar_colsplit.h      # AR ColSplit Kernel 实现
│       ├── reduce_nansum_ara_fullload.h     # ARA 全载 Kernel 实现
│       └── reduce_nansum_ara_rowsplit.h     # ARA RowSplit Kernel 实现
├── tests/
│   ├── ut/                                  # 单元测试
│   │   ├── CMakeLists.txt
│   │   ├── op_host/
│   │   │   ├── test_reduce_nansum_tiling.cpp
│   │   │   └── test_reduce_nansum_infershape.cpp
│   │   └── run.sh
│   └── st/                                  # 系统测试
│       ├── CMakeLists.txt
│       ├── test_aclnn_reduce_nansum.cpp
│       └── run.sh
└── docs/
    ├── REQUIREMENT_ANALYSIS.md              # 需求分析文档
    ├── DETAILED_DESIGN.md                   # 本文档
    ├── TEST_DESIGN.md                       # 测试设计文档（测试阶段生成）
    └── DEVELOPMENT_LOG.md                   # 开发日志
```

---

## 9. 迭代规划

### 9.1 迭代一：骨架搭建（单核 + fp32 + 全量归约）

**目标**：端到端可运行，验证核心计算流程

**范围**：
- 仅 AR-全载分支（TilingKey = 0）
- 仅 fp32 数据类型
- 仅 dim=None 全量归约（A1=1, R=totalElements, A0=1）
- 单 TilingKey，单核运行

**交付物**：
| 文件 | 内容 |
|------|------|
| `reduce_nansum_def.cpp` | 算子原型定义 |
| `reduce_nansum_infershape.cpp` | InferShape（全量归约 shape 推导） |
| `reduce_nansum_tiling.cpp` | 基础 Tiling（仅 AR-全载） |
| `reduce_nansum_tiling_data.h` | TilingData 结构体 |
| `reduce_nansum_tiling_key.h` | TilingKey 定义（预埋全部 4 个分支） |
| `reduce_nansum_arch32.cpp` | Kernel 入口（预埋全部 4 个 if constexpr 分支） |
| `reduce_nansum_ar_fullload.h` | AR 全载 Kernel 实现 |
| `reduce_nansum.h` | 公共工具/基类（预埋骨架） |

**验收标准**：
- 编译通过
- Kernel 二进制生成
- UT 通过（基础 Tiling 测试）
- ST 通过：dim=None, fp32, shape=(128,), (4, 128), (2, 3, 4) 等小规模用例

### 9.2 迭代二：策略完善（多核 + 多 TilingKey）

**目标**：支持任意轴归约，覆盖全部 4 个 TilingKey 分支

**范围**：
- 新增 AR-ColSplit、ARA-全载、ARA-RowSplit 三个分支
- 多核并行
- 支持任意 axis 参数（含多轴归约）
- keepdim 支持
- 仍仅 fp32 数据类型

**交付物**：
| 文件 | 内容 |
|------|------|
| `reduce_nansum_tiling.cpp` | 完整 Tiling 逻辑（4 个分支判定 + 多核切分） |
| `reduce_nansum_infershape.cpp` | 完整 InferShape（任意 axis + keepdim） |
| `reduce_nansum_ar_colsplit.h` | AR ColSplit Kernel 实现 |
| `reduce_nansum_ara_fullload.h` | ARA 全载 Kernel 实现 |
| `reduce_nansum_ara_rowsplit.h` | ARA RowSplit Kernel 实现 |

**验收标准**：
- 编译通过
- UT 通过（Tiling 分支覆盖测试）
- ST 通过：多 shape + 多 axis 组合（fp32）
  - AR 场景：axis=-1，shape=(16, 1024), (8, 20000)
  - ARA 场景：axis=0，shape=(64, 128); axis=1，shape=(4, 128, 64)
  - 多轴场景：dim=[0,2]，shape=(3, 4, 5)

### 9.3 迭代三：规格完整（全 dtype + 边界处理）

**目标**：全量 dtype 支持，边界场景覆盖

**范围**：
- 新增 fp16、bfloat16 支持（混合精度路径）
- 边界场景处理：
  - 全 NaN 输入（输出应为 0）
  - 无 NaN 输入（等价于 ReduceSum）
  - 空 tensor（某维度为 0，输出为 0）
  - dim=None + keepdim=true（输出全 1 shape）
  - 非对齐 shape（R 或 A0 不是 8 的倍数）
- dtype 参数支持（输入 fp16 指定输出 fp32 等）

**交付物**：
| 文件 | 变更 |
|------|------|
| `reduce_nansum_tiling.cpp` | 增加 dtype 分发、混合精度阈值 |
| `reduce_nansum_tiling_key.h` | 已预埋，无变更 |
| `reduce_nansum_ar_fullload.h` | 增加混合精度路径 |
| `reduce_nansum_ar_colsplit.h` | 增加混合精度路径 |
| `reduce_nansum_ara_fullload.h` | 增加混合精度路径 |
| `reduce_nansum_ara_rowsplit.h` | 增加混合精度路径 |
| `reduce_nansum_def.cpp` | 完善 dtype 支持声明 |

**验收标准**：
- 编译通过
- UT 无回归
- ST 全量通过：
  - fp16 + fp32 + bf16，所有 TilingKey 分支
  - 边界场景：全 NaN、无 NaN、空 tensor、非对齐 shape
  - 精度达标：fp32 (1e-4), fp16 (1e-3), bf16 (1e-2)

---

## 10. 风险与缓解

| 风险 | 概率 | 影响 | 缓解措施 |
|------|------|------|---------|
| IsNan API 在 910B 上不可用或行为异常 | 低 | 中 | 使用 `Compare(x, x, CMPMODE::NE)` 替代（NaN 的自比较特性：NaN != NaN） |
| Select API 对 fp32 和 half mask 的兼容性 | 低 | 中 | 编译期验证，必要时统一 mask 类型 |
| ARA 模板 bf16 精度不达标 | 中 | 高 | 强制 fp32 中间计算，充分测试 |
| 全量归约（dim=None）大 tensor UB 不足 | 低 | 中 | 自动走 AR-ColSplit 分支，分 chunk 处理 |
| 多轴归约 shape 变换复杂 | 中 | 中 | Host 侧预处理，将多轴归约转化为等价的单轴/两轴归约 |
| repeatTimes 超过 255 限制 | 低 | 中 | Host 侧 R_max = min(R_max, 255)，超出则走 RowSplit |
| 非连续轴归约（如 dim=[0,2]）的 3D 抽象困难 | 中 | 中 | 分步执行：先归约一个轴，再归约另一个轴；或在 Host 侧 transpose 为连续轴 |

---

## 附录 A：关键 API 参数对照表

### AR 模板参数使用规则

| 参数位置 | 用 rLength（有效数据） | 用 rLengthAlign（对齐后） |
|---------|---------------------|------------------------|
| DataCopyPad blockLen | rLength * sizeof(T) | - |
| ReduceSum count | rLength | - |
| IsNan/Select count | rLength | - |
| UB rowOffset | - | rowIdx * rLengthAlign |
| Buffer 大小计算 | - | rLengthAlign * sizeof(T) |

### ARA 模板参数使用规则

| 参数位置 | 用 tileA0Len（实际 A0） | 用 alignedCols（对齐后） |
|---------|----------------------|------------------------|
| DataCopyPad blockLen | tileA0Len * sizeof(T) | - |
| DataCopyPad srcStride | (A0 - tileA0Len) * sizeof(T) | - |
| ReduceSum Pattern srcShape | - | {R, alignedCols} |
| IsNan/Select count | R * tileA0Len | - |
| Buffer 大小计算 | - | R * alignedCols * sizeof(T) |
| 写回 GM blockLen | tileA0Len * sizeof(T) | - |

### 对齐计算公式

```cpp
// fp32 对齐到 32 字节 = 8 个 float 元素
uint32_t alignedCols = ((count * sizeof(float) + 31) / 32) * 32 / sizeof(float);

// fp16 对齐到 32 字节 = 16 个 half 元素
uint32_t alignedCols = ((count * sizeof(half) + 31) / 32) * 32 / sizeof(half);
```

---

## 附录 B：ReduceNansum 与 ReduceSum 的差异

| 对比项 | ReduceSum | ReduceNansum |
|-------|-----------|--------------|
| NaN 处理 | NaN 传播（输出也为 NaN） | NaN 视为 0（输出不含 NaN） |
| 计算步骤 | ReduceSum | IsNan → Select → ReduceSum |
| 额外 Buffer | 无 | maskBuf + zeroBuf |
| UB 空间占用 | 较小 | 增加约 50%（mask + zero buffer） |
| 全 NaN 输入 | 输出 NaN | 输出 0 |
| 性能 | 较快 | 增加 NaN 检测和 Select 开销 |

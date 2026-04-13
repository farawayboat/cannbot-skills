# 算术运算 API 优化指南

> **适用场景**：使用算术运算 API（Add/Sub/Mul/Div）时，选择最优实现方式，避免不必要的广播 buffer 和指令开销。

---

## 目录

- [概述](#概述)
- [场景1：标量操作（单行）](#场景1标量操作单行)
  - [方案对比](#方案对比)
  - [API 接口](#api-接口)
  - [完整示例](#完整示例)
- [场景2：广播操作（多行）](#场景2广播操作多行)
  - [方案对比-1](#方案对比-1)
  - [核心原理](#核心原理)
  - [分批处理](#分批处理)
- [场景3：半精度加法精度优化](#场景3半精度加法精度优化)
  - [问题根因](#问题根因)
  - [BF16 vs FP16](#bf16-vs-fp16)
  - [方案对比-2](#方案对比-2)
  - [正确实现](#正确实现)
  - [何时需要升精度](#何时需要升精度)
- [性能对比](#性能对比)
- [适用 API](#适用-api)
- [常见错误](#常见错误)

---

## 概述

算术运算 API（Add/Sub/Mul/Div）支持两种使用模式：

| 模式 | API | 适用场景 | Buffer 需求 |
|-----|-----|---------|------------|
| **标量操作** | `Adds/Muls` | 单行处理（Softmax AR 模板） | 32B |
| **广播操作** | `Sub/Div + BinaryRepeatParams` | 多行处理（Softmax ARA 模板） | alignedCols×4 |

**关键优化**：
- 单行：使用 `Adds/Muls` 避免 Duplicate
- 多行：使用 `src1RepStride=0` 避免逐行循环

---

## 场景1：标量操作（单行）

### 方案对比

**问题**：需要对 tensor 每个元素执行 `x - scalar` 或 `x / scalar`

**典型场景**：
- Softmax AR 模板：`x - max_val`（数值稳定）
- Softmax AR 模板：`exp(x) / sum`（归一化）
- LayerNorm：`x - mean`（中心化）
- BatchNorm：`x * gamma + beta`

**方案对比**：

| 方案 | 指令数 | Buffer 需求 | 推荐度 |
|-----|--------|------------|--------|
| Duplicate + Sub | 2 条 | `rLength × sizeof(T)` | ⭐⭐ |
| Duplicate + Div | 2 条 | `rLength × sizeof(T)` | ⭐⭐ |
| **Adds(-scalar)** | **1 条** | **32B** | **⭐⭐⭐⭐⭐** |
| **Muls(1/scalar)** | **1 条** | **32B** | **⭐⭐⭐⭐⭐** |

### API 接口

**Adds（标量加法）**：
```cpp
template <typename T, bool isSetMask = true>
__aicore__ inline void Adds(
    const LocalTensor<T>& dst, 
    const LocalTensor<T>& src, 
    const T& scalarValue, 
    const int32_t& count);

// 功能: dst[i] = src[i] + scalarValue
// 示例: Adds(dst, src, -maxVal, count)  // 减法转加法
```

**Muls（标量乘法）**：
```cpp
template <typename T, bool isSetMask = true>
__aicore__ inline void Muls(
    const LocalTensor<T>& dst, 
    const LocalTensor<T>& src, 
    const T& scalarValue, 
    const int32_t& count);

// 功能: dst[i] = src[i] * scalarValue
// 示例: Muls(dst, src, 1.0/sum, count)  // 除法转乘法
```

### 完整示例

#### 优化前（Sub/Div + Duplicate）

```cpp
// Buffer 初始化
uint32_t broadcastBufSize = rLengthAlign * sizeof(T);  // 例如：512B (rLength=128, FP32)
pipe.InitBuffer(broadcastBuf, broadcastBufSize);
pipe.InitBuffer(reduceBuf, reduceBufSize);

// Compute
LocalTensor<T> broadcastLocal = broadcastBuf.Get<T>();

for (uint32_t row = 0; row < rowsThisLoop; row++) {
    uint32_t rowOffset = row * rLengthAlign;
    
    // Step 1: ReduceMax
    ReduceMax<T>(broadcastLocal, xLocal[rowOffset], reduceTmpLocal, rLength, false);
    
    // Step 2: Duplicate + Sub（需要广播 buffer）
    T maxVal = broadcastLocal.GetValue(0);
    Duplicate<T>(broadcastLocal, maxVal, rLength);  // 指令 1
    Sub<T>(yLocal[rowOffset], xLocal[rowOffset], broadcastLocal, rLength);  // 指令 2
    
    // Step 3: Exp
    Exp<T>(yLocal[rowOffset], yLocal[rowOffset], rLength);
    
    // Step 4: ReduceSum
    ReduceSum<T, true>(broadcastLocal, yLocal[rowOffset], reduceTmpLocal, rLength);
    
    // Step 5: Duplicate + Div（需要广播 buffer）
    T sumVal = broadcastLocal.GetValue(0);
    Duplicate<T>(broadcastLocal, sumVal, rLength);  // 指令 3
    Div<T>(yLocal[rowOffset], yLocal[rowOffset], broadcastLocal, rLength);  // 指令 4
}

// 总计：6 条指令/行，需要 broadcastBuf (512B for rLength=128)
```

#### 优化后（Adds/Muls + 标量）

```cpp
// Buffer 初始化（节省 broadcastBuf）
uint32_t scalarBufSize = 32;  // 最小对齐要求，仅需存储 1 个标量
pipe.InitBuffer(scalarBuf, scalarBufSize);
pipe.InitBuffer(reduceBuf, reduceBufSize);

// Compute
LocalTensor<T> scalarLocal = scalarBuf.Get<T>();

for (uint32_t row = 0; row < rowsThisLoop; row++) {
    uint32_t rowOffset = row * rLengthAlign;
    
    // Step 1: ReduceMax
    ReduceMax<T>(scalarLocal, xLocal[rowOffset], reduceTmpLocal, rLength, false);
    
    // Step 2: Adds（直接标量操作，无需广播）
    T maxVal = scalarLocal.GetValue(0);
    Adds<T>(yLocal[rowOffset], xLocal[rowOffset], -maxVal, rLength);  // 指令 1
    
    // Step 3: Exp
    Exp<T>(yLocal[rowOffset], yLocal[rowOffset], rLength);
    
    // Step 4: ReduceSum
    ReduceSum<T, true>(scalarLocal, yLocal[rowOffset], reduceTmpLocal, rLength);
    
    // Step 5: Muls（除法转乘法，直接标量操作）
    T sumVal = scalarLocal.GetValue(0);
    T invSumVal = (T)1.0 / sumVal;  // CPU 端计算 1/sum
    Muls<T>(yLocal[rowOffset], yLocal[rowOffset], invSumVal, rLength);  // 指令 2
}

// 总计：4 条指令/行，节省 broadcastBuf (480B for rLength=128)
```

---

## 场景2：广播操作（多行）

### 方案对比

**问题**：需要对多行数据执行相同的标量操作（如 `x - max`、`exp / sum`）

**方案对比**：

| 方案 | API 调用 | Buffer 需求 | 推荐度 |
|-----|---------|------------|--------|
| 逐行循环 | R 次 | alignedCols×4 | ⭐⭐ |
| 单次广播（R ≤ 64） | 1 次 | alignedCols×4 | ⭐⭐⭐⭐⭐ |
| 分批广播（R > 64） | ceil(R/64) 次 | alignedCols×4 | ⭐⭐⭐⭐⭐ |

### 核心原理

**BinaryRepeatParams.src1RepStride=0 实现广播**：

```cpp
struct BinaryRepeatParams {
    uint8_t dstBlkStride;    // 单次迭代内，dst 的 block 步长
    uint8_t src0BlkStride;   // 单次迭代内，src0 的 block 步长
    uint8_t src1BlkStride;   // 单次迭代内，src1 的 block 步长
    uint8_t dstRepStride;    // 相邻迭代间，dst 的 block 步长
    uint8_t src0RepStride;   // 相邻迭代间，src0 的 block 步长
    uint8_t src1RepStride;   // =0 实现广播
};
```

**工作原理**：
- `dstRepStride = alignedCols/8`：每次迭代，dst 前进 `alignedCols` 个元素
- `src0RepStride = alignedCols/8`：每次迭代，src0 前进 `alignedCols` 个元素
- `src1RepStride = 0`：每次迭代，src1 **不前进**，重复读取相同位置

**效果**：
```
迭代 0: dst[0:cols]     = src0[0:cols]     - src1[0:cols]
迭代 1: dst[cols:2cols] = src0[cols:2cols] - src1[0:cols]  ← 重复读取
迭代 2: dst[2cols:3cols]= src0[2cols:3cols]- src1[0:cols]  ← 重复读取
```

### 分批处理

#### 方案1：逐行循环（低效）

```cpp
for (uint32_t r = 0; r < R; r++) {
    Sub(dstLocal[r * alignedCols], srcLocal[r * alignedCols], scalarLocal, alignedCols);
}
// API 调用：R 次
```

#### 方案2：单次广播（高效，R ≤ 64）

```cpp
uint64_t mask = alignedCols;
uint8_t repeatTime = R;

Sub(dstLocal, srcLocal, scalarLocal, mask, repeatTime, 
    {1, 1, 1, alignedCols/8, alignedCols/8, 0});
// API 调用：1 次
// 性能提升：R 倍
```

#### 方案3：分批广播（高效，R > 64）

```cpp
constexpr uint32_t BATCH_SIZE = 64;
uint32_t totalBatches = (R + BATCH_SIZE - 1) / BATCH_SIZE;  // ceil(R/64)

for (uint32_t batch = 0; batch < totalBatches; batch++) {
    uint32_t startRow = batch * BATCH_SIZE;
    uint8_t repeatTime = (startRow + BATCH_SIZE <= R) ? BATCH_SIZE : (R - startRow);
    uint32_t offset = startRow * alignedCols;
    
    Sub(dstLocal[offset], srcLocal[offset], scalarLocal, 
        mask, repeatTime, {1, 1, 1, alignedCols/8, alignedCols/8, 0});
}
// API 调用：ceil(R/64) 次
// 性能提升：约 64 倍
```

---

## 场景3：半精度加法精度优化

### 问题根因

半精度浮点（FP16/BF16）的尾数位较少，当两个数量级差异较大的数相加时，小数的有效位会在浮点对齐阶段被截断，导致 **大数吃小数**：

```
例：a = 1024.0, b = 0.0625
  直接 FP16 加法：a + b = 1024.0   ← b 被完全丢弃
  升 FP32 加法  ：a + b = 1024.0625 ← 精度正确
```

**典型触发场景**：
- 累加求和（多个半精度值累加，误差按 √N 放大）
- 残差连接（residual add：`x + sublayer(x)`，两边量级可能差异大）
- 归一化后加偏置（归一化值 ≈ 0，偏置量级显著）
- 量化/反量化中的加法（scale 后量级差异显著）

### BF16 vs FP16

两种半精度格式触发"大数吃小数"的临界比值不同，BF16 更敏感：

| 格式 | 尾数位 | 临界比值（单次加法即丢精度） | 累加 N=1024 时阈值 |
|------|-------|----------------------------|--------------------|
| FP16 | 10    | 2¹⁰ ≈ 1024（约 3 个十进制数量级） | 比值 > 32 即不可控 |
| BF16 | 7     | 2⁷ = 128（约 2 个十进制数量级）   | 比值 > 4 即不可控  |

> **结论**：BF16 比 FP16 更应升 FP32 计算。本文示例统一以 half 演示，BF16 路径将 `half` 替换为 `bfloat16_t` 即可，Cast/Add 接口完全一致。

### 方案对比

`Add<float>(dst, src0, src1)` 允许 dst 与 src0/src1 别名（in-place），只需 **2 份** FP32 临时空间：把降精度结果直接写回输入 half buffer，可省去专门的 dst FP32 buffer。

| 方案 | 精度 | 额外 Buffer | 额外指令 | 推荐度 |
|-----|------|------------|---------|--------|
| 直接 `Add<half>` | ❌ 大数吃小数 | 无 | 1 条 | ⭐（仅 spec 明确同量级时可用） |
| **Cast(FP32) + Add(in-place) + Cast(half)** | **✅ FP32 精度** | **2 × count × sizeof(float)** | **4 条** | **⭐⭐⭐⭐⭐（默认）** |

### 正确实现

#### 错误写法：直接 FP16 加法

```cpp
// ❌ 当 src0 和 src1 量级差异大时，精度严重丢失
AscendC::Add<half>(dstLocal, src0Local, src1Local, count);
```

#### 正确写法：升精度再加（in-place 复用）

```cpp
// ✅ 半精度加法标准范式：升 FP32 → in-place Add → 降回 FP16
// 关键：Add 的 dst 复用 src0Fp32，省一份 buffer

// 1. 从同一 TBuf 切出两段 FP32 空间（Get(len) 单位是元素数）
constexpr uint32_t TILE = 256;
AscendC::LocalTensor<float> src0Fp32 = tmpBuf.Get<float>(TILE);
AscendC::LocalTensor<float> src1Fp32 = src0Fp32[TILE]; // 偏移 TILE 个元素

// 2. 升精度：half → float（CAST_NONE：低→高精度无损失）
AscendC::Cast<float, half>(src0Fp32, src0Local,
    AscendC::RoundMode::CAST_NONE, count);
AscendC::Cast<float, half>(src1Fp32, src1Local,
    AscendC::RoundMode::CAST_NONE, count);

// 3. FP32 加法：dst 复用 src0Fp32（in-place）
AscendC::Add<float>(src0Fp32, src0Fp32, src1Fp32, count);

// 4. 降精度：float → half（CAST_ROUND：高→低精度需舍入）
AscendC::Cast<half, float>(dstLocal, src0Fp32,
    AscendC::RoundMode::CAST_ROUND, count);
```

#### 完整示例：Residual Add（残差连接）

```cpp
// 关键设计：
// - inQueue/outQueue 深度 = 2，启用 Double Buffer 重叠 CopyIn/Compute/CopyOut
// - tmpBuf 用 TPosition::VECCALC（与 Queue 的 TPosition::VECIN/VECOUT 同枚举）
// - tmpBuf 仅 2 份 FP32 空间，Add 复用 src0Fp32 实现 in-place
constexpr uint32_t BUFFER_NUM = 2;

class KernelResidualAdd {
public:
    __aicore__ KernelResidualAdd() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR residual, GM_ADDR y,
                                 uint32_t totalElements);
    __aicore__ inline void Process();

private:
    __aicore__ inline void CopyIn(uint32_t i, uint32_t alignLen);
    __aicore__ inline void Compute(uint32_t alignLen);
    __aicore__ inline void CopyOut(uint32_t i, uint32_t alignLen);

    AscendC::TPipe pipe;
    AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuf;
    AscendC::TQue<AscendC::TPosition::VECIN, BUFFER_NUM> inQueueX, inQueueRes;
    AscendC::TQue<AscendC::TPosition::VECOUT, BUFFER_NUM> outQueueY;
    AscendC::GlobalTensor<half> xGm, residualGm, yGm;
    uint32_t blockLength;
    uint32_t tilesPerBlock;
    static constexpr uint32_t TILE = 256;
};

__aicore__ inline void KernelResidualAdd::Init(
    GM_ADDR x, GM_ADDR residual, GM_ADDR y, uint32_t totalElements) {
    blockLength = totalElements;
    tilesPerBlock = (blockLength + TILE - 1) / TILE;

    xGm.SetGlobalBuffer((__gm__ half*)x, blockLength);
    residualGm.SetGlobalBuffer((__gm__ half*)residual, blockLength);
    yGm.SetGlobalBuffer((__gm__ half*)y, blockLength);

    // FP32 临时空间：2 份（src0Fp32, src1Fp32），dst 复用 src0Fp32
    // tmpBuf 不参与流水，无需 Double Buffer
    pipe.InitBuffer(tmpBuf, 2 * TILE * sizeof(float));
    // Queue 启用 Double Buffer：CopyIn/Compute/CopyOut 三阶段重叠
    pipe.InitBuffer(inQueueX,   BUFFER_NUM, TILE * sizeof(half));
    pipe.InitBuffer(inQueueRes, BUFFER_NUM, TILE * sizeof(half));
    pipe.InitBuffer(outQueueY,  BUFFER_NUM, TILE * sizeof(half));
}

__aicore__ inline void KernelResidualAdd::CopyIn(uint32_t i, uint32_t alignLen) {
    auto xLocal   = inQueueX.AllocTensor<half>();
    auto resLocal = inQueueRes.AllocTensor<half>();
    AscendC::DataCopy(xLocal,   xGm[i * TILE],        alignLen);
    AscendC::DataCopy(resLocal, residualGm[i * TILE], alignLen);
    inQueueX.EnQue(xLocal);
    inQueueRes.EnQue(resLocal);
}

__aicore__ inline void KernelResidualAdd::Compute(uint32_t alignLen) {
    auto xLocal   = inQueueX.DeQue<half>();
    auto resLocal = inQueueRes.DeQue<half>();
    auto dstLocal = outQueueY.AllocTensor<half>();

    // Get<T>(len) 的 len 是元素数
    auto src0Fp32 = tmpBuf.Get<float>(TILE);
    auto src1Fp32 = src0Fp32[TILE]; // 偏移 TILE 个元素

    AscendC::Cast<float, half>(src0Fp32, xLocal,
        AscendC::RoundMode::CAST_NONE, alignLen);
    AscendC::Cast<float, half>(src1Fp32, resLocal,
        AscendC::RoundMode::CAST_NONE, alignLen);
    // in-place：dst 复用 src0Fp32（Vector Add 支持 dst/src 别名）
    AscendC::Add<float>(src0Fp32, src0Fp32, src1Fp32, alignLen);
    AscendC::Cast<half, float>(dstLocal, src0Fp32,
        AscendC::RoundMode::CAST_ROUND, alignLen);

    outQueueY.EnQue(dstLocal);
    inQueueX.FreeTensor(xLocal);
    inQueueRes.FreeTensor(resLocal);
}

__aicore__ inline void KernelResidualAdd::CopyOut(uint32_t i, uint32_t alignLen) {
    auto yLocal = outQueueY.DeQue<half>();
    AscendC::DataCopy(yGm[i * TILE], yLocal, alignLen);
    outQueueY.FreeTensor(yLocal);
}

__aicore__ inline void KernelResidualAdd::Process() {
    for (uint32_t i = 0; i < tilesPerBlock; i++) {
        uint32_t tileLen = (i == tilesPerBlock - 1)
            ? (blockLength - i * TILE) : TILE;
        // half 类型 32B 对齐 = 16 elements
        uint32_t alignLen = (tileLen + 15) / 16 * 16;
        CopyIn(i, alignLen);
        Compute(alignLen);
        CopyOut(i, alignLen);
    }
}
```

### 何时需要升精度

> **默认策略：半精度加法默认升 FP32**。只有当算子 spec 明确给出"输入同量级"这一分布信息时，才允许直接 `Add<half>`。这是因为通用算子的调用方分布未知，一旦遇到残差/累加/归一化等量级差异场景即不可控；BF16 尾数仅 7 位，临界比值 128，风险更高。
>
> **决策路径（一步判定）**：
> ```
> 新写 Add 类算子：spec 是否明确"输入同量级"？
>   ├─ 是 → 可直接 Add<half>
>   └─ 否 → 默认升精度
> ```

| 场景 | 是否需要升精度 | 原因 |
|------|-------------|------|
| **通用 elementwise Add（分布未知）** | **必须（默认）** | 调用方分布未知，按最坏情况处理 |
| 残差连接（residual add） | **必须** | 主路径与残差量级差异大 |
| 累加求和（partial sum） | **必须** | 多次累加，误差累积放大 |
| 归一化后加偏置 | **必须** | 归一化值 ≈ 0，偏置量级大 |
| 量化/反量化中的加法 | **必须** | scale 后量级差异显著 |
| **spec 明确同量级**（如 mask 叠加、已归一化的概率相加） | 可选 | 需 spec 或上游文档明确注明 |

**判断原则**：
- **默认升精度**：spec 未声明输入分布时，一律按"必须升精度"处理。
- **单次加法**：当两个操作数的比值超过尾数位决定的临界值（FP16 ≈ 1024，BF16 ≈ 128）时，必须升精度。
- **累加场景**：误差按 √N 放大，N 次累加后阈值需除以 √N。例如 N=1024 的 FP16 累加，操作数比值超过 32 即不可控；BF16 在同样规模下比值超过 4 即不可控。
- **BF16 更应升精度**：尾数位仅为 FP16 的 70%，同等规模下精度风险显著更高。

> **API 别名约束**：`Add<float>(dst, src0, src1)` 在 Vector 上支持 dst 与 src0/src1 别名（in-place）；具体重叠约束以 Add API 官方文档为准。注意 Reduce 类 API（如 ReduceMax）明确禁止 `dst == tmpBuffer`，二者不可类比。

> **延伸阅读**：精度转换的 RoundMode 选择和 Buffer 规划详见 [api-precision.md](api-precision.md)。

---

## 性能对比

### 标量操作（单行）

| 项目 | 优化前 | 优化后 | 改善 |
|-----|--------|--------|------|
| **指令数/行** | 6 条 | 4 条 | **-33%** |
| **Buffer 大小** | 512B (rLength=128) | 32B | **-94%** |
| **UB 节省** | - | ~480B | 可用于更大 rowsPerLoop |

### 广播操作（多行）

| R (行数) | 逐行循环 | 单次广播 | 分批广播 | 性能提升 |
|---------|---------|---------|---------|---------|
| 32 | 32 次 | 1 次 | - | **32×** |
| 64 | 64 次 | 1 次 | - | **64×** |
| 100 | 100 次 | - | 2 次 | **50×** |
| 128 | 128 次 | - | 2 次 | **64×** |
| 200 | 200 次 | - | 4 次 | **50×** |

### 半精度加法（FP16/BF16 Add）

| 项目 | 直接 Add\<half\> | 升精度 Add\<float\>（in-place） | 代价 |
|-----|-----------------|-------------------------------|----|
| **精度** | 大数吃小数，误差不可控 | FP32 全精度，误差可控 | - |
| **指令数** | 1 条 | 4 条（2×Cast + Add + Cast） | +3 条 |
| **额外 Buffer** | 无 | 2 × count × sizeof(float) | ~4× UB 空间 |
| **适用场景** | 仅 spec 明确"输入同量级" | **默认路径**：通用 Add、残差、累加、归一化、BF16 | - |

### 实测示例（Softmax ARA 分支）

**场景**：R=128, alignedCols=64, FP32

| 操作 | 优化前 | 优化后 | 提升 |
|-----|--------|--------|------|
| Sub (x-max) | 128 次 | 2 次 | 64× |
| Div (exp/sum) | 128 次 | 2 次 | 64× |
| **总计** | **256 次** | **4 次** | **64×** |

---

## 适用 API

所有支持 `BinaryRepeatParams` 的二元运算 API：

| API | 用途 | 单行优化 | 多行优化 |
|-----|------|---------|---------|
| **Add** | 加法 | Adds | src1RepStride=0 |
| **Sub** | 减法 | Adds(-val) | src1RepStride=0 |
| **Mul** | 乘法 | Muls | src1RepStride=0 |
| **Div** | 除法 | Muls(1/val) | src1RepStride=0 |
| **Max** | 最大值 | - | src1RepStride=0 |
| **Min** | 最小值 | - | src1RepStride=0 |

---

## 常见错误

| 错误 | 原因 | 解决方案 |
|-----|------|---------|
| 编译错误：mask 超限 | `mask > 64` (FP32) | 分批处理或回退循环 |
| 数据错误 | `src1RepStride` 未设置为 0 | 确认参数：`{..., 0}` |
| 部分行正确 | offset 计算错误 | `offset = startRow * alignedCols` |
| 越界崩溃 | repeatTime 计算错误 | 使用三目运算 |
| Buffer 不足 | 使用 Duplicate 方案 | 改用 Adds/Muls |
| dst == tmpBuffer | Reduce API 限制 | 使用不同 buffer |
| FP16/BF16 加法精度丢失 | 直接 `Add<half>` 大数吃小数 | 升精度：`Cast→FP32 Add(in-place)→Cast` |
| 半精度加法 Cast 后越界 | 临时 Buffer 不足 | 预留 `2 × count × sizeof(float)`，Add 复用 src0Fp32 |
| `Get<T>(len)` 取出长度异常 | 误把字节数当成元素数 | `len` 是元素数，不是字节数 |

---

## 检查清单

使用算术运算 API 时，确保：

**标量操作（单行）**：
- [ ] 使用 `Adds(-scalar)` 替代 `Duplicate + Sub`
- [ ] 使用 `Muls(1/scalar)` 替代 `Duplicate + Div`
- [ ] 标量除法转换为乘法（CPU 端计算 1/scalar）

**广播操作（多行）**：
- [ ] alignedCols ≤ 64 (FP32) / ≤ 128 (FP16)
- [ ] 使用 `src1RepStride = 0` 实现广播
- [ ] R > 64 时使用分批处理
- [ ] offset 计算正确：`offset = startRow * alignedCols`

**半精度加法（FP16/BF16 Add）**：
- [ ] **默认升精度**：使用 `Cast(FP32) → Add(in-place) → Cast(half)`，无论是通用 Add 还是残差/累加/归一化场景
- [ ] 仅当 spec 明确声明"输入同量级"时（如 mask 叠加），才允许直接 `Add<half>`
- [ ] BF16 路径**必须**升精度（尾数仅 7 位，临界比值 128）
- [ ] 临时 Buffer 预留 `2 × count × sizeof(float)`，Add 复用 src0Fp32（in-place）
- [ ] `Get<T>(len)` 的 len 是元素数，不是字节数；偏移用 `tensor[N]`
- [ ] half 类型 32B 对齐 = 16 elements；float 类型 32B 对齐 = 8 elements
- [ ] Cast 方向正确：`half→float` 用 `CAST_NONE`，`float→half` 用 `CAST_ROUND`

---

## 参考资料

- [BinaryRepeatParams 结构体](../../../asc-devkit/docs/api/context/BinaryRepeatParams.md)
- [Adds API](../../../asc-devkit/docs/api/context/Adds.md)
- [Muls API](../../../asc-devkit/docs/api/context/Muls.md)
- [Sub API](../../../asc-devkit/docs/api/context/Sub.md)
- [Div API](../../../asc-devkit/docs/api/context/Div.md)

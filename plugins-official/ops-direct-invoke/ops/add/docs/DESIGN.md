# Add 算子设计文档

---

## 0. 概述

### 0.0 需求类型判断

| 判断项 | 结论 |
|-------|------|
| 需求类型 | **通用** — 用户未指定具体 shape，需支持任意合法 shape |
| 依据 | "两个输入张量逐元素相加"，shape 由用户运行时指定 |

### 0.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | add |
| 算子类别 | Elementwise（逐元素），归入 Broadcast 类设计体系 |
| 需求类型 | 通用（支持任意 shape，输入 shape 相同） |
| 支持数据类型 | FP16（half）、FP32（float） |
| 支持芯片 | Ascend910B（NpuArch=DAV_2201, `__NPU_ARCH__`=2201） |
| CANN 版本 | 9.0.0 |
| 特殊约束 | 两个输入 shape 必须相同；本设计不覆盖广播场景 |

---

## 1. 算子设计

### 1.1 数学公式

```
输入: x0 - shape [D0, D1, ..., Dn], dtype ∈ {half, float}
      x1 - shape [D0, D1, ..., Dn], dtype ∈ {half, float}
      (x0.shape == x1.shape)
输出: y  - shape [D0, D1, ..., Dn], dtype 与输入一致

公式: y = x0 + x1  （逐元素求和）
```

### 1.2 API 映射

| 数学操作 | 对应 API | 关键参数 | 数据布局 | 官方文档 |
|---------|---------|---------|---------|---------|
| 逐元素加法 (Tensor+Tensor) | `Add(dst, src0, src1, count)` | count = 当前 tile 元素数 | 连续 1D, 32B 对齐 | `asc-devkit/docs/api/context/Add.md` |
| 逐元素加法 (Tensor+标量) | `Adds(dst, src, scalarValue, count)` | scalarValue = 标量值 | 连续 1D, 32B 对齐 | `asc-devkit/docs/api/context/Adds.md` |
| GM→UB 搬入 | `DataCopyPad(local, global, copyParams, padParams)` | blockLen = curLen * sizeof(T) | 连续 GM→VECIN | `asc-devkit/docs/api/context/DataCopyPad(ISASI).md` |
| UB→GM 搬出 | `DataCopyPad(global, local, copyParams)` | blockLen = curLen * sizeof(T) | 连续 VECOUT→GM | `asc-devkit/docs/api/context/DataCopyPad(ISASI).md` |
| FP16→FP32 升精度 | `Cast(dst_float, src_half, CAST_NONE, count)` | roundMode = CAST_NONE | 连续 1D, 32B 对齐 | `asc-devkit/docs/api/context/Cast.md` |
| FP32→FP16 降精度 | `Cast(dst_half, src_float, CAST_ROUND, count)` | roundMode = CAST_ROUND | 连续 1D, 32B 对齐 | `asc-devkit/docs/api/context/Cast.md` |

#### 1.2.1 API 语义验证

| API | 数据布局 | 功能需求 | API 选择 | 限制条件 | 匹配 | 文档 |
|-----|---------|---------|---------|---------|-----|------|
| Add | 连续 1D LocalTensor，32B 起始地址对齐 | 两个 Tensor 逐元素求和 | `Add(dst, src0, src1, count)` | src0/src1/dst 数据类型一致；Atlas A2 支持 half/int16_t/int32_t/float | ✅ | Add.md |
| Adds | 连续 1D LocalTensor，32B 起始地址对齐 | Tensor 逐元素加标量 | `Adds(dst, src, scalarValue, count)` | scalarValue 类型与 dst 元素类型一致；Atlas A2 支持 half/int16_t/float/int32_t | ✅ | Adds.md |
| DataCopyPad | GM↔VECIN/VECOUT 连续搬运 | 非对齐数据搬运 | `DataCopyPad(dst, src, {blockCount, blockLen, ...})` | Atlas A2 支持 GM→VECIN/VECOUT, VECIN/VECOUT→GM | ✅ | DataCopyPad(ISASI).md |
| Cast (half→float) | 连续 1D, 32B 对齐 | FP16 升精度到 FP32 | `Cast<float, half>(dst, src, CAST_NONE, count)` | Atlas A2 支持 half→float，roundMode=CAST_NONE | ✅ | Cast.md |
| Cast (float→half) | 连续 1D, 32B 对齐 | FP32 降精度到 FP16 | `Cast<half, float>(dst, src, CAST_ROUND, count)` | Atlas A2 支持 float→half，roundMode=CAST_ROUND | ✅ | Cast.md |

**验证清单**：

- [x] Add: 数据布局连续 1D ✅，功能为逐元素加 ✅，Atlas A2 支持 half/float ✅，32B 起始对齐 ✅
- [x] Adds: 数据布局连续 1D ✅，功能为张量加标量 ✅，Atlas A2 支持 half/float ✅
- [x] DataCopyPad: 支持 GM↔VECIN/VECOUT ✅，Atlas A2 支持 ✅，blockLen 按 byte 计 ✅
- [x] Cast (half→float): Atlas A2 支持 ✅，roundMode=CAST_NONE 无精度损失 ✅
- [x] Cast (float→half): Atlas A2 支持 ✅，roundMode=CAST_ROUND 四舍五入 ✅

### 1.3 数据流

**FP32 分支（直接计算）**：

```
GM [x0] ──DataCopyPad──→ UB [inQueueX0] ─┐
                                          ├─ Add ──→ UB [outQueueY] ──DataCopyPad──→ GM [y]
GM [x1] ──DataCopyPad──→ UB [inQueueX1] ─┘
```

**FP16 分支（直接计算）**：

```
GM [x0] ──DataCopyPad──→ UB [inQueueX0(half)] ─┐
                                                 ├─ Add ──→ UB [outQueueY(half)] ──DataCopyPad──→ GM [y]
GM [x1] ──DataCopyPad──→ UB [inQueueX1(half)] ─┘
```

**FP16 分支（升精度计算，推荐用于精度敏感场景）**：

```
GM [x0] ──DataCopyPad──→ UB [inQueueX0(half)] ──Cast──→ UB [tmpBuf: src0Fp32(float)] ─┐
                                                                                         ├─ Add(in-place) ──→ UB [tmpBuf: src0Fp32(float)] ──Cast──→ UB [outQueueY(half)] ──DataCopyPad──→ GM [y]
GM [x1] ──DataCopyPad──→ UB [inQueueX1(half)] ──Cast──→ UB [tmpBuf: src1Fp32(float)] ─┘
```

### 1.4 核心计算步骤

**核心计算步骤**：

```
1. CopyIn — 从 GM 搬入 x0, x1 到 UB
2. Compute — 逐元素 Add 计算
3. CopyOut — 从 UB 搬出结果 y 到 GM
```

**分支差异对比**：

| 操作 | FP32 直算 | FP16 直算 | FP16 升精度 |
|------|----------|----------|------------|
| 搬入 | DataCopyPad (float) | DataCopyPad (half) | DataCopyPad (half) |
| 计算 | Add(float, float) | Add(half, half) | Cast→FP32, Add(float, in-place), Cast→FP16 |
| 搬出 | DataCopyPad (float) | DataCopyPad (half) | DataCopyPad (half) |
| UB Buffer 数 | 3 | 3 | 5 |
| 精度 | 精确 | FP16 精度 | 接近 FP32 精度 |

**关键设计要点**：

1. **Buffer 使用**: FP32/FP16 直算分支使用 3 个 Buffer（2 输入 + 1 输出）；FP16 升精度分支使用 5 个 Buffer（2 half 输入 + 1 TBuf 内 2 份 FP32 + 1 half 输出），通过 `Add<float>` in-place 优化节省 1 份 FP32 Buffer
2. **API 选择**: 使用 `Add(dst, src0, src1, count)` 的"tensor 前 n 个数据计算"接口，简洁高效
3. **参数含义**: count 使用有效元素数（curLen），Buffer 大小使用对齐后的 ubFormer
4. **对齐处理**: DataCopyPad 支持 blockLen 非对齐搬运，无需手动 padding

**参数使用规则**：

| 参数位置 | 用有效长度 (curLen) | 用对齐长度 (ubFormer) |
|---------|---------------------|----------------------|
| DataCopyPad blockLen | ✓ | ✗ |
| Add count | ✓ | ✗ |
| Cast count | ✓ | ✗ |
| UB Buffer 大小 | ✗ | ✓ |
| Pipe InitBuffer | ✗ | ✓ |

### 1.5 内存管理（Buffer 规划）

#### FP32 / FP16 直算分支

| Buffer 名称 | 用途 | 大小计算 | TPosition |
|------------|------|---------|-----------|
| inQueueX0 | 输入 x0 | `ubFormer * sizeof(T)` | VECIN |
| inQueueX1 | 输入 x1 | `ubFormer * sizeof(T)` | VECIN |
| outQueueY | 输出 y | `ubFormer * sizeof(T)` | VECOUT |

- **bufferNum** = 3（同时存活的 Buffer 数）
- **总 UB 使用量**: `3 * ubFormer * sizeof(T)`

#### FP16 升精度分支

| Buffer 名称 | 用途 | 大小计算 | TPosition |
|------------|------|---------|-----------|
| inQueueX0 | 输入 x0 (half) | `ubFormer * sizeof(half)` | VECIN |
| inQueueX1 | 输入 x1 (half) | `ubFormer * sizeof(half)` | VECIN |
| tmpBuf | x0/x1 FP32 中间（连续分配） | `2 * ubFormer * sizeof(float)` | VECCALC |
| outQueueY | 输出 y (half) | `ubFormer * sizeof(half)` | VECOUT |

- **bufferNum** = 3（半精度），**K** = 2（FP32 中间 Buffer，Add<float> 支持 in-place）
- **总 UB 使用量**: `3 * ubFormer * sizeof(half) + 2 * ubFormer * sizeof(float)` = `7 * ubFormer` bytes

---

## 2. 架构设计

### 2.1 多核切分策略

采用 EleWise 标准多核切分：将所有维度展平为 dim0（元素总数），均分给多核。

| 项目 | 说明 |
|-----|------|
| 切分维度 | 展平为 1D，按元素线性切分 |
| 单核任务量 | `blockFormer`，对齐到 512 元素 |
| 使用的核数 | 动态计算：`min(ceil(dim0*elemBytes*8/32768), availableCoreNum)` |
| 负载均衡方式 | 等 blockFormer 均分，尾核处理余量 blockTail |

**计算公式**：

```cpp
constexpr int64_t ELEM_ALIGN_FACTOR = 512;   // 多核切分对齐因子
constexpr int64_t MIN_TILING_BITS = 32768;    // 每核最少 4KB（bits）

coreNum = (dim0 * elemBytes * 8 + MIN_TILING_BITS - 1) / MIN_TILING_BITS;
coreNum = min(coreNum, availableCoreNum);

blockFormer = ((dim0 + coreNum - 1) / coreNum + ELEM_ALIGN_FACTOR - 1)
              / ELEM_ALIGN_FACTOR * ELEM_ALIGN_FACTOR;
blockNum    = (dim0 + blockFormer - 1) / blockFormer;
blockTail   = dim0 - (blockNum - 1) * blockFormer;
```

### 2.2 UB 切分策略

| 项目 | 说明 |
|-----|------|
| UB 容量 | 192KB（DAV_2201） |
| 单次处理数据量 | `ubFormer`，按 256B 对齐 |
| 是否需要分 chunk | 是，当 blockFormer > ubFormer 时需多轮 UB 循环 |
| chunk 大小计算公式 | 见下方 |

**FP32 / FP16 直算分支**：

```cpp
constexpr int64_t UB_SIZE = 192 * 1024;       // 192KB
constexpr int64_t ALIGN_256 = 256;             // UB 对齐字节数

int64_t bufferDivisor = 3 * elemBytes;         // bufferNum=3
int64_t maxElemNum = UB_SIZE / bufferDivisor;
int64_t alignFactor = ALIGN_256 / elemBytes;   // FP32:64, FP16:128
int64_t ubFormer = (maxElemNum / alignFactor) * alignFactor;
```

**各 dtype 的 ubFormer 参考值**：

| dtype | elemBytes | bufferNum | maxElemNum | alignFactor | ubFormer | 单次处理量 |
|-------|-----------|-----------|------------|-------------|----------|-----------|
| FP32 | 4 | 3 | 16384 | 64 | 16384 | 64KB |
| FP16 | 2 | 3 | 32768 | 128 | 32768 | 64KB |

**FP16 升精度分支**：

```cpp
// bufferNum=3 份 half + K=2 份 float（Add<float> 支持 in-place，dst 复用 src0Fp32）
int64_t bufferDivisor = 3 * sizeof(half) + 2 * sizeof(float);  // = 14
int64_t maxElemNum = UB_SIZE / bufferDivisor;                   // = 14043
int64_t alignFactor = ALIGN_256 / sizeof(half);                 // = 128
int64_t ubFormer = (maxElemNum / alignFactor) * alignFactor;    // = 14016
```

**FP16 升精度 ubFormer 参考值**：

| 分支 | bufferDivisor | maxElemNum | alignFactor | ubFormer | 单次处理量 |
|------|--------------|------------|-------------|----------|-----------|
| FP16 升精度 (K=2) | 14 | 14043 | 128 | 14016 | ~68KB（含 half+float） |

**UB 循环参数**：

```cpp
ubLoopOfFormerBlock = (blockFormer + ubFormer - 1) / ubFormer;
ubTailOfFormerBlock = blockFormer - (ubLoopOfFormerBlock - 1) * ubFormer;

ubLoopOfTailBlock   = (blockTail + ubFormer - 1) / ubFormer;
ubTailOfTailBlock   = blockTail - (ubLoopOfTailBlock - 1) * ubFormer;
```

### 2.3 分支场景覆盖

| 分支条件 | 处理策略 |
|---------|---------|
| **FP32 dtype** | 直接 Add(float)，3 个 Buffer，无精度损失 |
| **FP16 dtype（精度不敏感）** | 直接 Add(half)，3 个 Buffer |
| **FP16 dtype（精度敏感）** | Cast→FP32→Add(in-place)→Cast→FP16，5 个 Buffer |
| **大 shape** (dim0 > coreNum * ubFormer) | 标准多核+UB 多轮循环 |
| **小 shape** (dim0 < 单核 4KB) | 减少核数，保证每核 ≥ 4KB |
| **非对齐元素数** | DataCopyPad 支持 blockLen 非对齐，Add 使用有效 count |
| **边界: dim0 = 0** | Tiling 阶段拦截，blockNum = 0 |
| **边界: dim0 = 1** | 单元素，1 核处理 |

### 2.4 类别特有设计

#### 2.4.1 EleWise 直算分支（FP32 / FP16 通用）

**适用场景**：FP32 直接计算 或 FP16 非精度敏感场景

**Compute 核心流程伪代码**：

```cpp
// TilingData 包含: blockFormer, blockNum, blockTail,
//                  ubFormer, ubLoopOfFormerBlock, ubTailOfFormerBlock,
//                  ubLoopOfTailBlock, ubTailOfTailBlock

__aicore__ inline void Process()
{
    bool isLastBlock = (GetBlockIdx() == blockNum - 1);
    int64_t curBlockLen = isLastBlock ? blockTail : blockFormer;
    int64_t loopNum = isLastBlock ? ubLoopOfTailBlock : ubLoopOfFormerBlock;
    int64_t tailNum = isLastBlock ? ubTailOfTailBlock : ubTailOfFormerBlock;
    int64_t offset = GetBlockIdx() * blockFormer;

    for (int64_t i = 0; i < loopNum; i++) {
        int64_t curLen = (i == loopNum - 1) ? tailNum : ubFormer;

        // CopyIn
        LocalTensor<T> x0Local = inQueueX0.AllocTensor<T>();
        LocalTensor<T> x1Local = inQueueX1.AllocTensor<T>();
        DataCopyPad(x0Local, x0Global[offset], {1, static_cast<uint32_t>(curLen * sizeof(T)), 0, 0, 0}, {false, 0, 0, 0});
        DataCopyPad(x1Local, x1Global[offset], {1, static_cast<uint32_t>(curLen * sizeof(T)), 0, 0, 0}, {false, 0, 0, 0});
        inQueueX0.EnQue(x0Local);
        inQueueX1.EnQue(x1Local);

        // Compute
        x0Local = inQueueX0.DeQue<T>();
        x1Local = inQueueX1.DeQue<T>();
        LocalTensor<T> yLocal = outQueueY.AllocTensor<T>();
        Add(yLocal, x0Local, x1Local, static_cast<int32_t>(curLen));
        outQueueY.EnQue<T>(yLocal);
        inQueueX0.FreeTensor(x0Local);
        inQueueX1.FreeTensor(x1Local);

        // CopyOut
        yLocal = outQueueY.DeQue<T>();
        DataCopyPad(yGlobal[offset], yLocal, {1, static_cast<uint32_t>(curLen * sizeof(T)), 0, 0, 0});
        outQueueY.FreeTensor(yLocal);

        offset += ubFormer;
    }
}
```

**Buffer 需求**：

| Buffer 名称 | 用途 | 大小计算 |
|------------|------|---------|
| inQueueX0 | 输入 x0 | `ubFormer * sizeof(T)` |
| inQueueX1 | 输入 x1 | `ubFormer * sizeof(T)` |
| outQueueY | 输出 y | `ubFormer * sizeof(T)` |

#### 2.4.2 FP16 升精度分支

**适用场景**：FP16 精度敏感场景，需要规避"大数吃小数"问题

**Compute 核心流程伪代码**：

```cpp
__aicore__ inline void ProcessFP16Upgrade()
{
    bool isLastBlock = (GetBlockIdx() == blockNum - 1);
    int64_t curBlockLen = isLastBlock ? blockTail : blockFormer;
    int64_t loopNum = isLastBlock ? ubLoopOfTailBlock : ubLoopOfFormerBlock;
    int64_t tailNum = isLastBlock ? ubTailOfTailBlock : ubTailOfFormerBlock;
    int64_t offset = GetBlockIdx() * blockFormer;

    for (int64_t i = 0; i < loopNum; i++) {
        int64_t curLen = (i == loopNum - 1) ? tailNum : ubFormer;

        // CopyIn (half)
        LocalTensor<half> x0Local = inQueueX0.AllocTensor<half>();
        LocalTensor<half> x1Local = inQueueX1.AllocTensor<half>();
        DataCopyPad(x0Local, x0Global[offset], {1, static_cast<uint32_t>(curLen * sizeof(half)), 0, 0, 0}, {false, 0, 0, 0});
        DataCopyPad(x1Local, x1Global[offset], {1, static_cast<uint32_t>(curLen * sizeof(half)), 0, 0, 0}, {false, 0, 0, 0});
        inQueueX0.EnQue(x0Local);
        inQueueX1.EnQue(x1Local);

        // Compute: Cast → Add(in-place) → Cast
        x0Local = inQueueX0.DeQue<half>();
        x1Local = inQueueX1.DeQue<half>();

        // K=2 FP32 中间 Buffer：Add<float> 支持 dst/src 别名，dst 复用 src0Fp32
        auto src0Fp32 = tmpBuf.Get<float>(ubFormer);
        auto src1Fp32 = src0Fp32[ubFormer];

        Cast(src0Fp32, x0Local, RoundMode::CAST_NONE, static_cast<uint32_t>(curLen));   // half → float
        Cast(src1Fp32, x1Local, RoundMode::CAST_NONE, static_cast<uint32_t>(curLen));   // half → float
        Add(src0Fp32, src0Fp32, src1Fp32, static_cast<int32_t>(curLen));                // float add, in-place

        LocalTensor<half> yLocal = outQueueY.AllocTensor<half>();
        Cast(yLocal, src0Fp32, RoundMode::CAST_ROUND, static_cast<uint32_t>(curLen));    // float → half

        outQueueY.EnQue<half>(yLocal);
        inQueueX0.FreeTensor(x0Local);
        inQueueX1.FreeTensor(x1Local);

        // CopyOut (half)
        yLocal = outQueueY.DeQue<half>();
        DataCopyPad(yGlobal[offset], yLocal, {1, static_cast<uint32_t>(curLen * sizeof(half)), 0, 0, 0});
        outQueueY.FreeTensor(yLocal);

        offset += ubFormer;
    }
}
```

**Buffer 需求**：

| Buffer 名称 | 用途 | 大小计算 |
|------------|------|---------|
| inQueueX0 | 输入 x0 (half) | `ubFormer * sizeof(half)` |
| inQueueX1 | 输入 x1 (half) | `ubFormer * sizeof(half)` |
| tmpBuf | x0 FP32 + x1 FP32（连续分配） | `2 * ubFormer * sizeof(float)` |
| outQueueY | 输出 y (half) | `ubFormer * sizeof(half)` |

> **in-place 优化**：`Add<float>` 支持 dst 与 src 别名（`api-arithmetic.md` 场景3），dst 复用 src0Fp32，因此 K=2 份 FP32 即可（从 TBuf 连续分配 `2 * ubFormer * sizeof(float)`）。

---

## 3. TilingData 结构

```cpp
struct AddTilingData {
    int64_t dim0;                   // 元素总数量
    int32_t coreNum;                // 实际使用核数
    int64_t blockFormer;            // 每核基础元素数（512 对齐）
    int64_t blockNum;               // 总 block 数
    int64_t blockTail;              // 尾核元素数
    int64_t ubFormer;               // UB 单次处理元素数（256B 对齐）
    int64_t ubLoopOfFormerBlock;    // 首核 UB 循环次数
    int64_t ubTailOfFormerBlock;    // 首核 UB 尾部元素数
    int64_t ubLoopOfTailBlock;      // 尾核 UB 循环次数
    int64_t ubTailOfTailBlock;      // 尾核 UB 尾部元素数
};
```

---

## 4. 精度策略

### 4.1 精度标准（社区标准）

| dtype | Threshold | MARE 阈值 | 说明 |
|-------|-----------|----------|------|
| FP32 | 2^-13 ≈ 0.000122 | 10 * Threshold ≈ 0.00122 | 高精度 |
| FP16 | 2^-10 ≈ 0.000977 | 10 * Threshold ≈ 0.00977 | 半精度 |

### 4.2 策略选择

| 分支 | 精度保障 | 说明 |
|------|---------|------|
| FP32 直算 | 自然满足 FP32 Threshold | float 精度足够 |
| FP16 直算 | 满足 FP16 Threshold | Add(half) 精度达标 |
| FP16 升精度 | 接近 FP32 精度 | 规避"大数吃小数" |

### 4.3 Golden 参考实现

CPU 侧使用 FP64（double）计算 golden，与 NPU 输出按 dtype 对应 Threshold 比对。

---

## 5. 确认清单

- [x] 多核切分策略已确定 — EleWise 展平切分，512 对齐，最小 4KB/核
- [x] UB 切分策略已确定 — 256B 对齐，3 Buffer（直算）/ 5 Buffer（升精度，K=2）
- [x] Buffer 规划已完成 — 3 类分支各有详细 Buffer 规划
- [x] 分支场景已覆盖 — FP32 直算 / FP16 直算 / FP16 升精度 / 大小 shape / 对齐/非对齐
- [x] API 已全部验证 — Add ✅ / Adds ✅ / DataCopyPad ✅ / Cast ✅
- [x] 精度策略已确定 — 社区标准，FP16 可选升精度

# Abs 算子技术设计文档

---

## 0. 概述

### 0.0 需求类型判断

**特定用例**：用户明确指定 shape=[1,128], dtype=float16。

### 0.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | abs |
| 算子类别 | Elementwise（逐元素） |
| 需求类型 | 特定用例（shape=[1,128], dtype=float16） |
| 支持数据类型 | half (float16) |
| 支持芯片 | Atlas A2 训练/推理系列（Ascend910B） |
| 特殊约束 | 无 |

---

## 1. 算子设计

### 1.1 数学公式

```
输入: x - shape=[1, 128], dtype=half
输出: y - shape=[1, 128], dtype=half

数学公式:
y[i] = |x[i]|, i = 0, 1, ..., 127
```

### 1.2 API 映射

| 数学操作 | 对应 API | 关键参数 | 数据布局 | 官方文档 |
|---------|---------|---------|---------|---------|
| 逐元素取绝对值 | `AscendC::Abs` | `dst, src, count` | 连续 1D, 32B 对齐 | [Abs.md](../../../asc-devkit/docs/api/context/Abs.md) |
| GM → UB 搬运 | `AscendC::DataCopyPad` | `blockCount=1, blockLen=256B` | GM 连续 → UB 连续 | [api-datacopy](../../.opencode/skills/ascendc-api-best-practices/references/api-datacopy.md) |
| UB → GM 搬运 | `AscendC::DataCopyPad` | `blockCount=1, blockLen=256B` | UB 连续 → GM 连续 | [api-datacopy](../../.opencode/skills/ascendc-api-best-practices/references/api-datacopy.md) |

#### 1.2.1 API 语义验证

| API | 数据布局 | 功能需求 | API选择 | 限制条件 | 匹配 | 文档 |
|-----|---------|---------|---------|---------|-----|------|
| Abs | 连续 1D LocalTensor, 32B 对齐 | 逐元素取绝对值, half 类型, count=128 | `Abs<half>(dst, src, count)` | dst/src 必须 32B 对齐; Atlas A2 支持 half | ✅ | [Abs.md](../../../asc-devkit/docs/api/context/Abs.md) |
| DataCopyPad (CopyIn) | GM 连续 → UB 连续, blockLen=256B | 128 个 half 元素 (256B) 从 GM 搬到 UB | `DataCopyPad(local, gm, {1, 256, 0, 0}, {false, 0, 0, 0})` | blockLen 单位为字节; 256B = 32B × 8, 满足对齐 | ✅ | [api-datacopy](../../.opencode/skills/ascendc-api-best-practices/references/api-datacopy.md) |
| DataCopyPad (CopyOut) | UB 连续 → GM 连续, blockLen=256B | 128 个 half 元素 (256B) 从 UB 搬到 GM | `DataCopyPad(gm, local, {1, 256, 0, 0})` | CopyOut 自动处理非对齐 | ✅ | [api-datacopy](../../.opencode/skills/ascendc-api-best-practices/references/api-datacopy.md) |

**验证清单**：

- [x] 1. 数据布局确认：连续 1D 张量，128 × 2B = 256B，满足 32B 对齐
- [x] 2. 功能需求明确：逐元素取绝对值，half → half
- [x] 3. 已查阅官方文档：`asc-devkit/docs/api/context/Abs.md`、`Abs-15.md`（Reg 级 API，仅 950PR/DT，不适用）、`abs-1.md`（标量 abs，不适用）
- [x] 4. 匹配验证：`Abs(dst, src, count)` 签名支持 half，A2 平台支持，32B 对齐满足
- [x] 5. 已记录验证过程

**API 版本选择说明**：

| 变体文档 | 适用范围 | 选择 |
|---------|---------|------|
| `Abs.md` | Atlas A2/A3, 支持 half/float | ✅ **选择此版本** |
| `Abs-15.md` | 仅 Ascend 950PR/DT, Reg 级编程 | ❌ 不适用 |
| `abs-1.md` | 标量 abs, 单值计算 | ❌ 不适用（需要 tensor 级批量计算） |

### 1.3 数据流

```
输入 x (Global Tensor, GM)
    ↓ DataCopyPad (MTE2, 256B)
输入 x (Local Tensor, UB / VECIN)
    ↓ AscendC::Abs (Vector, count=128)
输出 y (Local Tensor, UB / VECOUT)
    ↓ DataCopyPad (MTE3, 256B)
输出 y (Global Tensor, GM)
```

**流水线同步机制**：使用 TQue 的 EnQue/DeQue 队列同步（非 PipeBarrier），确保 MTE2/MTE3 与 Vector 操作的正确时序。

### 1.4 核心计算步骤

**核心计算步骤**：
```
1. CopyIn  - DataCopyPad 从 GM[progress * tileLength] 搬入 tileLength 个 half 到 UB (VECIN)
2. Compute - AscendC::Abs 对 tileLength 个 half 逐元素取绝对值
3. CopyOut - DataCopyPad 将 tileLength 个 half 从 UB (VECOUT) 搬出到 GM[progress * tileLength]
以上步骤循环 tileNum × BUFFER_NUM 次，Double Buffer 自动轮转实现流水并行
```

**关键设计要点**：
1. **Buffer 使用**：仅需 inQueueX（输入）和 outQueueY（输出），无中间计算 Buffer
2. **API 选择**：使用 `Abs(dst, src, count)` 前n个数据计算接口，最简单直接
3. **数据量**：128 × 2B = 256B，满足 32B 对齐，无需 padding 处理
4. **同步机制**：EnQue/DeQue 队列同步，支持 Double Buffer 流水并行

### 1.5 内存管理(Buffer 规划)

| Buffer 名称 | 用途 | 大小计算 | TPosition |
|------------|------|---------|-----------|
| inQueueX | 输入数据缓冲 | tileLength × sizeof(half) = 64 × 2B = 128B × 2 (Double Buffer) = **256B** | VECIN |
| outQueueY | 输出数据缓冲 | tileLength × sizeof(half) = 64 × 2B = 128B × 2 (Double Buffer) = **256B** | VECOUT |

**总 UB 使用量**: 256B + 256B = **512B**

> 远低于 UB 容量限制（A2: 192KB），资源充裕。

---

## 2. 架构设计

### 2.1 多核切分策略

| 项目 | 说明 |
|-----|------|
| 切分维度 | 按元素总数在多核间均分 |
| 单核任务量 | blockLength = totalLength / GetBlockNum() |
| 使用的核数 | **动态计算**：根据 totalLength 和可用核数确定。当前 shape [1,128] 总量仅 128 个元素，单核即可处理 |
| 负载均衡方式 | 均分 blockLength 给各核，每核内部再按 tileLength 切分 tile 循环处理 |

**当前场景分析**：
- totalLength = 128, blockNum = 1
- blockLength = 128 / 1 = 128
- tileNum = 1, tileLength = 128 / 1 / 2 = 64
- loopCount = tileNum × BUFFER_NUM = 2
- 数据量极小，单核 2 次迭代完成

### 2.2 UB 切分策略

| 项目 | 说明 |
|-----|------|
| UB 容量 | 192KB (Atlas A2) |
| 单次处理数据量 | tileLength = blockLength / tileNum / BUFFER_NUM = 128 / 1 / 2 = 64 元素 = 128B |
| 是否需要分 chunk | **否**。64 个 half = 128B，远小于 UB 容量，单次全部处理 |
| chunk 大小计算公式 | N/A（无需分 chunk） |

### 2.3 分支场景覆盖

| 分支条件 | 处理策略 |
|---------|---------|
| 数据类型 | 当前需求仅 half，无需分支 |
| 大 shape | 按 tileLength 分 tile 循环处理，Double Buffer 自动轮转（loopCount = tileNum × BUFFER_NUM） |
| 小 shape | 当前 [1,128] 即为小 shape，单核 2 次迭代完成 |
| 对齐 | tileLength = 64，64 × 2B = 128B = 32B × 4，**天然 32B 对齐**，无需特殊处理 |
| 非对齐 | 当前场景不涉及。若未来扩展，使用 DataCopyPad + isPad 自动处理 |
| 尾 tile | 当前场景 blockLength 可被 tileNum × BUFFER_NUM 整除，无尾 tile。若非整除场景，CopyIn/CopyOut 根据 progress 判断并调整 blockLen |
| 边界情况 | 输入含 0、正数、负数、FP16 最小/最大值 |

### 2.4 类别特有设计

#### 2.4.1 Elementwise 单分支（Abs）

**适用场景**：所有 abs 逐元素计算场景，当前仅 half 类型。

**Tiling 结构体定义**（Host 与 Kernel 的数据契约）：

```cpp
struct AbsTilingData {
    uint32_t totalLength;   // 总元素数
    uint32_t tileNum;       // 每核 tile 分块数
};
```

**Kernel 入口函数签名**：

```cpp
__global__ __vector__ void abs_custom(GM_ADDR x, GM_ADDR y, AbsTilingData tiling);
```

**Host 侧 Tiling 计算逻辑**（参考）：
- `blockNum` = min(availableCoreNum, ceil(totalLength / minTileSize))
- `tileNum` = ceil(totalLength / blockNum / tileLength)
- 当前 shape=[1,128]：blockNum=1, tileNum=1

**Compute 核心流程伪代码**（参考 `asc-devkit/examples/.../add.asc` 官方模板）：

```cpp
// Abs 算子 - 核心计算流程
// 单输入单输出，无中间 Buffer
// 参考模板：asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc

constexpr uint32_t BUFFER_NUM = 2;  // Double Buffer 深度

// ========== Init ==========
blockLength = totalLength / GetBlockNum();        // 多核均分
tileNum = tiling.tileNum;
tileLength = blockLength / tileNum / BUFFER_NUM;  // Double Buffer 切分

// GM 多核偏移：每个核只访问自己负责的数据段
xGm.SetGlobalBuffer((__gm__ half *)x + blockLength * GetBlockIdx(), blockLength);
yGm.SetGlobalBuffer((__gm__ half *)y + blockLength * GetBlockIdx(), blockLength);

// Double Buffer: depth=2 以支持 MTE2/Vector 流水并行
// 当前 128 元素单 tile 场景下无实际并行收益，但保留以支持未来扩展
pipe->InitBuffer(inQueueX,  BUFFER_NUM, tileLength * sizeof(half));
pipe->InitBuffer(outQueueY, BUFFER_NUM, tileLength * sizeof(half));

// ========== Process ==========
int32_t loopCount = tileNum * BUFFER_NUM;
for (int32_t i = 0; i < loopCount; i++) {
    CopyIn(i);    // progress = i
    Compute(i);
    CopyOut(i);
}

// ========== CopyIn ==========
void CopyIn(int32_t progress) {
    LocalTensor<half> xLocal = inQueueX.AllocTensor<half>();
    DataCopyPad(xLocal, xGm[progress * tileLength],
                {1, (uint16_t)(tileLength * sizeof(half)), 0, 0},
                {false, 0, 0, 0});
    inQueueX.EnQue(xLocal);
}

// ========== Compute ==========
void Compute(int32_t progress) {
    LocalTensor<half> xIn = inQueueX.DeQue<half>();
    LocalTensor<half> yLocal = outQueueY.AllocTensor<half>();
    Abs(yLocal, xIn, tileLength);  // count 类型 int32_t 与 API 签名一致
    outQueueY.EnQue(yLocal);
    inQueueX.FreeTensor(xIn);
}

// ========== CopyOut ==========
void CopyOut(int32_t progress) {
    LocalTensor<half> yOut = outQueueY.DeQue<half>();
    DataCopyPad(yGm[progress * tileLength], yOut,
                {1, (uint16_t)(tileLength * sizeof(half)), 0, 0});
    outQueueY.FreeTensor(yOut);
}
```

**设计说明**：
1. **多核偏移**：Init 中通过 `SetGlobalBuffer + GetBlockIdx()` 实现多核数据隔离，CopyIn/CopyOut 通过 `progress * tileLength` 实现 tile 级偏移
2. **Double Buffer**：`loopCount = tileNum * BUFFER_NUM`，每次处理 `tileLength`（= blockLength / tileNum / BUFFER_NUM），通过队列自动轮转实现 ping-pong
3. **类型安全**：progress 和 count 使用 `int32_t`，与 Abs API 签名 `const int32_t& count` 一致
4. **尾 tile 处理**：当前场景 blockLength 可被 tileNum × BUFFER_NUM 整除，无尾 tile。若未来扩展需处理非整除场景，在 CopyIn/CopyOut 中根据 progress 判断是否为最后一次迭代并调整 blockLen

**当前场景数值验证**：
- totalLength=128, blockNum=1, tileNum=1
- blockLength = 128 / 1 = 128
- tileLength = 128 / 1 / 2 = 64
- loopCount = 1 × 2 = 2
- 每次处理 64 个 half = 128B（32B × 4，满足对齐）

**Buffer 需求**：

| Buffer 名称 | 用途 | 大小计算 |
|------------|------|---------|
| inQueueX (depth=2) | 输入搬运缓冲 | 64 × 2B × 2 = 256B |
| outQueueY (depth=2) | 输出搬运缓冲 | 64 × 2B × 2 = 256B |
| **总计** | | **512B** |

---

## 3. 确认清单

- [x] 多核切分策略已确定（动态核数，当前单核即可）
- [x] UB 切分策略已确定（单 tile 处理，无 chunk 分割）
- [x] Buffer 规划已完成（inQueueX + outQueueY，共 512B）
- [x] 分支场景已覆盖（仅 half 类型，对齐场景，无分支需求）
- [x] 类别特有设计已完成（Elementwise 单分支，伪代码已包含）
- [x] 所有 API 已通过文档验证（Abs ✅, DataCopyPad ✅）

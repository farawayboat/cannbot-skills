# UB/TBuf 常驻复用与 Bank 冲突规避优化设计

## 1. 优化目标

在 Vector 算子中，小尺寸参数（weight、gamma、scale）或跨迭代状态（累加器、递推结果）若每个 tile/loop 都重复从 GM 搬运，会造成大量冗余 MTE2 开销。本优化通过将这类数据常驻 UB/TBuf，在循环外一次初始化、循环内片上读写，**消除重复搬运**。同时，通过地址分配优化和计算逻辑调整**规避 UB bank 冲突**，避免 Vector 计算性能退化。

| 指标 | naive | optimized | 收益 |
|------|-------|-----------|------|
| 参数搬运次数 | 每 tile/loop 1 次 | Process 生命周期仅 1 次 | 搬运次数降低 N 倍（N=tile/loop 数） |
| 临时 buffer 总量 | `sum(stage_buffers)` | `max(concurrent_buffers)` | UB 占用降低 30-60% |
| Vector 单 Repeat 周期 | 8 拍（bank 冲突） | 1-2 拍（无冲突） | 计算速度提升 4-8 倍 |
| 代码复杂度 | 低 | 中（需生命周期管理） | 常驻 buffer + 分区 offset |

> 适用算子族：`elementwise`（`rms_norm`、`layer_norm`、`conv1d`、`aggregate_hidden` 等含小参数或跨迭代状态的算子）。

## 2. 架构概览

### 2.1 常驻复用 vs 分时复用

| 策略类型 | 数据生命周期 | 复用方式 | 典型场景 |
|---------|------------|---------|---------|
| **常驻复用（P81）** | 跨整个 Process 或多层循环 | 循环外搬入，循环内只读/读写 | weight、gamma、scale 小参数 |
| **分时复用（P85）** | 单次 Process 内多阶段串行 | 前一阶段结束，后一阶段覆盖 | RmsNorm→RoPE、SoftMax→后处理 |

### 2.2 UB Bank 结构

```
UB (192KB) = 48 bank × 4KB
           = 16 bank group × 3 bank/group

Bank Conflict 条件：同一 bank group 内并发读写
Impact：单 Repeat 从 1 拍 → 8 拍
```

### 2.3 数据流 — 常驻复用

```
GM ──[MTE2, 一次]──→ UB(weightFp32) ──[循环内只读]──→ Vector Compute
                             ↑
                        常驻 TBuf/VECCALC
                        全程不复用 GM
```

### 2.4 数据流 — 分时复用（Zone Reuse）

```
阶段 1: RmsNorm
  zone0 ──[xLocalFp32]────┐
  zone1 ──[xSquareLocal]──┼──→ 阶段 1 结束，zone0/zone1/zone2 数据失效
  zone2 ──[xSumLocal]─────┘

阶段 2: RoPE
  zone0 ──[ropeCosLocal]──┐──→ 复用阶段 1 的 zone0/zone1/zone2
  zone1 ──[ropeSinLocal]──┤
  zone2 ──[tempLocal]─────┘
```

## 3. 关键参数配置

```cpp
// 常驻复用参数
struct ResidentBufferConfig {
    uint32_t paramSize;       // 常驻参数元素数（如 hidden_size）
    uint32_t computePrecision; // 计算精度：FP16=2, FP32=4 bytes
};

// 分时复用参数
struct ZoneReuseConfig {
    uint32_t zone0Size;       // 阶段 1 临时 buffer 大小
    uint32_t zone1Size;       // 阶段 2 临时 buffer 大小
    uint32_t zone2Size;       // 阶段 3 临时 buffer 大小
};

// Bank 冲突规避参数
struct BankConflictConfig {
    uint32_t dataSize;        // 数据大小（字节）
    uint32_t paddingSize;     // Padding 大小（通常为 256B）
};
```

### 3.1 参数选取原则

| 参数 | 典型值 | 说明 |
|------|--------|------|
| `paramSize` | 64 / 128 / 576 / 1024 | head_dim 或 hidden_size |
| `paddingSize` | 256 | 使相邻 buffer 错开 bank group |
| `zoneOffset` | `rows * headSize` | 按数据量对齐划分 zone |

## 4. 核心计算循环

### 4.1 naive 版本（优化前）

**参数每 tile 重复搬运：**
```cpp
for (int64_t bIdx = 0; bIdx < baseB; ++bIdx) {
    for (int64_t sIdx = 0; sIdx < baseS; ++sIdx) {
        // 每次 loop 都从 GM 搬运 weight
        LocalTensor<half> weightLocal = inQueueW.AllocTensor<half>();
        DataCopyPad(weightLocal, weightGm, copyParams);
        Cast(weightFp32, weightLocal, RoundMode::CAST_NONE, alignBaseH);
        Compute(xLocalFp32, weightFp32, ...);
        inQueueW.FreeTensor(weightLocal);
    }
}
```

**分时复用反例 — 独立分配：**
```cpp
// 各阶段独立 buffer，总量 = sum
pipe.InitBuffer(rmsBuf0, 1, zoneSize);
pipe.InitBuffer(rmsBuf1, 1, zoneSize);
pipe.InitBuffer(rmsBuf2, 1, zoneSize);
pipe.InitBuffer(ropeCosBuf, 1, zoneSize);
pipe.InitBuffer(ropeSinBuf, 1, zoneSize);
// 总量 = 5 × zoneSize
```

**Bank 冲突反例 — 连续分配：**
```cpp
// 连续分配导致同一 bank group
pipe.InitBuffer(xBuf, 1, dataSize);   // bank group 0
pipe.InitBuffer(yBuf, 1, dataSize);   // bank group 0（冲突！）
pipe.InitBuffer(zBuf, 1, dataSize);   // bank group 0（冲突！）

// 跳读连续写，blk_stride=16
Adds(dst, src, scalar, MASK, 1, {1, 16, 1, 16});  // 8 DataBlock 同 group
```

### 4.2 optimized 版本（优化后）

**常驻复用 — Process 入口搬入，循环内只读：**
```cpp
__aicore__ inline void Process() {
    // 阶段 0：一次搬入 + Cast，常驻 UB
    LocalTensor<float> weightFp32 = this->inQueueW.AllocTensor<float>();
    DataCopyPad(weightLocal, weightGm, copyParams, padParams);
    Cast(weightFp32, weightLocal, RoundMode::CAST_NONE, alignBaseH);

    // 阶段 1~N：循环内只读常驻 weightFp32
    for (int64_t bIdx = 0; bIdx < baseB; ++bIdx) {
        for (int64_t sIdx = 0; sIdx < baseS; ++sIdx) {
            Compute(xLocalFp32, weightFp32, y0Fp32, y1Fp32, y2Fp32);
        }
    }
    this->inQueueW.FreeTensor(weightFp32);
}
```

**分时复用 — Zone 划分：**
```cpp
// 单块 TBuf 划分为多 zone
int64_t xLocalFp32Offset = 0;
int64_t xSquareLocalOffset = rows * headSize;
int64_t xSumLocalOffset = rows * headSize * 2;

LocalTensor<float> xLocalFp32 = wsLocal[xLocalFp32Offset];
LocalTensor<float> xSquareLocal = wsLocal[xSquareLocalOffset];
LocalTensor<float> xSumLocal = wsLocal[xSumLocalOffset];

// 阶段 1：使用 zone0/1/2
RmsNorm(xLocalFp32, xSquareLocal, xSumLocal, ...);

// 阶段 2：复用 zone0/1/2 做 RoPE
LocalTensor<float> ropeCosLocal = wsLocal[xLocalFp32Offset];
LocalTensor<float> ropeSinLocal = wsLocal[xSquareLocalOffset];
RoPE(ropeCosLocal, ropeSinLocal, ...);
```

**Bank 冲突规避 — Padding 错开：**
```cpp
// 正例：x 多申请 256 字节，使 y/z 错开 bank group
pipe.InitBuffer(xBuf, 1, dataSize + 256);  // 额外 256B padding
pipe.InitBuffer(yBuf, 1, dataSize);
pipe.InitBuffer(zBuf, 1, dataSize);
```

**Bank 冲突规避 — 连续读跳写：**
```cpp
// 正例：连续读跳写，读操作连续不冲突
Adds(dst, src, scalar, MASK, 1, {16, 1, 16, 1});  // 读连续，写跳步
```

## 5. 从 naive 到 ub_resident 的关键修改点

| 修改项 | naive（优化前） | ub_resident（优化后） |
|--------|---------------|---------------------|
| 参数搬运 | 每 tile/loop 重复 MTE2 | Process 入口一次搬入，常驻 UB |
| 临时 buffer 总量 | `sum(stage_buffers)`（独立分配） | `max(concurrent_buffers)`（分区复用） |
| UB 地址分配 | 连续分配，无 padding | 256B padding 错开 bank group |
| Vector stride | 跳读连续写（blk_stride=16） | 连续读跳写（blk_stride=1） |
| 数据生命周期 | 每阶段独立 buffer | 串行阶段复用同一物理空间 |

## 6. 注意事项 / 约束

1. **常驻 buffer 压缩主数据 tile 空间**：常驻 buffer 会长期占用 UB，需确保剩余空间仍可容纳主数据 tile、双缓冲和临时计算空间。

2. **TBuf/VECCALC 不受队列同步保护**：需要手动使用 PipeBarrier 或明确阶段边界保证一致性。

3. **分时复用需严格串行边界**：各阶段必须具备严格的串行边界，错误判断生命周期会导致后续阶段覆盖仍在使用的数据。

4. **Bank 冲突规避需理解 UB 结构**：UB 划分为 48 个 bank（16 个 group，每组 3 个 bank），每 bank 4KB。

5. **Padding 增加 UB 占用**：256B padding 虽然小，但多个 buffer 累积后需计入总 UB 预算。

6. **后续阶段重叠流水时需重算 zone**：若后续优化把串行阶段改造成重叠流水，原有 zone reuse 方案可能失效。

## 7. 实施常见问题与解决方案

| 问题 | 根因 | 解决方案 |
|------|------|---------|
| 常驻 buffer 后 UB 溢出 | 常驻 buffer + 主 tile + 双缓冲超预算 | 减小 tile_size 或常驻 buffer 大小；精确计算 UB 预算 |
| 分时复用数据被覆盖 | 阶段边界判断错误 | 确保前一阶段完全结束后再覆盖；使用 PipeBarrier 明确边界 |
| Vector 性能仍低 | bank 冲突未解决 | 检查 blk_stride 是否为 16 倍数；使用 padding 错开 bank group |
| 累加器精度不足 | FP16 累加溢出 | 常驻累加器使用 FP32 精度 |

## 8. 选型决策与自检清单

### 8.1 选型决策

```
if (算子包含小尺寸参数 weight/gamma/scale 且跨 loop 不变):
    → 启用常驻复用（P81）：Process 入口搬入，循环内只读
elif (算子包含多阶段串行计算，临时 buffer 生命周期不重叠):
    → 启用分时复用（P85）：单块 TBuf 分区，阶段间覆盖
elif (Profiling 显示 Vector 计算时间异常高):
    → 启用 bank 冲突规避（P65）：padding 错开 或 连续读跳写
else:
    → 标准分配即可
```

### 8.2 自检清单

- [ ] 常驻 buffer 大小 + 主 tile + 双缓冲 ≤ UB 容量
- [ ] 分时复用各阶段有严格的串行边界（PipeBarrier）
- [ ] Bank 冲突规避：相邻 buffer 间隔 ≥ 256B 或 不在同一 bank group
- [ ] Vector API 的 blk_stride 避免为 16 倍数（8 DataBlock 同 group）
- [ ] 累加器/递推状态使用 FP32 精度
- [ ] 验证通过：与 naive 实现对比，结果一致

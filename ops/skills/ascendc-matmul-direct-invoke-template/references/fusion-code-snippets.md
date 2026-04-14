# 融合算子实战代码片段 (Fusion Code Snippets)

本文档提供经过验证的融合算子核心代码片段，可直接用于 `matmul-fused-kernel-dev` 子 Agent 的开发参考。

## 1. AIC 侧：L0C→UB Fixpipe 标准写法

**位置**：`BlockMmadFused::operator()` 末尾
**说明**：将 L0C 结果搬运到 UB offset 0，并通知 AIV。

```cpp
// 1. 创建 UB Tensor (固定 offset 0)
auto layoutUB = AscendC::Te::MakeNDLayout<float>(curM, curN);
auto ubTensor = AscendC::Te::MakeTensor(
    AscendC::Te::MakeUBmemPtr<float>(0), layoutUB);

// 2. L0C → UB Copy
auto CopyL0C2UB = AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2UB{});
AscendC::Te::Copy(CopyL0C2UB, ubTensor, tensorL0C,
    AscendC::Te::FixpipeParams{FINAL_ACCUMULATION});

// 3. CV 同步：通知 AIV 数据就绪
if ASCEND_IS_AIC {
    countId_ = count_ / COUNT_ID_MAX % COUNT_FLAG;
    AscendC::CrossCoreSetFlag<4, PIPE_FIX>(AIC_SYNC_AIV_FLAG + countId_);

    // 等待 AIV 消费完成
    AscendC::CrossCoreWaitFlag<4, PIPE_FIX>(AIV_SYNC_AIC_FLAG + countId_);
    count_++;
}
```

**关键约束**：
- `ubTensor` 必须使用 `MakeUBmemPtr<float>(0)` 创建。
- `FixpipeParams` 通常传 `{FINAL_ACCUMULATION}`。
- `count_` 必须在每次 tile 迭代后递增。

---

## 2. AIV 侧：Eltwise 计算标准写法

**位置**：`BlockEpilogueMxfp8Eltwise::Run()`
**说明**：使用传统 AscendC API 从 UB 读取数据并执行 Add/Mul。

```cpp
// 1. 等待 AIC 完成 L0C→UB
AscendC::CrossCoreWaitFlag<4, PIPE_V>(AIC_SYNC_AIV_FLAG + countId);

// 2. 创建 LocalTensor 指向 UB offset 0 (L0C 数据)
LocalTensor<float> cLocal(TPosition::VECIN, 0, totalElements);

// 3. 加载 x3 从 GM 到 UB (Eltwise 输入)
GlobalTensor<EltwiseType> gmX3Global;
gmX3Global.SetGlobalBuffer(gmX3, m * n);
LocalTensor<EltwiseType> x3Local(TPosition::VECIN, ubEltwiseOffset, totalElements);
DataCopy(x3Local, gmX3Global[rowOffset * n], bf16CopyLen);
PipeBarrier<PIPE_V>();

// 4. 转换 x3 到 Float 并计算
LocalTensor<float> x3Float(TPosition::VECIN, ubEltwiseOffset, totalElements);
Cast(x3Float, x3Local, RoundMode::CAST_NONE, totalElements);
PipeBarrier<PIPE_V>();

if constexpr (OpType == FusionOpType::ADD) {
    Add(cLocal, cLocal, x3Float, totalElements);
} else if constexpr (OpType == FusionOpType::MUL) {
    Muls(cLocal, cLocal, x3Float, totalElements); // 注意：确认 Muls 支持 Tensor 乘
}
PipeBarrier<PIPE_V>();

// 5. Cast 输出到 BF16
LocalTensor<OutputType> castOut(TPosition::VECIN, ubCastOffset, totalElements);
Cast(castOut, cLocal, RoundMode::CAST_RINT, totalElements);
PipeBarrier<PIPE_V>();

// 6. 写回 GM
GlobalTensor<OutputType> gmOutGlobal;
gmOutGlobal.SetGlobalBuffer(gmCOut, m * n);
DataCopy(gmOutGlobal[rowOffset * n], castOut, bf16CopyLen);
PipeBarrier<PIPE_V>();

// 7. 通知 AIC 消费完成
AscendC::CrossCoreSetFlag<4, PIPE_MTE3>(AIV_SYNC_AIC_FLAG + countId);
```

**关键约束**：
- **必须使用 `TPosition::VECIN`**：AIV 侧向量计算必须使用传统 API，不能使用 `Te::LocalTensor`。
- **UB Offset 对齐**：`cLocal` 固定 offset 0，`x3Local` 和 `castOut` 使用 Tiling 计算的静态 offset。
- **PipeBarrier**：每次 DataCopy/Cast/Add 后必须同步。

---

## 3. CV 同步 Flag 分配标准

**位置**：`fusion_op_types.h` 或头文件常量定义

```cpp
// CV sync constants for fusion mode
constexpr int16_t AIC_SYNC_AIV_FLAG = 8;   // AIC → AIV: L0C ready
constexpr int16_t AIV_SYNC_AIC_FLAG = 5;   // AIV → AIC: UB consumed
constexpr int16_t COUNT_ID_MAX = 15;       // Max count ID
constexpr int16_t COUNT_FLAG = 3;          // Number of flags in cycle

// Count ID calculation (used in both AIC and AIV)
int16_t countId = count_ / COUNT_ID_MAX % COUNT_FLAG;
```

**同步时序**：
```
AIC: SetFlag(8 + id) → WaitFlag(5 + id) → count++
AIV: WaitFlag(8 + id) → ... Compute ... → SetFlag(5 + id)
```

---

## 4. UB 静态分配模板

**位置**：Host Launcher Tiling 检查 + Kernel Params

### Host 侧检查

```cpp
uint64_t ubL0cSize = tilingData.baseM * tilingData.baseN * sizeof(float);
uint64_t ubEltwiseSize = tilingData.baseM * tilingData.baseN * sizeof(bfloat16_t);
uint64_t ubCastSize = tilingData.baseM * tilingData.baseN * sizeof(bfloat16_t);
uint64_t ubTotal = ubL0cSize + ubEltwiseSize + ubCastSize;

if (ubTotal >= TOTAL_UB_SIZE) {
    std::cerr << "ERROR: UB overflow for fusion mode." << std::endl;
    return 1;
}

// Offsets
uint64_t ubEltwiseOffset = ubL0cSize;
uint64_t ubCastOffset = ubL0cSize + ubEltwiseSize;
```

### Kernel Params 结构

```cpp
struct Params {
    // ... 其他参数 ...
    uint64_t ubEltwiseOffset; // UB offset for x3 input
    uint64_t ubCastOffset;    // UB offset for cast output
    // Note: L0C data is always at UB offset 0
};
```

---

## 5. 常见错误排查

| 错误现象 | 可能原因 | 修复方案 |
|---------|---------|---------|
| **死锁** | AIC WaitFlag 没有对应的 AIV SetFlag | 检查 Flag ID 配对 (8↔5) |
| **数据错误** | AIV 侧使用了 `Te::LocalTensor` | 改用 `LocalTensor<T>(TPosition::VECIN, offset, size)` |
| **UB 越界** | `ubTotal >= 256KB` | 减小 `baseM/baseN` 或检查 Tiling |
| **编译失败** | `Add` 操作数类型不匹配 | 确保 `x3Float` 已 Cast 为 float |
| **精度异常** | `Muls` 误用为标量乘 | 确认 API 重载，或改用 `Mul` |

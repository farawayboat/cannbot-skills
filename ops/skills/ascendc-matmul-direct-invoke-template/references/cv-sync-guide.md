# CV 同步机制指南

> CrossCore Flag 用于 AIC (Cube) 与 AIV (Vector) 之间的核间同步。

---

## 一、概述

在 MIX 模式（AIC + AIV 混合执行）下，AIC 负责矩阵计算，AIV 负责 eltwise 融合。
两者通过 `CrossCoreWaitFlag` / `CrossCoreSetFlag` 进行同步。

---

## 二、API 接口

```cpp
// 等待 Flag
template <uint16_t Mode, HardEvent Event>
__aicore__ inline void CrossCoreWaitFlag(int16_t flagId);

// 设置 Flag
template <uint16_t Mode, HardEvent Event>
__aicore__ inline void CrossCoreSetFlag(int16_t flagId);
```

**参数说明**：

| 参数 | 说明 |
|------|------|
| `Mode` | 同步模式，通常使用 `4` (AIC_SYNC_AIV_MODE_4) |
| `Event` | 硬件事件类型，AIC 侧用 `PIPE_FIX`，AIV 侧用 `PIPE_V` / `PIPE_MTE3` |
| `flagId` | Flag ID，范围 0~15 |

---

## 三、Flag ID 分配

```cpp
// AIC → AIV: 通知 L0C 数据就绪
constexpr int16_t AIC_SYNC_AIV_FLAG = 8;

// AIV → AIC: 通知 UB 已消费
constexpr int16_t AIV_SYNC_AIC_FLAG = 5;

// Flag 循环参数
constexpr int16_t FLAG_ID_MAX = 16;
constexpr int16_t COUNT_ID_MAX = 15;
constexpr int16_t COUNT_FLAG = 3;

// Count ID 循环机制（用有限 Flag 支持无限迭代）
countId = count / COUNT_ID_MAX % COUNT_FLAG;  // 0, 1, 2 循环
```

---

## 四、同步时序

```
AIC (Cube)                              AIV (Vector)
────────                                ─────────

GM → L1 (CopyGM2L1)
L1 → L0 (CopyL12L0)
Te::Mad (累加到 L0C)

L0C → UB (CopyL0C2UB) ──Fixpipe──→     [UB 数据就绪]

CrossCoreSetFlag<MODE_4, PIPE_FIX>    ──→ CrossCoreWaitFlag<MODE_4, PIPE_V>
  (AIC_SYNC_AIV_FLAG + countId)           (AIC_SYNC_AIV_FLAG + countId)

[等待 AIV 消费]                        DataCopy(x3 GM → UB)
                                       Eltwise(cLocal, x3Local)
                                       Cast(FP32 → OutputType)
                                       DataCopy(UB → GM)

CrossCoreWaitFlag<MODE_4, PIPE_FIX>   ←─ CrossCoreSetFlag<MODE_4, PIPE_MTE3>
  (AIV_SYNC_AIC_FLAG + countId)           (AIV_SYNC_AIC_FLAG + countId)
[继续下一 tile]
```

---

## 五、代码示例

### AIC 侧

```cpp
// BlockMmad 的 operator() 末尾
if constexpr (EnableFusion && !Std::is_same_v<TensorUB, void>) {
    // L0C → UB
    auto CopyL0C2UB = AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2UB{});
    AscendC::Te::Copy(CopyL0C2UB, ubTensor, tensorL0C,
        AscendC::Te::FixpipeParams{FINAL_ACCUMULATION});

    // 通知 AIV 数据就绪
    if ASCEND_IS_AIC {
        countId_ = count_ / COUNT_ID_MAX % COUNT_FLAG;
        AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_FIX>(
            AIC_SYNC_AIV_FLAG + countId_);

        // 等待 AIV 消费完成
        AscendC::CrossCoreWaitFlag<AIC_SYNC_AIV_MODE_4, PIPE_FIX>(
            AIV_SYNC_AIC_FLAG + countId_);
    }
}
```

### AIV 侧

```cpp
// BlockEpilogue 的 Run() 方法
__aicore__ inline void Run(int64_t m, int64_t n, int64_t gmOffset, uint64_t countId) {
    // 1. 等待 AIC 完成 L0C→UB
    AscendC::CrossCoreWaitFlag<AIC_SYNC_AIV_MODE_4, PIPE_V>(
        AIC_SYNC_AIV_FLAG + countId);

    // 2. Eltwise 计算
    DataCopy(eltwiseLocal_, eltwiseGlobal_[gmOffset], ...);
    PipeBarrier<PIPE_V>();
    Add(outputLocal_, cLocal_, eltwiseLocal_, totalElements);
    PipeBarrier<PIPE_V>();

    // 3. 输出到 GM
    Cast(castOut, outputLocal_, RoundMode::CAST_RINT, totalElements);
    DataCopy(outputGlobal_[gmOffset], castOut, ...);

    // 4. 通知 AIC 消费完成
    AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_MTE3>(
        AIV_SYNC_AIC_FLAG + countId);
}
```

---

## 六、常见错误

| 错误 | 原因 | 修复 |
|------|------|------|
| 死锁 | WaitFlag 没有对应的 SetFlag | 检查配对 |
| 数据竞争 | countId 计算错误 | 确认 `count / COUNT_ID_MAX % COUNT_FLAG` |
| Pipeline 错误 | AIC 侧用了 PIPE_V | AIC 侧必须用 PIPE_FIX |
| 遗漏同步 | L0C→UB 后未 SetFlag | 必须在 Fixpipe 后 SetFlag |

---

## 七、注意事项

1. **Count ID 必须递增**：每次 tile 迭代后 `count_++`
2. **Flag ID 范围**：0~15，超出会越界
3. **Pipeline 匹配**：AIC 用 PIPE_FIX，AIV 用 PIPE_V/PIPE_MTE3
4. **MIX 模式必需**：纯 `__cube__` 模式不需要 CrossCoreFlag

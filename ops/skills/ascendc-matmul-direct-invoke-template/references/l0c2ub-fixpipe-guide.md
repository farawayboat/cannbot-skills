# L0C→UB Fixpipe 机制指南

> Tensor API 的 L0C→UB 数据搬运机制，用于融合算子中将 Cube 计算结果搬运到 UB 供 Vector 处理。

---

## 一、概述

在融合算子中，L0C 的矩阵乘法结果需要先搬运到 UB，再由 AIV 执行 eltwise 融合。
Tensor API 通过 `Te::Copy(CopyL0C2UB{}, ...)` 自动完成此操作。

---

## 二、API 接口

### 2.1 创建 UB 位置 Tensor

```cpp
// 通过 byte offset 创建 UB 位置 tensor
template <typename T, typename U>
__aicore__ inline auto MakeUBmemPtr(const U& byteOffset);

// 通过迭代器创建 UB 位置 tensor
template <typename Iterator>
__aicore__ inline constexpr auto MakeUBmemPtr(Iterator iter);
```

### 2.2 创建 UB Tensor

```cpp
auto layoutUB = AscendC::Te::MakeNDLayout<float>(curM, curN);
auto tensorUB = AscendC::Te::MakeTensor(
    AscendC::Te::MakeUBmemPtr<float>(ubOffset), layoutUB);
```

### 2.3 L0C→UB Copy

```cpp
auto CopyL0C2UB = AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2UB{});
AscendC::Te::Copy(CopyL0C2UB, tensorUB, tensorL0C,
    AscendC::Te::FixpipeParams{FINAL_ACCUMULATION});
```

---

## 三、Fixpipe 路由机制

Tensor API 根据 dst/src 的 Hardware 位置自动选择 Fixpipe 实现：

```cpp
// fixpipe_routing.h
// L0C to UB routing for V3510
template <>
struct FixpipeTensor2Tensor<Hardware::UB, Hardware::L0C, Hardware::MAX, ArchVersion::V3510> {
    using type = FixpipeL0C2Out3510;  // 无量化版本
};

template <>
struct FixpipeTensor2Tensor<Hardware::UB, Hardware::L0C, Hardware::L1, ArchVersion::V3510> {
    using type = FixpipeQuantL0C2Out3510;  // 带量化版本
};
```

**路由规则**：
- `Hardware::UB` + `Hardware::L0C` + `Hardware::MAX` → `FixpipeL0C2Out3510`
- `Hardware::UB` + `Hardware::L0C` + `Hardware::L1` → `FixpipeQuantL0C2Out3510`

---

## 四、格式转换

L0C 输出为 NZ 格式，UB 目标为 ND 格式，Fixpipe 自动完成 NZ→ND 转换：

```cpp
// nz2nd.h
class Fixpipe2OutNz2Nd3510 {
    // 自动处理 NZ → ND 格式转换
    // 从 Layout 中提取 nSize, mSize, srcStride, dstStride
};
```

**支持的路径**：
- NZ → ND（常用）
- NZ → NZ
- NZ → DN

---

## 五、数据类型检查

Fixpipe 对 L0C→UB 有独立的数据类型检查：

```cpp
if constexpr (GetHardPos<T>() == Hardware::GM) {
    CheckDataTypeFor3510::CheckL0C2GmDataType<quantPre, T, U>();
} else {
    CheckDataTypeFor3510::CheckL0C2UbDataType<quantPre, T, U>();  // UB 路径
}
```

**支持的类型组合**（需验证）：
- L0C: float (FP32), UB: float (FP32) — 常用
- L0C: float (FP32), UB: half (FP16) — 需验证
- L0C: float (FP32), UB: bfloat16_t — 需验证

---

## 六、AIV 侧 UB 数据处理规范（核心）

> **关键原则**：AIC 侧使用 Tensor API 进行搬运，**AIV 侧必须使用传统 AscendC API 进行计算**。

### 6.1 Scope 隔离

| 侧 | API 体系 | 用途 | 示例 |
| :--- | :--- | :--- | :--- |
| **AIC (Cube)** | Tensor API (`Te::`) | GM/L1/L0/UB 数据搬运 | `Te::Copy(CopyL0C2UB{}, ubTensor, l0C)` |
| **AIV (Vector)** | 传统 API (`LocalTensor`) | 向量计算 (Add/Cast/DataCopy) | `LocalTensor<T>(TPosition::VECIN, offset, size)` |

### 6.2 L0C 固定 Offset 0 约定

为简化 AIV 侧逻辑，**强制约定** AIC 侧始终将 L0C 数据搬运到 **UB Offset 0**。
AIV 侧直接通过 Offset 0 读取数据，无需传递复杂指针。

### 6.3 AIV 侧标准代码示例

```cpp
// AIV 侧 Epilogue 实现
__aicore__ inline void Run(uint64_t m, uint64_t n, uint64_t countId) {
    // 1. 等待 AIC 完成 L0C→UB (数据已在 UB Offset 0)
    AscendC::CrossCoreWaitFlag<4, PIPE_V>(AIC_SYNC_AIV_FLAG + countId);

    uint64_t totalElements = m * n;

    // 2. 从 UB Offset 0 创建 L0C 数据视图 (float)
    // 注意：使用 TPosition::VECIN 对应 UB 空间
    LocalTensor<float> cLocal(TPosition::VECIN, 0, static_cast<uint32_t>(totalElements));

    // 3. 加载 x3 从 GM 到 UB (Eltwise 区域)
    uint64_t ubEltwiseOffset = m * n * sizeof(float); // 紧跟 L0C 之后
    GlobalTensor<bfloat16_t> gmX3Global;
    gmX3Global.SetGlobalBuffer(gmX3, totalElements);
    
    LocalTensor<bfloat16_t> x3Local(TPosition::VECIN, static_cast<uint32_t>(ubEltwiseOffset), static_cast<uint32_t>(totalElements));
    DataCopy(x3Local, gmX3Global[rowOffset * n], CeilDiv(totalElements * sizeof(bfloat16_t), 32UL));
    PipeBarrier<PIPE_V>();

    // 4. Eltwise 计算 (Add)
    // 需要将 x3 (bf16) Cast 到 float 再计算
    uint64_t ubCastOffset = ubEltwiseOffset + m * n * sizeof(bfloat16_t);
    LocalTensor<float> x3Float(TPosition::VECIN, static_cast<uint32_t>(ubEltwiseOffset), static_cast<uint32_t>(totalElements));
    
    Cast(x3Float, x3Local, RoundMode::CAST_NONE, totalElements);
    PipeBarrier<PIPE_V>();
    
    Add(cLocal, cLocal, x3Float, totalElements);
    PipeBarrier<PIPE_V>();

    // 5. Cast 结果到 bf16 并写回 GM
    LocalTensor<bfloat16_t> castOut(TPosition::VECIN, static_cast<uint32_t>(ubCastOffset), static_cast<uint32_t>(totalElements));
    Cast(castOut, cLocal, RoundMode::CAST_RINT, totalElements);
    PipeBarrier<PIPE_V>();

    GlobalTensor<bfloat16_t> gmOutGlobal;
    gmOutGlobal.SetGlobalBuffer(gmCOut, totalElements);
    DataCopy(gmOutGlobal[rowOffset * n], castOut, CeilDiv(totalElements * sizeof(bfloat16_t), 32UL));
    PipeBarrier<PIPE_V>();

    // 6. 通知 AIC 消费完成
    AscendC::CrossCoreSetFlag<4, PIPE_MTE3>(AIV_SYNC_AIC_FLAG + countId);
}
```

---

## 七、UB 内存布局

```
┌─────────────────────────────────────────────────────┐
│  UB 内存布局 (TOTAL_UB_SIZE)                        │
│  ┌──────────────┬──────────────┬──────────────────┐ │
│  │ L0C 输出区    │ eltwise 输入  │ 临时/对齐填充     │ │
│  │ (VECIN 位置)  │ (x3 GM→UB)   │                  │ │
│  │ float[M*N]   │ EltwiseType  │                  │ │
│  └──────────────┴──────────────┴──────────────────┘ │
└─────────────────────────────────────────────────────┘
```

**容量检查**（Tiling 阶段）：
```cpp
if (data.enableFusion) {
    uint64_t ubL0cSize = data.baseM * data.baseN * sizeof(float);
    uint64_t ubEltwiseSize = data.baseM * data.baseN * sizeof(EltwiseType);
    uint64_t ubTotal = ubL0cSize + ubEltwiseSize;
    ASCENDC_ASSERT(ubTotal < AscendC::TOTAL_UB_SIZE,
        "UB overflow for fusion mode");
}
```

---

## 八、注意事项

1. **必须使用 `MakeUBmemPtr`**：不能直接用 `__ubuf__` 指针
2. **Layout 必须匹配**：UB tensor 用 `MakeNDLayout`，L0C tensor 用 `MakeL0CLayout`
3. **FixpipeParams**：通常传 `{FINAL_ACCUMULATION}` 表示最终累加结果
4. **SplitM 限制**：NZ 格式输出到 UB 时不支持 SplitN，需使用 ND 格式
5. **静态分配**：融合算子使用静态偏移分配 UB，避免 TPipe

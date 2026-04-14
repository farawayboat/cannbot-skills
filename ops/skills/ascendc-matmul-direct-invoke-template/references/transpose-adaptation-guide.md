# Matmul 转置适配指南

## 概述

本文档提供 matmul_recipes 支持四种转置组合（NN/NT/TN/TT）的精确修改清单。
基于 cann-samples 现有 NN 模式实现，通过增量改造支持全转置组合。

## 转置与 Layout 映射表

### GM 层 Layout

| 模式 | transA | transB | A GM Layout | B GM Layout | 数学运算 |
|------|--------|--------|-------------|-------------|---------|
| NN   | false  | false  | ND (RowMajor) | DN (ColumnMajor) | C = A @ B |
| NT   | false  | true   | ND (RowMajor) | ND (RowMajor) | C = A @ B^T |
| TN   | true   | false  | DN (ColumnMajor) | DN (ColumnMajor) | C = A^T @ B |
| TT   | true   | true   | DN (ColumnMajor) | ND (RowMajor) | C = A^T @ B^T |

### L1 层 Layout（不随转置变化）

| 矩阵 | L1 Layout | 原因 |
|------|-----------|------|
| A | Nz | Cube 硬件 MMAD 单元要求的内部格式 |
| B | Zn | Cube 硬件 MMAD 单元要求的内部格式 |

### Scale 层 Layout

| 模式 | ScaleA GM Layout | ScaleB GM Layout |
|------|-----------------|-----------------|
| transA=false | ScaleANDLayout | - |
| transA=true | ScaleADNLayout | - |
| transB=false | - | ScaleBDNLayout |
| transB=true | - | ScaleBNDLayout |

### MMAD 参数

| 模式 | btBuffCtrl | 说明 |
|------|-----------|------|
| transB=false | false | B 以 ColumnMajor 存储，MMAD 不需要转置 |
| transB=true | true | B 以 RowMajor 存储，MMAD 需要转置解释 |

## 核心规则

### 规则 1：L1 Layout 不随转置变化

**Nz/Zn 是 Cube 硬件 MMAD 单元的内部数据格式（fractal format），与输入矩阵的转置状态无关。**

Tensor API 的 `Te::Copy` 会根据源 tensor 的 layout 和目标 tensor 的 layout 自动选择 DMA 路径：

| 源 Layout | 目标 Layout | DMA 路由 |
|-----------|------------|---------|
| ND | Nz | CopyGmToCbufMultiND2Nz |
| DN | Nz | CopyGmToCbufMultiDN2Nz |
| ND | Zn | CopyGmToCbufMultiND2Zn |
| DN | Zn | CopyGmToCbufMultiDN2Zn |

**因此 `MakeLayoutAL1 = NzLayoutFormat` 和 `MakeLayoutBL1 = ZnLayoutFormat` 不需要条件化。**

### 规则 2：transA/transB 是运行时参数

transA/transB 应作为命令行参数传入，通过 TilingData 传递到 Kernel，而非编译期宏定义。
Host launcher 中根据 transA/transB 运行时分发到不同的 Kernel 模板实例。

### 规则 3：Tensor API 切片基于逻辑坐标

`Te::MakeCoord` 和 `Te::MakeShape` 使用的是逻辑坐标，Tensor API 会根据 tensor 的 layout 自动映射到物理地址。
当 GM tensor 的 layout 从 ND 切换为 DN 时，切片坐标需要相应调整。

## 增量修改清单（6 处）

### 修改 1：Host Launcher — layoutA/layoutB 条件化

**文件**: `src/quant_matmul_mxfp8_swat.cpp`

**修改位置**: Kernel 模板实例化处

**修改前**（NN 模式硬编码）:
```cpp
using layoutA = layout::RowMajor;
using layoutB = layout::ColumnMajor;
```

**修改后**（根据 transA/transB 条件化）:
```cpp
using layoutA = AscendC::Std::conditional_t<transA, layout::ColumnMajor, layout::RowMajor>;
using layoutB = AscendC::Std::conditional_t<transB, layout::RowMajor, layout::ColumnMajor>;
```

**说明**:
- `layout::RowMajor` → `transA=false` → A 以行优先存储（不转置）
- `layout::ColumnMajor` → `transA=true` → A 以列优先存储（已转置）
- `TagToTrans<layout::RowMajor>::value = false`
- `TagToTrans<layout::ColumnMajor>::value = true`

---

### 修改 2：Kernel 层 — MakeLayoutA 条件化

**文件**: `include/kernel/quant_matmul_mx_kernel_swat.h`

**修改位置**: MakeLayoutA 类型别名定义

**修改前**:
```cpp
using MakeLayoutA = AscendC::Te::NDLayoutFormat<AType>;
```

**修改后**:
```cpp
using MakeLayoutA = AscendC::Std::conditional_t<transA,
    AscendC::Te::DNLayoutFormat<AType>,
    AscendC::Te::NDLayoutFormat<AType>>;
```

**说明**:
- `NDLayoutFormat`: (m, k) 行优先，对应 transA=false
- `DNLayoutFormat`: (k, m) 列优先，对应 transA=true

---

### 修改 3：Kernel 层 — MakeLayoutB 条件化

**文件**: `include/kernel/quant_matmul_mx_kernel_swat.h`

**修改位置**: MakeLayoutB 类型别名定义

**修改前**:
```cpp
using MakeLayoutB = AscendC::Te::DNLayoutFormat<BType>;
```

**修改后**:
```cpp
using MakeLayoutB = AscendC::Std::conditional_t<transB,
    AscendC::Te::NDLayoutFormat<BType>,
    AscendC::Te::DNLayoutFormat<BType>>;
```

**说明**:
- `DNLayoutFormat`: (k, n) 列优先，对应 transB=false
- `NDLayoutFormat`: (n, k) 行优先，对应 transB=true

---

### 修改 4：Kernel 层 — MakeLayoutScaleA/B 条件化

**文件**: `include/kernel/quant_matmul_mx_kernel_swat.h`

**修改位置**: MakeLayoutScaleA 和 MakeLayoutScaleB 类型别名定义

**修改前**:
```cpp
using MakeLayoutScaleA = AscendC::Te::ScaleANDLayoutFormat<fp8_e8m0_t>;
using MakeLayoutScaleB = AscendC::Te::ScaleBDNLayoutFormat<fp8_e8m0_t>;
```

**修改后**:
```cpp
using MakeLayoutScaleA = AscendC::Std::conditional_t<transA,
    AscendC::Te::ScaleADNLayoutFormat<fp8_e8m0_t>,
    AscendC::Te::ScaleANDLayoutFormat<fp8_e8m0_t>>;

using MakeLayoutScaleB = AscendC::Std::conditional_t<transB,
    AscendC::Te::ScaleBNDLayoutFormat<fp8_e8m0_t>,
    AscendC::Te::ScaleBDNLayoutFormat<fp8_e8m0_t>>;
```

**说明**:
- `ScaleANDLayoutFormat`: ScaleA 不转置时的布局 (m, scaleK)
- `ScaleADNLayoutFormat`: ScaleA 转置时的布局 (scaleK, m)
- `ScaleBDNLayoutFormat`: ScaleB 不转置时的布局 (scaleK, n)
- `ScaleBNDLayoutFormat`: ScaleB 转置时的布局 (n, scaleK)

---

### 修改 5：Kernel 层 — GM 切片坐标条件化

**文件**: `include/kernel/quant_matmul_mx_kernel_swat.h`

**修改位置**: Process() 函数中的 GM 切片代码

**修改前**（NN 模式硬编码坐标）:
```cpp
auto gmBlockA = gmA(AscendC::Te::MakeCoord(mPos, kPos),
                    AscendC::Te::MakeShape(Get<MNK_M>(singleShape), params.problemShape.k));
auto gmBlockB = gmB(AscendC::Te::MakeCoord(kPos, nPos),
                    AscendC::Te::MakeShape(params.problemShape.k, Get<MNK_N>(singleShape)));
```

**修改后**（根据 transA/transB 条件化）:
```cpp
// A 切片坐标根据 transA 条件化
auto gmBlockA = gmA(AscendC::Te::MakeCoord(mPos, kPos),
                    AscendC::Te::MakeShape(Get<MNK_M>(singleShape), params.problemShape.k));
if constexpr (transA) {
    gmBlockA = gmA(AscendC::Te::MakeCoord(kPos, mPos),
                   AscendC::Te::MakeShape(params.problemShape.k, Get<MNK_M>(singleShape)));
}

// B 切片坐标根据 transB 条件化
auto gmBlockB = gmB(AscendC::Te::MakeCoord(kPos, nPos),
                    AscendC::Te::MakeShape(params.problemShape.k, Get<MNK_N>(singleShape)));
if constexpr (transB) {
    gmBlockB = gmB(AscendC::Te::MakeCoord(nPos, kPos),
                   AscendC::Te::MakeShape(Get<MNK_N>(singleShape), params.problemShape.k));
}
```

**说明**:
- ScaleA 和 ScaleB 的切片坐标同样需要条件化，规则与 A/B 相同

---

### 修改 6：BlockMmad 层 — btBuffCtrl 参数

**文件**: `include/block/quant_matmul_mx_block_mmad_swat.h`

**修改位置**: MMAD 调用中的 btBuffCtrl 参数

**修改前**（硬编码 false）:
```cpp
AscendC::Te::Mad(
    AscendC::Te::MmadAtom<AscendC::Te::MmadTraits<::Tile::MmadMx>>{}.with(
        static_cast<uint16_t>(curM),
        static_cast<uint16_t>(CeilAlign(curKL0, MXFP_DIVISOR_SIZE)),
        static_cast<uint16_t>(curN), mmadUnitFlag, false, mmadCmatrixInitVal),
    tensorL0C, tensorAL0, tensorBL0);
```

**修改后**（关联 transB）:
```cpp
AscendC::Te::Mad(
    AscendC::Te::MmadAtom<AscendC::Te::MmadTraits<::Tile::MmadMx>>{}.with(
        static_cast<uint16_t>(curM),
        static_cast<uint16_t>(CeilAlign(curKL0, MXFP_DIVISOR_SIZE)),
        static_cast<uint16_t>(curN), mmadUnitFlag, transB, mmadCmatrixInitVal),
    tensorL0C, tensorAL0, tensorBL0);
```

**说明**:
- `btBuffCtrl` 是 MMAD 指令的 "B-transpose buffer control" 参数
- 当 transB=true 时，告诉硬件 B 矩阵在 L0B 中的布局需要转置解释
- 该参数对应 `with()` 的第 5 个参数

---

## 无需修改的部分

### BlockMmad 内部

| 组件 | 原因 |
|------|------|
| `MakeLayoutAL1 = NzLayoutFormat` | L1 内部统一使用 Nz，Cube 硬件要求 |
| `MakeLayoutBL1 = ZnLayoutFormat` | L1 内部统一使用 Zn，Cube 硬件要求 |
| `MakeNzLayout`/`MakeZnLayout` (L0) | L0 格式由硬件固定要求 |
| GM→L1 Copy 路由 | Tensor API 自动处理 ND/DN→Nz/Zn 转换 |
| L1→L0 Copy | L0 格式固定，与输入无关 |
| L1 buffer 大小和偏移计算 | 基于元素数量，与 layout 无关 |
| Scale L1→L0 Copy | L0 Scale 格式固定 |

### Tile 层

| 文件 | 原因 |
|------|------|
| `tile_mmad_mx.h` | MMAD 指令封装，与转置无关 |
| `copy_scale_gm_to_l1.h` | 已通过 `IsScaleANDFormat`/`IsScaleBNDFormat` 自动分发 |
| `copy_scale_l1_to_l0a.h` | L0 Scale 格式固定 |
| `copy_scale_l1_to_l0b.h` | L0 Scale 格式固定 |
| `pad_mx_kl1.h` | 已通过 `IsNDFormat`/`IsDNFormat` 自动分发 |

### 其他

| 组件 | 原因 |
|------|------|
| BlockScheduler | 只做 M/N tile 调度，与转置无关 |
| DispatchPolicy | 策略定义不变 |
| 常量定义 | MXFP 相关常量不变 |

## Host 端运行时分发模板

Host launcher 中根据命令行 transA/transB 参数分发到不同的 Kernel 模板实例：

```cpp
// 命令行解析
uint64_t m, k, n;
uint8_t transA, transB;
ParseArguments(argc, argv, m, k, n, transA, transB);

// Tiling 计算
QuantMatmulTilingData tilingData;
tilingEngine.GetTilingData(m, n, k, tilingData);
tilingData.transA = transA;
tilingData.transB = transB;

// 4 路运行时分发
if (!transA && !transB) {
    QuantMatmulMxfp8SwatKernel<Stages, false, false><<<...>>>(args);
} else if (!transA && transB) {
    QuantMatmulMxfp8SwatKernel<Stages, false, true><<<...>>>(args);
} else if (transA && !transB) {
    QuantMatmulMxfp8SwatKernel<Stages, true, false><<<...>>>(args);
} else {
    QuantMatmulMxfp8SwatKernel<Stages, true, true><<<...>>>(args);
}
```

## 常见错误

### 错误 1：条件化 MakeLayoutAL1/BL1

```cpp
// ❌ 错误：L1 Layout 不应条件化
using MakeLayoutAL1 = std::conditional_t<transA, ZnLayout, NzLayout>;

// ✅ 正确：L1 Layout 固定
using MakeLayoutAL1 = NzLayoutFormat<AType>;
```

### 错误 2：使用编译期宏定义 transA/transB

```cpp
// ❌ 错误：使用 CMake 宏
#ifndef TRANS_A
#define TRANS_A 0
#endif

// ✅ 正确：作为运行时参数
uint8_t transA, transB;
ParseArguments(argc, argv, m, k, n, transA, transB);
```

### 错误 3：生成 4 个独立二进制文件

```cmake
# ❌ 错误：4 个独立目标
add_executable(quant_matmul_mxfp8_swat_nn ...)
add_executable(quant_matmul_mxfp8_swat_nt ...)

# ✅ 正确：单一目标
add_executable(quant_matmul_mxfp8_swat src/quant_matmul_mxfp8_swat.cpp)
```

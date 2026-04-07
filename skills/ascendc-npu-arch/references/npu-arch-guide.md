# NPU 架构代际说明

本文档说明 Ascend NPU 的架构代际划分及其对算子开发的影响。

---

## 目录

1. [架构代际概述](#架构代际概述)
2. [完整映射表（产品系列 → SocVersion → NpuArch）](#完整映射表产品系列--socversion--npuarch)
3. [SocVersion 枚举完整定义](#socversion-枚举完整定义)
4. [NpuArch 枚举说明](#npuarch-枚举说明)
5. [字符串到 SocVersion 的运行时映射](#字符串到-socversion-的运行时映射)
6. [开发指导](#开发指导)
7. [Ascend950 (DAV_3510) 特殊优化](#ascend950-dav_3510-特殊优化)
8. [参考信息来源](#参考信息来源)

---

## 架构代际概述

### 核心概念

| 概念 | 说明 | 特点 |
|-----|------|------|
| **NpuArch** | 芯片架构号 | 定义指令集和微架构，运行时通过 `GetCurNpuArch()` 获取 |
| **SocVersion** | 片上系统版本 | 软件命名标识，运行时通过 `GetSocVersion()` 获取 |
| **__NPU_ARCH__** | Device 侧编译宏 | 四位数值，用于条件编译 |

### 架构代号别名

在部分文档和代码中，也使用以下简写代号：

| 代号 | 对应 SocVersion | 对应 NpuArch | 说明 |
|-----|----------------|-------------|------|
| **A2** | ASCEND910B | DAV_2201 | Ascend910B1~B4, Ascend910B2C |
| **A3** | ASCEND910B (含 Ascend910_93) | DAV_2201 | 推理芯片 |
| **A5** | ASCEND950 | DAV_3510 | Ascend950DT (Decode) / Ascend950PR (Prefill) |

**核心关系：一对多**

一个 NpuArch 可以对应多个 SocVersion。例如：
- `DAV_2201` 对应：ASCEND910B（含 Ascend910B1~B4、Ascend910B2C、Ascend910_93）
- `DAV_3510` 对应：ASCEND950（含 Ascend950DT、Ascend950PR）

> **注意**：对 NPU 核内算子开发来说，通常不需要感知具体 SocVersion，使用 NpuArch 来区分芯片有利于易用性和可维护性。

---

## 完整映射表（产品系列 → SocVersion → NpuArch）

| 产品系列编号 | 服务器产品 | SocVersion | NpuArch | __NPU_ARCH__ | 芯片型号 | 说明 |
|:---:|-----------|-----------|---------|:---:|---------|------|
| A2 | Atlas A2 训练/推理系列 | ASCEND910B | DAV_2201 | 2201 | Ascend910B1~B4, Ascend910B2C | 主流训练芯片 |
| A3 | Atlas A3 推理系列 | ASCEND910B | DAV_2201 | 2201 | Ascend910_93 | 推理芯片 |
| A5 | Atlas A5 训练系列 | ASCEND950 | DAV_3510 | 3510 | Ascend950DT | 新一代 Decode |
| A5 | Atlas A5 推理系列 | ASCEND950 | DAV_3510 | 3510 | Ascend950PR | 新一代 Prefill |
| - | Atlas 训练系列 | ASCEND910 | DAV_1001 | 1001 | Ascend910 | 初代训练架构 |
| - | Atlas 推理系列 | ASCEND310P | DAV_2002 | 2002 | Ascend310P1, P3 | 推理芯片 |
| - | Atlas 200I/500 A2 推理 | ASCEND310B | DAV_3002 | 3002 | Ascend310B1~B4 | 推理芯片 |

### 产品系列说明

| 系列 | 定位 | 代表芯片 |
|------|------|---------|
| **Atlas A2** | 训练/推理 | Ascend910B 系列 |
| **Atlas A3** | 推理 | Ascend910_93 |
| **Atlas A5** | 训练/推理（新一代） | Ascend950DT / Ascend950PR |

### Atlas A5 芯片说明

| 芯片 | 全称 | 场景 |
|------|------|------|
| **Ascend950DT** | Ascend950 Decode | LLM 生成阶段 |
| **Ascend950PR** | Ascend950 Prefill | LLM 预填充阶段 |

两者 NpuArch 相同（DAV_3510），SocVersion 相同（ASCEND950）。

### Ascend910_93 特殊说明

`Ascend910_93` 在 SocVersion 枚举中有独立值 `ASCEND910_93`，但在运行时字符串映射中，`"Ascend910_93"` 被映射到 `SocVersion::ASCEND910B`。其 NpuArch 为 `DAV_2201`，与 Ascend910B 系列相同。

---

## SocVersion 枚举完整定义

来源：`platform_ascendc.h:60-85`

```cpp
enum class SocVersion {
    ASCEND910 = 0,      // Ascend910A, Ascend910B
    ASCEND910B,         // Ascend910B1~4, Ascend910B2C, Ascend910_93 Serials
    ASCEND310P,         // Ascend310P1, Ascend310P3
    ASCEND310B,         // Ascend310B1, Ascend310B2, Ascend310B3, Ascend310B4
    ASCEND950,          // ASCEND950, __DAV_C310__
    ASCEND910_55,       // ASCEND910_55, __DAV_310R6__
    AS31XM1,
    ASCEND031,
    ASCEND035,
    ASCEND310,
    ASCEND610,
    ASCEND610Lite,
    ASCEND910_93,
    BS9SX1A,
    BS9SX2A,
    HI3796CV300CS,
    HI3796CV300ES,
    MC61AM21A,
    MC62CM12A,
    SD3403,
    KIRINX90,
    KIRIN9030,
    MC32DM11A,
    RESERVED_VERSION = 99999
};
```

共 24 个枚举值。算子开发主要使用前 5 个（ASCEND910、ASCEND910B、ASCEND310P、ASCEND310B、ASCEND950）。

---

## NpuArch 枚举说明

NpuArch 的实际定义在 CANN 安装路径下的 `include/platform/soc_spec.h` 中，asc-devkit 代码库中仅有前向声明（`platform_ascendc.h:44`）：

```cpp
enum class NpuArch : uint32_t;
```

### 已确认的 NpuArch 值

| 枚举值 | 数值 | 对应产品 | 来源 |
|--------|:---:|---------|------|
| DAV_1001 | 1001 | Ascend910 | GetCurNpuArch.md + 代码 `__DAV_C100__` 宏 |
| DAV_2002 | 2002 | Ascend310P | GetCurNpuArch.md |
| DAV_2201 | 2201 | Atlas A2/A3 系列 | GetCurNpuArch.md |
| DAV_3002 | 3002 | Ascend310B | GetCurNpuArch.md |
| DAV_3510 | 3510 | Ascend950DT/PR | GetCurNpuArch.md |
| **DAV_RESV** | 0 或负数 | 保留/错误 | `platform_ascendc.cpp:221,228,232` |

> `DAV_RESV` 是错误返回值：当获取失败、字符串转换失败或值 <= 0 时返回。

### 编译宏对照

代码中使用的 `__DAV_*` 编译宏与 NpuArch 的对应关系：

| 编译宏 | 对应 NpuArch | 说明 |
|--------|-------------|------|
| `__DAV_C100__` | DAV_1001 | Ascend910 |
| `__DAV_C220_CUBE__` | DAV_2201 | Ascend910B Cube 模式 |
| `__DAV_C310__` | DAV_3510 | Ascend950（注意：数值 3510，不是 310） |
| `__DAV_310R6__` | - | ASCEND910_55 |
| `__DAV_M200_VEC__` | - | M200 Vector 模式 |
| `__DAV_CUBE__` | - | Cube 模式通用 |
| `__DAV_VEC__` | - | Vector 模式通用 |

> `__DAV_C310__` 是代码内部命名，对应 NpuArch DAV_3510（Ascend950），不可按数值推断。

---

## 字符串到 SocVersion 的运行时映射

来源：`platform_ascendc.cpp:44-67`

运行时通过 `GetPlatformResWithLock("version", "Short_SoC_version", socVerStr)` 获取字符串，再通过 `convertMap` 映射为 `SocVersion` 枚举：

| 字符串 | SocVersion | 备注 |
|--------|-----------|------|
| Ascend310P | ASCEND310P | |
| Ascend910 | ASCEND910 | |
| Ascend910B | ASCEND910B | |
| Ascend910_93 | **ASCEND910B** | 映射到 ASCEND910B，非独立值 |
| Ascend310B | ASCEND310B | |
| Ascend950 | ASCEND950 | |
| AS31XM1 | AS31XM1 | |
| Ascend031 | ASCEND031 | |
| Ascend035 | ASCEND035 | |
| Ascend310 | ASCEND310 | |
| Ascend610 | ASCEND610 | |
| Ascend610Lite | ASCEND610Lite | |
| BS9SX1A | BS9SX1A | |
| BS9SX2A | BS9SX2A | |
| Hi3796CV300CS | HI3796CV300CS | |
| Hi3796CV300ES | HI3796CV300ES | |
| MC61AM21A | MC61AM21A | |
| MC62CM12A | MC62CM12A | |
| SD3403 | SD3403 | |
| KirinX90 | KIRINX90 | |
| Kirin9030 | KIRIN9030 | |
| MC32DM11A | MC32DM11A | |

未匹配的字符串返回 `SocVersion::RESERVED_VERSION`。

---

## 开发指导

### 获取当前架构

**Tiling 阶段（推荐方式）**：

```cpp
#include "platform/soc_spec.h"
#include "utils/tiling/platform/platform_ascendc.h"

auto platformInfo = context->GetPlatformInfo();
auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
NpuArch npuArch = ascendcPlatform.GetCurNpuArch();

bool isArch35 = (npuArch == NpuArch::DAV_3510);
bool isArch2201 = (npuArch == NpuArch::DAV_2201);
```

**获取 SocVersion**：

```cpp
platform_ascendc::SocVersion socVer = ascendcPlatform.GetSocVersion();
bool is910B = (socVer == platform_ascendc::SocVersion::ASCEND910B);
```

### 架构条件编译

**推荐方式：模板参数**

```cpp
template <bool isArch35>
__aicore__ inline void ProcessArchSpecific() {
    if constexpr (isArch35) {
        // Ascend950 特定优化
    } else {
        // 通用实现
    }
}
```

**Tiling 中选择实现**：

```cpp
if (ascendcPlatform.GetCurNpuArch() == NpuArch::DAV_3510) {
    tilingData.SetTilingKey(ARCH35_TILING_KEY);
} else {
    tilingData.SetTilingKey(GENERAL_TILING_KEY);
}
```

### 编译配置

在 CMakeLists.txt 中指定目标架构：

```cmake
# Ascend910B (DAV_2201)
set(SOC_VERSION "Ascend910B")

# Ascend950 (DAV_3510)
set(SOC_VERSION "Ascend950")
```

---

## Ascend950 (DAV_3510) 特殊优化

### 独有特性

| 特性 | 说明 | 典型算子 |
|-----|------|---------|
| **Regbase 编程** | 直接操作寄存器，更高性能 | 量化算子 |
| **SIMT 编程** | 线程级并行编程模型 | 随机数、排序 |
| **FP8 格式** | 8-bit 浮点格式 | 量化、动态量化 |

### 1. Regbase 编程

```cpp
// 仅在 Ascend950 (DAV_3510) 可用
template <typename T, typename T1, typename T2, typename U, ...>
class QuantizePerChannelRegbase : public QuantizeBase<T, T1, T2, U, ...> {
    __aicore__ inline void Init(...) {
        this->SetFloatOverflowModeForRegbase();  // 950 特有
    }
};
```

### 2. SIMT 编程

```cpp
// 仅在 Ascend950 (DAV_3510) 可用
__simt_vf__ __aicore__ LAUNCH_BOUND(512) inline void SimtCompute(...) {
    int64_t groupIndex = Simt::GetBlockIdx() * Simt::GetThreadNum() + Simt::GetThreadIdx();
}

AscendC::Simt::VF_CALL<SimtCompute<Y_T, OFFSET_T>>(
    AscendC::Simt::Dim3{USED_THREAD}, ...);
```

**SIMT API**：
- `Simt::GetBlockIdx()` - 获取块索引
- `Simt::GetThreadIdx()` - 获取线程索引
- `Simt::GetThreadNum()` - 获取线程数
- `Simt::VF_CALL<Func>()` - 向量函数调用
- `Simt::AtomicAdd()` - 原子加
- `Simt::ThreadBarrier()` - 线程同步

### 3. FP8/FP4 低精度格式

| 格式 | 类型名 | 说明 | 适用场景 |
|-----|-------|------|---------|
| **FP8 E5M2** | `fp8_e5m2_t` | 5位指数，2位尾数 | 训练、梯度 |
| **FP8 E4M3FN** | `fp8_e4m3fn_t` | 4位指数，3位尾数 | 推理、激活 |
| **HiFloat8** | `hifloat8_t` | 华为自定义格式 | 混合精度 |
| **INT4** | `int4b_t` | 4-bit 整数 | 极限量化 |

---

## 参考信息来源

### 源码文件

| 文件路径 | 内容 |
|---------|------|
| `include/utils/tiling/platform/platform_ascendc.h:44` | NpuArch 前向声明 |
| `include/utils/tiling/platform/platform_ascendc.h:60-85` | SocVersion 枚举完整定义 |
| `impl/utils/tiling/platform/platform_ascendc.cpp:44-67` | 字符串到 SocVersion 的 convertMap |
| `impl/utils/tiling/platform/platform_ascendc.cpp:215-235` | GetCurNpuArch() 实现 |
| `impl/utils/tiling/platform/platform_ascendc.cpp:272-284` | GetLibApiWorkSpaceSize() 内部使用 GetCurNpuArch() |

### 文档

| 文档路径 | 内容 |
|---------|------|
| `docs/api/context/GetCurNpuArch.md` | GetCurNpuArch API 文档，含产品-NpuArch 对应表 |
| `docs/api/context/PlatformAscendC.md` | PlatformAscendC 类文档 |

### 外部参考

| 资源 | 说明 |
|------|------|
| [NpuArch说明和使用指导](https://gitcode.com/cann/ops-math/wiki/NpuArch%E8%AF%B4%E6%98%8E%E5%92%8C%E4%BD%BF%E7%94%A8%E6%8C%87%E5%AF%BC.md) | ops-math 官方的 NpuArch 使用说明 |
| `include/platform/soc_spec.h`（CANN 安装路径） | NpuArch 枚举的完整定义 |

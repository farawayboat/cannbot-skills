---
name: ascendc-npu-arch
description: Ascend NPU 架构知识查询技能。通过芯片型号映射、架构代际划分和 arch35 特性说明，帮助判断目标平台能力、特性支持与条件编译策略。当需要确认芯片型号、NpuArch/SocVersion、架构差异、特性支持或编译分支条件时使用。
---

# Ascend NPU 架构知识

## 架构代际概述

| 概念 | 说明 |
|-----|------|
| **NpuArch** | 芯片架构号，定义指令集和微架构，运行时通过 `GetCurNpuArch()` 获取 |
| **SocVersion** | 片上系统版本，软件命名标识，运行时通过 `GetSocVersion()` 获取 |
| **__NPU_ARCH__** | Device 侧编译宏，四位数值，用于条件编译 |
| **archXX** | 算子仓目录简写，取 DAV 编号前两位（如 DAV_3510 → arch35） |

## 完整映射表

| NpuArch | __NPU_ARCH__ | SocVersion | 产品系列 | 芯片型号 |
|---------|-------------|------------|---------|---------|
| DAV_1001 | 1001 | ASCEND 910 | Atlas 训练系列 | Ascend 910 |
| DAV_2002 | 2002 | ASCEND 310P | Atlas 推理系列 | Ascend 310P1~P7 |
| DAV_2201 | 2201 | ASCEND 910B | Atlas A2 训练/推理系列 | Ascend 910B1~B4, 910B2C, 910B4-1 |
| DAV_2201 | 2201 | ASCEND 910B | Atlas A3 训练/推理系列 | Ascend 910_93 |
| DAV_3002 | 3002 | ASCEND 310B | Atlas 200I/500 A2 推理产品 | Ascend 310B1~B4 |
| DAV_3510 | 3510 | ASCEND 950 | Atlas A5 训练系列 | Ascend 950DT (Decode) |
| DAV_3510 | 3510 | ASCEND 950 | Atlas A5 推理系列 | Ascend 950PR (Prefill) |

> **注意**：`Ascend910_93` 的 SocVersion 字符串在运行时映射到 `SocVersion::ASCEND910B`（源码中存在独立枚举值 `ASCEND910_93`，但 convertMap 将字符串映射到 `ASCEND910B`），NpuArch 同为 DAV_2201。
>
> **310P 架构特例**：`core_type_list=AICore,VectorCore`，无独立 CubeCore（其余 DAV 均含独立的 `CubeCore` 或 `AICore+VectorCore+CubeCore` 三合一），Cube 功能集成在 AICore 内，AICore 与 VectorCore 非 1:2 比例关系。详见 `references/npu-hardware-params.md` §2.2、§4。

## 获取当前架构

```cpp
#include "utils/tiling/platform/platform_ascendc.h"

auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
NpuArch npuArch = ascendcPlatform.GetCurNpuArch();         // DAV_2201 / DAV_3510 / ...
SocVersion socVer = ascendcPlatform.GetSocVersion();
```

`GetCurNpuArch()` 失败返回 `NpuArch::DAV_RESV`，`GetSocVersion()` 失败返回 `SocVersion::RESERVED_VERSION`。

## DAV_3510 相对 DAV_2201 的关键变化

> 详细硬件参数真值见 `references/npu-hardware-params.md`。以下概要中 **Buffer 类参数为架构恒定值**（所有 3510/2201 子型号一致），**频率/核数/L2/Memory 随子型号变化**，运行时必须以 `PlatformAscendC` 接口获取实际值。

- **Buffer 变化**（架构恒定）：L0C 128KB → 256KB；UB(物理) 192KB → 256KB（可用约 248KB，~8KB 系统保留）；BT 1KB → 4KB；FB 7KB → 6KB（分区由 FB0~3 四区变为 FB0~1 两区）
- **频率与核心数**（随子型号变化）：示例 Ascend910B2 24 核 @ 1.8GHz、Ascend950PR 32 核 @ 1.65GHz；完整范围见 [子型号变化参数表](references/npu-hardware-params.md#3-各架构子型号变化参数)
- **L2 / Memory**（随子型号变化）：示例 910B2 L2=192MB / 950PR L2=128MB；完整范围见同表
- **CV 直通通路**：新增 L0C → UB、UB → L1、SSBuffer 消息（FA/FIA 类融合算子可消除 GM workspace）
- **数据格式扩展**：新增 FP8 / MXFP8 / MXFP4 / HiF8 Cube MMAD 支持（不含 4:2 稀疏）
- **编程模型新增**：SIMT（CUDA 风格 grid-block-thread）、SIMD-Regbase、NDDMA、CCU 通算融合
- **同步机制**：BufferID 替代 set/wait 强配对

> FP8/MXFP4 算力值、Vector 算力值、Memory 带宽等无法从 INi 独立验证，详见 [无法验证规格清单](references/npu-hardware-params.md#5-无法从已安装文件验证的规格)。

## 详细文档索引

`references/` 按需加载：

- **`npu-hardware-params.md`** — 硬件参数真值：各架构恒定参数、子型号变化范围、无法验证规格清单
- **`npu-arch-guide.md`**：
  - **典型硬件参数与获取方式**：核数 / Buffer 容量典型值，`GetCoreNumA*` / `GetCoreMemSize` / `aclrtGetDeviceInfo` 接口用法（含硬编码反例）
- **DAV_3510 微架构**：AI Core Buffer 层级、MTE 引擎、CV 数据通路改动、BufferID 同步
- **SIMT vs SIMD**：硬件能力差异与适用场景
- **SIMD-Regbase**：寄存器组、核心优势、代码形态变化
- **数据格式扩展**：完整数据类型表、C++ 类型名映射、MXFP Tiling 约束
- **NDDMA / CCU**：高维 DMA 用法、CCU 三种通信范式、KFC 调度模型
- **架构兼容性检查清单 / 参考信息来源**

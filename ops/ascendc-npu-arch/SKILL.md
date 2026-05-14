---
name: ascendc-npu-arch
description: |
  Ascend NPU 架构知识查询与新 SOC 芯片适配技能。
  覆盖：芯片型号映射、NpuArch/SocVersion、架构代际划分、arch35 特性说明，
  以及新芯片适配的交付件排查清单与逐项修改方法。
  适用场景：确认芯片架构参数、判断特性支持、新增 SOC 适配、交付件完整性审查。
---

# Ascend NPU 架构与芯片适配

## 快速导航

| 需求 | 参阅文档 |
|------|---------|
| 查询芯片架构参数、NpuArch/SocVersion 映射、arch35 特性 | 本文档 §架构代际概述 |
| 了解 Ascend950 独有特性（Regbase/SIMT/FP8）、开发指导 | [NPU 架构详细指南](references/npu-arch-guide.md) |
| **新增 SOC 芯片适配**（交付件排查、逐项修改方法、常见陷阱） | [新 SOC 芯片适配指南](references/npu-arch-adapt.md) |

---

## 架构代际概述

### 核心概念

| 概念 | 说明 |
|-----|------|
| **NpuArch** | 芯片架构号，定义指令集和微架构，运行时通过 `GetCurNpuArch()` 获取 |
| **SocVersion** | 片上系统版本，软件命名标识，运行时通过 `GetSocVersion()` 获取 |
| **__NPU_ARCH__** | Device 侧编译宏，四位数值，用于条件编译 |
| **archXX** | 算子仓架构目录简写，取 DAV 编号前两位，如 arch35（DAV_3510）、arch22（DAV_2201） |

### 完整映射表

| NpuArch | __NPU_ARCH__ | SocVersion | 产品系列 | 芯片型号 |
|---------|-------------|------------|---------|---------|
| DAV_1001 | 1001 | ASCEND 910 | Atlas 训练系列 | Ascend 910 |
| DAV_2002 | 2002 | ASCEND 310P | Atlas 推理系列 | Ascend 310P1, Ascend 310P3 |
| DAV_2201 | 2201 | ASCEND 910B | Atlas A2/A3 训练/推理 | Ascend 910B1~B4, Ascend 910B2C, Ascend 910_93 |
| DAV_3002 | 3002 | ASCEND 310B | Atlas 200I/500 A2 推理 | Ascend 310B1~B4 |
| DAV_3510 | 3510 | ASCEND 950 | Atlas A5 训练/推理 | Ascend 950DT (Decode), Ascend 950PR (Prefill) |
| DAV_3510 | 3510 | ASCEND 350 | Atlas A5 训练/推理 | Ascend 350 |

> **注意**：`Ascend910_93` 的 SocVersion 字符串在运行时映射到 `SocVersion::ASCEND910B`（非独立枚举值），NpuArch 同为 DAV_2201。

**核心关系：一对多** — 一个 NpuArch 可对应多个 SocVersion。对 NPU 核内算子开发，通常使用 NpuArch 区分芯片即可。

### 获取当前架构

```cpp
#include "platform/soc_spec.h"
#include "utils/tiling/platform/platform_ascendc.h"

auto platformInfo = context->GetPlatformInfo();
auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
NpuArch npuArch = ascendcPlatform.GetCurNpuArch();          // 返回 NpuArch 枚举
platform_ascendc::SocVersion socVer = ascendcPlatform.GetSocVersion();  // 返回 SocVersion 枚举
```

- `GetCurNpuArch()` 失败时返回 `NpuArch::DAV_RESV`
- `GetSocVersion()` 失败时返回 `SocVersion::RESERVED_VERSION`

### Ascend 950 / Ascend 350 (DAV_3510) 独有特性

| 特性 | 说明 | 典型算子 |
|-----|------|---------|
| Regbase 编程 | 直接操作寄存器 | 量化算子 |
| SIMT 编程 | 线程级并行 | 随机数、排序 |
| FP8 格式 | 8-bit 浮点 | 量化、动态量化 |

> **芯片长名对应**：Ascend950 对应 `Ascend950PR_9599`，Ascend350 对应 `Ascend350_355e`，编译选项中使用的 `COMPUTE_UNIT` 标志须区分。

---

## 新 SOC 芯片适配

当需要将已有算子适配到新的 Ascend SOC（芯片）时，需要按交付件维度逐一排查：

1. **算子注册** (`_def.cpp`) — 追加 `AddConfig`
2. **配置目录** (`config/`) — 复制基准芯片配置
3. **编译配置** (`CMakeLists.txt`) — 追加 COMPUTE_UNIT，**保留原始 if/else 语义**
4. **Tiling 代码** — 扩展 SocVersion/NpuArch 判断
5. **Infershape 代码** — 追加芯片字符串（如适用）
6. **op_api 运行时分发** — 扩展芯片判断分支 **（最容易遗漏）**
7. **ascendc_config.json** — 追加 compute_units（ops-transformer 除外），**禁止 json.load()**
8. **枚举/基础设施层** — 确认目标芯片枚举存在
9. **build.sh** — 追加目标芯片到 SUPPORT_COMPUTE_UNIT_SHORT 数组、usage 文本、example/simulator 路径判断
10. **CMake 语义校验** — 检查 if/else 是否被错误改写为 if/elseif/endif，确保 else() 不丢失

**核心原则：新芯片在运行时必须和基准芯片走完全相同的代码路径。**

> 完整的适配清单、逐项修改方法、排查命令和常见陷阱，详见 **[新 SOC 芯片适配指南](references/npu-arch-adapt.md)**。

---

## 参考文档

- [NPU 架构详细指南](references/npu-arch-guide.md) — 架构代际说明、开发指导、Ascend950 特性详解、兼容性检查清单
- [新 SOC 芯片适配指南](references/npu-arch-adapt.md) — 交付件总览、SOC 适配排查清单、逐项适配方法、仓库差异、芯片参数速查表、排查命令、常见陷阱

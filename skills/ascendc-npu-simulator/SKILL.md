---
name: ascendc-npu-simulator
description: NPU 仿真器技能。提供 CANN Simulator 的使用指导，包括精度仿真、性能仿真、流水线分析。当需要在无 NPU 硬件环境下验证算子功能、分析性能瓶颈、定位精度问题时使用。
---

# NPU 仿真器使用指南

## 概述

CANN Simulator 是一款面向算子开发场景的 SoC 级芯片仿真工具，主要功能：

- **精度仿真**：输出 bit 级精度结果，协助算子精度验证
- **性能仿真**：输出指令流水图，协助定位性能瓶颈

**特点**：与板上运行保持二进制兼容，无需真实芯片即可开发和验证，支持 Ascend950 等昇腾芯片架构

## 适用场景

| 场景 | 说明 |
|------|------|
| 无 NPU 硬件环境 | 在没有真实 NPU 硬件的情况下进行算子开发 |
| 精度验证 | 需要 bit 级精度验证的场景 |
| 性能调优 | 需要分析指令流水、定位性能瓶颈 |
| 资源受限 | 芯片资源紧缺时的替代验证方案 |

### 使用约束

| 约束项 | 说明 |
|--------|------|
| 单卡场景 | 仅支持单卡，代码中只能设置为 0 卡 |
| 算子类型 | 仅支持 AI Core 计算类算子（不支持 MC2/HCCL） |
| 架构限制 | 仅支持 X86，不支持 ARM |
| 环境要求 | CPU 16 核，内存 32GB 以上；Python >= 3.7，GCC >= 7.3，CMake >= 3.16 |

## 使用步骤

### 1. 环境准备

```bash
# 安装 CANN toolkit 后设置环境变量
source ${install_path}/cann/set_env.sh
```

### 2. 编译算子

```bash
mkdir build && cd build && cmake .. && make -j
export LD_LIBRARY_PATH=$(pwd)/lib:$LD_LIBRARY_PATH
```

### 3. 执行仿真

```bash
# 精度仿真 + 性能仿真（生成报告）
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
```

### 4. 查看性能流水

在 Chrome 浏览器中打开 `chrome://tracing`，拖入 `build/cannsim_*/report/trace_core0.json` 文件

### 5. 查看输出文件

```
build/cannsim_*/
├── cannsim.log               # 仿真执行日志
└── report/trace_core0.json   # 指令流水图文件
```

## 快速参考

| 命令 | 说明 |
|------|------|
| `cannsim record ./<exe> -s Ascend950` | 执行精度仿真 |
| `cannsim record ./<exe> -s Ascend950 --gen-report` | 执行性能仿真并生成报告 |
| `source ${install_path}/cann/set_env.sh` | 配置 CANN 环境变量 |
| `export LD_LIBRARY_PATH=$(pwd)/lib:$LD_LIBRARY_PATH` | 设置动态库路径 |

## 常见问题

| 问题 | 解决方法 |
|------|---------|
| CMake 找不到 CANN | 检查 `ASCEND_HOME_PATH` 环境变量 |
| 仿真失败 | 确保代码中只设置 0 卡，仅使用 AI Core 计算算子 |
| 性能报告未生成 | 确保使用 `--gen-report` 参数 |

## 参考资料

- [references/environment-setup.md](references/environment-setup.md) - 环境配置详解
- [references/compilation-guide.md](references/compilation-guide.md) - 编译配置详解
- [references/performance-analysis.md](references/performance-analysis.md) - 性能分析方法
- [references/simulator-commands.md](references/simulator-commands.md) - 仿真命令参考
- [references/troubleshooting.md](references/troubleshooting.md) - 问题排查指南

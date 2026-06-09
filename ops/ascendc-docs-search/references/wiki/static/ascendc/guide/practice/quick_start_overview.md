---
title: AscendC 快速入门与项目概述
ID: wiki_static_ascendc_guide_practice_quick_start_overview
tags: [ascendc, quick-start, setup, devkit]
sources: ["raw/static/ascendc/asc-devkit/docs/quick_start.md lines 1-250", "raw/static/ascendc/asc-devkit/docs/README.md lines 1-58"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 快速入门与项目概述

AscendC 是 CANN 针对算子开发场景推出的编程语言，原生支持 C 和 C++ 标准规范，兼具开发效率和运行性能。asc-devkit 是 AscendC 的开源开发套件仓，提供完整的 API 类库和开发工具链。

## 项目结构

asc-devkit 仓库的关键目录：

```
├── docs/                    # 文档目录
│   ├── api/                 # API 文档
│   │   ├── context/         # 每个 API 的详细说明（2091 文件）
│   │   └── README.md        # API 列表总览
│   ├── quick_start.md       # 快速入门
│   ├── asc_adv_api_contributing.md   # 高阶 API 贡献指南
│   ├── asc_basic_api_contributing.md # 基础 API 贡献指南
│   └── asc_c_api_contributing.md     # C API 贡献指南
│   └── README.md            # 项目文档说明
├── tests/                   # 测试用例
├── tools/                   # 编译与运行工具
```

## API 类库体系

AscendC 提供 6 大类 API：

| 类别 | 说明 | 兼容性 |
|------|------|--------|
| **基础数据结构** | LocalTensor、GlobalTensor、Coordinate、Layout、TensorTrait | 保证兼容 |
| **C API** | 纯C风格接口，开放芯片完备编程能力，基于指针编程 | 保证兼容 |
| **基础 API** | 对硬件能力的抽象，开放芯片能力。标注 ISASI 的接口不保证跨硬件兼容 | 部分兼容 |
| **高阶 API** | 常用计算算法封装（数学库、Matmul、Softmax 等），调用多种基础 API 实现 | 保证兼容 |
| **SIMT API** | 单指令多线程 API，适合离散访问和复杂控制逻辑场景 | - |
| **Utils API** | 通用工具类，涵盖标准库、平台信息获取、运行时编译及日志输出 | - |

## 环境搭建

### Docker 方式（推荐）

1. 安装驱动与固件（昇腾 NPU 24.1.0+），使用 `npu-smi info` 确认版本
2. 拉取预集成镜像：
   ```bash
   # ARM 架构
   docker pull --platform=arm64 swr.cn-south-1.myhuaweicloud.com/ascendhub/cann:8.5.0-910b-ubuntu22.04-py3.10-ops
   # X86 架构
   docker pull --platform=amd64 swr.cn-south-1.myhuaweicloud.com/ascendhub/cann:8.5.0-910b-ubuntu22.04-py3.10-ops
   ```
3. 运行 Docker，挂载 NPU 设备：
   ```bash
   docker run --name cann_container --device /dev/davinci0 \
     --device /dev/davinci_manager --device /dev/devmm_svm \
     --device /dev/hisi_hdc \
     -v /usr/local/dcmi:/usr/local/dcmi \
     -v /usr/local/bin/npu-smi:/usr/local/bin/npu-smi \
     -v /usr/local/Ascend/driver/lib64/:/usr/local/Ascend/driver/lib64/ \
     -it <镜像名> bash
   ```
4. 验证环境：`npu-smi info` 和 `cat /usr/local/Ascend/cann/share/info/asc-devkit/version.info`

### 源码编译方式

1. 安装依赖：python ≥ 3.9.0, gcc ≥ 7.3.0, cmake ≥ 3.16.0, patch
2. 安装 CANN toolkit 包（9.0.0 版本）
3. 安装 CANN ops 包（运行态依赖，编译时可跳过）
4. 配置环境变量：`source /usr/local/Ascend/cann/set_env.sh`
5. 下载源码：`git clone https://gitcode.com/cann/asc-devkit.git`

## 编译安装

```bash
bash build.sh --pkg
# 编译完成后在 build_out/ 目录生成 cann-asc-devkit_<version>_linux-<arch>.run
cd build_out
./cann-asc-devkit_<version>_linux-<arch>.run --full
```

## UT 验证

依赖 pytest ≥ 8.0.0、coverage ≥ 4.5.4、lcov ≥ 1.16，执行命令：

```bash
bash build.sh --adv_test          # 高阶 API 测试
bash build.sh --basic_test_one    # 基础 API Part 1
bash build.sh --basic_test_two    # 基础 API Part 2
bash build.sh --basic_test_three  # 基础 API Part 3
```

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/quick_start.md]]
- [[raw/static/ascendc/asc-devkit/docs/README.md]]
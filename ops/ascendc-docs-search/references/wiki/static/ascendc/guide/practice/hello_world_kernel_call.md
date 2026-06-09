---
title: HelloWorld核函数直调入门
ID: wiki_static_ascendc_guide_practice_hello_world_kernel_call
tags: [practice, quickstart, kernel-call, npu, compilation]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/00_quickstart/README.md lines 1-11", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/00_quickstart/hello_world_npu/README.md lines 1-57", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/00_quickstart/README.md lines 1-11", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/00_quickstart/hello_world_npu/README.md lines 1-57", "raw/static/ascendc/asc-devkit/examples/README.md lines 1-18"]
created: 2026-06-03
updated: 2026-06-03
---

# HelloWorld核函数直调入门

本页面介绍 AscendC HelloWorld 算子的核函数直调方法，展示从核函数定义到 NPU 端执行验证的完整流程。这是 AscendC 编程的第一个实践样例。

## <<<>>> 内核调用符

AscendC 使用 `<<<>>>` 内核调用符启动核函数在 NPU 侧执行，语法类似于 CUDA 的 `<<<gridDim, blockDim>>>`：

```
kernel_name<<<blockNum, threadNum>>>(arg1, arg2, ...);
```

- `blockNum`：启动的核数（对应 AI Core 数量）
- `threadNum`：SIMT 模式下每核线程数（SIMD 模式下通常为 1）

HelloWorld 示例中核函数仅调用 `printf` 打印输出，每个核（Block）独立执行：

```
[Block (0/8)]: Hello World!!!
[Block (1/8)]: Hello World!!!
...
[Block (7/8)]: Hello World!!!
```

## 编译与运行流程

所有 examples 样例遵循统一的编译运行流程：

**1. 配置环境变量**

根据 CANN 安装方式选择对应命令：
```bash
source /usr/local/Ascend/cann/set_env.sh      # root 默认路径
source $HOME/Ascend/cann/set_env.sh            # 非 root 默认路径
source ${install_path}/cann/set_env.sh         # 指定路径
```

**2. 编译执行**
```bash
mkdir -p build && cd build
cmake ..; make -j
./demo
```

**3. npu-arch 编译选项**

CMakeLists.txt 中需根据执行环境设置 `--npu-arch`：

| 产品型号 | npu-arch 参数 |
|---|---|
| Ascend 950PR/950DT | `--npu-arch=dav-3510` |
| Atlas A3/A2 训练/推理 | `--npu-arch=dav-2201` |
| Atlas 推理系列 AI Core | `--npu-arch=dav-2002` |

## 工程目录结构

HelloWorld NPU 样例的典型目录结构：

```
hello_world_npu/
├── CMakeLists.txt      # 编译工程文件（含 npu-arch 选项）
└── hello_world.asc      # AscendC 算子实现 & 调用样例
```

`.asc` 文件包含核函数实现和 `main()` 函数，main 函数通过 `<<<>>>` 调用核函数。

## 三种 API 风格的 HelloWorld

| API 风格 | 路径 | 说明 |
|---|---|---|
| SIMD C++ API | `examples/01_simd_cpp_api/00_introduction/00_quickstart/` | 基础 <<<>>> 直调 |
| SIMD C API | `examples/02_simd_c_api/00_introduction/00_quickstart/` | C API 风格 <<<>>> 直调 |
| SIMT API | `examples/03_simt_api/00_introduction/` | SIMT <<<>>> 直调（多线程） |

三种风格的 HelloWorld 流程一致，区别在于核函数内部的实现方式。详见 [[wiki/static/ascendc/guide/practice/quick_start_overview.md]]。

## 交叉引用

- 核函数编程模型与指令体系：[[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]
- 快速入门总览：[[wiki/static/ascendc/guide/practice/quick_start_overview.md]]
- Add 算子多种实现实战：[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]]
- 算子编译与调用工程：[[wiki/static/ascendc/guide/engineering/operator_compilation_invocation.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/00_quickstart/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/00_quickstart/hello_world_npu/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/00_quickstart/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/00_quickstart/hello_world_npu/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/README.md]]
---
title: AscendC 自定义算子工程结构
ID: wiki_static_ascendc_guide_engineering_project_structure
tags: [ascendc, engineering, project-structure, directory, naming, architecture]
sources: ["raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md lines 93-160", "raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md lines 138-235", "raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md lines 68-102"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 自定义算子工程结构

asc-devkit 仓库为三类API（基础API、高阶API、C API）分别设计了独立的目录结构和实现架构。本文梳理三类API的目录规划、文件命名规范和核心架构设计。

## 基础API工程结构

### 目录规划

```
asc-devkit/
├── include/basic_api/            # 接口声明层
│   ├── kernel_operator_common_intf.h
│   ├── kernel_operator_vec_binary_intf.h
│   ├── kernel_operator_vec_unary_intf.h
│   ├── kernel_operator_data_copy_intf.h
│   ├── kernel_operator_fixpipe_intf.h
│   ├── kernel_operator_mm_intf.h
│   ├── kernel_operator_scalar_intf.h
│   ├── kernel_operator_sys_var_intf.h
│   ├── kernel_operator_atomic_intf.h
│   ├── kernel_tensor.h
│   └── kernel_struct_*.h
├── impl/basic_api/               # 指令实现层
│   ├── dav_m200/                 # NPU ARCH 200x 架构
│   ├── dav_c220/                 # NPU ARCH 220x 架构
│   └── CMakeLists.txt
├── tests/api/basic_api/          # 测试用例
└── docs/api/context/             # 文档
```

### 三层架构

基础API采用**三层架构**设计：

| 层次 | 路径 |职责 | 示例 |
|------|------|------|------|
| **接口声明层** | `include/basic_api/` | 定义LocalTensor风格函数原型，声明模板参数 | `Add(LocalTensor, LocalTensor, ...)` |
| **指令实现层** | `impl/basic_api/dav_*/` | 调用硬件底层指令（vadd等），处理架构差异 | `AddImpl(__ubuf__ T*, ...)` → `vadd(...)` |
| **接口封装层** | `impl/basic_api/*_intf_impl.h` | LocalTensor→指针的参数转换，调用Impl | `Add(dst.GetPtr(), src.GetPtr(), ...)` |

接口声明层通过 `#include "impl/basic_api/..."` 引入封装层，实现编译期自包含。

### 文件命名规范

| 文件类型 | 命名规范 | 示例 |
|---------|---------|------|
| 接口头文件 | `kernel_operator_<category>_intf.h` | `kernel_operator_vec_binary_intf.h` |
| 实现文件 | `kernel_operator_<category>_impl.h` | `kernel_operator_vec_binary_impl.h` |
| 测试文件 | `test_operator_<category>.cpp` | `test_operator_vec_binary.cpp` |
| 文档文件 | `<api>.md` | `Add.md` |

### API分类

| 分类 | 说明 | 示例 |
|------|------|------|
| vec_binary | 矢量二元运算 | Add, Sub, Mul, Div, Max, Min |
| vec_unary | 矢量一元运算 | Relu, Exp, Cast, Abs |
| vec_reduce | 矢量归约 | Sum, Max, Mean |
| data_copy | 数据搬运 | DataCopy, LoadData |
| fixpipe | 流水线控制 | Fixpipe |
| mm | 矩阵乘法 | Mmad, Conv2D |
| scalar | 标量运算 | ToFloat |
| atomic | 原子操作 | AtomicAdd, AtomicCAS |

## C API工程结构

### 目录规划

```
asc-devkit/
├── include/c_api/                # C API头文件
│   ├── vector_compute/           # 矢量计算（vector_compute.h）
│   ├── scalar_compute/           # 标量计算
│   ├── vector_datamove/          # 矢量数据搬运
│   ├── cube_compute/             # Cube计算
│   ├── cube_datamove/            # Cube数据搬运
│   ├── sync/                     # 同步控制
│   ├── cache_ctrl/               # 缓存控制
│   ├── atomic/                   # 原子操作
│   ├── sys_var/                  # 系统变量
│   ├── misc/                     # 杂项
│   ├── utils/                    # 工具+常量+debug(asc_dump/printf/assert)
│   ├── asc_simd.h                # 总入口
│   └── c_api_utils_intf.h
├── impl/c_api/                   # C API实现
│   ├── instr_impl/
│   │   ├── npu_arch_2201/        # 220X架构实现
│   │   └── npu_arch_3510/        # 351X架构实现
│   ├── utils/c_api_utils_impl.cpp
│   └── stub/cce_stub.h
├── tests/api/c_api/              # 按架构组织测试
│   ├── npu_arch_2201/
│   ├── npu_arch_3510/
│   └── common/
└── docs/api/context/c_api/       # 文档
```

### 文件组织原则

1. **按功能分类**：矢量计算、标量计算、数据搬运等
2. **按架构隔离**：不同NPU架构的实现分开组织（npu_arch_2201/3510）
3. **接口与实现分离**：include/ 存放声明，impl/ 存放实现
4. **测试按架构组织**：便于多架构测试和维护

### C API文件命名规范

- 头文件：`<category>.h`（如 `vector_compute.h`）
- 实现文件：`<api_name>_impl.h`（如 `asc_abs_impl.h`）
- 测试文件：`test_<api>_instr.cpp`（如 `test_add_instr.cpp`）
- 文档文件：`<api_name>.md`（如 `asc_add.md`）

## 高阶API工程结构

高阶API目录布局：

```
include/adv_api/                  # 对外接口
├── <category>/                   # 按功能分类（math/nn/...）
│   ├── <api>.h                   # Kernel侧接口
│   ├── <api>_tiling.h            # Tiling侧接口声明
│   └── <api>_tiling_intf.h       # Tiling接口定义
├── kernel_api.h                  # 所有API头文件总入口
└── tiling_api.h                  # 所有Tiling接口总入口

impl/adv_api/                     # 内部实现
├── detail/<category>/<api>/      # Kernel侧实现
│   └── <api>_common_impl.h
├── tiling/<category>/            # Tiling侧实现
│   └── <api>_tiling_impl.cpp
└── tiling/CMakeLists.txt         # 编译配置

tests/api/adv_api/                # 测试用例
├── <category>/<api>/             # 按功能组织
└── tiling/test_tiling.cpp        # 统一Tiling测试
```

关键约定：
- `kernel_api.h` 包含所有高阶API头文件，调用时只需引入此文件
- `tiling_api.h` 包含所有Tiling接口头文件
- Tiling 实现需在 `CMakeLists.txt` 中 `add_library(tiling_api STATIC ...)` 注册

## 与其他页面的关系

- 编程模型详见 [[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]
- Tiling策略详见 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- API开发流程详见 [[wiki/static/ascendc/guide/engineering/api_development_workflow.md]]
- C API概览详见 [[wiki/static/ascendc/guide/api/c_api_overview.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md]]
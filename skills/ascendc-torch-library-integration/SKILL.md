---
name: ascendc-torch-library-integration
description: |
  将已有 Ascend C <<<>>> 直调工程通过 TORCH_LIBRARY 对接到 PyTorch，实现 torch.ops.npu.xxx() 调用。
  使用 PyTorch 原生算子注册机制，支持 torch.compile/torch.export 等高级特性。
  触发：用户提到 TORCH_LIBRARY、.asc 对接 PyTorch、Python 调用 Ascend C 算子、注册到 torch、算子接入 PyTorch dispatch、
  PyTorch binding、torch extension、或想在 Python 中用 torch.ops.xxx() 调用已有 Ascend C kernel。
  不适用：从零建工程（用 ascendc-direct-invoke-template）；注册调用转直调（用 ascendc-registry-invoke-to-direct-invoke）。
---

# Ascend C 算子 TORCH_LIBRARY 对接指南

## 前置条件

- 已有可编译运行的 Ascend C `<<<>>>` 直调工程
- 环境已安装：torch、torch_npu
- CANN 环境已配置（`ASCEND_HOME_PATH` 已设置）

## 目标产出

无论源工程是什么目录结构，改造后都需要以下文件：

```
├── xxx_tiling.h             (Tiling 结构体 + 常量，kernel 和 host 共用)
├── xxx_kernel.asc           (纯 kernel 代码，引用 xxx_tiling.h)
├── xxx.asc                  (host+main 可执行文件入口，引用 xxx_kernel.asc)
├── xxx_host.cpp             (Host 侧：torch::Tensor 接口 + Tiling 计算 + kernel launch)
├── register.cpp             (TORCH_LIBRARY 注册)
├── ops.h                    (函数声明)
└── CMakeLists.txt           (双 target：可执行文件 + libxxx_ops.so)
```

**已存在的文件保留不动，缺失的按 Step 逐个补齐。**

## 架构原理

```
文件依赖:
  xxx_tiling.h                  (单一数据源：Tiling 结构体 + 常量)
    ├── xxx_kernel.asc          (#include "xxx_tiling.h")
    │   └── xxx.asc             (#include "xxx_kernel.asc"，间接引入)
    └── xxx_host.cpp            (#include "xxx_tiling.h")

Python 调用链:
  torch.ops.npu.xxx(x1, x2)
      │
      ▼ PyTorch dispatch（PrivateUse1 后端）
  ascend_kernel::xxx_host()          ← xxx_host.cpp 实现
      │
      ├─ ComputeTiling()             ← 计算 Tiling 参数
      ├─ aclrtMemcpy(tiling→device)  ← Tiling 搬到 device
      └─ xxx_kernel(...)             ← <<<>>> 直调 kernel 入口
            │
            ▼ NPU 执行
```

## 改造步骤

### Step 0: 拆分 kernel 与 host（仅单文件 .asc 工程需要）

**跳过条件**：kernel 和 host 已在不同文件中。

对单文件 `.asc` 工程（kernel + host + main 在一个文件里），执行以下操作：

1. **提取 `xxx_tiling.h`**：从原 `.asc` 中提取以下内容到新文件 `xxx_tiling.h`：
   - 命名常量（`constexpr`，如 `TILE_LENGTH`、`DOUBLE_BUFFER`）
   - Tiling 数据结构体（`struct XxxTilingData`）
   
   `xxx_tiling.h` 只含纯 C/C++ 语法，不含 `__aicore__`、`__gm__` 等 ASC 关键字。所有编译单元（kernel、host main、torch host）共用此文件。

2. **提取 `xxx_kernel.asc`**：从原 `.asc` 中剪切以下内容到新文件 `xxx_kernel.asc`：
   - `#include "kernel_operator.h"` 及 ASC 专用头文件
   - `#include "xxx_tiling.h"`（替代原有的内联常量和结构体）
   - Kernel 类（`class KernelXxx`）
   - 核函数入口（`extern "C" __global__ __vector__ void xxx_kernel(...)`）
   
   `xxx_kernel.asc` 只含 ASC 语法，不含任何 host 代码（main、文件读写、iostream 等）。

3. **改造原 `.asc`**：删除已剪切的 kernel 内容，改为：
   ```cpp
   #include "xxx_kernel.asc"    // 引用拆出的纯 kernel 文件
   // ... 以下保留原有的 host 侧代码（main 等），不做任何修改
   ```

4. **验证**：编译可执行文件目标，确认拆分未破坏功能。

### Step 1: 创建 `ops.h`（函数声明）

**已存在则跳过。**

读取模板：[templates/ops_template.h](templates/ops_template.h)

在 `ascend_kernel` 命名空间中声明算子函数签名，供 `register.cpp` 和 `xxx_host.cpp` 共用。

### Step 2: 创建 `xxx_host.cpp`（Host 实现）

这是核心文件。读取源工程代码后，基于模板改造：[templates/host_template.cpp](templates/host_template.cpp)

模板中的 Tiling 结构体和 `ComputeTiling` 函数是**示例占位**，应替换为源工程的实际定义和计算逻辑。

**关键设计决策**：
- `#include "acl/acl.h"` 放在 torch 头文件**之前**——torch 的宏会干扰 ACL 头文件解析
- `#include "xxx_tiling.h"` 引入 Tiling 结构体和常量
- 参数校验用 `x1.is_privateuseone()`（C++ API），不是 `is_npu()`
- 框架 stream：`c10_npu::getCurrentNPUStream().stream(false)`，torch_npu 已初始化设备，无需手动 `aclrtSetDevice`

**适配指引**：Tiling 计算、kernel 入口声明、kernel 调用方式等需从源码提取。详见 [references/operation_checklist.md](references/operation_checklist.md)。

### Step 3: 创建 `register.cpp`（算子注册）

**已存在则跳过。**

读取模板：[templates/register_template.cpp](templates/register_template.cpp)

用 `TORCH_LIBRARY_FRAGMENT(npu, m)` 定义签名，`TORCH_LIBRARY_IMPL(npu, PrivateUse1, m)` 绑定实现。推荐用 FRAGMENT 版本，允许多文件注册同一命名空间。

### Step 4: 更新 CMakeLists.txt

读取模板：[templates/CMakeLists_template.cmake](templates/CMakeLists_template.cmake)

双目标结构：保留原有可执行文件 Target，新增 `add_library(xxx_ops SHARED ...)` 编译 `.so`。`set(CMAKE_CXX_STANDARD 17)` 不可省略。`npu-arch` 按实际芯片修改：A2/A3=dav-2201, A5=dav-3510。

kernel 文件形态不同时的 CMakeLists 处理方式见 [references/operation_checklist.md](references/operation_checklist.md)。

**注意**：如果 CMakeLists.txt 中已有 PyTorch 相关的 Target，直接替换为新的 Target 2 配置，不要保留旧目标。

### Step 5: 编译验证

```bash
mkdir -p build && cd build
cmake .. && make -j4
```

编译成功后会产出：
- `build/<operator_name>_custom` — 原有可执行文件（直调验证）
- `build/libxxx_ops.so` — PyTorch 扩展库

### Step 6: Python 测试

```python
import torch
import torch_npu

torch.ops.load_library("build/libxxx_ops.so")

x1 = torch.randn(1024, 4096, dtype=torch.float32).npu()
x2 = torch.randn(1024, 4096, dtype=torch.float32).npu()

y = torch.ops.npu.xxx(x1, x2)

assert y.is_npu                # 注意：Python 中是 property 不是方法
assert torch.allclose(y.cpu(), x1.cpu() + x2.cpu())
```

多算子场景加载多个 `.so` 即可：

```python
torch.ops.load_library("/path/to/libadd1_ops.so")
torch.ops.load_library("/path/to/libmul1_ops.so")

y1 = torch.ops.npu.add1(x1, x2)
y2 = torch.ops.npu.mul1(x1, x2)
```

## 多算子扩展

一个 `.so` 可注册多个算子：

```
register.cpp:
  TORCH_LIBRARY_FRAGMENT(npu, m) {
      m.def("op_a(Tensor x1, Tensor x2) -> Tensor");
      m.def("op_b(Tensor x1, Tensor x2) -> Tensor");
  }
  TORCH_LIBRARY_IMPL(npu, PrivateUse1, m) {
      m.impl("op_a", TORCH_FN(ascend_kernel::op_a));
      m.impl("op_b", TORCH_FN(ascend_kernel::op_b));
  }
```

## 踩坑清单

遇到编译/链接/运行时问题时，读取 [references/troubleshooting.md](references/troubleshooting.md)。

## 参考资源

- 官方 TORCH_LIBRARY 示例：`asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/torch_library/`
- PyTorch 框架适配文档：`asc-devkit/docs/guide/编程指南/附录/AI框架算子适配/PyTorch框架.md`
- PyTorch Custom Operators：https://pytorch.org/tutorials/advanced/torch_script_custom_ops.html

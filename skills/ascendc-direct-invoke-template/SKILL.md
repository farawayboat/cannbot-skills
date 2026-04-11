---
name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"时使用本 skill。
---

# Ascend C Kernel 直调工程

## 使用方法

1. **复制样例目录**：
   **your_project_name**是你的算子名称
   ```bash
   # 若算子目录<your_project_name>未创建
   cp -r references/add_kernel <your_project_name>
   # 若算子目录<your_project_name>已存在
   cp -r references/add_kernel/* <your_project_name>
   cd <your_project_name>
   ```

2. **阅读代码中的注释**（搜索 `[MODIFY]` 标记），修改以下内容：
   - 类名和 kernel 函数名
   - Tiling 结构体（`add_tiling.h`）
   - 计算逻辑（`add_kernel.asc`）
   - 输入/输出数量
   - `CMakeLists.txt` 中的目标名

3. **编译运行**：
   ```bash
   # 完整流程（含编译）
   bash run.sh

   # 仅运行测试，复用已有编译产物（代码审查阶段使用，避免重复编译）
   bash run.sh --skip-build
   ```
   > `run.sh` 在运行 kernel 前会自动删除旧的 `output/output.bin`，确保精度验证读取的是本次运行的新鲜输出。

## 文件结构

模板默认采用三文件拆分结构，PyTorch 对接开箱即用：

```
├── add_tiling.h        Tiling 常量 + 结构体（纯 C/C++，kernel 和 host 共用）
├── add_kernel.asc      纯 kernel 代码（KernelAdd 类 + add_custom 核函数入口）
├── add.asc             Host + main 入口（#include "add_kernel.asc"）
├── add_host.cpp        PyTorch host 实现（Tiling 计算 + kernel launch）
├── register.cpp        TORCH_LIBRARY 注册
├── ops.h               函数声明
├── data_utils.h        数据读写工具
├── CMakeLists.txt      双 target：可执行文件 + libadd_ops.so
└── scripts/            数据生成和验证脚本
```

## PyTorch 对接

模板已内置 PyTorch 对接，编译后即可使用：

```python
import torch
import torch_npu

torch.ops.load_library("build/libadd_custom_ops.so")
y = torch.ops.npu.add_custom(x1, x2)
```

详见 `ascendc-torch-library-integration` skill 了解完整对接细节。

## 文件说明

| 文件 | 说明 |
|------|------|
| `references/add_kernel/add_tiling.h` | Tiling 常量和结构体 |
| `references/add_kernel/add_kernel.asc` | **Kernel 核心样例**，包含详细注释和修改指南 |
| `references/add_kernel/add.asc` | Host + main 入口 |
| `references/add_kernel/add_host.cpp` | PyTorch host 实现 |
| `references/add_kernel/register.cpp` | TORCH_LIBRARY 注册 |
| `references/add_kernel/ops.h` | 函数声明 |
| `references/add_kernel/data_utils.h` | 数据读写工具 |
| `references/add_kernel/scripts/` | 数据生成和验证脚本 |
| `references/kernel_launch_details.md` | 深入理解：编程模型、性能优化技巧 |

## 代码关键模式

在 `add_kernel.asc` 和 `add.asc` 中可直接学习：

- **内存分配**: `TPipe` + `TQue` 管理 UB Buffer
- **数据流**: CopyIn → Compute → CopyOut 三段模式
- **同步**: `EnQue/DeQue` 确保操作顺序
- **Host 流程**: ACL 初始化 → KernelCall → 资源释放

## 参考资源

- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
- NPU 架构配置详见 `ascendc-npu-arch` skill
- PyTorch 对接详见 `ascendc-torch-library-integration` skill

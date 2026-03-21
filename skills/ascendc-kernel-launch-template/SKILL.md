---
name: ascendc-kernel-launch-template
description: |
  Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供工程结构、代码模板和最佳实践参考。
  无论用户何时需要：创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、为算子创建独立测试工程，
  或者提及"Kernel直调"、"<<<>>>内核调用"、"单文件算子开发"，都应使用本 skill。
---

# Ascend C Kernel 直调工程

## 概述

本 Skill 帮助你快速创建 Ascend C Kernel 直调工程项目。Kernel 直调通过内核调用符 `<<<>>>` 直接在 host 代码中调用核函数，无需编写单独的 host 端框架代码。

**适用场景**：学习 Ascend C 编程、快速原型验证、性能调优、单元测试

## 工程结构

```
<project_name>/
├── <operator_name>.asc      # Ascend C 算子实现 + Host 调用代码
├── data_utils.h             # 数据读写工具函数
├── CMakeLists.txt           # CMake 构建配置
├── README.md                # 项目说明文档
└── scripts/
    ├── gen_data.py          # 测试数据生成脚本
    └── verify_result.py     # 结果验证脚本
```

## 快速开始

### 方式一：使用脚本自动创建

```bash
python3 scripts/init_project.py --name <project_name> --operator <operator_name>
```

### 方式二：手动创建

1. **确认需求**：算子名称、输入输出规格、目标 NPU 架构、测试规格

2. **创建目录**：`mkdir -p <project_name>/{scripts,input,output}`

3. **复制模板**：从 `templates/` 目录复制并修改模板文件

4. **编译运行**：
   ```bash
   source ${ASCEND_HOME_PATH}/set_env.sh
   mkdir -p build && cd build && cmake .. && make -j
   cd .. && python3 scripts/gen_data.py
   cd build && ./<operator_name>
   python3 ../scripts/verify_result.py output/output.bin output/golden.bin
   ```

## 模板文件

| 文件 | 用途 | 修改要点 |
|------|------|----------|
| `operator.asc.template` | 算子实现主文件 | 修改计算逻辑、输入输出数量 |
| `data_utils.h` | 数据读写工具 | 通常无需修改 |
| `CMakeLists.txt.template` | 编译配置 | 配置 `--npu-arch` 参数 |
| `scripts/gen_data.py.template` | 测试数据生成 | 修改 shape、dtype 和计算逻辑 |
| `scripts/verify_result.py.template` | 结果验证 | 修改 dtype 和容差参数 |

## 最佳实践

详细说明见 `references/kernel_launch_details.md`：

- **内存分配**：优先使用 LocalMemAllocator（简单易用），性能敏感场景使用 TQue 手动分配
- **Double Buffer**：使用两个 Event ID 交替执行 MTE2 和 MTE3
- **事件同步**：推荐 MTE2 等待 MTE3 的同步方式
- **Host 内存管理**：遵循 ACL 标准流程
- **Tiling 设计**：数据对齐、负载均衡、边界处理

## 参考资源

- `references/kernel_launch_details.md` - 深入理解：Kernel 直调原理、编程模型、性能优化、调试技巧
- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples) - 官方样例仓库

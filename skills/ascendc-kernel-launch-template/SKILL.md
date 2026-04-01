---
name: ascendc-kernel-launch-template
description: |
  Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。
  当用户需要：创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、为算子创建独立测试工程，
  或提及"Kernel直调"、"<<<>>>内核调用"、"单文件算子开发"时，使用本 skill。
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

2. **阅读 `add.asc` 中的注释**（搜索 `[MODIFY]` 标记），修改以下内容：
   - 类名和 kernel 函数名
   - Tiling 结构体
   - 计算逻辑
   - 输入/输出数量
   - `CMakeLists.txt` 中的目标名

3. **编译运行**：
   ```bash
   source ${ASCEND_HOME_PATH}/set_env.sh
   mkdir -p build && cd build && cmake .. && make -j
   cd .. && python3 scripts/gen_data.py
   cd build && ./<op_name>
   python3 ../scripts/verify_result.py output/output.bin output/golden.bin
   ```

## 文件说明

| 文件 | 说明 |
|------|------|
| `references/add_kernel/add.asc` | **核心样例**，包含详细注释和修改指南 |
| `references/add_kernel/data_utils.h` | 数据读写工具 |
| `references/add_kernel/scripts/` | 数据生成和验证脚本 |
| `references/kernel_launch_details.md` | 深入理解：编程模型、性能优化技巧 |

## 代码关键模式

在 `add.asc` 中可直接学习：

- **内存分配**: `LocalMemAllocator` 简化 UB 分配
- **数据流**: CopyIn → Compute → CopyOut 三段模式
- **同步**: `PipeBarrier<PIPE_*>` 确保操作顺序
- **Host 流程**: ACL 初始化 → KernelCall → 资源释放

## 参考资源

- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
- NPU 架构配置详见 `ascendc-npu-arch` skill

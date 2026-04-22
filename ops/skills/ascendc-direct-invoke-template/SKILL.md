---
name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"时使用本 skill。
---

# Ascend C Kernel 直调工程

本 skill 提供两条独立的样例：**Vector 类**（element-wise，以 Add 为代表）与 **Cube/Matmul 类**（矩阵乘法）。根据用户算子类型先路由到对应模板，再按其注释修改。

## 路由决策

| 用户需求 | 选择模板 | 典型特征 |
|---------|---------|---------|
| 逐元素/归约/广播（add、mul、relu、softmax、layernorm…） | **`references/add_kernel/`** | 只用 UB / vector 单元；CopyIn→Compute→CopyOut 三段式 |
| 矩阵乘 / GEMM / BMM / Matmul 融合（matmul、量化 matmul、matmul+bias、attention QK/PV…） | **`references/matmul_kernel/`** | 依赖 Cube 单元；L1/L0A/L0B/L0C 四级缓存；需要 tiling + scheduler |
| 含 Cube + Vector 混合（matmul+softmax、FA、MoE…） | **`references/matmul_kernel/`** 为基，在 Kernel 里再组合 vector 段 | 混合核，Cube 侧为主干 |

**快速判断**：算子里是否需要 `Mad/MMAD/矩阵乘` → 有则 matmul 分支；无则 add 分支。

## 使用方法

### A. Vector / Element-wise 算子（Add 分支）

1. **复制样例目录**：**your_project_name** 是你的算子名称
   ```bash
   # 若目录未创建
   cp -r references/add_kernel <your_project_name>
   # 若已存在
   cp -r references/add_kernel/* <your_project_name>
   cd <your_project_name>
   ```

2. **阅读 `add.asc` 中的注释**（搜索 `[MODIFY]`），修改以下内容：
   - 类名和 kernel 函数名
   - Tiling 结构体
   - 计算逻辑（`Add` → 目标 vector API）
   - 输入/输出数量
   - `CMakeLists.txt` 中的目标名

3. **编译运行**：
   ```bash
   bash run.sh                      # 完整流程
   bash run.sh --skip-build         # 复用已编译产物
   ```
   > `run.sh` 在运行前会删除旧的 `output/output.bin`，确保精度验证读取的是本次运行的新输出。

### B. Matmul / Cube 算子（Matmul 分支）

1. **复制样例目录**：
   ```bash
   cp -r references/matmul_kernel <your_project_name>
   cd <your_project_name>
   ```

2. **阅读 `matmul_custom.cpp` 中的 `[MODIFY]` 标记**，修改点按优先级：
   - **(1) dtype**：`AType / BType / CType`（bf16 / fp16 / fp8 / fp4…），同步 `sizeA/B/C` 字节数
   - **(2) LayoutA / LayoutB**：`RowMajor` / `ColumnMajor`；B 侧一般在 host 按 `transB` 实例化两份 kernel
   - **(3) Kernel 函数名与 CMake 目标名**：`matmul_custom` → `<your_op>_custom`（`run.sh` 中 `OP_NAME` 同步）
   - **(4) TilingData / Tiling 引擎**：`include/tiling/matmul_tiling_data.h` + `matmul_tiling.h`；新增 bias/scale 字段需同步
   - **(5) BlockMmad 特化**：通常无需改；需要量化/MX/Attention 变种时在 `include/policy/dispatch_policy.h` 加新 tag，在 `include/block/matmul_block_mmad.h` 加新 SFINAE 特化
   - **(6) gen_data.py**：生成 A/B 输入，golden 用 fp32 计算后 cast 到目标 dtype

3. **编译运行**：
   ```bash
   bash run.sh                      # 默认 256 256 256，transA=false transB=true
   bash run.sh 1024 1024 1024       # 指定 M K N
   bash run.sh 256 256 256 false false   # 指定 transA transB
   bash run.sh --skip-build 256 256 256  # 跳过编译
   ```

## 文件说明

### 通用入口
| 文件 | 说明 |
|------|------|
| `SKILL.md` | 本文件，路由与入口 |
| `references/kernel_launch_details.md` | **进阶（通用）**：内存层次、Double Buffer、同步机制、多 I/O |
| `references/matmul_kernel_launch_details.md` | **进阶（Matmul 专用）**：四层架构、Cube 内存层次、SWAT tiling、serpentine 调度、ping-pong 流水、dtype 切换 |

### Add 分支
| 文件 | 说明 |
|------|------|
| `references/add_kernel/add.asc` | 核心样例，含详细注释 |
| `references/add_kernel/data_utils.h` | 数据读写工具 |
| `references/add_kernel/scripts/` | 数据生成和验证脚本 |

### Matmul 分支
| 文件 | 说明 |
|------|------|
| `references/matmul_kernel/matmul_custom.cpp` | 核心样例 launcher，含 `[MODIFY]` 标记 |
| `references/matmul_kernel/include/kernel/matmul_kernel.h` | Kernel 模板层：GM Tensor 构造 + scheduler/mmad 驱动 |
| `references/matmul_kernel/include/block/matmul_block_mmad.h` | BlockMmad：L1/L0/L0C 三级 ping-pong MMAD 流水 |
| `references/matmul_kernel/include/block/matmul_block_scheduler.h` | BlockScheduler：serpentine 行遍历 |
| `references/matmul_kernel/include/policy/dispatch_policy.h` | DispatchPolicy tag（扩展变种的入口） |
| `references/matmul_kernel/include/tiling/matmul_tiling*.h` | Host SWAT tiling（baseM/baseN/baseK/kL1） |
| `references/matmul_kernel/include/utils/matmul_constant.h` | C0 颗粒度、数据字节数、WINDOW_LEN 等常量 |
| `references/matmul_kernel/common/` | host_utils（ACL 会话、IO）+ kernel_utils（layout trait、shape） |
| `references/matmul_kernel/third_party/tensor_api/` | dav-3510 专用硬件 API（CopyGM2L1/CopyL12L0/Mad/fixpipe） |
| `references/matmul_kernel/scripts/{gen_data,verify_result}.py` | A/B 生成 + golden + bf16 精度校验（rtol=atol=1e-3） |

## Matmul 关键模式（速查）

在 `matmul_custom.cpp` + `matmul_kernel.h` 中可直接学习：
- **四层模板堆叠**：Launcher → Kernel → BlockMmad → tensor_api
- **SFINAE dispatch**：通过 DispatchPolicy tag 在编译期分派计算变种（量化 / MX / 默认）
- **LayoutB 运行时选择**：host 按 `transB` 模板实例化两份 kernel；kernel 内 `std::conditional_t` 映射 `NDLayoutFormat` / `DNLayoutFormat`
- **三级 ping-pong**：L1 双缓冲 + L0 ping-pong + L0C ping-pong
- **fixpipe 自动 cast**：L0C 始终 fp32 累加，`CType` 推断 quantPre，bf16/fp16/fp32 写回全自动

## Add 代码关键模式（速查）

在 `add.asc` 中可直接学习：
- **内存分配**：`LocalMemAllocator` 简化 UB 分配
- **数据流**：CopyIn → Compute → CopyOut 三段模式
- **同步**：`PipeBarrier<PIPE_*>` 确保操作顺序
- **Host 流程**：ACL 初始化 → KernelCall → 资源释放

## 参考资源

- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
- NPU 架构配置详见 `ascendc-npu-arch` skill

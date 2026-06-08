---
name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的 Vector 样例工程（add_custom）和 mxfp8 matmul+eltwise 融合工程，含清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"、"mxfp8 融合"时使用本 skill。
---
# Ascend C Kernel 直调工程

先按算子类型路由到模板，再按 `[MODIFY]` 注释改造。


## 场景路由

| 算子类型 | 入口 | 典型算子 |
|---|---|---|
| **Vector**（A 分支） | `references/add_custom/` | add、mul、relu、softmax、layernorm 等逐元素/归约算子 |
| **mxfp8 matmul + eltwise 融合** | `references/matmul_fusion_kernel/` + `references/matmul_fusion_guide.md` | Cube+Vector 融合专用变种；该指南独立自洽，进入后不必再回本页 |

| 算子类型 | 选择模板 | 典型特征与适用算子 |
|---------|---------|---------|
| **Vector**（A 分支） | `references/add_custom/` | 只用 UB / vector 单元；CopyIn→Compute→CopyOut 三段式。适用：add、mul、relu、softmax、layernorm 等逐元素 / 归约 / 广播算子 |
| **Matmul / Cube**（B 分支） | `references/matmul_custom/` | 仅适用dav-3510平台；依赖 Cube 单元；L1/L0A/L0B/L0C 四级缓存；需 tiling + scheduler。适用：matmul、GEMM、BMM、量化 matmul、matmul+bias |
| **mxfp8 matmul + eltwise 融合** | `references/matmul_fusion_guide.md` | Cube + Vector 融合的专用变种。该指南独立自洽，进入后不必再回本页 |
| **Kirin Vector** (端侧-A 分支) | `references/kirin_add_template/` | Kirin SoC（KirinX90/Kirin9030）专用；单文件 kernel（.cpp）；无 Tiling 结构体；仅 sim/NPU 模式；适用：add、mul、relu 等逐元素算子 |


**不支持的场景**：Cube + Vector 混合（如 matmul+softmax、matmul+layernorm 等非 mxfp8 融合）不在本 skill 覆盖范围，请改用其他方案。

## 使用方法

### A. Vector 算子（Add 分支）

1. **复制样例目录**：
   ```bash
   # 若算子目录 <your_op> 未创建
   cp -r references/add_custom <your_op>
   # 若算子目录 <your_op> 已存在
   cp -r references/add_custom/* <your_op>
   cd <your_op>
   ```
2. **全局替换算子名**：`add_custom` → `<your_op>`（add_custom 是整体算子名，_kernel/_torch/_tiling 是固定后缀）
3. **按 `[MODIFY]` 标记改造**：
   - 类名和 kernel 函数名
   - Tiling 结构体（`add_custom_tiling.h`）
   - 计算逻辑（`add_custom_kernel.asc`）
   - 输入/输出数量
   - `CMakeLists.txt` 中的目标名
4. **编译运行**：
   ```bash
   # 完整流程（含编译）
   bash run.sh
   # 仅运行测试，复用已有编译产物
   bash run.sh --skip-build
   ```
   > `run.sh` 在运行 kernel 前会自动删除旧的 `output/output.bin`，确保精度验证读取的是本次运行的新鲜输出。

### B. mxfp8 matmul + eltwise 融合

1. **复制样例目录**：
   ```bash
   cp -r references/matmul_custom <your_project_name>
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

### 端侧-A.  Kirin Vector 算子（Add 分支）

> **适用平台**：KirinX90 / Kirin9030，仅支持 sim（仿真）和 NPU 模式，不支持 CPU 调测模式。

1. **复制样例目录**：
   ```bash
   cp -r references/kirin_add_template <your_op>
   cd <your_op>
   rm -rf build *_sim *_cpu *_npu cceprint npuchk *.vcd sim_log input/*.bin output/*.bin
   ```

2. **全局替换算子名**：`add_custom` → `<your_op>_custom`

3. **按步骤修改各文件**（以下以开发 `mul` 算子为例）：

   **步骤 1 — `run.sh`**：修改 `FILE_NAME`
   ```bash
   FILE_NAME="mul"    # 原: FILE_NAME="add"
   ```

   **步骤 2 — `add_custom.cpp` → `<your_op>_custom.cpp`**（核函数实现，整体替换）：
   - **计算常量**（行19-24）：调整 `TOTAL_LENGTH`、`USE_CORE_NUM`、`BLOCK_LENGTH`、`TILE_NUM`、`BUFFER_NUM`、`TILE_LENGTH`
   - **Kernel 类名和逻辑**：改类名，修改 `Init`/`Process`/`CopyIn`/`Compute`/`CopyOut`
     - `Compute`：将 `AscendC::Add` 替换为目标计算接口（如 `AscendC::Mul`）
     - `CopyIn`/`CopyOut`：调整输入/输出队列数量和搬运逻辑
   - **核函数入口**：改名为新算子名，调整参数列表
     ```cpp
     extern "C" __global__ __aicore__ void mul_custom(GM_ADDR x, GM_ADDR y, GM_ADDR z)
     ```
   - **`_do` 桥接函数**：改函数名，与核函数名一致
     ```cpp
     void mul_custom_do(uint32_t blockDim, void *l2ctrl, void *stream, uint8_t *x, uint8_t *y, uint8_t *z)
     ```

   **步骤 3 — `main.cpp`**（Host侧调用接口）：
   - **extern声明**：改为新算子名
   - **数据大小**：根据新算子的 shape 和 dtype 调整 `sizeof` 倍数
   - **调用点**：改函数名，参数与核函数保持一致
   - **输入数据读取**：输入参数数量/名称变化时同步调整 `ReadFile` 的文件名

   **步骤 4 — `scripts/gen_data.py`**（生成输入和真值）：
   - **Shape**：修改 `[8, 2048]` 及 dtype（`np.float16`/`np.float32`/`np.int32` 等）
   - **输入参数数量**：增减输入文件
   - **计算公式**：将 `+` 改为目标运算
   - **输出文件名**：多输出时生成多个 golden 文件

   **步骤 5 — `scripts/verify_result.py`**（验证逻辑）：
   - 调整输出 dtype（`np.float16` → `np.float32` 等）
   - 调整容差（fp32 可用更小容差：`rtol=1e-5, atol=1e-8`）

4. **编译运行**：
   ```bash
   # 配置环境变量
   export ASCEND_INSTALL_PATH=$HOME/Ascend/cann-mobile/cann-8.5.0

   # 仿真运行（Kirin SoC 推荐方式）
   bash run.sh -r sim -v Kirin9030
   bash run.sh -r sim -v KirinX90
   ```

5. **常见扩展场景修改要点**：

   | 场景 | 需修改的文件 |
   |------|-------------|
   | 改 dtype（half→float） | `*_custom.cpp`（Tensor类型）、`main.cpp`（sizeof）、`gen_data.py`（dtype）、`verify_result.py`（dtype+容差） |
   | 改 Shape | `*_custom.cpp`（TOTAL_LENGTH等常量）、`main.cpp`（inputByteSize）、`gen_data.py`（shape） |
   | 多输入（3个以上） | `*_custom.cpp`（增加队列和GlobalTensor）、`main.cpp`（增加malloc/read/memcpy）、`gen_data.py`（增加输入文件） |
   | 多输出 | `*_custom.cpp`（增加输出队列）、`main.cpp`（增加malloc+WriteFile）、`gen_data.py`（增加golden文件）、`verify_result.py`（多输出对比） |
   | 多核并行 | `*_custom.cpp`（调整USE_CORE_NUM和GetBlockIdx逻辑）、`main.cpp`（调整blockDim） |

## 文件结构（Add 分支）

```
├── op_kernel/               NPU 计算层
│   ├── add_custom_tiling.h      Tiling 常量 + 结构体（kernel 和 host 共用）
│   └── add_custom_kernel.asc    纯 kernel 代码（KernelAdd 类 + add_custom_kernel 核函数入口）
├── op_host/                 Host 直调层
│   ├── add_custom.asc           Host + main 入口（#include "add_custom_kernel.asc"）
│   └── data_utils.h             数据读写工具
├── op_extension/            PyTorch 接入层
│   ├── add_custom_torch.cpp     PyTorch host 实现（Tiling 计算 + kernel launch）
│   ├── register.cpp             TORCH_LIBRARY 注册（含 Meta backend）
│   └── ops.h                    函数声明
├── scripts/                 测试脚本
│   ├── gen_data.py               生成输入数据
│   ├── golden.py                 Golden 计算函数（直调 & PyTorch 双通路共用）
│   ├── verify_result.py          直调通路精度验证
│   └── test_torch.py             PyTorch 通路测试
├── CMakeLists.txt           双 target：可执行文件 + libadd_custom_ops.so
├── run.sh                   一键运行（支持 --torch 跑 PyTorch 通路）
└── README.md
```

## 文件结构（Kirin Add 分支）

Kirin 模板为单文件结构，无 PyTorch 对接层：

```
├── kirin_add_template
│   ├── cmake                   编译工程文件
│   │   ├── Modules/            CCE编译器检测模块（无需修改）
│   │   └── npu/CMakeLists.txt  NPU编译配置（无需修改）
│   ├── input                   脚本生成的输入数据目录
│   ├── output                  算子运行输出数据和真值数据目录
│   ├── scripts
│   │   ├── acl.json            ACL初始化配置（默认空JSON）
│   │   ├── gen_data.py         生成输入数据和golden真值（需修改）
│   │   └── verify_result.py    输出与golden对比验证（需修改）
│   ├── add_custom.cpp          算子核函数实现（需替换）
│   ├── data_utils.h            通用文件读写/日志工具（无需修改）
│   ├── main.cpp                Host侧主程序（需修改）
│   ├── CMakeLists.txt          顶层CMake配置（无需修改）
│   └── run.sh                  一键编译+执行+验证脚本（需修改）
```

## PyTorch 对接

模板已内置 PyTorch 对接，编译后即可使用：

```python
import torch
import torch_npu

torch.ops.load_library("build/libadd_custom_ops.so")
y = torch.ops.npu.add_custom(x1, x2)
```

## 文件说明

### 通用入口
| 文件 | 说明 |
|------|------|
| `SKILL.md` | 本文件，路由与入口 |
| `references/kernel_launch_details.md` | **进阶（通用）**：内存层次、Double Buffer、同步机制、多 I/O |
| `references/matmul_custom_launch_details.md` | **进阶（Matmul 专用）**：四层架构、Cube 内存层次、SWAT tiling、serpentine 调度、ping-pong 流水、dtype 切换 |

### Kirin Add 分支
| 文件 | 说明 |
|------|------|
| `references/kirin_add_template/add_custom.cpp` | 核函数实现 + `_do` 桥接函数，含 `ASCENDC_CPU_DEBUG` 宏分支 |
| `references/kirin_add_template/main.cpp` | Host侧主程序：ACL初始化 → 数据搬运 → kernel调用 → 结果写回 |
| `references/kirin_add_template/scripts/gen_data.py` | 生成输入数据和 golden 真值 |
| `references/kirin_add_template/scripts/verify_result.py` | 输出与 golden 对比验证 |
| `references/kirin_add_template/run.sh` | 一键编译+执行+验证（支持 `-r sim/npu` `-v KirinX90/Kirin9030`） |
| `references/kirin_add_template/data_utils.h` | 通用文件读写/日志工具（无需修改） |

### Matmul 分支
| 文件 | 说明 |
|------|------|
| `references/matmul_custom/matmul_custom.cpp` | 核心样例 launcher，含 `[MODIFY]` 标记 |
| `references/matmul_custom/include/kernel/matmul_kernel.h` | Kernel 模板层：GM Tensor 构造 + scheduler/mmad 驱动 |
| `references/matmul_custom/include/block/matmul_block_mmad.h` | BlockMmad：L1/L0/L0C 三级 ping-pong MMAD 流水 |
| `references/matmul_custom/include/block/matmul_block_scheduler.h` | BlockScheduler：serpentine 行遍历 |
| `references/matmul_custom/include/policy/dispatch_policy.h` | DispatchPolicy tag（扩展变种的入口） |
| `references/matmul_custom/include/tiling/matmul_tiling*.h` | Host SWAT tiling（baseM/baseN/baseK/kL1） |
| `references/matmul_custom/include/utils/matmul_constant.h` | C0 颗粒度、数据字节数、WINDOW_LEN 等常量 |
| `references/matmul_custom/common/` | host_utils（ACL 会话、IO）+ kernel_utils（layout trait、shape） |
| `references/matmul_custom/third_party/tensor_api/` | dav-3510 专用硬件 API（CopyGM2L1/CopyL12L0/Mad/fixpipe） |
| `references/matmul_custom/scripts/{gen_data,verify_result}.py` | A/B 生成 + golden + bf16 精度校验（rtol=atol=1e-3） |

## Matmul 关键模式（速查）

在 `matmul_custom.cpp` + `matmul_kernel.h` 中可直接学习：
- **四层模板堆叠**：Launcher → Kernel → BlockMmad → tensor_api
- **SFINAE dispatch**：通过 DispatchPolicy tag 在编译期分派计算变种（量化 / MX / 默认）
- **LayoutB 运行时选择**：host 按 `transB` 模板实例化两份 kernel；kernel 内 `std::conditional_t` 映射 `NDLayoutFormat` / `DNLayoutFormat`
- **三级 ping-pong**：L1 双缓冲 + L0 ping-pong + L0C ping-pong
- **fixpipe 自动 cast**：L0C 始终 fp32 累加，`CType` 推断 quantPre，bf16/fp16/fp32 写回全自动

## Add 代码关键模式（速查）

在 `add_custom_kernel.asc` 和 `add_custom.asc` 中可直接学习：

- **内存分配**: `TPipe` + `TQue` 管理 UB Buffer
- **数据流**: CopyIn → Compute → CopyOut 三段模式
- **同步**: `EnQue/DeQue` 确保操作顺序
- **Host 流程**: ACL 初始化 → KernelCall → 资源释放

## PyTorch 对接

模板已内置 PyTorch 对接，编译后即可使用：

```python
import torch; import torch_npu
torch.ops.load_library("build/libadd_custom_ops.so")
y = torch.ops.npu.add_custom(x1, x2)
```

## Kirin Version


- **单文件 kernel**：核函数类 + `__aicore__` 入口 + `_do` 桥接函数同在一个 `.cpp` 文件
- **`ASCENDC_CPU_DEBUG` 宏**：区分 CPU 调测分支和 NPU/仿真分支；Kirin SoC 仅支持 NPU/仿真分支
- **`_do` 桥接函数**：用 `<<<>>>` 调用符包装核函数，供 `main.cpp` Host侧调用
- **Host 流程**：ACL 初始化 → `aclrtMalloc`+`aclrtMemcpy` 数据搬运 → kernel 调用 → `WriteFile` 写回结果

## 参考资源

| 文件 | 说明 |
|---|---|
| `references/matmul_fusion_guide.md` | mxfp8 matmul + eltwise 融合 Epilogue 规范 |
| `references/kernel_launch_details.md` | 进阶（通用）：内存层次/Double Buffer/同步机制/多 I/O |

- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
- NPU 架构配置详见 `npu-arch` skill
- PyTorch 对接详见 `torch-ascendc-op-extension` skill

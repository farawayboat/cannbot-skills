---
name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"时使用本 skill。
---

# Ascend C Kernel 直调工程

本 skill 提供三条独立样例，使用流程固定：**先按算子类型路由到对应模板，再按模板内 `[MODIFY]` 注释改造**。

## 场景路由

先用下表选定目标模板，再跳到 [使用方法](#使用方法) 对应分支：

| 算子类型 | 选择模板 | 典型特征与适用算子 |
|---------|---------|---------|
| **Vector**（A 分支） | `references/add_custom/` | 只用 UB / vector 单元；CopyIn→Compute→CopyOut 三段式。适用：add、mul、relu、softmax、layernorm 等逐元素 / 归约 / 广播算子 |
| **Matmul / Cube**（B 分支） | `references/matmul_custom/` | 仅适用dav-3510平台；依赖 Cube 单元；L1/L0A/L0B/L0C 四级缓存；需 tiling + scheduler。适用：matmul、GEMM、BMM、量化 matmul、matmul+bias |
| **mxfp8 matmul + eltwise 融合** | `references/matmul_fusion_guide.md` | Cube + Vector 融合的专用变种。该指南独立自洽，进入后不必再回本页 |


**不支持的场景**：Cube + Vector 混合（如 matmul+softmax、matmul+layernorm 等非 mxfp8 融合）不在本 skill 覆盖范围，请改用其他方案。

## 使用方法

### A. Vector 算子（Add 分支）

1. **复制样例目录**：
   ```bash
   # 若算子目录<your_op>未创建
   cp -r references/add_custom <your_op>
   # 若算子目录<your_op>已存在
   cp -r references/add_custom/* <your_op>
   cd <your_op>
   ```

2. **全局替换算子名**：`add_custom` → `<your_op>`（add_custom 是整体算子名，_kernel/_torch/_tiling 是固定后缀）

3. **阅读代码中的注释**（搜索 `[MODIFY]` 标记），修改以下内容：
   - 类名和 kernel 函数名
   - Tiling 结构体（`add_custom_tiling.h`）
   - 计算逻辑（`add_custom_kernel.asc`）
   - 输入/输出数量
   - `CMakeLists.txt` 中的目标名

4. **编译运行**：
   ```bash
   # 完整流程（含编译）
   bash run.sh

   # 仅运行测试，复用已有编译产物（代码审查阶段使用，避免重复编译）
   bash run.sh --skip-build
   ```
   > `run.sh` 在运行 kernel 前会自动删除旧的 `output/output.bin`，确保精度验证读取的是本次运行的新鲜输出。

### B. Matmul / Cube 算子（Matmul 分支）

1. **复制样例目录**：
   ```bash
   cp -r references/matmul_custom <your_project_name>
   cd <your_project_name>
   ```

2. **按 `matmul_custom.cpp` 顶部的 `[MODIFY]` 三档分级**逐一改动（搜索 `[MODIFY]` 即可定位）：

   | 档位 | 标记 | 内容 |
   |------|------|------|
   | **必改** | `[MODIFY N1]` | 函数名 / CMake 目标名 / `run.sh::OP_NAME` 三处保持一致 |
   | **必改** | `[MODIFY N2]` | `AType / BType / CType` + `sizeA/B/C` 字节数 + `matmul_tiling_constant.h::DATA_SIZE_FP16` |
   | **必改** | `[MODIFY N3]` | `scripts/gen_data.py` 输入分布 + `verify_result.py` dtype/容差 |
   | 常改 | `[MODIFY C1]` | `layoutA/layoutB` 与 `transA/transB` 的模板实例化（默认锁 transA=false） |
   | 常改 | `[MODIFY C2]` | TilingData / BlockMmadParams 增删字段（bias / scale 等） |
   | 选改 | `[MODIFY A1]` | DispatchPolicy / Scheduler（量化 / MX / Attention 等） |
   | 选改 | `[MODIFY A2]` | `L1_BUFFER_NUM = 4` 等更深 stage |

   每档下沉到具体改造步骤、PITFALL 清单见 `references/matmul_custom_launch_details.md`。

3. **编译、运行与精度验证**：详见 `references/matmul_custom_launch_details.md` §11。

## 文件结构（Add 分支）

模板按职责分目录，PyTorch 对接开箱即用：

```
├── op_kernel/               NPU 计算层
│   ├── add_custom_tiling.h      Tiling 常量 + 结构体（纯 C/C++，kernel 和 host 共用）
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

## 文件结构（Matmul 分支）

Matmul 分支没有 PyTorch 接入层，按四层模板组织（Launcher → Kernel → BlockMmad → tensor_api）：

```
├── matmul_custom.cpp        Launcher：模板实例化 + ACL host 主流程（[MODIFY] 入口）
├── include/                 Kernel/Block/Policy/Tiling 头（核心模板层）
│   ├── kernel/matmul_kernel.h          Kernel 层：构造 GM Tensor + 驱动 scheduler/mmad
│   ├── block/
│   │   ├── matmul_block_mmad.h         L1/L0/L0C 三级 ping-pong MMAD 流水（SFINAE 特化）
│   │   ├── matmul_block_scheduler.h    Serpentine 行遍历调度器
│   │   ├── block_mmad.h / block_scheduler_*.h  forward 声明 + selector
│   ├── policy/dispatch_policy.h        Dispatch tag（扩展量化/MX 变种的入口）
│   ├── tiling/
│   │   ├── matmul_tiling.h             Host SWAT tiling 引擎（FormulateBasicBlock 等）
│   │   ├── matmul_tiling_data.h        TilingData POD（host→device 传参）
│   │   └── matmul_tiling_base.h        Tiling base class
│   └── utils/
│       ├── matmul_constant.h           C0、event id、accumulation flag 等 device 常量
│       └── matmul_tiling_constant.h    DATA_SIZE_FP16 等 host tiling 常量
├── common/                  通用工具
│   ├── host_utils/                     ACL 会话、I/O、命令行解析（acl_utils/io_utils/common_utils）
│   └── kernel_utils/                   Layout trait、Shape、IDX_* 等 kernel 端工具
├── third_party/tensor_api/  dav-3510 专用硬件 API（CopyGM2L1/CopyL12L0A,B/Mmad/fixpipe）
├── scripts/                 数据生成与精度验证
│   ├── gen_data.py                     bf16 输入 + fp32 golden cast
│   └── verify_result.py                bf16 精度对比（rtol=atol=1e-3）
├── input/, output/          输入/输出 .bin 暂存目录
├── CMakeLists.txt           Bisheng 构建脚本（--npu-arch=dav-3510）
└── run.sh                   一键编译+生成数据+运行+校验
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
| `references/matmul_custom_launch_details.md` | **进阶（Matmul 专用）**：四层架构、Cube 内存层次、SWAT tiling、serpentine 调度、ping-pong 流水、transA 改造、dtype 切换、static_assert 排错速查 |

### Matmul 分支
| 文件 | 说明 |
|------|------|
| `references/matmul_custom/matmul_custom.cpp` | 核心样例 launcher，[MODIFY] 标记按 N1-3 / C1-2 / A1-2 三档分级 |
| `references/matmul_custom/include/kernel/matmul_kernel.h` | Kernel 模板层：GM Tensor 构造 + scheduler/mmad 驱动；LayoutA/B 直接吃 tensor_api pattern |
| `references/matmul_custom/include/block/matmul_block_mmad.h` | BlockMmad：L1/L0/L0C 三级 ping-pong MMAD 流水（SFINAE 特化按 DispatchPolicy 派发） |
| `references/matmul_custom/include/block/matmul_block_scheduler.h` | BlockScheduler：WINDOW_LEN=4 的 serpentine 行遍历 + 尾块切分 |
| `references/matmul_custom/include/policy/dispatch_policy.h` | DispatchPolicy tag（扩展量化/MX/Attention 变种的入口） |
| `references/matmul_custom/include/tiling/matmul_tiling*.h` | Host SWAT tiling（FormulateBasicBlock → CalL1Tiling 4 步 + LoadBalanceBlock 二选） |
| `references/matmul_custom/include/utils/matmul_constant.h` | C0 颗粒度、event id、accumulation flag、DOUBLE_BUFFER_COUNT 等 device 常量 |
| `references/matmul_custom/include/utils/matmul_tiling_constant.h` | DATA_SIZE_FP16/FP32、BASIC_BLOCK_SIZE_*、WINDOW_LEN 等 host tiling 常量 |
| `references/matmul_custom/common/` | host_utils（ACL 会话、IO、命令行）+ kernel_utils（layout trait、shape、Min/Max） |
| `references/matmul_custom/third_party/tensor_api/` | dav-3510 专用硬件 API（CopyGM2L1/CopyL12L0A,B/Mmad/CopyL0C2GM/fixpipe） |
| `references/matmul_custom/scripts/{gen_data,verify_result}.py` | A/B 生成 + golden + bf16 精度校验（rtol=atol=1e-3） |

## Matmul 关键模式（速查）

在 `matmul_custom.cpp` + `matmul_kernel.h` + `matmul_block_mmad.h` 中可直接学习：
- **四层模板堆叠**：Launcher → Kernel → BlockMmad → tensor_api
- **SFINAE dispatch**：通过 DispatchPolicy tag 在编译期分派计算变种（量化 / MX / 默认）
- **LayoutA/B 直传 pattern**：launcher 直接用 `AscendC::Te::NDExtLayoutPtn` / `DNExtLayoutPtn` 实例化 kernel，不再经过 `RowMajor`/`ColumnMajor` 中间标签；`TagToTrans<Pattern>` 在 layout_utils.h 派生 `transA/transB`
- **三级 ping-pong**：L1 双缓冲（`L1_BUFFER_NUM=2`） + L0 ping-pong（M↔MTE1 事件） + L0C ping-pong（`l0cDB ∈ {1,2}`）
- **L0C 累加 dtype 自动派生**：bf16/fp16/fp8 → fp32；int8 → int32；硬件 static_assert 拒绝非法组合
- **fixpipe 自动 cast**：`CType` 决定 quantPre，bf16/fp16/fp32 写回全自动

## Add 代码关键模式（速查）

在 `add_custom_kernel.asc` 和 `add_custom.asc` 中可直接学习：

- **内存分配**: `TPipe` + `TQue` 管理 UB Buffer
- **数据流**: CopyIn → Compute → CopyOut 三段模式
- **同步**: `EnQue/DeQue` 确保操作顺序
- **Host 流程**: ACL 初始化 → KernelCall → 资源释放

## 参考资源

- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
- NPU 架构配置详见 `ascendc-npu-arch` skill
- PyTorch 对接详见 `torch-ascendc-op-extension` skill

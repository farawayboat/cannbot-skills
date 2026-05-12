---

## name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"、"tensor_api / TENSOR_API / CUTLASS 风格"时使用本 skill。注意：用户提到 "tensor_api" 一词时含义可能存在歧义，使用前必须先读「术语对照（先看这一节）」段。

# Ascend C Kernel 直调工程

本 skill 提供三条独立样例，使用流程固定：**先按算子类型路由到对应模板，再按模板内 `[MODIFY]` 注释改造**。

## 术语对照（先看这一节）

⚠️ **Ascend C 生态中 `tensor_api` / `basic_api` / `高阶 API` 等词存在歧义，路由到错误模板会导致需要回退重做。在选模板前必须先按下表澄清用户意图：**


| 用户说法                                                                          | 实际含义                                                                                                                                               | 路由结论                                                                                                                     | 平台限制           |
| ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | -------------- |
| 「tensor_api」/「TENSOR_API」/「CUTLASS 风格」/「ops-tensor」                           | asc-devkit 官方 `examples/01_simd_cpp_api/02_features/05_tensor_api/` 分类，对应 ops-tensor 仓的 CUTLASS 风格四层模板（Launcher → Kernel → BlockMmad → tensor_api） | **B 分支：`references/matmul_custom/`**                                                                                     | **仅 dav-3510** |
| 「basic_api」/「低阶 API」/「直接用 Mmad / Fixpipe / LoadData / DataCopy」/「对标 mmad.asc」 | asc-devkit 官方 `examples/01_simd_cpp_api/02_features/03_basic_api/` 分类，对硬件指令的薄封装                                                                    | 无专用 Matmul 模板。从 **A 分支：`references/add_custom/`** 拷一份骨架，按 `examples/.../03_basic_api/01_matrix_compute/mmad/mmad.asc` 实现 | A2 / A3 均可     |
| 「Matmul 高阶 API」/「aclnn」/「op_api」                                              | 不在直调范围                                                                                                                                             | **不属于本 skill**，请改用 op_api 路径                                                                                             | —              |
| 仅说「matmul」「GEMM」「BMM」未指明 API 层级                                               | 模糊                                                                                                                                                 | **禁止猜测**，必须返回上游要求澄清；不可默认按 basic_api 或 tensor_api 推进                                                                      | —              |


**平台冲突的处理**：若用户说「tensor_api」但目标平台是 A2（dav-2201/2202），`matmul_custom/` 无法直接用（仅 dav-3510）。此时必须：

1. 停止设计/开发，返回上游报告冲突
2. 由上游决定：(a) 切换目标平台到 A3，或 (b) 改用 basic_api 路径（A 分支 + mmad.asc）

**tensor_api 完整代码的唯一来源（硬性约束）**：

> ⚠️ **tensor_api 的完整代码必须从 ops-tensor 仓拉取，禁止依赖本地任何镜像**。


**tensor_api 用法的唯一参考（硬性约束）**：

> ⚠️ **查找 tensor_api 的 API 用法，必须参考 [`references/tensor_api_user_guide.md`](references/tensor_api_user_guide.md)。**

- 若 `tensor_api_user_guide.md` 没覆盖某 API，则查上游 ops-tensor 仓的 `include/tensor_api/` 头文件作为兜底


## 场景路由

先用下表选定目标分支，再跳到 [使用方法](#使用方法) 对应章节：


| 算子类型                          | 入口                                                           | 典型特征与适用算子                                                                                                                                                                                                                                                                                                                                                                                |
| ----------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Vector**（A 分支）              | `references/add_custom/`                                     | 只用 UB / vector 单元；CopyIn→Compute→CopyOut 三段式。适用：add、mul、relu、softmax、layernorm 等逐元素 / 归约 / 广播算子。**也用作 basic_api Cube 算子（如基于 mmad.asc 的简易 matmul）的起步骨架**：从 add_custom 复制工程结构（CMakeLists / op_host / op_kernel / op_extension / scripts），但 kernel 内换成 Mmad/Fixpipe/LoadData 指令。                                                                                                            |
| **Matmul / Cube**（B 分支）       | `references/matmul_custom/` + `references/matmul_pattern.md` | **当用户说「tensor_api / TENSOR_API / CUTLASS 风格」时走此分支**（对应 asc-devkit `examples/01_simd_cpp_api/02_features/05_tensor_api/` 分类）。仅适用 dav-3510 平台；Cube 单元 + L1/L0A/L0B/L0C 四级缓存。**单一模板 `matmul_custom/` 同时支持两种 mode**：默认 NO_FULL_LOAD_MODE（通用 SWAT，无 shape 限制），通过 launcher 中 [MODIFY A1] 替换 3 行即可切到 A_FULL_LOAD_MODE（M·K 装入 L1 且 N ≫ M 时启用）。适用：matmul / GEMM / BMM / 量化 matmul / matmul+bias 等 |
| **mxfp8 matmul + eltwise 融合** | `references/matmul_fusion_guide.md`                          | Cube + Vector 融合的专用变种。该指南独立自洽，进入后不必再回本页                                                                                                                                                                                                                                                                                                                                                  |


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

Matmul 分支只有**一个统一模板** `references/matmul_custom/`，内部同时驻留两种 SFINAE 特化（NO_FULL_LOAD_MODE / A_FULL_LOAD_MODE）和两个 Tiling 引擎（`MatmulTilingSwat` / `MatmulTilingAFullLoad`）。复制、改造、切换 mode 全部下沉到 `[references/matmul_pattern.md](references/matmul_pattern.md)`：

1. **首次使用先拉取 `tensor_api` 依赖**（仓内未提交）：见 `matmul_pattern.md` §0.5「步骤 0：准备 tensor_api」。
2. **复制模板**：`cp -r references/matmul_custom <your_op>` 后按 `[MODIFY]` 三档（N / C / A）改造，详见 `matmul_pattern.md` §0.5。
3. **选 mode**（仅当默认 SWAT 不合适时）：按 `matmul_pattern.md` §0「模式总览」表看是否切到 A 全载（M·K ≤ ~256KB 且 N ≫ M）。切换只需 3 行替换，标记位于 `matmul_custom.cpp::[MODIFY A1]`。
4. **共享基础**（四层抽象 / Cube 内存 / serpentine 调度 / 三级 ping-pong / Layout / `<<<>>>` 启动 / 对齐 / 排错 / 编译运行）见 `matmul_pattern.md` §1–§9。
5. **专属深度**：通用模板的 SWAT Tiling + 改造（dtype / Bias / 量化 / stage）见 `[matmul_basic.md](references/matmul_basic.md)`；A 全载的适用判据 / L1 布局 / Tiling 算法 / SFINAE 特化 / 实战陷阱见 `[matmul_a_full_load.md](references/matmul_a_full_load.md)`。

编译运行入口与 Add 分支一致（`bash run.sh` / `bash run.sh --skip-build`），细节见 `matmul_pattern.md` §9。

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

Matmul 分支只有一份统一模板 `matmul_custom/`，按四层模板组织（Launcher → Kernel → BlockMmad → tensor_api）。两种 mode 通过 SFINAE 特化和 Tiling 类切换。

> `third_party/tensor_api/` 在仓内为空目录，需按 `matmul_pattern.md` §0.5 步骤 0 从 `https://gitcode.com/cann/ops-tensor.git` 拉取后放入。

```
├── matmul_custom.cpp        Launcher：模板实例化 + ACL host 主流程（[MODIFY] 入口）
│                            [MODIFY A1] 标记 3 行替换即可切到 A 全载（DispatchPolicy / Scheduler / TilingEngine）
├── include/                 Kernel/Block/Policy/Tiling 头（核心模板层）
│   ├── kernel/matmul_kernel.h              Kernel 层：构造 GM Tensor + 驱动 scheduler/mmad
│   ├── block/
│   │   ├── matmul_block_mmad.h             NO_FULL_LOAD_MODE 特化 + 末尾 #include A 全载特化
│   │   ├── matmul_block_mmad_a_full_load.h A_FULL_LOAD_MODE 特化（A 单缓冲 + abL1LoopCnt 守卫 + A_FLAG 独立 event）
│   │   ├── matmul_block_scheduler.h        Serpentine 行遍历调度器 + 两种 mode 的 selector 注册
│   │   ├── block_mmad.h / block_scheduler_*.h  forward 声明 + selector
│   ├── policy/dispatch_policy.h            Dispatch tag `MatmulMultiBlockPolicy<MODE>`
│   ├── tiling/
│   │   ├── matmul_tiling.h                 同时含 `MatmulTilingSwat`（默认）+ `MatmulTilingAFullLoad`
│   │   ├── matmul_tiling_data.h            TilingData POD（host→device 传参）
│   │   └── matmul_tiling_base.h            Tiling base class
│   └── utils/
│       ├── matmul_constant.h               C0、event id、accumulation flag 等 device 常量
│       └── matmul_tiling_constant.h        DATA_SIZE_FP16 等 host tiling 常量
├── common/                  通用工具
│   ├── host_utils/                         ACL 会话、I/O、命令行解析
│   └── kernel_utils/                       Layout trait、Shape、IDX_*、A_FULL_LOAD_MODE 常量等
├── third_party/tensor_api/  dav-3510 专用硬件 API（外部依赖，从 ops-tensor 仓拉取）
├── scripts/                 数据生成与精度验证
│   ├── gen_data.py                         bf16 输入 + fp32 golden cast（默认 trans_b=True，A 全载需改 False）
│   └── verify_result.py                    bf16 精度对比（默认严格 allclose；长 K + A 全载改 MERE/MARE 双门，详见 [MODIFY N3]）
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


| 文件                                    | 说明                                                                                                                                                                                                             |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md`                            | 本文件，分支路由与入口                                                                                                                                                                                                    |
| `references/kernel_launch_details.md` | **进阶（通用）**：内存层次、Double Buffer、同步机制、多 I/O                                                                                                                                                                       |
| `references/matmul_pattern.md`        | **Matmul 分支入口**：模式总览（NO_FULL_LOAD vs A_FULL_LOAD）+ 单一模板 `matmul_custom/` 复制 + [MODIFY] 表 + 模式切换 3 行 diff + 四层架构、Cube 内存、serpentine 调度、ping-pong 流水、Layout、launcher 启动、对齐、static_assert 排错、kernel hang 三连环、编译运行 |
| `references/matmul_basic.md`          | **NO_FULL_LOAD_MODE 深度**：SWAT tiling 算法 + 常见改造（dtype / Bias / 量化 trait / L1 stage 数）                                                                                                                           |
| `references/matmul_a_full_load.md`    | **A_FULL_LOAD_MODE 深度**：适用判据、L1 布局、tiling 算法、BlockMmad SFINAE 特化、3 行切换 diff、改造检查清单、实战陷阱、性能直觉                                                                                                                   |
| `references/tensor_api_user_guide.md` | tensor_api 用法手册（`MakeMemPtr` / `MakeFrameLayout` / `Mmad.with()` 等新版 API）                                                                                                                                      |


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


---

## name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"时使用本 skill。

# Ascend C Kernel 直调工程

## 1. 场景路由

仅做一次判断，然后进入对应章节。

**判断问题：** 算子是否为mxfp8 matmul 加 eltwise（Div/Mul/Add/Relu/Cast/...）融合场景？

- 是 → **§3 MatMul 融合分支**
- 否 → **§2 通用分支**

---

## 2. 通用分支

### 2.1 使用方法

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

### 2.2 文件说明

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

## PyTorch 对接

模板已内置 PyTorch 对接，编译后即可使用：

```python
import torch
import torch_npu

torch.ops.load_library("build/libadd_custom_ops.so")
y = torch.ops.npu.add_custom(x1, x2)
```

### 2.3 代码关键模式

在 `add_custom_kernel.asc` 和 `add_custom.asc` 中可直接学习：

- **内存分配**: `TPipe` + `TQue` 管理 UB Buffer
- **数据流**: CopyIn → Compute → CopyOut 三段模式
- **同步**: `EnQue/DeQue` 确保操作顺序
- **Host 流程**: ACL 初始化 → KernelCall → 资源释放

---

## 3. MatMul 融合分支

### 3.1 适用范围

- ✅ mxfp8 (e4m3/e5m2) × mxfp8 matmul + 任意 eltwise Epilogue（Div/Mul/Add/Relu/Cast/...）

### 3.2 三步操作流程

Step 1：初始化工程

```bash
bash workflows/scripts/init_operator_project.sh <op_name> --template matmul
cd operators/<op_name>
bash run.sh
```

Step 2：扩展Epilogue

- 复制 `include/epilogue/div_epilogue.h` 到 `<your_op>_epilogue.h`
- 修改类名，并在 `operator()` 的 Step c 修改vector计算
- 在 `src/matmul_fused_swat.cpp` 更新 `include` 与 `using`
- 逐条重评 `[SAMPLE]` 标注（见 `references/matmul_fusion_guide.md` 的“附录 A：[SAMPLE] 重评清单”）

Step 3：适配golden脚本

- 在 `scripts/gen_data.py` 修改 `OUTPUT_DTYPE`、`gen_fusion_inputs`、`compute_golden`

### 3.3 标注体系（6 级）


| 标注                | 含义         | 操作                                                                                           |
| ----------------- | ---------- | -------------------------------------------------------------------------------------------- |
| `[MODIFY]`        | **必须修改**   | 算子名、数据类型、shape 参数                                                                            |
| `[EXTEND]`        | **扩展点**    | 按需新增字段/接口                                                                                    |
| `[CONFIG]`        | **可调参数**   | 默认可用，按需调整                                                                                    |
| `[PATTERN]`       | **固定模式**   | 融合算子通用骨架，**禁止修改**                                                                            |
| `[USER]`          | **业务变量**   | 算子语义相关，按当前算子填写                                                                               |
| `[SAMPLE]`        | **样例硬编码**  | 仅对 Div+float 样例成立，**其他算子必须重评**（详见 `references/matmul_fusion_guide.md` 的“附录 A：[SAMPLE] 重评清单”） |
| `[SAMPLE-alt: X]` | **替换样例注释** | `div_epilogue.h` 中针对 Mul/Add/Relu/Cast/Div+Relu 等算子的 1 行替换提示                                 |


### 3.4 文件索引

参考工程 `references/matmul_fusion_kernel/` 是一个可 `cp -r` 的融合算子工程，目录扁平：


| 路径                                     | 角色                                 | Developer 改动                                             |
| -------------------------------------- | ---------------------------------- | -------------------------------------------------------- |
| `src/matmul_fused_swat.cpp`            | Host Launcher                      | **[MODIFY]+[USER]** 主要修改 include / using / Params        |
| `include/epilogue/div_epilogue.h`      | **主样板**（Div）；含 `[SAMPLE-alt]` 替换注释 | **复制并改名后修改 1~3 行**                                       |
| `include/epilogue/epilogue_skeleton.h` | 通用骨架                               | 特殊融合形态可选用                                                |
| `include/epilogue/cv_sync_constants.h` | CV Flag 常量                         | `[PATTERN]` 不改                                           |
| `include/kernel/matmul_kernel_fused.h` | MIX 模式 Kernel 模板                   | `[PATTERN]` **禁改**（修改后极易导致死锁）                            |
| `include/block/block_mmad_swat.h`      | BlockMmad（L0C→UB 单路径）              | `[PATTERN]` **禁改**                                       |
| `include/tile/*.h`                     | 硬件指令封装                             | `[PATTERN]` 不改动                                          |
| `include/tiling/tiling_data.h`         | Tiling 参数                          | `[EXTEND]` 可加 Epilogue 私有字段                              |
| `include/utils/hardware_constants.h`   | UB_SIZE 等芯片级常量                     | `[PATTERN]+[SAMPLE]` 跨芯片才改                               |
| `scripts/gen_data.py`                  | 数据生成 + golden                      | **[MODIFY]+[USER]** 修改 `compute_golden` / `OUTPUT_DTYPE` |
| `scripts/verify_result.py`             | 精度验证                               | `[MODIFY]+[CONFIG]` 调整 atol/rtol                         |
| `CMakeLists.txt` / `run.sh`            | 构建运行                               | target 名称已由 init 脚本设置                                    |


### 3.5 四条禁止修改项

1. **禁改 `include/kernel/matmul_kernel_fused.h`** —— CV 同步在此统一管理，擅自修改后极易导致死锁
2. **禁改 `include/block/block_mmad_swat.h`** —— L0C→UB Fixpipe 路径已是唯一实现
3. **禁在 Epilogue 内 `CrossCoreWaitFlag`** —— 由 Kernel 层 Wait；Epilogue 只发 `SetFlag(AIV→AIC)`
4. **禁止未经核对照搬 `[SAMPLE]`** —— `UB_SIZE`、`stageNum=2`、`DataType=float`、`sizeof(float)` 等必须逐条重评

### 3.6 快速自检（四项易遗漏项）

```bash
rg -c "void Init\(|auto GetTensor|void operator\(\)" include/epilogue/*_epilogue.h  # 应为 3    契约 A
rg    "CrossCoreWaitFlag"                             include/epilogue/              # 应为空  契约 C
rg -c "params\.(problemShape|mmadParams|l1Params|schParams|qbmmParams|epilogueParams)" src/*.cpp  # 应为 6  契约 D
rg    "__cube__"                                      src/matmul_fused_*.cpp         # 应为空  契约 H
```

完整 8 条契约 A–H 与提交前核查项详见 `references/matmul_fusion_guide.md` 的“强约束规范（契约 A-H）”章节。

### 3.7 深度资料

- `references/matmul_fusion_guide.md` — 快速执行路径 / 契约 A–H / 机制说明 / `[SAMPLE]` 重评清单 / 派生算子改动矩阵
- Architect 为 matmul 融合算子撰写 DESIGN.md 的设计指南：`workflows/templates/matmul-design-template.md`

---

## 4. 参考资源

- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
- NPU 架构配置详见 `ascendc-npu-arch` skill
- PyTorch 对接详见 `torch-ascendc-op-extension` skill


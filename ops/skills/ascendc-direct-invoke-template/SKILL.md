---
name: ascendc-direct-invoke-template
description: Kernel直调工程模板，用于创建 Ascend C Kernel 直调工程项目。提供经过验证的样例工程和清晰的修改指南。触发：当用户需要创建 Kernel 直调工程、学习 Ascend C 编程、快速原型验证、或提及"Kernel直调"、"<<<>>>内核调用"时使用本 skill。
---

# Ascend C Kernel 直调工程

## 1. 场景路由决策树

在开始之前，请按下表依次判定所属分支，**仅阅读对应章节**，勿同时阅读两条分支。

| 判定问题（按顺序） | 答 Yes → 分支 | 跳到 |
|---|---|---|
| Q1. 算子是否包含 `matmul(mxfp8, mxfp8)` 且其后接任意 eltwise 后处理（Div/Mul/Add/Relu/Cast/...）？ | **MatMul 融合分支** | §3 |
| Q2. 是否为纯 Vector 算子（softmax / reduce / layernorm / elementwise / conversion / broadcast / ...）？ | **通用 Vector 分支** | §2 |
| Q3. 以上均否（纯 matmul 无后处理、mxfp4 / int8 量化、Cube-only 非融合、其他 cube 原语）？ | **暂不覆盖** | — |

> 单次判定原则：Q1 为是则固定采用 §3；Q1 为否且 Q2 为是则固定采用 §2。
> 快速识别关键词：含 `mxfp8` / `matmul 融合` / `fused matmul` 或 DESIGN.md 标注 `target_arch: Ascend950` 且有 Epilogue → §3。

---

## 2. 通用 Vector 分支

### 2.1 使用方法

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
   # 完整流程（含编译）
   bash run.sh

   # 仅运行测试，复用已有编译产物（代码审查阶段使用，避免重复编译）
   bash run.sh --skip-build
   ```
   > `run.sh` 在运行 kernel 前会自动删除旧的 `output/output.bin`，确保精度验证读取的是本次运行的新鲜输出。

### 2.2 文件说明

| 文件 | 说明 |
|------|------|
| `references/add_kernel/add.asc` | **核心样例**，包含详细注释和修改指南 |
| `references/add_kernel/data_utils.h` | 数据读写工具 |
| `references/add_kernel/scripts/` | 数据生成和验证脚本 |
| `references/kernel_launch_details.md` | 深入理解：编程模型、性能优化技巧 |

### 2.3 代码关键模式

在 `add.asc` 中可直接学习：

- **内存分配**: `LocalMemAllocator` 简化 UB 分配
- **数据流**: CopyIn → Compute → CopyOut 三段模式
- **同步**: `PipeBarrier<PIPE_*>` 确保操作顺序
- **Host 流程**: ACL 初始化 → KernelCall → 资源释放

---

## 3. MatMul 融合分支

### 3.1 适用范围

- ✅ mxfp8 (e4m3/e5m2) × mxfp8 matmul + 任意 eltwise Epilogue（Div/Mul/Add/Relu/Cast/...）
- ❌ 纯 matmul 无后处理 → 不在本分支范围
- ❌ 非 mxfp8 量化（mxfp4 / int8）→ 当前样板未覆盖
- ❌ 其他 Vector 算子 → 走 §2

### 3.2 三步操作流程

```bash
# Step 1: 初始化工程（单条命令复制整个融合工程）
bash workflows/scripts/init_operator_project.sh <op_name> --template matmul
cd operators/<op_name>
bash run.sh      # 先以 Div 基线验证编译与运行环境

# Step 2: 扩展新 Epilogue
#   复制 include/epilogue/div_epilogue.h → <your_op>_epilogue.h
#   修改类名 + operator() 里 Step c 的 1 行计算（参考文件内 [SAMPLE-alt: Mul/Add/Relu/Cast/Div+Relu] 注释）
#   在 src/matmul_fused_swat.cpp 修改 include + using
#   逐条重评 [SAMPLE] 标注（见 references/matmul_fusion_guide.md“附录 A：[SAMPLE] 重评清单”）

# Step 3: 更新数据并运行
#   scripts/gen_data.py: 修改 OUTPUT_DTYPE + gen_fusion_inputs + compute_golden
#   bash run.sh
```

### 3.3 标注体系（6 级）

| 标注 | 含义 | 操作 |
|------|------|------|
| `[MODIFY]`  | **必须修改** | 算子名、数据类型、shape 参数 |
| `[EXTEND]`  | **扩展点**   | 按需新增字段/接口 |
| `[CONFIG]`  | **可调参数** | 默认可用，按需调整 |
| `[PATTERN]` | **固定模式** | 融合算子通用骨架，**禁止修改** |
| `[USER]`    | **业务变量** | 算子语义相关，按当前算子填写 |
| `[SAMPLE]`  | **样例硬编码** | 仅对 Div+float 样例成立，**其他算子必须重评**（详见 `references/matmul_fusion_guide.md` 的“附录 A：[SAMPLE] 重评清单”） |
| `[SAMPLE-alt: X]` | **替换样例注释** | `div_epilogue.h` 中针对 Mul/Add/Relu/Cast/Div+Relu 等算子的 1 行替换提示 |

### 3.4 文件索引

参考工程 `references/matmul_fusion_kernel/` 是一个可 `cp -r` 的融合算子工程，目录扁平：

| 路径 | 角色 | Developer 改动 |
|------|------|--------------|
| `src/matmul_fused_swat.cpp` | Host Launcher | **[MODIFY]+[USER]** 主要修改 include / using / Params |
| `include/epilogue/div_epilogue.h` | **主样板**（Div）；含 `[SAMPLE-alt]` 替换注释 | **复制并改名后修改 1~3 行** |
| `include/epilogue/epilogue_skeleton.h` | 通用骨架 | 特殊融合形态可选用 |
| `include/epilogue/cv_sync_constants.h` | CV Flag 常量 | `[PATTERN]` 不改 |
| `include/kernel/matmul_kernel_fused.h` | MIX 模式 Kernel 模板 | `[PATTERN]` **禁改**（修改后极易导致死锁） |
| `include/block/block_mmad_swat.h` | BlockMmad（L0C→UB 单路径） | `[PATTERN]` **禁改** |
| `include/tile/*.h` | 硬件指令封装 | `[PATTERN]` 不改动 |
| `include/tiling/tiling_data.h` | Tiling 参数 | `[EXTEND]` 可加 Epilogue 私有字段 |
| `include/utils/hardware_constants.h` | UB_SIZE 等芯片级常量 | `[PATTERN]+[SAMPLE]` 跨芯片才改 |
| `scripts/gen_data.py` | 数据生成 + golden | **[MODIFY]+[USER]** 修改 `compute_golden` / `OUTPUT_DTYPE` |
| `scripts/verify_result.py` | 精度验证 | `[MODIFY]+[CONFIG]` 调整 atol/rtol |
| `CMakeLists.txt` / `run.sh` | 构建运行 | target 名称已由 init 脚本设置 |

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
- Vector API（`AscendC::Add/Mul/Div/Relu/Cast/DataCopyPad`）用法查 `ascendc-docs-search` skill
- MatMul 融合分支的 Cube 数据通路（`Te::Copy/Te::Mad/Te::Fixpipe`）已封装在参考工程 `[PATTERN]` 层（`tile/*.h` + `block/block_mmad_swat.h`），**禁改**；如需查阅 Tensor API 签名可直接阅读源码，无需再单独加载外部 skill

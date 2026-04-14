---
name: ascendc-matmul-direct-invoke-template
description: >
  Matmul 算子直调工程模板。提供完整可编译的分层 matmul 参考工程（references/matmul_kernel/），
  支持单算子（__cube__ 模式）和融合算子（MIX 模式）。
  内嵌 cann-samples matmul_recipes 范例化代码，通过 [MODIFY]/[EXTEND]/[CONFIG]/[PATTERN]
  四级标注指引增量开发。适用于 mxfp4/mxfp8 等量化矩阵乘法算子开发。
  当 DESIGN.md 指明 matmul 开发模式，或用户需求涉及 matmul/矩阵乘/mxfp 时加载。
---

# Matmul 算子直调工程模板

## 1. 概述

本 skill 是 `ascendc-direct-invoke-template` 的 **matmul 专用扩展**。

- `ascendc-direct-invoke-template`：通用算子，单文件工程，从零编写
- **本 skill**：matmul 算子，分层多文件工程，基于参考实现增量改造

### 触发时机

- DESIGN.md 指明使用 matmul 开发模式
- 用户需求涉及 matmul / 矩阵乘 / mxfp4 / mxfp8
- 需要开发 matmul + eltwise 融合算子

### 与通用模板的关系

两个 skill 并列存在，Developer 根据 DESIGN.md 指示选择加载哪个：

| 场景 | 加载的 Skill |
|------|------------|
| abs、softmax 等通用算子 | `/ascendc-direct-invoke-template` |
| matmul、mxfp 量化矩阵乘 | `/ascendc-matmul-direct-invoke-template`（本 skill） |

---

## 2. 快速开始

### 3 步工作流

```bash
# Step 1: 复制参考工程
cp -r references/matmul_kernel ops/{your_operator_name}

# Step 2: 搜索 [MODIFY] 标注，修改数据类型、参数等
grep -rn '\[MODIFY\]' ops/{your_operator_name}/

# Step 3: 编译运行
cd ops/{your_operator_name} && bash run.sh
```

### 标注体系

代码中使用四级标注指引开发：

| 标注 | 含义 | 操作 |
|------|------|------|
| `[MODIFY]` | **必须修改** | 适配新数据类型、Shape 参数 |
| `[EXTEND]` | **扩展点** | 新增转置组合、融合类型时在此添加 |
| `[CONFIG]` | **可调参数** | 默认值可用，按需调整 |
| `[PATTERN]` | **固定模式** | 学习理解，通常不修改 |

---

## 3. 分层架构设计理念

Matmul 算子采用 **Host → Kernel → Block → Tile** 四层架构，各层职责隔离：

```
Host Launcher (src/matmul_swat.cpp)
  │  Tiling 计算、ACL 资源管理、Kernel Launch
  ▼
Kernel 层 (include/kernel/matmul_kernel.h)
  │  GM Layout 条件化、BlockScheduler 调度、BlockMmad 调用
  ▼
Block 层 (include/block/block_mmad_swat.h)
  │  K 轴迭代、L1 流水线调度、GM→L1→L0→MMAD→L0C→GM
  ▼
Tile 层 (include/tile/*.h)
  │  硬件指令封装（MMAD、DMA 拷贝、Scale 处理、Padding）
```

### 核心设计原则

1. **L1 Layout 不随转置变化** — `MakeLayoutAL1=Nz`、`MakeLayoutBL1=Zn` 是 Cube 硬件要求，Tensor API 自动处理 GM→L1 格式转换
2. **模板参数传递** — Kernel 通过 `DispatchPolicy`/`LayoutA`/`LayoutB` 模板参数选择 Block 偏特化
3. **Tile 层硬件无关** — Tile 层封装的 MMAD/DMA 指令已通过类型 trait 自动分发，不需要修改

### 数据流

```
GM → L1 (MTE2: 自动 ND/DN → Nz/Zn)
 → L0 (MTE1: Nz/Zn 格式)
 → MMAD (Cube 计算)
 → L0C (累加结果, float)
 → GM (Fixpipe 写回)           ← 单算子
 → UB → Eltwise → GM           ← 融合算子
```

---

## 4. 参考工程文件清单

| 路径 | 标注级别 | 说明 |
|------|---------|------|
| `src/matmul_swat.cpp` | `[MODIFY]` | 单算子 Host Launcher |
| `src/matmul_fused_swat.cpp` | `[EXTEND]` | 融合算子 Host Launcher（结构示意） |
| `include/kernel/matmul_kernel.h` | `[MODIFY]` | 单算子 Kernel（Layout 条件化） |
| `include/kernel/matmul_kernel_fused.h` | `[EXTEND]` | 融合 Kernel（MIX 模式） |
| `include/block/block_mmad_swat.h` | `[MODIFY]+[EXTEND]` | BlockMmad（btBuffCtrl + 融合输出路径） |
| `include/block/block_mmad.h` | `[PATTERN]` | BlockMmad 基类模板 |
| `include/block/block_scheduler.h` | `[PATTERN]` | 蛇形多核调度 |
| `include/tile/*.h` (5 个) | `[PATTERN]` | 硬件指令封装，不修改 |
| `include/tiling/tiling_data.h` | `[MODIFY]+[EXTEND]` | Tiling 参数（基础字段 + fusion 预留） |
| `include/tiling/tiling_swat.h` | `[CONFIG]` | SWAT Tiling 引擎 |
| `include/epilogue/fusion_types.h` | `[EXTEND]` | 融合类型枚举 |
| `include/epilogue/block_epilogue.h` | `[EXTEND]` | AIV 侧 eltwise 计算 |
| `include/utils/tiling_key.h` | `[EXTEND]` | 转置模式枚举 |
| `include/utils/constants.h` | `[CONFIG]` | 全局常量 |
| `common/host_utils/common_utils.h` | `[MODIFY]` | 命令行参数解析 |
| `common/` (其他文件) | `[PATTERN]` | 工具函数，不修改 |
| `third_party/tensor_api/` | 不修改 | Tensor API 头文件 |
| `scripts/gen_data.py` | `[MODIFY]` | 测试数据生成 |
| `scripts/verify_result.py` | `[MODIFY]+[CONFIG]` | 精度验证 |
| `CMakeLists.txt` | `[MODIFY]+[CONFIG]` | 构建配置 |
| `run.sh` | `[MODIFY]` | 一键编译运行 |

---

## 5. 单算子开发指南

从参考工程出发开发新 matmul 变体的 4 步流程：

### 步骤 1：确认数据类型

修改 Host Launcher 和 Kernel 中所有 `[MODIFY]` 标注的类型别名。

### 步骤 2：支持转置组合

按 `references/transpose-adaptation-guide.md` 中的 **6 处修改点**，条件化 GM Layout：

| # | 层级 | 修改项 | 标注位置 |
|---|------|--------|---------|
| 1 | Host | layoutA/layoutB | `src/matmul_swat.cpp` `[MODIFY]` |
| 2 | Kernel | MakeLayoutA | `kernel/matmul_kernel.h` `[MODIFY]` |
| 3 | Kernel | MakeLayoutB | `kernel/matmul_kernel.h` `[MODIFY]` |
| 4 | Kernel | MakeLayoutScaleA/B | `kernel/matmul_kernel.h` `[MODIFY]` |
| 5 | Kernel | GM 切片坐标 | `kernel/matmul_kernel.h` `[MODIFY]` |
| 6 | Block | btBuffCtrl | `block/block_mmad_swat.h` `[MODIFY]` |

### 步骤 3：编译验证

```bash
mkdir -p build && cd build && cmake .. && make
```

确保单一二进制零错误编译。

### 步骤 4：代码自检

关注流水线同步和内存安全，建议加载 `/ascendc-code-review` skill。

### 禁止事项

1. 禁止修改 `MakeLayoutAL1`/`MakeLayoutBL1`（L1 格式由硬件决定）
2. 禁止修改 BlockScheduler（蛇形调度与转置无关）
3. 禁止修改 Tile 层（底层指令通过 trait 自动分发）
4. 禁止使用 CMake 宏定义 transA/transB（必须是运行时参数）
5. 禁止生成多个独立二进制（必须单一二进制 + 运行时分发）

---

## 6. 融合算子扩展指南

在单算子基础上扩展融合能力的 6 步流程：

### 步骤 1：定义融合类型

在 `include/epilogue/fusion_types.h` 的 `[EXTEND]` 处添加新枚举值。

### 步骤 2：扩展 Tiling Data

在 `include/tiling/tiling_data.h` 的 `[EXTEND]` 区域取消注释或添加 fusion 字段。

### 步骤 3：扩展 BlockMmad

在 `include/block/block_mmad_swat.h` 的 `[EXTEND]` 标注处，通过 `EnableFusion` 模板参数切换 L0C 输出路径：
- 单算子：L0C → GM（CopyL0C2GM）
- 融合算子：L0C → UB（CopyL0C2UB）+ CrossCoreSetFlag

### 步骤 4：实现 Epilogue

在 `include/epilogue/block_epilogue.h` 的 `[EXTEND]` 处添加新融合类型的计算分支。

### 步骤 5：新建融合 Kernel

参照 `include/kernel/matmul_kernel_fused.h` 的 AIC/AIV 分发模式。

### 步骤 6：新建融合 Host Launcher

参照 `src/matmul_fused_swat.cpp`，取消 CMakeLists.txt 中融合 target 的注释。

### 融合算子与单算子的架构差异

| 维度 | 单算子 | 融合算子 |
|------|--------|----------|
| Kernel 标记 | `__cube__` | 无（MIX 模式） |
| 执行核 | 仅 AIC | AIC + AIV |
| L0C 输出 | L0C → GM | L0C → UB → Eltwise → GM |
| 同步机制 | 核内 Flag | 核间 CrossCoreFlag + 核内 Flag |

### 融合禁止事项

1. 禁止修改单算子相关代码（通过 `if constexpr (EnableFusion)` 隔离）
2. 禁止使用 TPipe 管理 UB（融合算子使用静态偏移分配）
3. 禁止跳过 CV 同步（L0C→UB 后必须 CrossCoreSetFlag）

---

## 7. 验收标准

### 单算子

| 检查项 | 标准 |
|--------|------|
| 编译通过 | 单一二进制零错误 |
| Tiling Key 分发 | 4 种转置组合运行时分发正确 |
| 流水线同步 | 三级流水线（GM→L1→L0→MMAD）无死锁 |
| 硬件事件 | SetFlag/WaitFlag 配对正确 |
| 代码安全 | 无高危安全问题、无内存越界 |

### 融合算子

| 检查项 | 标准 |
|--------|------|
| 上述全部 | — |
| L0C→UB 路径 | Fixpipe 路由正确 |
| CV 同步 | CrossCoreFlag 配对正确，无死锁 |
| AIV Epilogue | eltwise 计算正确 |
| 隔离原则 | 单算子代码不受影响 |

---

## 8. 参考资源

| 文档 | 路径 | 使用时机 |
|------|------|---------|
| 分层架构总览 | `references/architecture-overview.md` | 理解整体架构 |
| 转置适配指南 | `references/transpose-adaptation-guide.md` | 单算子步骤 2（6 处修改点详解） |
| CV 同步机制 | `references/cv-sync-guide.md` | 融合算子步骤 3~5（核间同步） |
| L0C→UB Fixpipe | `references/l0c2ub-fixpipe-guide.md` | 融合算子步骤 3（数据搬运） |
| 融合代码片段 | `references/fusion-code-snippets.md` | 融合算子全流程（验证过的模板） |

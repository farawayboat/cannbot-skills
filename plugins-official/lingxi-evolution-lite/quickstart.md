# Lingxi Evolution Lite 快速入门指南

## 概述

Lingxi Evolution Lite 是 **AscendC 算子设计-转译-进化** 的轻量级方案。它从 PyTorch Model 出发，通过 TileLang 设计表达和 AscendC 转译完成算子实现，并通过简化进化循环迭代优化性能。

### 核心理念

- **TileLang 作为设计语言**：用于表达设计意图，不作为 correctness/performance 的验证基准
- **AscendC 作为最终产物**：最终验证以 AscendC 实现为准
- **简化进化循环**：并行变体生成 → 评估 → 选择最佳 → 迭代，无复杂世界模型

### 与直接调用技能的对比

| 对比维度 | Lingxi Evolution Lite (主 Agent + 子 Agent) | 单独调用 tilelang-op-design / ops-profiling |
|---------|------------------------------------------|------------------------------------------|
| 工作流 | 端到端：设计 → 转译 → 验证 → 进化优化 | 单点技能调用 |
| 自动化 | 全自动，无需人工干预各阶段 | 需手动编排各技能 |
| 优化能力 | 内置进化循环，自动搜索最佳实现 | 无自动优化 |
| 退化检测 | 内置 AST 静态分析检测 PyTorch 退化 | 无退化检测 |
| 适用场景 | 算子从零设计到优化全链路 | 已有设计的单点补充 |

## 一、环境搭建

### 前置要求

- Python 3.8+
- PyTorch + torch_npu (NPU 环境)
- CMake / build.sh 编译工具链（用于 AscendC kernel 编译）

### 安装步骤

#### 方式一：项目级安装（推荐）

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/cannbot-skills.git

# 2. 进入插件目录
cd cannbot-skills/plugins-official/lingxi-evolution-lite

# 3. 执行初始化脚本
bash init.sh project opencode   # OpenCode 用户（默认）
bash init.sh project claude     # Claude Code 用户
bash init.sh project trae       # Trae 用户
bash init.sh project cursor     # Cursor 用户
```

#### 方式二：全局安装

```bash
bash init.sh global opencode    # OpenCode 用户
bash init.sh global claude      # Claude Code 用户
bash init.sh global cursor      # Cursor 用户
```

### 安装内容

| 内容 | 来源 | 说明 |
|------|------|------|
| `ops-profiling` | 共享 ops/ | 性能分析技能 |
| `ascendc-precision-debug` | 共享 ops/ | 精度调试技能 |
| `ascendc-env-check` | 共享 ops/ | 环境检查技能 |
| `tilelang-op-design` | ops-lab/tilelang/skills/ | TileLang 算子设计技能 |
| `lingxi-designer` | 本地 agents/ | TileLang 设计子 Agent |
| `lingxi-translator` | 本地 agents/ | AscendC 转译与验证子 Agent |
| `lingxi-evolver` | 本地 agents/ | 进化变体执行子 Agent |

## 二、快速上手

### 启动

```bash
opencode   # OpenCode 用户
claude     # Claude Code 用户
```

### 使用示例

在交互界面中输入算子生成需求：

```
生成并优化 AscendC 算子，npu=6，算子描述文件为 /path/to/elu.py，输出到 /path/to/output/elu/
```

主 Agent 会自动执行完整工作流：

```
Phase 0: 参数确认
Phase 1: 环境准备
Phase 2: 测试用例精简
Phase 3: TileLang 设计表达
Phase 4: AscendC 转译与验证（基线版本）
Phase 5: 性能分析（基线）
Phase 6: 全量用例验证
Phase 7: Trace 记录
Phase 8: 进化优化（并行变体 → 评估 → 迭代）
```

### 输入参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `npu` | NPU 设备 ID | 0 |
| `op_file` | 算子描述文件路径（model.py） | 必填 |
| `output_dir` | 结果输出目录 | 必填 |
| `max_rounds` | 最大进化轮数 | 2 |
| `parallel_num` | 每轮并行候选数 | 3 |
| `target_speedup` | 目标加速比 | 2.0 |

## 三、核心工作流

### Phase 1-3: 准备阶段

```
复制算子文件 → 精简测试用例 → TileLang Block/Tile 设计
```

**产出**：
- `design/block_level/` — Block-level 设计
- `design/tile_level/` — TileLang tile-level 设计

### Phase 4: AscendC 转译与验证

```
TileLang → AscendC 转译 → 生成 model_new_ascendc.py → 退化检测 → 功能验证
```

**退化检测**（4 种类型）：

| 类型 | 含义 | 修复方向 |
|------|------|---------|
| Type1 | 无 AscendC 扩展导入 | 导入编译好的 kernel 扩展 |
| Type2 | 有导入但 forward() 未调用 kernel | 在 forward() 中调用 kernel |
| Type3 | 仍使用 PyTorch 计算 | 将计算移入 AscendC kernel |
| Type4 | 存在逐元素 Python for 循环 | 消除循环，使用向量化操作 |

### Phase 5-7: 基线验证

```
性能评测（vs PyTorch）→ 全量用例验证 → 生成 trace.md
```

**基线性能保存**：`baseline_perf.json`

### Phase 8: 进化优化（核心）

```
while 未达目标 and 未停滞 and 轮数未耗尽:
    设计本轮优化方向 (O1-O8)
    并行启动 N 个 lingxi-evolver 子 Agent
    收集评估结果
    选择最佳变体（精度通过 + speedup 最高）
    更新停滞计数
```

**优化方向池**：

| 方向 | 描述 | 适用场景 |
|------|------|---------|
| O1 | 双缓冲（Double Buffer） | 内存密集型算子 |
| O2 | Tiling 参数调整 | 计算密集型算子 |
| O3 | 向量化宽度调整 | 逐元素算子 |
| O4 | 循环展开（Loop Unrolling） | 循环主导算子 |
| O5 | 内存合并访问 | 访存模式不规则 |
| O6 | 精度降级（FP32→FP16） | 精度余量充足 |
| O7 | 融合相邻计算阶段 | 多阶段算子 |
| O8 | 减少中间结果分配 | 内存受限 |

## 四、产出物说明

### 目录结构

```
{output_dir}/
├── model.py                     # 算子描述文件
├── {op_name}.json               # 精简后测试用例
├── {op_name}.json.bak           # 原始用例备份
├── design/
│   ├── block_level/             # Block-level 设计
│   └── tile_level/              # TileLang tile-level 设计
├── kernel/                      # AscendC kernel 实现
│   ├── *.cpp / *.h              # Kernel 源码
│   ├── *_tiling.h               # Tiling 定义
│   └── pybind11.cpp             # Python 绑定
├── model_new_ascendc.py         # AscendC wrapper（最终版本）
├── baseline_perf.json           # 基线性能数据
├── trace.md                     # 执行 trace
└── evolution/                   # 进化产物
    ├── round_1/
    │   ├── parallel_0/          # 变体 0
    │   ├── parallel_1/          # 变体 1
    │   └── parallel_2/          # 变体 2
    ├── round_2/
    │   └── ...
    ├── summary.md               # 进化摘要
    ├── kernel_optimized/        # 最佳 kernel
    └── model_new_ascendc_optimized.py  # 最佳 wrapper
```

### 关键文件

| 文件 | 说明 |
|------|------|
| `model.py` | PyTorch 参考实现（输入） |
| `model_new_ascendc.py` | AscendC 优化实现（输出） |
| `baseline_perf.json` | 基线性能：ref_time_ms, gen_time_ms, speedup |
| `evaluation_results.json` | 各变体验证结果 |
| `evolution/summary.md` | 进化过程摘要，含每轮结果 |

## 五、可用技能与 Agent

### Skills

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `tilelang-op-design` | TileLang 算子设计 | Phase 3 |
| `ops-profiling` | 性能分析 | Phase 5, Phase 8 |
| `ascendc-precision-debug` | 精度调试 | Phase 4, Phase 8 修复 |
| `ascendc-env-check` | 环境检查 | 启动时 |

### Agents

| Agent | 用途 | 角色 |
|-------|------|------|
| `lingxi-designer` | TileLang Block/Tile 设计 | Phase 3 子 Agent |
| `lingxi-translator` | TileLang→AscendC 转译、退化检测、功能验证 | Phase 4 子 Agent |
| `lingxi-evolver` | 按指定方向修改 kernel、Local Refinement、验证、性能评测 | Phase 8 子 Agent |

## 六、常见问题

### Q: 进化优化是否会修改原始算子文件？

不会。原始 `model.py` 和 `design/` 始终保留。所有修改都在 `evolution/` 目录下的变体目录中进行，最终最佳变体会复制到 `kernel_optimized/` 和 `model_new_ascendc_optimized.py`。

### Q: 如何调整进化参数？

在启动命令中直接指定：

```
生成并优化 AscendC 算子，npu=6，算子文件为 /path/to/elu.py，
输出到 /path/to/output/elu/，max_rounds=3，parallel_num=4，target_speedup=3.0
```

### Q: 进化过程中某变体编译失败怎么办？

系统会自动标记失败变体，继续评估同轮其他变体。若本轮全部失败，`stagnation_count` 增加，达到阈值后终止进化。

### Q: 如何查看某轮进化的详细结果？

读取 `{output_dir}/evolution/round_{N}/parallel_{P}/evaluation_results.json`：

```json
{
  "compilation_success": true,
  "precision_passed": true,
  "speedup": 2.5,
  "base_time_ms": 12.3,
  "gen_time_ms": 4.9,
  "optimization_direction": "O1-双缓冲",
  "implementation_note": "启用双缓冲 BUFFER_NUM=2"
}
```

### Q: TileLang 设计文件有什么用？

TileLang 设计文件（`design/tile_level/`）是算子设计的结构化表达，用于指导 AscendC kernel 的转译。它不是最终执行的代码，而是设计意图的文档化。

### Q: 项目级和全局安装如何选择？

- **项目级**：每个算子项目独立配置，互不干扰
- **全局**：所有项目共享同一套配置

### Q: 如何更新技能模块？

重新执行 `init.sh` 即可，脚本会自动覆盖旧版本符号链接。

---

## 总结

1. Lingxi Evolution Lite 提供端到端的 AscendC 算子生成与优化能力
2. 环境搭建核心两步：克隆仓库 → 执行 `init.sh`
3. 一条指令触发完整工作流，无需手动编排各阶段
4. 内置退化检测和进化优化，自动搜索高性能实现
5. 所有中间产物可追溯，便于审计和复现

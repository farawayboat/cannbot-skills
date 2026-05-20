# CANNBot Ascend C 算子自动生成快速入门指南

## 概述

Ascend C 算子自动生成模式适用于**从 PyTorch Model 自动生成 Ascend C Kernel**场景，支持双路径：简单算子走 design.md → 模板代码生成，复杂算子走 TileLang 设计表达 → AscendC 转译优化，端到端完成算子开发。

### 工作流

```
Phase 0: 参数确认 + 算子分类  (解析输入，判定简单/复杂路径)
Phase 1: 环境准备 + 工程初始化  (复制算子文件 + 初始化 kernel 工程)
Phase 2: Case 精简           (ascendc-case-simplifier)
Phase 3: 设计表达            (分支)
  ├─ 简单算子: design.md 生成 (ascendc-design-doc-generator)
  └─ 复杂算子: TileLang 设计  (ascendc-tilelang-designer + 退化检测 + 迭代)
Phase 4: AscendC 生成与验证   (分支)
  ├─ 简单算子: 模板代码生成  (ascendc-code-gen + 退化检测 + 迭代)
  └─ 复杂算子: 转译          (ascendc-translator + 退化检测 + 迭代)
Phase 5: 性能分析            (ascendc-performance-analyzer)
Phase 6: 全量验证
Phase 7: Trace 记录          (ascendc-trace-recorder)
```

### 算子分类路由

| 路径 | 算子类型 | Skill 链 |
|------|---------|---------|
| 简单算子 | Index, IndexPut, Gather, Scatter, Nonzero, RepeatInterleave, EmbeddingDenseBackward | ascendc-design-doc-generator → ascendc-code-gen |
| 复杂算子 | Attention, MatMul 变体, Norm 变体, Sort, TopK, 多输入融合 | ascendc-tilelang-designer → ascendc-translator |

## 一、环境搭建

### Claude Code

**首选：Plugin Marketplace（一键安装）**

```bash
# 注册 marketplace（首次，GitCode 仓库需完整 URL）
/plugin marketplace add https://gitcode.com/cann/cannbot-skills.git

# 安装插件
/plugin install ascendc-ops-lab-developer@cannbot
```

**备选：init.sh 脚本**

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd skills/plugins-community/ascendc-ops-lab-developer
bash init.sh project claude     # 项目级
bash init.sh global claude      # 全局级
```

### OpenCode

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd skills/plugins-community/ascendc-ops-lab-developer
bash init.sh project opencode   # 项目级（默认）
bash init.sh global opencode    # 全局级
```

### Trae

仅支持项目级安装。

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd skills/plugins-community/ascendc-ops-lab-developer
bash init.sh project trae
```

## 二、快速上手

### 使用方式

#### 场景一：单算子生成
在交互界面中输入算子开发需求：

```
生成ascendC算子，npu=0，算子描述文件为 /path/to/op/model.py，输出到 /path/to/output/op_name/
```

CANNBot 会自动调度 ascend-kernel-developer 按 7 Phase 流程执行：
1. 解析参数、判定算子类型（简单/复杂）
2. 准备环境、初始化 kernel 工程
3. 精简测试用例（≤ 10 个代表性 case）
4. 设计表达（简单算子生成 design.md，复杂算子做 TileLang 设计）
5. AscendC 生成与验证（最多 3 轮迭代）
6. 性能分析（对比 reference 和 ascendc）
7. 全量用例验证
8. 生成 trace.md 记录完整过程

#### 场景二：Benchmark 批量评测

适用于批量评测算子的生成效果，支持单 NPU 串行或多 NPU 并行执行。

**操作步骤**：

1. 进入 plugins-community/ascendc-ops-lab-developer 目录，执行批量调度脚本：

**单 NPU 串行模式**：
```bash
bash workflows/scripts/run_benchmark_ascendc.sh \
    --benchmark-dir /path/to/NPUKernelBench \
    --level 1 \
    --range 1-30 \
    --npu 0 \
    --output /path/to/output
```

**多 NPU 并行模式**（推荐）：
```bash
bash workflows/scripts/run_benchmark_ascendc.sh \
    --benchmark-dir /path/to/NPUKernelBench \
    --level 1 \
    --range 1-30 \
    --npu-list "0,1,2,3,4,5" \
    --output /path/to/output
```

**参数说明**：
- `--benchmark-dir`: Benchmark 根目录路径（必填）
- `--level`: Level 编号，如 1, 2, 3（必填）
- `--range`: 算子范围，如 `1-30`（与 `--ids` 二选一）
- `--ids`: 指定算子编号列表，逗号分隔，如 `3,7,15`（与 `--range` 二选一）
- `--npu`: 单 NPU 设备 ID，如 0（默认 0，与 `--npu-list` 互斥）
- `--npu-list`: 多 NPU 列表，逗号分隔，如 `0,1,2,3,4,5`（与 `--npu` 互斥，优先级更高）
- `--output`: 输出目录（必填）

### 产出物示例

```
{output_dir}/
├── model.py                  # 算子描述文件（只读）
├── <op_name>.json            # 原始测试用例文件（备份保留）
├── <op_name>.json.bak        # 原始 .json 备份
├── design/
│   ├── design.md             # 设计文档（简单算子路径）
│   ├── block_level/          # Block-level 设计（复杂算子路径）
│   └── tile_level/           # Tile-level 设计（复杂算子路径）
├── kernel/                   # AscendC kernel 实现
├── model_new_tilelang.py     # TileLang 实现（复杂算子路径）
├── model_new_ascendc.py      # AscendC 实现
├── performance.json          # 性能数据
└── trace.md                  # 执行记录
```

## 三、可用技能

| Skill | 用途 | 适用路径 |
|-------|------|---------|
| `ascendc-case-simplifier` | 测试用例精简 | 所有 |
| `ascendc-design-doc-generator` | 简单算子设计文档生成 | 简单算子 |
| `ascendc-tilelang-designer` | TileLang kernel 设计表达 | 复杂算子 |
| `ascendc-code-gen` | 模板驱动 AscendC 代码生成 | 简单算子 |
| `ascendc-translator` | TileLang→AscendC 转译 | 复杂算子 |
| `ascendc-operator-project-init` | Kernel 工程初始化 | 所有 |
| `ascendc-performance-analyzer` | 性能测试分析 | 所有 |
| `ascendc-trace-recorder` | 执行记录生成 | 所有 |

## 四、常见问题

### Q: 如何查看帮助信息？

```bash
bash init.sh --help
```

### Q: 项目级和全局安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **全局**：适合单一项目，全局生效

### Q: 简单算子和复杂算子有什么区别？

简单算子（Index, Gather, Scatter 等）直接生成 design.md 设计文档，然后用模板生成 AscendC 代码。复杂算子（Attention, MatMul, Norm, Sort 等）需要先做 TileLang 设计表达，再转译为 AscendC 代码。

### Q: TileLang 验证失败了怎么办？

TileLang 当前主要用于设计表达，不是 correctness gate。若 TileLang 验证失败但设计意图正确，可跳过 TileLang 验证直接进入 AscendC 转译阶段。在 trace.md 中会记录跳过原因。

### Q: AscendC 验证迭代上限是多少？

最多 3 轮迭代。超过上限后停止并报告当前状态。

---

## 总结

1. 从 PyTorch Model 出发，支持双路径（简单/复杂）端到端完成算子开发
2. Claude Code 用户用 `/plugin install` 一键安装，OpenCode/Trae 用户用 `init.sh` 脚本安装
3. 7 Phase 工作流，自动算子分类路由，退化检测，迭代修复
4. 产出物包含设计文档/设计表达、kernel 代码、性能报告和 trace 记录

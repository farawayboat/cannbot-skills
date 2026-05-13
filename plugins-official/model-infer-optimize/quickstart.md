# NPU 模型推理优化快速入门

## 概述

`model-infer-optimize` 是 NPU 模型推理端到端优化 plugin。它通过 workflow skill 编排 `model-infer-analyzer`、`model-infer-implementer`、`model-infer-reviewer` 三类 Subagent，覆盖并行策略、KVCache/FA、融合算子、图模式、多流并行、预取和 SuperKernel 等优化路径。

## Claude Code Plugin 安装

```text
/plugin marketplace add https://gitcode.com/cann/cannbot-skills.git
/plugin install model-infer-optimize@cannbot
/reload-plugins
```

安装后，在目标 `cann-recipes-infer` 或模型仓中提出需求：

```text
帮我优化 deepseek-r1 模型的 NPU 推理性能
```

也可以直接调用 workflow skill：

```text
/model-infer-optimize
```

## 脚本安装

OpenCode / Trae / Cursor / standalone Claude 用户可使用脚本安装：

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd cannbot-skills/plugins-official/model-infer-optimize

bash init.sh project opencode
bash init.sh project claude
bash init.sh project trae
bash init.sh project cursor
```

全局安装：

```bash
bash init.sh global opencode
bash init.sh global claude
bash init.sh global cursor
```

> Trae 不支持全局安装，请使用项目级安装。

## 安装内容

| 内容 | 说明 |
| --- | --- |
| 原子 skills | 来自 `model/skills/model-infer-*`，覆盖推理优化各专项能力 |
| workflow skill | `plugins-official/model-infer-optimize/skills/model-infer-optimize` |
| Subagents | `plugins-official/model-infer-optimize/agents/model-infer-*.md` |
| hooks | 角色越界保护、progress.md 读取约束、自验证检查和长任务提醒 |
| 配置入口 | `AGENTS.md` / `CLAUDE.md`，只保留轻量入口约束 |

## 应用仓路径

plugin 不会默认 clone `cann-recipes-infer` 到自身目录。目标应用仓按以下顺序定位：

1. 用户明确提供的模型目录或仓库目录。
2. 当前工作区，如果包含 `models/`、`executor/`、`module/` 等推理仓特征。
3. 环境变量 `CANN_RECIPES_INFER_HOME`。
4. 信息不足时询问用户。

## 优化流程

```text
阶段 0：模型分析 + 性能基线
    ↓
阶段 1：并行化改造
    ↓
阶段 2：KVCache 静态化 + FA 算子替换
    ↓
阶段 3：融合算子优化
    ↓
阶段 4：图模式适配
    ↓
阶段 5：优化总结
```

每个阶段遵循：分析 → 方案确认 → 实施 → 验证 → 阶段总结。

## 可用技能

| Skill | 用途 |
| --- | --- |
| `model-infer-optimize` | 端到端优化 workflow |
| `model-infer-migrator` | 框架适配与基线建立 |
| `model-infer-parallel-analysis` | 并行策略分析 |
| `model-infer-parallel-impl` | 并行切分实施 |
| `model-infer-kvcache` | KVCache + FA 优化 |
| `model-infer-fusion` | 融合算子分析与替换 |
| `model-infer-graph-mode` | 图模式适配 |
| `model-infer-precision-debug` | NPU 推理精度诊断 |
| `model-infer-runtime-debug` | NPU 运行时错误诊断 |
| `model-infer-multi-stream` | 多流并行优化 |
| `model-infer-prefetch` | 权重预取 |
| `model-infer-superkernel` | SuperKernel 适配 |

## Subagents

| Agent | 职责 |
| --- | --- |
| `model-infer-analyzer` | 模型分析、方案设计、并行策略推荐 |
| `model-infer-implementer` | 代码改造、调试修复、自验证 |
| `model-infer-reviewer` | 精度验证、性能对比、结构化诊断 |

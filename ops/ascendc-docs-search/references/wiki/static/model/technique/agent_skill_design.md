---
title: NPU Agent Skills 设计
ID: wiki_static_model_technique_agent_skill_design
tags: [agent, skill, scheduling, team, staged-orchestration]
sources: ["raw/static/model/cann-recipes-infer/docs/agent/skill-design.md"]
created: 2026-06-03
updated: 2026-06-03
---

# NPU Agent Skills 设计

本项目是 cann-recipes-infer 仓库的 Agent Skills 扩展，基于 CANN 平台能力和仓库已有模型优化经验，将 NPU 推理优化中的路径知识、阶段依赖和验证流程模块化，支持 Agent 按流程完成端到端推理优化。

核心目标：(1) 将分散的 NPU 推理优化知识组织为可按需加载的 Skill；(2) 阶段化编排和验证驱动降低优化路径走偏风险；(3) 沉淀优化经验为可复用参考链路；(4) 建立昇腾社区 Skill 能力；(5) 促进 Skill 协同开发与创新。

## Skill 调度架构

采用 **Agent Team** 模式——编排 Agent 协调多个专业 Agent 协作。主 Agent 加载总入口 Skill 负责全局编排、阶段推进和进度管理；SubAgent 由主 Agent 按需启动，加载特定阶段 Skill 执行具体任务。

### 阶段编排流程

```
阶段 0：模型分析与基线建立 → analyzer + model-infer-migrator
阶段 1：并行化改造 → analyzer(parallel-analysis) + implementer(parallel-impl) + reviewer
阶段 2：KVCache + FA → analyzer/implementer(kvcache) + reviewer → FAIL→precision-debug
阶段 3：融合算子 → analyzer/implementer(fusion) + reviewer
阶段 4：图模式适配 → analyzer/implementer(graph-mode) + reviewer
阶段 5：优化总结 → 输出优化报告
```

model-infer-runtime-debug 可在任意阶段按需触发。

设计考虑：(1) 隔离上下文——每个 SubAgent 只加载对应阶段 Skill；(2) 阶段间状态传递——通过 progress.md 共享；(3) 验证卡点——主 Agent 在阶段间做验证判断。

## Skill 分类

| 类别 | Skill | 说明 |
|------|-------|------|
| 编排 | model-infer-optimize | 总入口，阶段 0-5 编排 |
| 主流程 | model-infer-migrator | 框架适配与基线建立 |
| 主流程 | model-infer-parallel-analysis | 并行策略分析 |
| 主流程 | model-infer-parallel-impl | 并行切分实施 |
| 主流程 | model-infer-kvcache | KVCache + FA 替换 |
| 主流程 | model-infer-fusion | 融合算子替换 |
| 主流程 | model-infer-graph-mode | 图模式适配 |
| 调试 | model-infer-precision-debug | 推理精度诊断 |
| 调试 | model-infer-runtime-debug | NPU 运行时错误诊断 |
| 独立进阶 | model-infer-multi-stream | 多流并行 |
| 独立进阶 | model-infer-prefetch | 权重预取 |
| 独立进阶 | model-infer-superkernel | SuperKernel 适配 |

## Agent 角色设计

| 角色 | 职责 | 权限 | 挂载 Skills |
|------|------|------|-----------|
| 主 Agent | 阶段编排、用户确认、进度管理 | 不直接修改模型代码 | model-infer-optimize |
| analyzer | 架构分析、方案设计 | 只读代码，只写 progress.md | parallel-analysis、kvcache、fusion、graph-mode |
| implementer | 代码改造、调试修复 | 读写全部文件 | migrator、parallel-impl、kvcache 等 |
| reviewer | 精度验证、性能对比 | 禁止修改模型代码 | precision-debug、runtime-debug |

协作流程：(1) 主 Agent 派发 analyzer 方案分析 → progress.md；(2) 用户确认方案；(3) 派发 implementer 实施 + 自验证；(4) 主 Agent 检查自验证完整性；(5) 派发 reviewer 精度/性能验证；(6) 未通过进入修复循环。

## 状态管理

通过 `progress.md` 共享阶段结论和任务状态：

- 常驻区：阶段 0 模型分析结果，不清除
- 工作区：当前阶段记录，阶段推进时归档清空
- `progress_history.md`：历史归档
- `baseline/baseline_metadata.json`：性能基线

## Skill 标准化

遵循 [Agent Skills 规范](https://agentskills.io/home)，Skill 自包含结构：

```
skill-name/
├── SKILL.md          # 技能定义（必需，含 frontmatter）
├── references/       # 参考文档
├── templates/        # 模板文件
└── scripts/          # 辅助脚本
```

SKILL.md frontmatter 必需字段：name（kebab-case）、description（单行）、user-invocable（布尔）。

知识分三层组织：(1) AGENTS.md 项目概述自动加载；(2) SKILL.md 阶段流程被匹配时加载；(3) references/ 领域知识按需读取。

## Harness 与约束

| 类型 | 机制 | 示例 |
|------|------|------|
| 角色权限 | Agent skills/tools 限制 | analyzer 禁止写代码 |
| 流程规则 | Skill 阶段前置+验证门禁 | 精度验证通过后才进下一阶段 |
| Hook 约束 | 工具调用前后脚本拦截 | 写文件前检查角色权限 |

Hook 列表：角色越界保护、改代码前必读 progress、自验证完整性检查、外循环重试上限(5轮)、长时间任务提醒(60min)。

## 参考文档

- [NPU 模型优化 Agent Skills 设计文档（原始文档）](raw/static/model/cann-recipes-infer/docs/agent/skill-design.md)
- [Agent Skills 规范](https://agentskills.io/home)
- 相关框架页面：[[wiki/static/model/parallelism/online_split_weight.md]]（权重在线切分）
- 相关框架页面：[[wiki/static/model/parallelism/cann_shmem.md]]（SHMEM 通算融合）
- 相关框架页面：[[wiki/static/model/technique/autofuse.md]]（AutoFuse 算子自动融合）
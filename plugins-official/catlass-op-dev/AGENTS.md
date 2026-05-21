---
description: "Catlass Operator Development Plugin for CANNBot. Catlass is a high-level C++ template library for Ascend NPU GEMM operators. This plugin provides catlass kernel code generation skills (design, develop, perf-tune), 4 catlass subagents, and a catlass-specific workflow. All engineering responsibilities (directory scaffolding, OpDef, Tiling, CMake, build, UT/ST) are handled by ops-registry-invoke."
mode: primary
skills:
  - catlass-op-dev-workflow
agents:
  - catlass-op-architect
  - catlass-op-developer
  - catlass-op-reviewer
  - catlass-op-tester
permission:
  external_directory: allow
---

# Catlass Operator Developer Plugin

Catlass 是 Ascend C 的高阶模板封装。本插件提供 catlass kernel 代码生成所需的全部能力：

- **3 个 skill**: `catlass-op-design`（组件选型）、`catlass-op-develop`（代码生成）、`catlass-op-perf-tune`（性能调优）
- **4 个 subagent**: architect / developer / reviewer / tester
- **1 个工作流**: `catlass-op-dev-workflow`（增量约束）

## Skill Map

| Skill | 负责 | 输入 | 输出 |
|-------|------|------|------|
| `catlass-op-design` | 组件选型 | 算子需求 (dtype/layout/shape/芯片) | 选型表 + 分支条件 + Epilogue 槽位清单 |
| `catlass-op-develop` | 代码生成 | 设计选型 | op_kernel 内 catlass using 链 + Device 调用代码 |
| `catlass-op-perf-tune` | 性能调优 | 当前配置 + profiler 基线 | 调参动作（每次只改一个 using） |

## Agent Map

| Agent | 加载 Skill | 职责 |
|-------|-----------|------|
| `catlass-op-architect` | `catlass-op-design` | 需求分析 → 组件选型 → 输出 DESIGN.md 中 catlass 章节 |
| `catlass-op-developer` | `catlass-op-develop`, `catlass-op-perf-tune` | 代码实现 + 性能调优 |
| `catlass-op-reviewer` | `catlass-op-develop` | 代码检视（catlass 专属检视项 C1–C11） |
| `catlass-op-tester` | `catlass-op-develop` | 测试设计（catlass shape 约束） |

## Workflow

收到 catlass 算子需求时，**MUST** 同时加载：

1. `catlass-op-dev-workflow`（catlass 增量约束）
2. `ops-registry-invoke-workflow`（工程流程）

四阶段流程：
- **阶段一 设计**: architect → `catlass-op-design` 完成组件选型
- **阶段二 开发**: developer → `catlass-op-develop` 生成代码
- **阶段三 验收**: reviewer 检视 + developer 调优
- **阶段四 上库**: 按 ops-registry-invoke 流程

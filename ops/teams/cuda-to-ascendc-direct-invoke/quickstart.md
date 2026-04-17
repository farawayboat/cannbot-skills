# cuda-to-ascendc-direct-invoke Team Quickstart

## 概述

该目录提供 `cuda-to-ascendc-direct-invoke` 的 Team 入口，并将该 skill 直接内嵌在 Team 目录中，便于按 Team 方式统一组织和分发。

当前结构如下：

```text
ops/teams/cuda-to-ascendc-direct-invoke/
├── AGENTS.md
├── quickstart.md
└── cuda-to-ascendc-direct-invoke/
    ├── SKILL.md
    ├── state-template.md
    └── references/
```

本 Team 不改写原 skill 内容，也不改变它的触发方式，只是把 skill 从 `ops/skills/` 收拢到了 Team 内部。

## 触发规则

- 该 skill 只能手动触发。
- 只有在用户明确指定 `cuda-to-ascendc-direct-invoke` 时才应使用。
- Team 或 Agent 不得因为上下文相关而自动触发该 skill。

## 适用场景

- 用户明确要求把 CUDA、TBE、CPU 参考实现、数学公式或文本规格迁移为 Ascend C 直调实现。
- 用户希望沿用原 marketplace skill 的完整 from-scratch 工作流。

## 不适用场景

- 仅修复已有 Ascend C kernel 的小问题。
- 只做测试修改、代码讲解或局部优化。
- 用户没有明确要求使用 `cuda-to-ascendc-direct-invoke`。

## 手动触发示例

示例 1：

```text
请使用 cuda-to-ascendc-direct-invoke，把这个 CUDA 算子迁移成 Ascend C 直调实现。
```

示例 2：

```text
手动触发 cuda-to-ascendc-direct-invoke，输入是这个 TBE Python 文件。
```

## 说明

- 该 Team 同时承载协同入口和 team-local skill。
- 原 skill 的 `disable-model-invocation: true` 会继续保留，用来约束禁止自动触发。

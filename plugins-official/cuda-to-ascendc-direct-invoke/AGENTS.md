---
description: Ascend C Team 开发编排入口，内嵌 cuda-to-ascendc-direct-invoke skill，并继续保留手动触发约束。
mode: primary
skills:
  - cuda-to-ascendc-direct-invoke
agents:
  - ascendc-kernel-architect
  - ascendc-kernel-developer
  - ascendc-kernel-reviewer
permission:
  external_directory: allow
---

# CUDA To AscendC Direct Invoke Team

## 核心原则

### 手动触发优先

- `cuda-to-ascendc-direct-invoke` 只允许在用户明确点名时手动触发。
- 禁止 Team 因任务“看起来相关”而自动调用该 skill。
- Team 的职责是提供协同入口和约束说明，不改变原 skill 的触发语义。

### Team 内嵌 Skill

- `cuda-to-ascendc-direct-invoke` 已内嵌到当前 Team 目录：`./cuda-to-ascendc-direct-invoke/`
- Skill 原有核心工作流、`references/`、`state-template.md` 和手动触发语义保持不变。
- Team 负责提供协同入口与约束说明，不把该 skill 改造成默认自动工作流。

### 协同边界

- Team 可以组织 `ascendc-kernel-architect`、`ascendc-kernel-developer`、`ascendc-kernel-reviewer` 协作。
- 未收到用户显式指令前，不主动进入 `cuda-to-ascendc-direct-invoke` 的技能流程。

## 职责

- 接收需要将 CUDA/TBE/数学定义迁移为 Ascend C 直调实现的开发任务。
- 在用户明确指定 `cuda-to-ascendc-direct-invoke` 时，协调相关 Agent 按 Team 内嵌 skill 的原始流程执行。
- 对外明确说明该能力为手动入口，不是默认自动加载的 Team 工作流。

## 使用约束

- 允许：用户明确说“使用 `cuda-to-ascendc-direct-invoke`”或等价手动指定。
- 禁止：仅根据“迁移”“直调”“Ascend C”之类模糊语义自动启用该 skill。
- 若用户未明确点名，优先先澄清或使用其他已有常规 Team/Skill。

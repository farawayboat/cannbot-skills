---
title: 流程记忆卡
purpose: 给 agent 在长任务中保持 RegBase 路径一致性的简短提醒。
read_when:
  - 任务很长，跨设计、开发、审查和修复。
  - agent 已经多次切换上下文。
keywords:
  - process
  - memory
  - checkpoint
next_reads:
  - regbase_programming_notes.md
  - tiling_review_notes.md
  - ../pitfalls/common_traps.md
depth: practice
topic_type: experience
---

# 流程记忆卡

## 进入 RegBase 分支后反复检查

- 重新加载 `/ascendc-regbase-best-practice` 后再解释 RegBase 专属行为。
- 先读 `references/index.md`，再按任务进入具体目录。
- 编码前至少检查一个真实 RegBase 参考实现。
- 每次修改设计，都确认 Host / Kernel / UB / VF 边界仍然清楚。
- 每次修改代码，都确认 `RegTensor` / `MaskReg` 生命周期没有越界。

## 设计阶段

- 不要只写“使用 RegBase”。要写触发依据。
- 不要只列 API。要写 API 属于哪一层。
- 不要把伪代码写成可直接编译承诺。
- tail mask 必须在设计里出现。

## 开发阶段

- 先搭工程骨架，再加 tiling，再加 kernel，再加 VF chain。
- 参考实现用于学习结构，不直接复制。
- `__simd_vf__` + `asc_vf_call` 路径要和工程模板对齐。
- 每步构建失败先定位层级，不要盲目改 API。

## 审查阶段

- 检查 API 是否来自白名单、文档或参考实现。
- 检查 MemBase 和 RegBase 是否混用。
- 检查 tail mask、dtype cast 和 store 长度。
- 检查分层，不只看最终结果。

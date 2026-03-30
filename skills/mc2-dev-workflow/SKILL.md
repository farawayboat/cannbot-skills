---
name: mc2-dev-workflow
description: MC2 算子开发主流程 Skill。支持从任一阶段开始执行，并在每个阶段结束后等待用户确认。
license: MIT
compatibility: opencode
metadata:
  audience: developers
  workflow: mc2-operator-dev-workflow
---

# MC2 算子开发主流程

> 参考文档位于 `references/` 目录。

## 职责

本 Skill 负责 MC2 算子开发的统一流程调度，保留 Stage 0 到 Stage 5 的阶段语义，并支持从任一阶段开始执行。

## 阶段顺序

```
Stage 0 (规划) → [确认] → Stage 1 (Host) → [确认] → Stage 2 (Aclnn) → [确认] → Stage 3 (Tiling) → [确认] → Stage 4 (Kernel) → [确认] → Stage 5 (验证)
```

## 阶段说明

- Stage 0：规划与模板选择
- Stage 1：Host 层基础搭建
- Stage 2：ACLNN 接口实现
- Stage 3：Tiling 逻辑实现
- Stage 4：Kernel 计算逻辑实现
- Stage 5：编译验证

## 执行规则

- 用户可以从任一阶段直接开始
- 阶段之间必须等待用户确认
- 每一阶段结束后输出阶段总结、变更清单和下一步建议
- 不得自动进入下一阶段
- 不得修改不在允许范围内的文件

## 参考目录

- `references/REFERENCE.md`：总规范
- `references/stage1-host.md`：Stage 1 说明
- `references/stage2-aclnn.md`：Stage 2 说明
- `references/stage3-tiling.md`：Stage 3 说明
- `references/stage4-kernel.md`：Stage 4 说明
- `references/stage5-verify.md`：Stage 5 说明
- `references/skeleton/`：算子骨架模板

## 使用方式

- 用户给出 Stage 0 需求时，先进入规划
- 用户指定任一阶段时，直接从该阶段开始
- 若缺少关键信息，先询问补充，再继续执行

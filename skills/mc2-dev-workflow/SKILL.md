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
- `references/stage0-plan.md`：Stage 0 规划说明
- `references/stage1-host.md`：Stage 1 说明
- `references/stage2-aclnn.md`：Stage 2 说明
- `references/stage3-tiling.md`：Stage 3 说明
- `references/stage4-kernel.md`：Stage 4 说明
- `references/stage5-verify.md`：Stage 5 说明
- `references/skeleton/`：算子骨架模板

## 协同能力

MC2 开发过程中，应有意识地结合现有 AscendC 能力：

- `ascendc-docs-search`：用于查找官方文档、API 示例和参考实现
- `ascendc-api-best-practices`：用于核对 API 语义、参数约束和常见坑位
- `ascendc-tiling-design`：用于规划多核切分、UB 切分、Buffer 规划和分支设计

## 决策表

| 阶段 | 优先能力 | 目的 |
|------|----------|------|
| Stage 0 | `ascendc-docs-search` + `ascendc-api-best-practices` | 明确需求、模板、约束 |
| Stage 1 | `ascendc-docs-search` + `ascendc-task-focus` | 确认目录、命名、保留项 |
| Stage 2 | `ascendc-docs-search` + `ascendc-api-best-practices` | 核对接口语义、错误码、workspace |
| Stage 3 | `ascendc-tiling-design` + `ascendc-docs-search` | 设计切分、Buffer、TilingData |
| Stage 4 | `ascendc-docs-search` + `ascendc-api-best-practices` | 统一计算链路和架构分支 |
| Stage 5-编译 | 仅编译验证相关能力 | 只看构建结果 |
| Stage 5-运行 | `ascendc-runtime-debug` + `ascendc-precision-debug` | 定位运行与精度问题 |

## 阶段触发细化

- Stage 0：优先触发 `ascendc-docs-search`，随后使用 `ascendc-api-best-practices` 做约束校验
- Stage 1：优先触发 `ascendc-docs-search`，确认目录结构与模板骨架
- Stage 2：优先触发 `ascendc-docs-search` + `ascendc-api-best-practices`，确认接口语义和边界
- Stage 3：优先触发 `ascendc-tiling-design`，完成切分、Buffer 与分支规划
- Stage 4：如实现细节不明确，回查 `ascendc-docs-search` 和 `ascendc-api-best-practices`
- Stage 5-编译：仅进行编译验证，不依赖 runtime / precision 调试
- Stage 5-运行：如验证异常，优先结合 `ascendc-runtime-debug` 和 `ascendc-precision-debug`

## 阶段输入约束

- Stage 1：必须先确认模板、目录、命名和保留项
- Stage 2：必须先确认两段式接口、参数约束和错误码
- Stage 3：必须先确认切分、workspace 和 TilingData 设计
- Stage 4：必须先确认计算流程、同步点和架构分支
- Stage 5：必须区分编译验证与运行验证

## 阶段检查清单

- Stage 0：是否输出 plan.md；是否补充 design.md；是否列出参考文档
- Stage 1：是否确认模板；是否确认目录和命名；是否明确保留/删除项
- Stage 2：是否确认两段式接口；是否明确参数校验；是否明确 workspace 与错误码
- Stage 3：是否明确切分策略；是否明确 TilingData；是否明确注册写法
- Stage 4：是否明确计算流程；是否明确同步点；是否明确 arch 分支
- Stage 5-编译：是否仅做编译验证；是否记录构建产物与错误信息
- Stage 5-运行：是否记录用例、误差和运行现象；是否区分 runtime / precision 问题

## 调用建议

- Stage 0 / Stage 1：优先检索文档与示例，明确模板、目录与约束
- Stage 2：优先核对 ACLNN/API 语义与边界条件
- Stage 3：优先结合 Tiling 设计方法论，完成切分与资源规划
- Stage 4：如涉及实现细节不明确，再回查文档与 API 约束
- Stage 5：编译与运行分开处理；编译失败只看构建问题，运行失败再进入 runtime / precision 定位

## 使用方式

- 用户给出 Stage 0 需求时，先进入规划
- 用户指定任一阶段时，直接从该阶段开始
- 若缺少关键信息，先询问补充，再继续执行

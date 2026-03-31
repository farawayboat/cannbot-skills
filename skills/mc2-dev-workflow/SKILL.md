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
- 默认直接执行当前阶段；只有存在关键分叉、实现策略不明确、或文档无法裁决的问题时，才整理问题给用户确认
- 阶段之间必须等待用户确认
- 每一阶段结束后输出阶段总结、变更清单和下一步建议
- 不得自动进入下一阶段
- 不得修改不在允许范围内的文件

## 参考目录

- `references/REFERENCE.md`：总规范
- `references/stage0-plan.md`：Stage 0 规划说明
- `references/stage1-host.md`：Stage 1 说明（优先，作为模板主入口）
- `references/stage2-aclnn.md`：Stage 2 说明（优先，作为模板主入口）
- `references/stage3-tiling.md`：Stage 3 说明（优先，作为模板主入口）
- `references/stage4-kernel.md`：Stage 4 说明（优先，作为模板主入口）
- `references/stage5-verify.md`：Stage 5 说明（优先，作为模板主入口）
- `references/skeleton/`：算子骨架模板

代码生成时，默认必须从 `references/skeleton/new_op/` 复制生成目录结构和文件骨架，再结合对应 `stage*.md` 填充内容。除非用户明确指定其他模板，否则不得改用仓内其他 template 作为主基线。

## 协同能力

MC2 开发过程中，应有意识地结合现有 AscendC 能力：

- `ascendc-docs-search`：用于查找官方文档、API 示例和参考实现
- `ascendc-api-best-practices`：用于核对 API 语义、参数约束和常见坑位
- `ascendc-tiling-design`：用于规划多核切分、UB 切分、Buffer 规划和分支设计

## 头文件路径规则

- 新算子生成后，必须检查头文件来源是否与同级 `mc2/` 正式算子一致，避免误引用 `experimental/` 下的同名头文件
- 对于 MC2 公共头文件，优先使用显式、稳定的正式路径，例如：
  - `common/utils/op_mc2.h`
  - `common/utils/op_mc2_def.h`
  - `op_host/op_tiling/mc2_tiling_utils.h`
- 禁止使用可能解析到 `experimental/` 目录的歧义写法，例如：
  - `op_mc2.h`
  - `op_mc2_def.h`
  - `tiling/mc2_tiling_utils.h`
- 若仓内同级正式 MC2 算子已有统一 include 风格，应优先与其保持一致

## 决策表

| 阶段 | 优先能力 | 目的 |
|------|----------|------|
| Stage 0 | `mc2-plan` + `stage0-plan` | 先产出规划，再补充必要知识 |
| Stage 1 | `references/stage1-host.md` + `ascendc-docs-search` | 先套模板，再补目录与命名细节 |
| Stage 2 | `references/stage2-aclnn.md` + `ascendc-docs-search` | 先套模板，再补接口语义与边界 |
| Stage 3 | `references/stage3-tiling.md` + `ascendc-tiling-design` | 先套模板，再补切分、TilingData 与 TilingKey |
| Stage 4 | `references/stage4-kernel.md` + `ascendc-docs-search` | 先套模板，再补基于 Stage 3 TilingKey 的计算链路和分支 |
| Stage 5-编译 | 仅编译验证相关能力 | 只看构建结果 |
| Stage 5-运行 | `ascendc-runtime-debug` + `ascendc-precision-debug` | 定位运行与精度问题 |

## 阶段触发细化

- Stage 0：先进入 `mc2-plan`，按 `stage0-plan` 形成规划；仅在信息不足时再补充文档检索
- Stage 1：先读 `references/stage1-host.md`，按模板化步骤执行；再按需补充文档检索
- Stage 2：先读 `references/stage2-aclnn.md`，按模板化步骤执行；再按需补充文档检索
- Stage 3：先读 `references/stage3-tiling.md`，按模板化步骤执行；再按需补充 Tiling 设计知识，TilingKey 也在此阶段完成
- Stage 4：先读 `references/stage4-kernel.md`，按模板化步骤执行；如 Stage 3 的 TilingKey 有多个，设计不同分支
- Stage 5-编译：先读 `references/stage5-verify.md` 的编译部分，按模板化步骤执行
- Stage 5-运行：先读 `references/stage5-verify.md` 的运行部分，按模板化步骤执行；验证异常时再用 runtime / precision 调试

## 阶段输入约束

- Stage 1：必须先确认模板、目录、命名和保留项
- Stage 2：必须先确认两段式接口、参数约束和错误码
- Stage 3：必须先确认切分、workspace 和 TilingData 设计；若 plan 阶段已记录用户的 tilingData 偏好，必须优先遵守
- Stage 4：必须先确认计算流程、同步点和架构分支；若 plan 阶段已记录用户的 kernel 计算逻辑偏好，必须优先遵守
- Stage 5：必须区分编译验证与运行验证

## 阶段检查清单

- Stage 0：是否输出 plan.md；是否补充 design.md；是否列出参考文档
- Stage 1：是否确认模板；是否确认目录和命名；是否明确保留/删除项
- Stage 2：是否确认两段式接口；是否明确参数校验；是否明确 workspace 与错误码
- Stage 3：是否明确切分策略；是否明确 TilingData；是否明确 TilingKey；是否明确注册写法
- Stage 4：是否明确基于 Stage 3 TilingKey 的计算流程；是否明确同步点；是否明确 arch 分支
- Stage 5-编译：是否仅做编译验证；是否记录构建产物与错误信息；是否保存构建日志路径；是否区分代码错误/构建链错误/环境错误
- Stage 5-运行：是否记录用例、误差和运行现象；是否区分 runtime / precision 问题

## 阶段启动规则

- 每个阶段启动前，必须先列出需要用户确认的事项
- 若存在不确定项，必须整理成问题清单，而不是自行推断
- 只有在用户确认后，才进入本阶段的具体执行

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

# MC2 专用资产

本目录保存 MC2 算子开发所需的参考文档、阶段说明和骨架模板。

## 开发总原则

- 先用 `references/skeleton/new_op/` 定框架
- 先用对应 `stage*.md` 定步骤
- 只参考已有算子的写法，不借其重构框架
- 默认不改骨架的目录结构与 `CMakeLists.txt`
- 仅在有明确说明时才调整骨架内容

## 内容说明

- `REFERENCE.md`：MC2 开发总规范，作为唯一参考入口
- `stage0-plan.md`：Stage 0 规划与方案文档规范
- `stage1-host.md` 至 `stage5-verify.md`：各阶段详细说明
- `skeleton/new_op/`：新算子的标准骨架，用于 Stage 1 起步
- `README.md`：当前说明文档

## 与 Skill 的关系

`SKILL.md` 负责流程调度和阶段切换；`references/` 负责存放具体规范与阶段说明。

## 说明

- MC2 仅作为 AscendC 场景下的子集能力存在
- 每个阶段完成后都需要用户确认
- 用户可以从任一阶段直接开始
- 规划产物建议落到 `mc2/<op_name>/docs/plan.md`，复杂方案可补充 `design.md`
- Stage 5 需区分编译验证与运行验证；runtime / precision 能力仅用于运行验证阶段

## 深度融合计划

当前已融合的能力：

- `ascendc-docs-search`：用于检索官方文档、API 示例和参考实现
- `ascendc-api-best-practices`：用于核对 API 语义、参数约束和常见坑位
- `ascendc-tiling-design`：用于规划多核切分、UB 切分、Buffer 规划和分支设计

## 本地优先原则

MC2 相关内容优先引用本地 `asc-devkit/docs/api/context/`、`asc-devkit/docs/quick_start.md` 和项目内 `docs/zh/` 文档；仅在本地资料不足时再考虑外部链接。

## skeleton 使用原则

- 代码生成优先参考 `references/skeleton/new_op/`
- 先复制骨架，再按 stage 文档补齐内容
- 不要直接从空目录手写完整结构
- 默认不改变 skeleton 已定义的目录框架和 `CMakeLists.txt`
- 仅在有明确说明时，才调整骨架结构或构建文件

## 阶段调用映射

| 阶段 | 优先调用 | 说明 |
|------|----------|------|
| Stage 0 | `stage0-plan.md`、`mc2-plan` | 先产出规划，再补充必要知识 |
| Stage 1 | `stage1-host.md` | 先套模板，再补目录与命名细节 |
| Stage 2 | `stage2-aclnn.md` | 先套模板，再补接口语义与边界 |
| Stage 3 | `stage3-tiling.md` | 先套模板，再补切分与 TilingData |
| Stage 4 | `stage4-kernel.md` | 先套模板，再补计算链路和分支 |
| Stage 5-编译 | `stage5-verify.md`（编译部分） | 只处理构建问题 |
| Stage 5-运行 | `stage5-verify.md`（运行部分） | 只处理运行与精度问题 |

后续可继续增强的能力：

- `ascendc-npu-arch`：芯片架构、编译宏、arch32/arch35 差异
- `ascendc-task-focus`：长任务聚焦、阶段状态、遗留问题跟踪
- `ascendc-runtime-debug`：运行时错误、挂起、超时、Tiling 错误定位
- `ascendc-precision-debug`：精度异常、数据错误、同步问题定位
- `ascendc-st-design`：测试计划与组合设计
- `ascendc-ut-develop`：UT 开发与覆盖率补齐
- `ascendc-code-review`：阶段性代码审查与规范检查
- `ascendc-env-check`：环境与设备检查

# MC2 专用资产

本目录保存 MC2 算子开发所需的参考文档、阶段说明和骨架模板。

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

## 阶段调用映射

| 阶段 | 优先调用 | 说明 |
|------|----------|------|
| Stage 0 | `ascendc-docs-search`、`ascendc-api-best-practices` | 先定需求与约束，再出规划 |
| Stage 1 | `ascendc-docs-search`、`ascendc-task-focus` | 先定模板、目录和保留项 |
| Stage 2 | `ascendc-docs-search`、`ascendc-api-best-practices` | 先定接口语义、参数和错误码 |
| Stage 3 | `ascendc-tiling-design`、`ascendc-docs-search` | 先定切分，再落实现 |
| Stage 4 | `ascendc-docs-search`、`ascendc-api-best-practices` | 先定计算链路，再补分支 |
| Stage 5-编译 | 编译验证相关能力 | 只处理构建问题 |
| Stage 5-运行 | `ascendc-runtime-debug`、`ascendc-precision-debug` | 只处理运行与精度问题 |

后续可继续增强的能力：

- `ascendc-npu-arch`：芯片架构、编译宏、arch32/arch35 差异
- `ascendc-task-focus`：长任务聚焦、阶段状态、遗留问题跟踪
- `ascendc-runtime-debug`：运行时错误、挂起、超时、Tiling 错误定位
- `ascendc-precision-debug`：精度异常、数据错误、同步问题定位
- `ascendc-st-design`：测试计划与组合设计
- `ascendc-ut-develop`：UT 开发与覆盖率补齐
- `ascendc-code-review`：阶段性代码审查与规范检查
- `ascendc-env-check`：环境与设备检查

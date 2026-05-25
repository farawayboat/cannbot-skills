---
name: ascendc-npu-migration
description: 生成面向华为 Ascend（昇腾）设备的 NPU 迁移流程，包括环境与版本校验、模型导出/编译生成 OM、INT8 校准与量化、部署验证以及精度/性能对比。Use when the user mentions NPU迁移、昇腾、Ascend、ATC、OM、MindIR、StreamManager、检测NPU适配情况，或谈到模型编译/量化、精度回归与延迟吞吐评估。
argument-hint: "[model-format] [soc-or-chip] [FP16|INT8]"
---

# NPU 迁移到昇腾（Ascend）

本技能**正文已拆分为 `skill/` 目录下多分册**。执行迁移时，agent 应**按表中顺序阅读分册**并完成要求；本文件仅保留元数据、资源链接与索引。

## 补充资源

- **分册索引（必读顺序）**：见下表 [技能分册](#技能分册)。
- 端到端流程：[workflow.md](workflow.md)（主线 / 文档线 / 经验线、分册 part-01～11 顺序表、Mermaid 图与节点对照）。
- 交付文档模板：[mig_docs/](mig_docs/README.md)（`mig-report.md`、`mig-readme.md`、`compare.md`、`summary.md` 等）。
- 环境准备目标清单（无仓库内一键脚本）：[scripts/environment-setup-objectives.md](scripts/environment-setup-objectives.md)、[scripts/README.md](scripts/README.md)；环境快照占位骨架 [mig_docs/environment.md](mig_docs/environment.md)。
- 错误修复文档模板：[log_docs/](log_docs/README.md)（`log-error.md`）。
- **经验仓**（`log-error` 闭环后同步脱敏摘要）：[skill/experience/](skill/experience/README.md)。
- **文档与流程关联总览**（交付物 ↔ 分册 ↔ `log_docs` ↔ 经验仓）：[mig_docs/README.md](mig_docs/README.md)。

## 文件命名约定

| 范围 | 规则 | 示例 |
|------|------|------|
| 交付与过程 Markdown | **小写 kebab-case** + `.md` | `mig-report.md`、`compare.md`、`log-error.md`、`environment.md` |
| 分册与脚本 | **小写 kebab-case** + `.md` | `part-03-environment.md`、`environment-setup-objectives.md` |
| 经验案例 | `YYYYMMDD-简短标题.md`（slug 小写 kebab） | `20260515-atc-shape-mismatch.md` |
| 经验模板 | `_template.md`（前导 `_` 表示勿直接提交） | `skill/experience/cases/_template.md` |
| 仓库/目录入口 | **大写** `README.md`；技能元数据 **大写** `SKILL.md` | 根目录、`mig_docs/`、`log_docs/`、`scripts/` |
| 工作流总览 | 小写 **`workflow.md`** | 根目录 |
| 目录名 | **小写 snake_case**（与 `mig_docs` 一致） | `mig_docs/`、`log_docs/`、`skill/`、`scripts/` |

详细说明见 [mig_docs/README.md](mig_docs/README.md) 与 [part-09-checklist-deliverables-output.md](skill/part-09-checklist-deliverables-output.md) 中的命名约定段落。

## 执行约定

1. **按序阅读** [技能分册](#技能分册) 中各 `skill/part-*.md`，不得跳过 [part-03-environment.md](skill/part-03-environment.md) 的 **§4.0 门禁** 再建议执行 `atc` 或推理测试。
2. 参数调用（如 `/ascendc-npu-migration ...`）时：`$ARGUMENTS[0]`=模型格式、`$ARGUMENTS[1]`=芯片/型号、`$ARGUMENTS[2]`=FP16/INT8；缺参先问，细节见 [part-01-scope-and-baseline.md](skill/part-01-scope-and-baseline.md)。
3. **先完成性能评估与精度对比（part-06）**，再按 [part-09](skill/part-09-checklist-deliverables-output.md) 做已完成文档的数据同步更新与收口；随后再进入 [part-07](skill/part-07-risk-rollback.md)、[part-08](skill/part-08-commands.md)、[part-10](skill/part-10-examples-troubleshooting.md) 的后置内容。**经验仓**规范见 [part-11](skill/part-11-experience-repository.md)。
4. `log-error` 中单条问题**解决并验证通过后**，按 [part-11](skill/part-11-experience-repository.md) **同步到经验仓**（`skill/experience/cases/`），并更新 [experience/README.md](skill/experience/README.md) 索引。
5. 若用户意图是**“检查当前 NPU 适配情况”**（仅状态核查/可见性核查/门禁判定），走**快速检查路径**：**直接从 [part-03-environment.md](skill/part-03-environment.md)** 开始，输出适配结论与待补齐项；该路径下**不进入 part-07 与 part-08**。

## 技能分册

| 顺序 | 文件 | 内容 |
|:----:|------|------|
| 1 | [skill/part-01-scope-and-baseline.md](skill/part-01-scope-and-baseline.md) | 总述、§1 信息收集、快速开始、§2 成功标准与基线 |
| 2 | [skill/part-02-feasibility.md](skill/part-02-feasibility.md) | §3 可编译性预判（含 **§3.4** 训练短测可行性收口） |
| 3 | [skill/part-03-environment.md](skill/part-03-environment.md) | §4 环境准备与验证（含 **4.0 门禁**；快照 **`mig_docs/environment.md`**；目标 [`scripts/environment-setup-objectives.md`](scripts/environment-setup-objectives.md)） |
| 4 | [skill/part-04-compile-om.md](skill/part-04-compile-om.md) | §5 导出/编译 OM |
| 5 | [skill/part-05-int8.md](skill/part-05-int8.md) | §6 INT8 校准与量化 |
| 6 | [skill/part-06-performance-accuracy.md](skill/part-06-performance-accuracy.md) | §7 性能评估、§8 精度对比 |
| 7 | [skill/part-09-checklist-deliverables-output.md](skill/part-09-checklist-deliverables-output.md) | 进度清单、mig_docs/log_docs 规范、输出格式（含经验仓状态） |
| 8 | [skill/part-07-risk-rollback.md](skill/part-07-risk-rollback.md) | §9 风险与回滚 |
| 9 | [skill/part-08-commands.md](skill/part-08-commands.md) | 命令模板 |
| 10 | [skill/part-10-examples-troubleshooting.md](skill/part-10-examples-troubleshooting.md) | 示例与问题排查 |
| 11 | [skill/part-11-experience-repository.md](skill/part-11-experience-repository.md) | 经验仓：与 `log-error` 闭环同步 |

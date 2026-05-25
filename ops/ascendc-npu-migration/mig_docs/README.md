# mig_docs 说明

本目录为**昇腾迁移交付文档模板**，在端到端工作流中属于 **「文档线」**（与 **「主线」** 编译/评测步骤、**「经验线」** 闭环后沉淀配合）。三条线的定义与 Mermaid 总图见根目录 [workflow.md](../workflow.md)。

| 线 | 含义 | 与本目录 / 相关路径 |
|----|------|---------------------|
| **主线** | 信息 → 基线 → 可行性 → 门禁与环境（[`environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) + **`environment.md`**）→ 编译 OM →（可选 INT8）→ 部署与精度/性能评测 → 交付检查 | 主线产出与结论写入 **`mig_docs/`** 各模板（报告、readme、对比、归档、环境快照） |
| **文档线** | 自迁移开始并行维护交付与过程记录；环境准备**只约定目标**（objectives），快照落盘 **`mig_docs/environment.md`** | **`mig_docs/`**（本目录）+ **`log_docs/`**（如 `log-error.md`）+ 可选复制 [`scripts/`](../scripts/README.md)；**测试完成后**补齐归档（`summary.md`、`mig-report.md` §9.0） |
| **经验线** | `log-error` **单条闭环并验证通过后**脱敏同步 | [skill/experience/](../skill/experience/README.md)，规范见 [part-11](../skill/part-11-experience-repository.md) |

执行迁移时建议：

1. **开始适配时**（文档线起点）：在目标仓库根目录确保 **`log_docs/`** 与 **`mig_docs/`** 已存在（无则按团队习惯创建空目录）。
2. **复制**整个 `mig_docs/`（或至少四份核心文档 + `README.md` + `environment.md`）到目标仓库根目录（或 `docs/mig_docs/`），与代码一并版本管理；**建议同时**将本 skill 的 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md)（及 [`scripts/README.md`](../scripts/README.md)）复制到目标仓库 **`scripts/`**，作为环境门禁的操作目标说明（无可执行脚本）。
3. 按模板填写文档（文件名保持统一，便于检索）：

| 文件 | 用途 |
|------|------|
| [mig-report.md](mig-report.md) | 迁移过程与**变更清单**、环境快照、产物与 ATC 命令 |
| [mig-readme.md](mig-readme.md) | 迁移后 **NPU** **训练（若适用）与推理**（§4～§5，含 **§5.3** 训练迭代与 >500 步无效时的代码/网络排查）；**§2.6** 基线侧 **GPU/CPU** 训练与推理调用接口（推荐在 NPU 短测/性能数据就绪后补齐，**由用户自行测试**）；**数据集与下载**（§3） |
| [compare.md](compare.md) | **精度与性能**对比（基线 vs 昇腾，含测量口径） |
| [summary.md](summary.md) | **测试完成后归档总结**（含**显式快照**：**baseline 为 CPU 或 GPU**、**选用原因**〔与原生一致 / 环境限制〕；迁移操作、环境、可行性、训练/推理效果、结论与计划） |
| [environment.md](environment.md)（本仓库为占位骨架；复制到目标工程后按 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) 补全） | **本机环境快照** + **README/requirements 适配判定**；落盘 **`mig_docs/environment.md`**；勿提交敏感信息。过程性错误日志等放在 **`log_docs/`**（如 `log_docs/log-error.md`） |

4. **训练/推理测试完成后执行归档总结**（文档线收口）：建议新增 `mig_docs/summary.md`（或在 `mig-report.md` 末尾追加“归档总结”章节），至少覆盖：
   - **当前进程与适配状态（显式快照）**：成功时**明确 baseline 测试为 CPU 还是 GPU**，并说明**选用原因**（与原生推理栈一致，或因机器/环境限制如无可 GPU 而回退等）；测试环境；在何数据集上完成性能/精度结论；失败时勾选算子缺失、NPU 依赖缺失、编译/加载失败等并写阻塞说明（与 `summary.md` 独立章节、`mig-report.md` §9.0 对齐）
   - 迁移操作：关键步骤、关键命令、变更文件与产物路径
   - 迁移环境：硬件、驱动、CANN、`atc`、是否沙箱内外检测及最终采信
   - 可行性测试：门禁判定、可编译性预判结论、关键风险与规避
   - 网络训练与推理效果：smoke、Golden、全量精度/性能结论与是否达标
   - 未解决问题与下一步计划：回滚点、优化计划、责任人与时间

5. **收口阶段执行结构清理**（文档线收尾）：在归档完成后，检查并清理冗余内容，仅保留有效交付物：
   - 删除重复或过期文档（保留最新、可复现版本）
   - 删除缓存与临时文件（如 `__pycache__/`、`*.pyc`、`*.tmp`、`*.log`）
   - 确认目录入口一致（`README.md`、`mig-report.md`、`mig-readme.md`、`compare.md`、`summary.md`、`environment.md`）

> **文件名约定**：`mig_docs/`、`log_docs/` 内 Markdown 一律 **小写 kebab-case** + `.md`（见上表）；目录名小写 snake_case；目录入口 `README.md` 保持大写。过程日志 `log_docs/log-error.md`；工作流 `workflow.md`；技能入口 `SKILL.md`。经验案例命名见 [part-11](../skill/part-11-experience-repository.md)。完整规则见根目录 [SKILL.md](../SKILL.md#文件命名约定)。

> 文件名说明：迁移报告为 **`mig-report.md`**（report，非 reprot）。

**环境与依赖门禁顺序**（与 [skill/part-03-environment.md](../skill/part-03-environment.md) 中 §4.0 一致，亦见根目录 [SKILL.md](../SKILL.md) 索引）：先确保 **`log_docs/`**、**`mig_docs/`** 存在 → 检测生成 **`mig_docs/environment.md`** → 再读工程 README / requirements 做适配性判定 → 仅当判定为 **AUTO** 时按 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) 补全 venv 与 pip 等目标；若为 **MANUAL_STOP**（需更换 CANN/驱动/离线安装包等），只列手动需求清单并停止自动化编译步骤。

## 与本仓库其他部分的关联

| 主题 | 位置 |
|------|------|
| 技能总入口与分册索引 | [SKILL.md](../SKILL.md) |
| 端到端工作流（**主线 / 文档线 / 经验线**、分册顺序表、Mermaid、节点对照） | [workflow.md](../workflow.md) |
| 环境门禁与目标清单 | [part-03](../skill/part-03-environment.md)、[`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md)、[`scripts/README.md`](../scripts/README.md)、[environment.md](environment.md) |
| 命令模板 | [part-08](../skill/part-08-commands.md) |
| 过程性错误 | [log_docs/README.md](../log_docs/README.md)、`log-error.md` |
| 已闭环问题经验（skill 内） | [experience/README.md](../skill/experience/README.md)、[part-11](../skill/part-11-experience-repository.md) |
| 数据集与数据路径（与 `mig-readme` §3.1/§3.2 对齐） | `mig-readme.md` §3、[part-08](../skill/part-08-commands.md) |
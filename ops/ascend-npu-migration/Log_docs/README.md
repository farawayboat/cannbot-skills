# Log_docs 说明

本目录属于端到端工作流中的 **「文档线」**：与 **`mig_docs/`** 并行维护过程性记录；**「经验线」**在 `log-error` **单条闭环并验证通过后**启动，将脱敏摘要同步到 [skill/experience/](../skill/experience/README.md)。三条线定义与总图见根目录 [workflow.md](../workflow.md)。

| 线 | 含义 | 与本目录 |
|----|------|----------|
| **主线** | 编译、评测、交付检查等技术步骤 | 失败时在本目录落笔，便于与主线排查同步 |
| **文档线** | 自迁移开始并行维护交付与过程记录 | **`Log_docs/`**（本目录）负责**过程性**错误与修复；**`mig_docs/`** 负责交付模板与结论 |
| **经验线** | 闭环后脱敏沉淀 | 见下文第 5 条与 [part-11](../skill/part-11-experience-repository.md) |

与 **`mig_docs/`** 分工：

- **`mig_docs/`**：迁移交付文档（报告、复现、对比、环境快照、归档总结）
- **`Log_docs/`**：过程性错误日志与修复记录（可持续追加）

## 推荐文件

| 文件 | 用途 |
|------|------|
| `log-error.md` | 错误记录主文档（时间线、复现、根因、修复、验证） |

## 使用建议

1. **文档线**：每次关键失败（如 `atc` 编译失败、模型加载失败、精度异常）都在 `log-error.md` 新增或追加一条记录。
2. 先写“可复现的原始现象”，再写“已尝试操作”，避免只写结论。
3. 修复后补充“最终有效方案”与“验证结果”，便于后续复用。
4. 涉及内网地址、密钥、客户数据时必须脱敏。
5. **经验线**：单条问题**闭环解决并验证通过后**，将脱敏摘要同步到本 skill 的 **经验仓** [`skill/experience/`](../skill/experience/README.md)（详见 [part-11](../skill/part-11-experience-repository.md)）。

## 与本仓库其他部分的关联

| 主题 | 位置 |
|------|------|
| 端到端工作流（**主线 / 文档线 / 经验线**） | [workflow.md](../workflow.md) |
| 交付文档模板（文档线） | [mig_docs/README.md](../mig_docs/README.md) |
| 环境快照与门禁目标（与 `log-error` 中环境类条目互链） | [part-03-environment.md](../skill/part-03-environment.md)、[`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md)、[`mig_docs/environment.md`](../mig_docs/environment.md) |
| 技能总入口 | [SKILL.md](../SKILL.md) |
| 经验仓与同步规范 | [experience/README.md](../skill/experience/README.md)、[part-11](../skill/part-11-experience-repository.md) |

## 快速入口

- 错误修复模板：[`log-error.md`](log-error.md)

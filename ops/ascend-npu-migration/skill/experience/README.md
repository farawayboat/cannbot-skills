# 经验仓（Experience）

> **用途**：存放经 `Log_docs/Log_error.md` 整理并已**闭环解决**的问题的**脱敏可复用摘要**，便于后续迁移与排障快速检索。  
> **与 Log_error 分工**：`Log_error` 保留项目内**完整过程与原始日志**；经验仓存**跨项目可借鉴的结论**，不写密钥、内网地址与未脱敏数据。

## 何时写入

在单条 `Log_error.md` 记录中，已同时具备：

- **根因分析**（§5）与 **最终修复方案**（§6）
- **验证结果**（§7）为通过或已明确可接受边界

之后由 agent 或维护者将摘要**同步**到本目录 `cases/` 下一条新文件，并在该条 `Log_error` 的「后续行动」中勾选「已同步经验仓」。

## 存放位置与命名

- 路径：`skill/experience/cases/`
- 文件名：`YYYYMMDD-简短标题.md`（标题用英文或拼音 slug，避免特殊字符）
- 同一问题多次迭代：可保留最新文件，旧文件在文首注明 `superseded_by: YYYYMMDD-other.md`

## 索引（维护时追加一行）

| 日期 | 文件 | 标签 | 一句话摘要 |
|------|------|------|------------|
| （在此追加已闭环案例；勿将模板文件当作正式经验提交） | | | |

新建案例后，在本表追加一行，便于浏览。新建文件请复制 [cases/_TEMPLATE.md](cases/_TEMPLATE.md)。

## 相关文档

- 技能总入口：[SKILL.md](../../SKILL.md)（分册表含本经验仓流程）
- 工作流总览：[WorkFlow.md](../../WorkFlow.md)
- 项目侧错误记录：[Log_docs/Log_error.md](../../Log_docs/Log_error.md)、[Log_docs/README.md](../../Log_docs/README.md)
- 使用规范：[part-11-experience-repository.md](../part-11-experience-repository.md)
- 交付物模板：[mig_docs/README.md](../../mig_docs/README.md)
- 环境快照与门禁目标（`ENV` 类案例常互链）：[`mig_docs/environment.md`](../../mig_docs/environment.md)、[part-03-environment.md](../part-03-environment.md)、[`scripts/environment-setup-objectives.md`](../../scripts/environment-setup-objectives.md)

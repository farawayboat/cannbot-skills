# 分册 11：经验仓（与 log-error 同步）

> 对应资源目录：[experience/](experience/README.md)。**在 `log-error` 中单条问题已解决并验证通过后**，将可复用信息同步到经验仓。

## 1. 同步触发条件

须同时满足：

1. `log_docs/log-error.md` 中该条已有 **§5 根因**、**§6 最终修复方案**、**§7 验证结果**（通过或已写明可接受边界）。
2. 内容已做**脱敏**（无账号密码、无完整内网 URL、无客户未脱敏数据）。

不满足时：只在 `log-error` 内继续迭代，**不**写入经验仓。

## 2. 同步动作（agent 执行约定）

1. 在 **`skill/experience/cases/`** 下新建 `YYYYMMDD-简短标题.md`（slug 使用**小写 kebab-case**；标题与 `log-error` 条目标题对应即可）。
2. 按 [experience/cases/_template.md](experience/cases/_template.md) 填写：**元信息、问题摘要、根因、修复与验证、关键词**；**禁止**大段粘贴原始日志。
3. 在 **「溯源」** 字段写明对应 `log-error` 的**标题行日期**及**仓库/项目名**（若为多项目 skill，写项目标识即可）。
4. 更新 [experience/README.md](experience/README.md) 底部 **索引表**，追加一行指向新文件。
5. 回到 `log-error.md` 该条 **§8 后续行动**，勾选 **「已同步 skill 经验仓」**（见 `log-error` 模板清单）。

## 3. 与项目仓库的关系

- **目标业务仓库**：`log_docs/log-error.md` 随项目版本管理；经验仓条目在 **本 skill 仓库** 中累积，供所有使用该 skill 的迁移复用。
- 若团队希望「项目私有经验库」，可在业务仓库自建 `docs/experience/`，结构可类比本目录；本 skill 经验仓仍为公共沉淀入口。

## 4. 质量要求

- **一条一案**：避免把多个无关问题混在一个 `cases/` 文件里。
- **可检索**：文内包含错误关键词、算子名、`atc` 参数名等，便于 `rg` 或 IDE 搜索。
- **可复现**：修复动作写清命令或配置键名；环境相关写 CANN/驱动粒度即可。

## 5. 相关链接

- [SKILL.md](../SKILL.md)（执行约定第 4 条、技能分册表第 11 项）
- [workflow.md](../workflow.md)（`ERR` / `ERR2` 节点与经验沉淀）
- [experience/README.md](experience/README.md)
- [log_docs/README.md](../log_docs/README.md)、[log_docs/log-error.md](../log_docs/log-error.md)
- 排障分册：[part-10-examples-troubleshooting.md](part-10-examples-troubleshooting.md)
- 交付与输出：[part-09-checklist-deliverables-output.md](part-09-checklist-deliverables-output.md)

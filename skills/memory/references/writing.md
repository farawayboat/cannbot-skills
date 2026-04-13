# Writing Guidance

## Core 条目

- 先写清楚这条知识为什么值得独立存在
- `source` 写到足够可审计
- 避免把 core 条目写成大而全教程

## Experience 条目

- 先描述症状或模式，再写原因
- `evidence` 保持具体，优先日志、输出路径、命令结果
- 正文里补充 `[[core/...]]` 和相关经验链接，形成可跳转链路

## 维护建议

- 命中旧条目时优先编辑，而不是重复新建
- 已过期的经验使用 `status` / `superseded_by` 表达
- 写完就跑 lint，再重建 `CATALOG.md`

# Frontmatter Rules

所有条目都必须使用 YAML frontmatter，字段名统一使用英文。

## Common

- `id`: 必填，必须等于相对 `memory/` 的路径去掉 `.md`
- `layer`: 必填，`core` 或 `experience`
- `type`: 必填，且必须属于该 layer 的合法集合
- `title`: 必填，人类可读标题
- `created`: 必填，脚本自动生成
- `updated`: 必填，脚本自动生成
- `verified`: 必填，布尔值
- `status`: 必填，`draft` / `active` / `deprecated` / `superseded`
- `superseded_by`: 仅在 `status: superseded` 时必填

## Core

- 允许类型：`api` / `hardware` / `concept` / `convention`
- `source`: 必填
- agent 新建的候选 L1 必须带 `provenance`

## Experience

- 允许类型：`pitfall` / `pattern` / `recipe` / `decision`
- `refs`: 必填，且至少 1 条指向 `core/`
- `provenance`: 必填
- `confidence`: 必填，`low` / `medium` / `high`
- `evidence`: 必填，记录日志、路径、命令或 issue

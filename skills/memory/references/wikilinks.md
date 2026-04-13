# Wikilinks

统一使用相对 `memory/` 的完整 id。

## 合法写法

- `[[core/api/datacopy]]`
- `[[core/concepts/ub-alignment]]`
- `[[experience/pitfalls/2026-04-11-datacopy-misalign]]`
- `[[core/api/datacopy|DataCopy API]]`

## 约束

- 不使用短名，如 `[[datacopy]]`
- path segment 使用 kebab-case
- `refs` 和 `superseded_by` 里的 target 必须能解析到实际文件
- `CATALOG.md` 只是机械目录，不替代条目间的真实 wikilink

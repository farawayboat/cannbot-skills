# Source Key 规范（本 skill 部分）

完整规范见：[`evolution-strategies/references/SOURCE_KEY.md`](../../evolution-strategies/references/SOURCE_KEY.md)

## 本 skill 的 kind 集合

source_key 格式：`evolution-knowledge#{kind}/{path}`

| kind | 路径 | 示例 source_key |
|---|---|---|
| `dav2201` | `references/dav2201/{category}/{name}.md` | `evolution-knowledge#dav2201/proven_solutions/INDEX` |
| `dav3510` | `references/dav3510/{category}/{name}.md` | `evolution-knowledge#dav3510/translation_rules/membase_to_regbase` |

DAV_2201 子类别（category）：
- `proven_solutions/`

DAV_3510 子类别：
- `hardware/`、`regbase_api/`、`vf_programming/`、`optimization_patterns/`、`translation_rules/`

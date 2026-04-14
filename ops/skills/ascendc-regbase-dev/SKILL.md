---
name: ascendc-regbase-dev
description: Ascend C regbase 开发知识与融合资产，服务于 ascend950/regbase 场景下的设计、实现、审查与参考算子融合。触发：用户提及 “ascend950”“regbase”“参考算子融合”“regbase 设计”“regbase 开发”“regbase 审查” 时使用；若 reference-ops 中没有已验证参考算子，立即回退到 normal direct-invoke workflow。
---

# Ascend C Regbase Development

用于在现有 team workflow 已判定进入 regbase 分支后，提供统一的知识、参考算子草架、审查规则和模板资产。当前 reference-ops 仅是 scaffold；如果没有明确列出的已验证参考算子，就不要把它当作可复用结论，直接回退到 normal direct-invoke workflow。

## 使用顺序

1. 先读 `references/knowledge/`
2. 如任务是参考算子驱动融合，再读 `references/reference-ops/`
3. 审查时读 `references/review/`
4. 需要整理融合设计时，使用 `templates/regbase-fusion-design-template.md`
5. 如果 `references/reference-ops/` 没有已验证匹配项，立即回退到 normal direct-invoke workflow

## 资产范围

- `references/knowledge/`：regbase API 与实现模式
- `references/reference-ops/`：参考算子索引草架与融合选型规则；无已验证匹配时直接回退
- `references/review/`：regbase 审查清单
- `templates/`：融合设计模板

---
name: ascendc-regbase-dev
description: Ascend C regbase 开发知识与融合资产，服务于 ascend950/regbase 场景下的设计、实现与参考算子候选检索。触发：用户提及 “ascend950”“regbase”“参考算子融合”“regbase 设计”“regbase 开发”“regbase 审查” 时使用；若 open source operator table 中没有有价值的候选项，则继续留在 regbase 分支并按 greenfield/manual regbase 设计推进，不宣称存在可复用参考。
---

# Ascend C Regbase Development

用于在现有 team workflow 已判定进入 regbase 分支后，提供统一的知识、开源仓候选算子信息表和模板资产。当前 `reference-ops` 只保留轻量候选表；名称命中或类型接近只代表可检索线索，不代表可以直接复用。

## 使用顺序

1. 先读 `references/index.md`
2. 进入知识细节时读 `references/knowledge/index.md`
3. 需要判断开源仓是否存在候选参考时，读 `references/reference-ops/open_source_operator_table.md`
4. 需要整理融合设计时，先读 `references/templates/index.md`
5. 如果 `references/reference-ops/open_source_operator_table.md` 没有有价值的候选项，保持在 regbase 分支，按 `references/knowledge/index.md` 做 manual/greenfield regbase 设计，不宣称存在可复用参考

## 资产范围

- `references/knowledge/`：regbase API 与实现模式
- `references/reference-ops/`：开源仓候选算子信息表；仅做候选检索，不作直接复用结论
- `references/templates/`：融合设计模板

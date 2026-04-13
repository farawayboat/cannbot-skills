# Memory Import

本文只说明导入范围、映射规则和失败处理。导入目标是迁移旧知识，不是验证旧知识真伪。

## 导入范围

- `api/` → `memory/core/api/`
- `api_reference/` → `memory/core/api/`
- `hardware/` → `memory/core/hardware/`
- `conventions/` → `memory/core/conventions/`
- `pitfalls/` → `memory/experience/pitfalls/`

本轮只自动导入上述类别。

以下类别只扫描并写入分类报告，不进入正式 `memory/`：

- `knowledge_cards/`
- `operator_cards/`
- `process/`
- `guides/`

## 分类映射

### L1 / Core

- `api` 和 `api_reference` 统一归入 `core/api`
- `hardware` 归入 `core/hardware`
- `conventions` 归入 `core/conventions`

### L2 / Experience

- `pitfalls` 归入 `experience/pitfalls`
- 每条 L2 都必须能挂到至少 1 条 `core/` ref

## Unresolved 规则

- 不能挂锚的 `pitfalls` 不写入正式库
- 这类条目只进入 `unresolved_refs.json`
- `classification_report.md` 只做待人工补锚标记，不把 unresolved 伪装成已导入成功
- 不生成空 `refs`
- 不使用 `refs: TODO`

## 迁移与验证

导入和验证是两件事：

- **迁移**：把旧 note 按新 schema 落到新的 `memory/`
- **验证**：检查新 `memory/` 是否满足 lint、catalog 和结构约束

因此导入阶段只做结构转换和最小必要映射，不把“已迁移”当成“已验证”。

### 结果约束

- 所有导入的 L1 保持 `verified: false`、`status: draft`
- 所有导入的 L2 保持 `verified: false`、`status: active`
- `apply` 完成后再运行 `memory_lint.py` 和 `memory_rebuild_catalog.py`

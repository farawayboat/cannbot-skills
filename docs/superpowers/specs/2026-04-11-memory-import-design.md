# Memory Import — Design Spec

**Date**: 2026-04-11
**Status**: Draft
**Related**:
- `docs/superpowers/specs/2026-04-11-three-layer-memory-skill-design.md` — memory skill 的基础三层模型
- `skills/memory/` — 当前已完成的 Phase 1 基础能力

---

## 1. 背景

当前 `skills/memory/` 已具备：

- 初始化 `memory/`
- 新建 L1 / L2 条目
- lint 校验
- 重建 `CATALOG.md`

但旧知识仍在 `docs/knowledge/notes/` 中，尚未迁移到新的三层 memory 结构。旧知识约 500+ 条，按目录可分为：

- `api/`
- `api_reference/`
- `hardware/`
- `conventions/`
- `pitfalls/`
- `knowledge_cards/`
- `operator_cards/`
- `process/`
- `guides/`

这些旧 note 的质量不一致，**不能把迁移等同于“验证通过”**。本次设计的目标是把可自动归类的部分先迁进新的 memory 结构，并显式保留“不确定、未验证、无法挂锚”的状态，而不是在导入时做事实背书。

---

## 2. 目标与非目标

### 2.1 目标

1. 支持从旧 `docs/knowledge/notes/` 扫描并导入到一个**全新的** `memory/`
2. 导入遵循当前三层模型，只向 L1 / L2 写数据
3. 先导入结构最清晰的类别，避免一次性全量误分类
4. 所有导入条目保留 legacy 来源与 provenance
5. 导入流程可审计：先产出 manifest，再 apply
6. 导入完成后仍能通过 `memory_lint.py` 并重建 `CATALOG.md`

### 2.2 非目标

- 不做与现有 `memory/` 的合并、去重或增量同步
- 不在导入阶段自动验证事实真伪
- 不在本轮自动导入 `knowledge_cards` / `operator_cards` / `process` / `guides`
- 不实现向量检索、数据库或其他新型索引
- 不重写旧正文内容，只做必要的 frontmatter 和结构迁移

---

## 3. 分层与导入范围

## 3.1 记忆层次

- **Layer 1 / Core Knowledge**：稳定事实
- **Layer 2 / Experience Memory**：动态经验
- **Layer 3 / Interface**：脚本与约定，不存导入数据

本轮导入只写入 Layer 1 和 Layer 2。

## 3.2 分批策略

采用 **方案 1：manifest + phased import**。

### 第 1 批：先导入 L1

以下旧类别自动导入：

- `api/` → `memory/core/api/`
- `api_reference/` → `memory/core/api/`
- `hardware/` → `memory/core/hardware/`
- `conventions/` → `memory/core/conventions/`

### 第 2 批：再导入 L2

以下旧类别自动导入：

- `pitfalls/` → `memory/experience/pitfalls/`

要求：

- 每条导入的 pitfall 必须能挂到至少 1 个 L1
- 无法挂锚的 pitfall 不进入正式 memory，进入 unresolved 报告

### 本轮不自动导入

以下类别只做扫描与分类报告，不落正式 memory：

- `knowledge_cards/`
- `operator_cards/`
- `process/`
- `guides/`

原因：

- 这些类别同时混有 `concept` / `pattern` / `recipe` / `convention` 属性
- 若无额外规则与抽样复核，一次性自动落库的误判风险过高

---

## 4. 配置与路径

## 4.1 skill 自带配置

`skills/memory/config.yaml` 只保留 memory 自身的长期配置：

```yaml
paths:
  memory_root: "memory"
```

说明：

- `memory_root` 按 project root 的相对路径解释
- 不再把目标目录写死在脚本里
- 本配置只服务于 memory skill 本体，不承载导入任务的临时参数

## 4.2 导入参数走 CLI

导入相关参数不放在 skill 配置里，统一走命令行：

- `--project-root`
- `--legacy-notes-root`
- `--import-output-root`
- `--include-categories`

示例：

```bash
python skills/memory/scripts/memory_import.py scan \
  --project-root /path/to/project \
  --legacy-notes-root docs/knowledge/notes \
  --import-output-root output/memory-import \
  --include-categories api,api_reference,hardware,conventions,pitfalls
```

---

## 5. 导入脚本设计

新增脚本：

```text
skills/memory/scripts/memory_import.py
```

采用两阶段执行：

## 5.1 `scan`

职责：

1. 扫描旧 `notes/` 目录
2. 对每个 note 计算候选 layer / type / target path
3. 提取候选 `source`、`refs`、`evidence`、`provenance`
4. 生成导入产物，不修改 `memory/`

输出到 `--import-output-root`：

- `import_manifest.json`
- `unresolved_refs.json`
- `classification_report.md`

## 5.2 `apply`

职责：

1. 读取 manifest
2. 创建一个**全新的**目标 `memory/`
3. 调用现有 `memory_init.py` 初始化目录
4. 写入成功导入的 L1 / L2 条目
5. 执行 `memory_lint.py`
6. 执行 `memory_rebuild_catalog.py`
7. 生成导入结果摘要

安全约束：

- 若目标 `memory_root` 已存在且非空，默认报错退出
- 不覆盖已有 memory
- 本轮不做 merge / patch / dedupe

---

## 6. 字段映射规则

## 6.1 通用规则

- 新 `id` 完全按新路径生成，不沿用旧 `note_id`
- 旧 `note_id` 记录在 `provenance.legacy_note_id`
- 旧文件路径记录在 `provenance.legacy_path`
- 旧平台记录在 `provenance.legacy_platform`
- 导入时间记录在 `provenance.imported_at`
- 旧 `verified` 状态只保留为 provenance，不继承为新条目的 `verified`

### 可信度策略

导入不等于验证。

因此：

- 所有导入的 L1：`verified: false`，`status: draft`
- 所有导入的 L2：`verified: false`，`status: active`

这样可以保留知识，同时清晰表达“已迁移，但尚未人工核验”。

## 6.2 `api/` 与 `api_reference/`

映射到：

- `layer: core`
- `type: api`
- 目标目录：`memory/core/api/`

字段规则：

- `title`：优先 H1；没有则退回文件名
- `tags`：继承旧 `tags`，并补平台标签
- `source` 提取优先级：
  1. 旧 frontmatter `sdk_source`
  2. 正文中“SDK 来源”字段
  3. 正文中“来源”字段
  4. `legacy:<relative_path>` 兜底

说明：

- 兜底 `legacy:` 不是权威来源背书，只是为了让导入条目满足 `source` 必填约束
- 因为导入后统一 `verified: false`、`status: draft`，不会把它误当成已验证核心知识

## 6.3 `hardware/`

映射到：

- `layer: core`
- `type: hardware`
- 目标目录：`memory/core/hardware/`

字段规则：

- `title`：优先 H1；没有则退回文件名
- `source`：优先正文来源字段；无则使用 `legacy:<relative_path>` 兜底

## 6.4 `conventions/`

映射到：

- `layer: core`
- `type: convention`
- 目标目录：`memory/core/conventions/`

字段规则：

- `source` 可使用正文来源；若无明确出处，则使用 `legacy:<relative_path>`
- 该类条目本身就是项目内部约定，因此 legacy doc path 可作为最小来源记录

## 6.5 `pitfalls/`

映射到：

- `layer: experience`
- `type: pitfall`
- 目标目录：`memory/experience/pitfalls/`

字段规则：

- `title`：优先 H1；没有则退回文件名
- `evidence` 至少包含旧文件路径
- 若正文中有“case / 报错 / 来源 / 修复”段落，保留在正文，不强制拆字段
- `provenance.by` 固定为 `imported`

---

## 7. `refs` 生成规则

L2 必须挂锚到 L1。

对 `pitfalls/`，按以下顺序生成 `refs`：

1. 优先读取旧 frontmatter `related_apis`
2. 用 `related_apis` 去匹配本轮已导入的 `core/api/*`
3. 若 `related_apis` 为空，再从标题 / H1 / 正文中提到的 API 名做保守匹配
4. 如果匹配到多个 API，可挂多个 `refs`

### unresolved 规则

若某条 pitfall 最终不能得到至少 1 条 `core/` ref：

- 不写入正式 memory
- 记录到 `unresolved_refs.json`
- 在 `classification_report.md` 中标记为“待人工补锚”

禁止：

- 生成空 `refs`
- 用 `refs: TODO`
- 将无锚点的 L2 混进正式库

---

## 8. 正文与格式迁移

## 8.1 frontmatter

- 丢弃旧 frontmatter
- 重建为新的 memory frontmatter
- 不保留旧 schema 字段在顶层

## 8.2 正文

原则：

- 尽量保留原 markdown 正文
- 不做大规模自动改写
- 不自动润色或重写语义

允许的轻量补充：

- 在正文前添加 `## Legacy Context`
- 记录旧路径、旧 note_id、旧平台

这样用户能追溯来源，也便于后续人工清洗。

---

## 9. 输出产物

`--import-output-root` 下至少生成：

## 9.1 `import_manifest.json`

包含每个旧 note 的：

- legacy 路径
- 是否纳入本轮导入
- 目标 layer / type / path
- 生成的 `id`
- 计算出的 `source` / `refs`
- 跳过原因（若跳过）

## 9.2 `unresolved_refs.json`

包含：

- 所有无法挂 L1 的 pitfall
- 它们原始 `related_apis`
- 尝试匹配失败的原因

## 9.3 `classification_report.md`

包含：

- 各类别扫描数量
- 本轮成功导入数量
- unresolved pitfall 数量
- `knowledge_cards / operator_cards / process / guides` 的延后原因

---

## 10. 错误处理

## 10.1 `scan` 阶段

- 单个旧 note 解析失败不终止全局扫描
- 错误记录进 manifest 和报告
- 最终输出汇总统计

## 10.2 `apply` 阶段

- 若 manifest 不存在或非法，立即失败
- 若目标 `memory_root` 已存在且非空，立即失败
- 若写入后 lint 出现 error，整个导入视为失败
- 若有 unresolved pitfall，不算失败，只进入报告

---

## 11. 验收标准

1. `scan` 能对指定类别生成：
   - `import_manifest.json`
   - `unresolved_refs.json`
   - `classification_report.md`
2. `apply` 能在一个全新的目标目录中成功生成 `memory/`
3. 首批可自动导入：
   - `api`
   - `api_reference`
   - `hardware`
   - `conventions`
   - `pitfalls`
4. 所有成功导入的 L2 都至少有 1 条 `core/` ref
5. 无法挂锚的 pitfall 只出现在 `unresolved_refs.json`，不进入正式库
6. 导入完成后：
   - `memory_lint.py` 返回 0 error
   - `CATALOG.md` 成功生成
7. `knowledge_cards / operator_cards / process / guides` 不被静默丢弃，而是在 `classification_report.md` 中可见

---

## 12. 下一步

1. 以本 spec 为准进入 implementation plan
2. 先实现 `memory_import.py scan`
3. 再实现 `apply`
4. 用一个精简 fixture 做单元 / 集成测试
5. 最后在真实 `docs/knowledge/notes/` 上跑一次导入演练并检查产物

---

*End of spec.*

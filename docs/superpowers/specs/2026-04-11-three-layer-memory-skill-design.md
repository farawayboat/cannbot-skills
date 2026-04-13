# Three-Layer Memory Skill — Design Spec

**Date**: 2026-04-11
**Status**: Draft, revised after review
**Related**:
- `docs/superpowers/mem0-memory-system-analysis.md` — mem0 与 LLM Wiki 两条路线分析
- `docs/superpowers/specs/2026-04-08-memory-system-design.md` — ascendc 专属的旧版 memory 方案（不同范围）

---

## 1. 背景

### 1.1 现状

`docs/knowledge/` 下已经有一套 500+ 条笔记 + `knowledge_index.json` + `search_knowledge.py` 的知识系统，服务于 ascendc-fusion-ops 团队。存在的问题：

- **领域绑死**：目录、脚本、frontmatter 都是为 ascendc 设计，难以复用到其他项目
- **核心 / 经验混放**：`api/`、`hardware/`、`pitfalls/`、`operator_cards/` 全在 `notes/` 下，没有结构上的稳定层 / 动态层区分
- **查询逻辑重**：BM25 + LLM rerank + embedding 索引的组合，调试、复用成本高
- **agent 不是主要写入方**：当前写入靠 `reflux.py` 从 session 事后抽取，agent 没法在遇到 pitfall 的瞬间立即记下来
- **写入偏追加**：更像 append-only 知识仓，而不是可持续维护的 wiki

### 1.2 参考思路

`docs/superpowers/mem0-memory-system-analysis.md` 对比了 Mem0 和 Karpathy 的 LLM Wiki 两类系统：

- **Mem0 风格**：向量数据库 + LLM 冲突裁决，适合聊天事实记忆和高频增量写入
- **LLM Wiki 风格**：纯 markdown 文件 + 双向链接，LLM 用 `Read` / `Grep` 直接查，并把知识库当成可编辑 wiki

本 skill 选择后者：**把 memory 当成一份可被人和 LLM 共同维护的 Obsidian-style wiki vault**，不再造一个查询引擎，也不引入向量库或写入时 LLM 仲裁。

---

## 2. 设计目标与非目标

### 2.1 目标

1. **通用**：skill 自身不绑定任何领域，AI、系统、业务项目都能用
2. **分层清晰**：稳定核心知识和动态经验严格分离
3. **Agent 原生**：agent 用 `Read` / `Grep` / `Glob` 就能查询和维护
4. **编辑优先**：写入不是无脑追加；先查现有条目，再决定编辑或新建
5. **Obsidian 可读**：人可以直接打开 `memory/` 目录，用 markdown 编辑器或 Obsidian 浏览
6. **Git 友好**：所有数据都是 markdown，diff / 审计 / 回滚都原生
7. **约定胜于实现**：脚本只做机械活（初始化、模板渲染、lint、目录重建），不做业务逻辑

### 2.2 非目标

- 不提供查询 DSL 或 `memory_search.py`
- 不提供数据库、向量索引、embedding 服务
- 不在 Phase 1 中引入写入时 LLM 仲裁、自动去重、自动 DELETE
- 不在 Phase 1 中支持多项目共享、云端同步或 Web UI
- 不迁移现有 `docs/knowledge/`

---

## 3. 三层架构

### 3.1 Layer 1 · Core Knowledge（稳定层）

**内容**：API 定义、硬件规格、概念解释、项目约定等**稳定、有权威出处**的事实。

**特点**：
- 每条必须标注 `source`
- 以“可被引用的知识单元”为目标，而不是完整教程
- 允许人类创建，也允许 agent 创建候选条目
- agent 创建的 L1 默认是 `verified: false` 的候选知识，不是自动生效的“真理”

**示例类型**：`api` / `hardware` / `concept` / `convention`

### 3.2 Layer 2 · Experience Memory（经验层）

**内容**：踩过的坑、调试经验、发现的模式、具体决策等**动态积累**的经验。

**特点**：
- 由 agent 或人类在工作中积累
- **必须通过 `refs:` 字段引用至少 1 条 L1 条目**
- 每条必须记录 `provenance` 和 `evidence`
- 可以被编辑、合并、标记过期；历史靠 git 追溯

**示例类型**：`pitfall` / `pattern` / `recipe` / `decision`

### 3.3 Layer 3 · Interface（接口层）

**内容**：一组轻量脚本 + 格式约定，不存储任何数据。

**提供**：
- 初始化 `memory/` 结构
- 结构化创建新条目
- 交叉校验（frontmatter、wikilink、refs、状态）
- 重建 `CATALOG.md` 作为全库目录

**不提供**：
- 查询 / 检索 API
- 数据库 / 索引服务
- 写入时 LLM 仲裁

---

## 4. 物理布局

### 4.1 Skill 本体

```text
skills/memory/
├── SKILL.md
├── references/
│   ├── frontmatter.md
│   ├── wikilinks.md
│   ├── layering.md
│   └── writing.md
├── templates/
│   ├── core/
│   │   ├── api.md
│   │   ├── hardware.md
│   │   ├── concept.md
│   │   └── convention.md
│   └── experience/
│       ├── pitfall.md
│       ├── pattern.md
│       ├── recipe.md
│       └── decision.md
└── scripts/
    ├── memory_init.py
    ├── memory_new.py
    ├── memory_lint.py
    └── memory_rebuild_catalog.py
```

说明：
- `SKILL.md` 只保留核心 workflow 和脚本入口
- 详细字段说明、写作规范、分层判断放到 `references/`
- 不额外创建 `README.md`

### 4.2 Consumer 项目的 memory/

```text
<project>/memory/
├── CATALOG.md
├── core/
│   ├── api/
│   ├── hardware/
│   ├── concepts/
│   └── conventions/
└── experience/
    ├── pitfalls/
    ├── patterns/
    ├── recipes/
    └── decisions/
```

### 4.3 路径约束

- 默认路径固定为 `<project>/memory/`
- `memory/core/` 和 `memory/experience/` 是保留目录名
- **Phase 1 固定二级 taxonomy**，不支持 consumer 项目自定义增减目录
- 文件名使用 kebab-case
- L2 文件默认带日期前缀，如 `2026-04-11-datacopy-misalign.md`

---

## 5. Frontmatter 规范

### 5.1 通用字段

以下字段适用于所有条目：

| 字段 | 要求 | 说明 |
|---|---|---|
| `id` | 必填 | 相对于 `memory/` 的路径（去掉 `.md`），且必须与文件路径一致 |
| `layer` | 必填 | `core` 或 `experience` |
| `type` | 必填 | 条目类型 |
| `title` | 必填 | 人类可读标题 |
| `tags` | 选填 | 简短标签列表 |
| `created` | 必填 | 自动生成 |
| `updated` | 必填 | 自动生成，编辑时更新 |
| `verified` | 必填 | 是否人工审核通过 |
| `status` | 必填 | `draft` / `active` / `deprecated` / `superseded` |
| `superseded_by` | 条件必填 | 当 `status: superseded` 时必须存在，且是有效 wikilink |

语言约定：
- **frontmatter 字段名统一用英文**
- `title`、`source`、正文内容允许中文、英文或中英混合

### 5.2 L1 条目（core）

额外字段：

| 字段 | 要求 | 说明 |
|---|---|---|
| `source` | 必填 | 权威出处；可为文档章节、头文件路径、标准名、URL |
| `provenance` | 条件必填 | 当条目由 agent 创建时必须存在 |

示例：

```yaml
---
id: core/api/datacopy
layer: core
type: api
title: DataCopy API 规范
tags: [ascendc, dma, memory]
source: "$ASCEND_HOME_PATH/include/ascendc/xxx.h"
created: 2026-04-11
updated: 2026-04-11
verified: true
status: active
---
```

agent 创建的 L1 候选示例：

```yaml
---
id: core/concepts/ub-alignment
layer: core
type: concept
title: UB alignment requirement
tags: [alignment, ub]
source: "CANN SDK v7.0 Reference §4.3"
created: 2026-04-11T14:33:18+08:00
updated: 2026-04-11T14:33:18+08:00
verified: false
status: draft
provenance:
  by: agent
  agent_name: compile-debugger
  session: sess_2026-04-11_ops-rope
---
```

### 5.3 L2 条目（experience）

额外字段：

| 字段 | 要求 | 说明 |
|---|---|---|
| `refs` | 必填 | 至少 1 个指向 `core/` 的 wikilink；可额外引用其他 L2 |
| `provenance` | 必填 | 谁写的、来自哪个 session |
| `confidence` | 必填 | `low` / `medium` / `high` |
| `evidence` | 必填 | 支撑该经验的日志、路径、命令输出、issue、commit 等 |

示例：

```yaml
---
id: experience/pitfalls/2026-04-11-datacopy-int8-unaligned
layer: experience
type: pitfall
title: DataCopy int8 未对齐导致 silent data corruption
tags: [910b, dma, alignment, silent-bug]
created: 2026-04-11T14:33:18+08:00
updated: 2026-04-11T14:33:18+08:00
verified: false
status: active
refs:
  - "[[core/api/datacopy]]"
  - "[[core/hardware/910b-memory-alignment]]"
provenance:
  by: agent
  agent_name: compile-debugger
  session: sess_2026-04-11_ops-rope
confidence: high
evidence:
  - "output/rope/debug_report.md"
  - "logs/compile_round_2.txt"
---
```

### 5.4 硬约束

由 `memory_lint.py` 强制：

1. `id` 全库唯一，且必须等于文件相对路径（去掉 `.md`）
2. `layer` 只能是 `core` 或 `experience`
3. `type` 必须属于对应 layer 的合法集合
   `core`: `api` / `hardware` / `concept` / `convention`
   `experience`: `pitfall` / `pattern` / `recipe` / `decision`
4. `status` 只能是 `draft` / `active` / `deprecated` / `superseded`
5. 若 `status: superseded`，则 `superseded_by` 必须存在且可解析
6. L2 条目 `refs` 至少 1 条，且**至少 1 条必须指向 `core/`**
7. `created` 和 `updated` 由脚本生成或维护
8. 不允许空 `refs` 或 `refs: TODO`

---

## 6. Wikilink 约定

**语法**：`[[<id>]]` 或 `[[<id>|<alias>]]`

**id 规则**：
- 所有 id 使用相对于 `memory/` 的路径（去掉 `.md`）
- 例：`[[core/api/datacopy]]`、`[[experience/pitfalls/2026-04-11-datacopy-int8-unaligned]]`
- 不允许短名，如 `[[datacopy]]`
- path segment 统一使用 kebab-case

**反向链接**：
- 不生成独立的 `backlinks.json`
- 关系全部从 markdown 正文和 frontmatter 中的 `refs` / `superseded_by` 推导
- `CATALOG.md` 里可以展示汇总后的 backlink 信息

---

## 7. 接口脚本

### 7.1 `memory_init.py`

```bash
python scripts/memory_init.py --project-root /path/to/project
```

**行为**：
- 在 `/path/to/project/memory/` 下创建：
  - `core/{api,hardware,concepts,conventions}/.gitkeep`
  - `experience/{pitfalls,patterns,recipes,decisions}/.gitkeep`
  - `CATALOG.md`
  - `.memory-version`
- 幂等：已存在的目录不覆盖

### 7.2 `memory_new.py`

```bash
python scripts/memory_new.py \
    --memory-root /path/to/project/memory \
    --layer experience \
    --type pitfall \
    --title "DataCopy 32B alignment silent failure" \
    --refs core/api/datacopy,core/hardware/ub-alignment \
    --tags alignment,910b,silent-bug \
    --provenance-by agent \
    --agent-name compile-debugger \
    --session sess_2026-04-11_ops-rope \
    --confidence high \
    --evidence output/rope/debug_report.md,logs/compile_round_2.txt
```

**行为**：
1. 根据 `--layer --type` 选择模板
2. 生成 slug，如 `datacopy-32b-alignment-silent-failure`
3. 按固定映射计算目标路径
   `core/api` -> `core/api/{slug}.md`
   `core/hardware` -> `core/hardware/{slug}.md`
   `core/concept` -> `core/concepts/{slug}.md`
   `core/convention` -> `core/conventions/{slug}.md`
   `experience/pitfall` -> `experience/pitfalls/{date}-{slug}.md`
   `experience/pattern` -> `experience/patterns/{date}-{slug}.md`
   `experience/recipe` -> `experience/recipes/{date}-{slug}.md`
   `experience/decision` -> `experience/decisions/{date}-{slug}.md`
4. 校验参数是否满足该 layer/type 的最小 schema
5. 若为 L2，校验 `--refs` 中至少 1 项指向实际存在的 core 条目
6. 渲染 frontmatter 和正文 skeleton，写入文件
7. 输出新文件路径到 stdout，供 agent 下一步 `Edit`

**说明**：
- L1 创建时必须提供 `--source`
- agent 创建 L1 时默认 `verified: false`、`status: draft`
- Phase 1 不提供 `memory_promote.py`

### 7.3 `memory_lint.py`

```bash
python scripts/memory_lint.py --memory-root /path/to/project/memory
```

**检查项**：

| # | 检查内容 | 严重度 |
|---|---|---|
| 1 | Frontmatter YAML 合法 | error |
| 2 | 必填字段存在 | error |
| 3 | `id` 与文件路径一致 | error |
| 4 | 重复 id | error |
| 5 | `layer` / `type` / `status` 取值合法 | error |
| 6 | L2 的 `refs` 至少 1 条且至少 1 条指向 `core/` | error |
| 7 | `[[...]]` / `superseded_by` 指向的文件存在 | error |
| 8 | agent 创建的 L1 若 `verified: false` 但无 `provenance` | error |
| 9 | `status: superseded` 但缺少 `superseded_by` | error |
| 10 | 未被任何 L2 引用的 L1 | warning |
| 11 | 同一主题疑似重复（同 layer/type/slug） | warning |

### 7.4 `memory_rebuild_catalog.py`

```bash
python scripts/memory_rebuild_catalog.py --memory-root /path/to/project/memory
```

扫描 `memory/` 下所有 markdown 文件，重建 `memory/CATALOG.md`，包括：

- 条目列表（按 layer/type 分组）
- 每条的 refs / backlinks / superseded 状态摘要
- 统计信息（L1 多少条、L2 多少条、最近一周新增多少条）

**说明**：
- `CATALOG.md` 是脚本生成的机械目录，不是人工写作页面
- 若将来需要人工维护的入口页，另开 `INDEX.md`，不与 `CATALOG.md` 混用

---

## 8. Agent 使用流程

### 8.1 查询（agent 想知道某事）

```text
1. 先 Grep memory/ 缩小范围
2. 如果主题较宽，再 Read memory/CATALOG.md 看全局目录
3. Read 命中的 .md 文件
4. 沿 [[wikilink]] 跳转
```

说明：
- `CATALOG.md` 是导航加速器，不是每次查询的强制入口
- 查询全程无需任何 search 脚本介入

### 8.2 写入或更新（agent 学到新东西）

```text
1. 先 Grep memory/ 查是否已有同主题条目
2. Read 命中的候选条目和相关 core 条目
3. 若已有条目应被补充、修订或标记过期，优先直接 Edit 现有文件
4. 只有在不存在合适条目时，才调用 memory_new.py 新建
5. 完成后运行 memory_lint.py
6. 在新增文件、改动 links 或状态后，运行 memory_rebuild_catalog.py
```

**这是 v1 的核心协议**：**edit-first，不是 append-only**。

### 8.3 缺少 L1 锚点时的处理

若 agent 想写 L2，但找不到合适的 L1：

```text
1. 先创建一个最小可用的 L1 候选条目
2. 该 L1 必须有 source
3. 该 L1 默认 verified: false, status: draft
4. 再创建 L2，并 refs 到该 L1
```

禁止做法：
- 不允许 `refs: TODO`
- 不允许先写无锚点 L2，等后面批处理补链

### 8.4 人工维护

人类维护流程仍然是普通 markdown 编辑：

```text
1. 编辑已有条目，或按需新建条目
2. 运行 memory_lint.py
3. 运行 memory_rebuild_catalog.py
4. git add + git commit
```

---

## 9. 关键设计决策

### 9.1 为什么不支持查询脚本

**决策**：L3 只提供初始化、创建、lint、目录重建，不提供 `memory_search.py`。

**理由**：
- agent 的 `Grep` / `Read` / `Glob` 已经是最强的查询工具
- 任何自定义 search 逻辑都会与 LLM 的判断竞争
- 维护一个 search 引擎是重包袱，不符合 skill 的极简目标

### 9.2 为什么要求 L2 必须 refs L1

**理由**：
- 避免 L2 退化成无锚点的“笔记堆”
- 当 L1 更新时，可以反查受影响的 L2
- LLM 在读 L2 时会自然跳到 L1，形成“具体经验 -> 抽象知识”的阅读路径
- 如果找不到合适的 L1，正确做法是先补一个 L1 候选，而不是容忍断链

### 9.3 为什么采用 edit-first，而不是 append-only

来自 `mem0-memory-system-analysis.md` 的核心启发不是“抄向量库”，而是：

- wiki 应该被持续编辑，而不是只追加
- 团队知识的核心问题不是 ANN 召回，而是**已有条目是否被维护**

因此本 spec 要求：
- 写入前先查现有条目
- 命中同主题时优先编辑原条目
- 用 `status` / `superseded_by` 表达过期和替代关系

### 9.4 为什么不用 `knowledge`，而用 `memory`

- `knowledge` 已被 `docs/knowledge/` 占用，容易歧义
- `memory` 更贴近 agent 的长期记忆语义
- 但它不是聊天 fact store；这里的 memory 更接近“可编辑 wiki”

### 9.5 为什么用 `CATALOG.md`，不用 `MOC`

- 本文件是脚本生成的机械目录，不是 Obsidian 社区语境里的手工 MOC
- `CATALOG.md` 更准确，不会误导实现
- 若未来需要人工维护的入口页，可单独引入 `INDEX.md`

---

## 10. Resolved Decisions（v1 已锁定）

### 10.1 默认路径

默认路径固定为：

```text
<project>/memory/
```

不放在 `docs/` 下，也不使用隐藏目录 `.memory/`。

### 10.2 目录重建时机

`memory_rebuild_catalog.py` 在以下场景运行：

- `memory_new.py` 成功写入后自动触发
- 用户或 agent 可手动再次执行

**Phase 1 不把 git hook 作为必选项**。如果后续需要，可单独加可选 hook。

### 10.3 L2 模板粒度

L2 采用 **4 个独立模板**：

- `pitfall`
- `pattern`
- `recipe`
- `decision`

理由：四类条目的正文结构和写作意图不同，不适合压成“单模板 + type 字段”。

### 10.4 L1 是否允许 agent 写入

允许，但只能写**候选 L1**：

- 必须有 `source`
- 默认 `verified: false`
- 默认 `status: draft`
- 必须记录 `provenance`

agent **不得**在无人工确认的前提下把新 L1 直接当成已验证核心知识，也不应随意改写现有 `verified: true` 的 L1。

### 10.5 语言策略

- frontmatter 字段名统一英文
- `title`、`source`、正文内容允许中文、英文或中英混合
- 不强制全文英文

### 10.6 L2 promote 到 L1 的流程

Phase 1 不提供 `memory_promote.py`。

若一个 L2 经验被反复验证、值得固化到 L1：
- v1 先手工处理
- promote 的自动化脚本放到后续独立 spec

---

## 11. 与现有 `docs/knowledge/` 的关系

本 spec **不迁移**现有 `docs/knowledge/`。两者共存：

- 老 `docs/knowledge/` 继续服务 ascendc-fusion-ops 团队，维持现有 `search_knowledge.py` 调用方式
- 新 `memory/` 由本 skill 在 consumer 项目里创建，从零开始

未来可能的迁移路径另起 spec 处理，例如：

- 一次性导入脚本，把 `knowledge_cards/` 转换到 `memory/core/concepts/`
- 把 `pitfalls/` 转换到 `memory/experience/pitfalls/`
- 把历史关联关系转换成 `[[wikilink]]`
- 为导入条目标记 `source: legacy-docs-knowledge`

这些都不属于 Phase 1。

---

## 12. Phase 1 范围

Phase 1 只做：

- skill 骨架
- 4 个脚本
- 固定 taxonomy
- 基本模板
- frontmatter / wikilink / 状态 lint
- `CATALOG.md` 自动重建

明确不包含：

- 从 `docs/knowledge/` 迁移数据
- 集成到现有 team workflow
- git hook
- 写入时 LLM 仲裁
- 向量检索或数据库
- 自动 promote

### 12.1 Phase 1 验收标准

1. 在空目录运行 `memory_init.py` 能初始化正确结构
2. 运行 `memory_new.py --layer core --type api --source ...` 能创建 L1 条目
3. 运行 `memory_new.py --layer experience --type pitfall --refs ... --evidence ...` 能创建 L2 条目
4. 对故意损坏的 `memory/` 运行 `memory_lint.py` 能报告缺字段、断链、空 refs、非法状态等问题
5. 运行 `memory_rebuild_catalog.py` 能生成正确的 `CATALOG.md`
6. agent 按“先 grep，再 edit-or-create”的协议能完成一次完整写入
7. 人类可以直接用 Obsidian 或普通编辑器浏览和编辑

---

## 13. 下一步

1. 以本 spec 为准进入 `writing-plans`
2. 先实现 `memory_init.py`、`memory_new.py`、模板和 `memory_lint.py`
3. 再实现 `memory_rebuild_catalog.py`
4. 在一个临时项目目录做 smoke test：
   - init 一个空 `memory/`
   - 新建 1 条 L1
   - 新建 1 条 L2
   - 编辑 1 次已有条目
   - lint + rebuild catalog

---

*End of spec.*

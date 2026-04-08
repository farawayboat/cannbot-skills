# Knowledge Memory System Design

> 知识记忆体系：从静态编译到动态检索，从人工维护到自动回流

**Date**: 2026-04-08
**Status**: Draft
**Scope**: Recording（知识回流）+ Recall（知识检索与注入）

## 1. 背景与问题

### 现状
- `notes/` 是原子知识源（knowledge_cards, operator_cards, pitfalls 等），全部人工编写
- `compiled/` 是按 `(type, platform, pattern)` 预聚合的中间产物，由 `compile_knowledge.py` 生成
- MasterAgent 设计阶段直接 Read 整个 compiled 文件，按关键词手工抽取段落拼接到子 Agent prompt
- `op_issues.json` 是会话内即时记录，会话结束后不回流到 notes/

### 问题
1. **Recording 缺失**：调试过程中发现的新陷阱、成功的实现模式不会自动回流到知识库，下次开发可能重复踩坑
2. **Recall 粗放**：全量读 compiled/ → 关键词过滤 → 无脑拼接，无语义排序、无 token 预算控制
3. **compiled/ 的尴尬定位**：既不是源（notes/ 才是），也不是索引（太重），维护成本高且容易与 notes/ 不同步

### 参考系统
- **Mem0**：LLM 提取事实 → 向量搜索去重 → LLM 决策 ADD/UPDATE/DELETE → 持久化。借鉴其提取-去重-决策三步模式
- **Graphiti**：时序知识图谱 + 混合检索（semantic + BM25 + graph traversal）+ LLM rerank。借鉴其关联展开和 rerank 机制
- **Letta**：Agent 自主管理记忆，通过工具调用按需检索 archival memory。借鉴其工具式按需检索模式

## 2. 设计目标

1. **消除 compiled/ 作为永久产物**：notes/ 成为唯一持久知识源，compiled/ 降级为运行时临时缓存（如有需要）
2. **自动回流**：从会话全过程（设计决策、调试修复、跨 agent 交互）中自动提取新知识，按置信度分流写入
3. **智能检索**：结构化过滤 + LLM rerank + 关联展开 + token 预算控制，替代全量拼接
4. **知识溯源**：每个算子开发过程中使用的知识上下文可追溯、可审计

## 3. 整体架构

```
┌─────────────────────────────────────────────────────┐
│                    notes/  (唯一持久源)               │
│  knowledge_cards/  operator_cards/  pitfalls/  ...   │
│  _pending/  (待审核区)                                │
└──────────────┬──────────────────────┬────────────────┘
               │                      │
          ┌────▼─────┐          ┌─────▼──────┐
          │  Index    │          │  Relation  │
          │  索引层    │          │  Graph     │
          │           │◄────────►│  关联图     │
          └────┬──────┘          └─────┬──────┘
               │    knowledge_index.json│
               │    (索引 + 关联，单文件) │
               └───────────┬───────────┘
                           │
              ┌────────────▼────────────┐
              │    search_knowledge()    │
              │    统一检索接口            │
              │  结构化过滤 → LLM rerank  │
              │  → 关联展开 → token 预算  │
              └─────┬──────────┬────────┘
                    │          │
            ┌───────▼──┐  ┌───▼──────────┐
            │MasterAgent│  │子 Agent       │
            │预注入+按需 │  │按需检索       │
            │budget:大  │  │budget:小      │
            └──────────┘  └──────────────┘

              ┌──────────────────────┐
              │  knowledge_reflux()  │
              │  会话知识回流          │
              │  提取 → 去重 → 分流   │
              └──────────┬───────────┘
                         │ 写入
                         ▼
                    notes/ 或 _pending/
                    自动更新 index
```

## 4. Recording：知识回流

### 4.1 提取时机

| 触发点 | 时机 | 典型产出 |
|--------|------|---------|
| **Step 回流** | 设计完成、实现完成、调试修复成功后 | API 行为发现、编译修复方案、设计决策 |
| **Debug 回流** | 每轮调试循环结束（compile/precision debugger 返回后） | pitfall、API 边界行为、dtype 兼容性 |
| **Session 回流** | 会话结束或用户主动触发 | 全局补漏：跨 step 的模式总结、被遗漏的隐性知识 |

### 4.2 提取流程

```
触发
  │
  ▼
收集素材：
  - op_issues.json（结构化问题记录）
  - output/{op_name}/knowledge/（本次注入了什么）
  - debug_report.md / precision_debug_report.md（修了什么）
  - design.md 中的非显然决策
  │
  ▼
LLM 提取（一次调用）：
  prompt: "从以下素材中提取可复用知识条目。
           每条包含：title, type, platform, tags,
           related_apis, related_notes, confidence, body, source
           排除：已在以下笔记中存在的知识（附笔记摘要列表）"
  │
  ▼
去重检查：
  对每条候选，查 knowledge_index.json：
  1. tags + platform + related_apis 结构化匹配 → 找候选重复项
  2. 有疑似重复 → LLM 判断：DUPLICATE / UPDATE / NEW
     - DUPLICATE → 丢弃
     - UPDATE → 修改已有笔记（git 保留历史）
     - NEW → 创建新笔记
  │
  ▼
分流写入：
  confidence == high 且 type ∈ {pitfall, api_behavior}
    → 直接写入 notes/{对应子目录}/
  其余
    → 写入 notes/_pending/
  │
  ▼
更新 knowledge_index.json（摘要 + 标签 + 关联）
```

### 4.3 自动分流规则

| confidence | type | 目标 |
|------------|------|------|
| high | pitfall, api_behavior | notes/ 正式目录 |
| high | pattern, convention | notes/_pending/ |
| medium | 任意 | notes/_pending/ |
| low | 任意 | notes/_pending/ |

理由：pitfall 和 api_behavior 来源明确（编译错误、实际运行行为），高置信度时可信度够。pattern 和 convention 更主观，即使高置信度也建议人工确认。

### 4.4 新笔记格式

```yaml
---
type: knowledge_card
platform: 950-regbase
verified: false
auto_extracted: true
source_op: CustomAdd
source_session: 2026-04-08
confidence: high
patterns: [elementwise]
tags: [Add, float16, atomic]
related_apis: [Add, SetAtomicAdd]
related_notes: [pitfall_atomic_910b]
---

## DataCopy 在 ascend950 上不支持 int4 输入

在 CustomAdd 算子开发中发现...

### 来源
compile_debugger 在第 2 轮修复中发现，编译错误信息：...
```

### 4.5 _pending/ 审核机制

- 未通过 §4.3 自动写入规则的条目（高置信 pattern/convention + 所有 medium/low）落入 `notes/_pending/`
- MasterAgent 在会话开始时检查 `_pending/` 是否有待审条目，有则提醒用户
- 用户审核后移入正式目录或删除
- `_pending/` 内的笔记**可参与检索，但降权处理**：Stage 2 rerank 时分数乘以 0.5 衰减因子，且结果中标记 `unverified: true`，让消费方知道此条目未经人工确认

## 5. 知识索引与关联图

### 5.1 knowledge_index.json 结构

```json
{
  "version": 1,
  "updated_at": "2026-04-08T15:30:00Z",
  "notes": {
    "pitfall_atomic_910b": {
      "path": "notes/pitfalls/910b-membase/atomic_add_alignment.md",
      "type": "pitfall",
      "platform": "910b-membase",
      "tags": ["atomic", "Add", "alignment", "int32"],
      "related_apis": ["SetAtomicAdd", "Add"],
      "patterns": ["elementwise"],
      "summary": "SetAtomicAdd 在 910b 上要求输出地址 32B 对齐，否则静默写错",
      "verified": true,
      "auto_extracted": false
    }
  },
  "relations": [
    {
      "from": "pitfall_atomic_910b",
      "to": "kc_elementwise_910b",
      "type": "relevant_to",
      "reason": "elementwise 算子常用 atomic add，需注意此对齐陷阱"
    }
  ]
}
```

### 5.2 索引字段说明

| 字段 | 用途 |
|------|------|
| path | 笔记文件相对路径（相对于 docs/knowledge/） |
| type | pitfall, knowledge_card, operator_card, api_behavior, convention, hardware |
| platform | 950-regbase, 910b-membase, common |
| tags | 关键词列表，用于 Stage 1 结构化过滤 |
| related_apis | 涉及的 API，用于过滤和关联 |
| patterns | 计算模式（elementwise, reduction, transpose...） |
| summary | 一句话摘要，用于 Stage 2 LLM rerank（不需读全文） |
| verified | 是否人工确认 |
| auto_extracted | 是否自动提取 |

### 5.3 关联关系类型

| type | 含义 |
|------|------|
| relevant_to | 内容相关（双向） |
| encountered_in | 某算子开发中实际触发 |
| supersedes | 新知识替代旧的 |
| extends | 补充扩展 |

### 5.4 索引构建

- `build_index.py`：全量重建，扫描 notes/ 所有 .md，解析 frontmatter，对缺少 summary 的笔记调用 LLM 生成
- Recording 回流时增量更新：新笔记写入 → 更新 notes 条目 + 追加 relations
- 关联关系来源：笔记 frontmatter 中的 `related_notes`（显式）+ LLM 提取时推断（自动）

## 6. Recall：知识检索与注入

### 6.1 search_knowledge() 接口

```python
search_knowledge(
    query: str,                 # 自然语言查询或关键词
    platform: str,              # 950-regbase | 910b-membase
    filters: dict = {},         # 可选：type, patterns, related_apis
    budget_tokens: int = 4000,  # token 预算
    expand_hops: int = 1        # 关联展开跳数
) → KnowledgeResult
```

### 6.2 三阶段检索

**Stage 1: 结构化过滤（零 LLM 调用）**
- 从 knowledge_index.json 中筛选
- platform 匹配：精确匹配 + `common`。跨平台笔记不召回（ascend950 查询不会返回 910b 笔记），但可通过关联展开间接到达（展开时不受平台过滤限制，因为关联关系本身已经蕴含了跨平台相关性）
- tags / related_apis 与 query 关键词交集
- filters 中指定的 type、patterns
- 产出：候选集（通常 10-30 条摘要）

**Stage 2: LLM Rerank（1 次 LLM 调用）**
- 将候选摘要列表 + query 传给 LLM
- LLM 按相关性打分 0-10
- 产出：排序后的候选列表

**Stage 3: 关联展开 + 预算装填**
- 从排名最高的条目开始 Read 笔记原文
- 沿 relations 展开 1 跳，关联笔记的打分规则：`expanded_score = source_score * 0.6`（继承源节点分数并衰减，避免无关联笔记挤占预算）。若展开笔记已在 Stage 2 候选中，取两者较高分
- 所有笔记（直接命中 + 展开）按最终分数降序排列
- 累计 token 计数，达到 budget_tokens 时停止
- 产出：最终知识上下文 + sources 记录（每条标记 `source: "direct"` 或 `source: "expand_hop"`）

### 6.3 两种消费模式

**预注入（自动）**：MasterAgent 进入每个 Step 时自动检索

| 阶段 | query 构造方式 | budget |
|------|---------------|--------|
| 设计（Step 2） | spec.json 中的 op_type + inputs + attrs + 计算描述 | 8000 tokens |
| 实现（Step 3） | design.md 中的 API 列表 + 数据流描述 | 6000 tokens |
| 调试（Step 4） | 错误信息 + 涉及的 API + dtype | 4000 tokens |
| Cross Review | design.md + 当前代码文件列表 | 4000 tokens |

**按需检索（工具调用）**：MasterAgent 和子 Agent 在任意时刻调用 search_knowledge()。

调用方式：`python scripts/fusion_ops/knowledge/search_knowledge.py --query "..." --platform "..." [--filters '...'] [--budget 4000] [--expand-hops 1]`，输出 markdown 到 stdout，同时将 sources 记录追加到指定的 sources.json。与现有 `validate_op.py` 的调用方式一致。

### 6.4 knowledge_match.py 迁移

现有 `knowledge_match.py` 的关键词提取和同义词扩展逻辑迁入 search_knowledge.py 的 Stage 1。原文件废弃。

## 7. 算子知识上下文目录

每个算子开发过程中使用的知识上下文保存在 `output/{op_name}/knowledge/`：

```
output/{op_name}/
├── spec.json
├── design.md
├── implementation_plan.md
├── op_issues.json
└── knowledge/
    ├── sources.json                  # 全局来源索引（所有检索记录）
    ├── master_design.md              # MasterAgent 设计阶段的知识上下文
    ├── master_debug.md               # MasterAgent 调试阶段的知识
    ├── implementer.md                # implementer 收到的知识注入
    ├── compile_debugger.md           # compile_debugger 收到的知识
    ├── precision_debugger.md         # precision_debugger 收到的知识
    └── cross_reviewer.md             # cross_reviewer 收到的知识
```

**命名规则**：`{角色}_{阶段}.md`，同一 agent 多次调度时追加轮次后缀（`precision_debugger_round2.md`）。

**sources.json** 汇总所有检索记录：
```json
[
  {
    "agent": "implementer",
    "stage": "step3",
    "query": "elementwise Add float16 ascend950",
    "results": [
      {"note_id": "kc_elementwise_950", "score": 9, "tokens": 1200, "source": "direct"},
      {"note_id": "pitfall_atomic_950", "score": 7, "tokens": 400, "source": "expand_hop"}
    ],
    "total_tokens": 1600,
    "budget_tokens": 6000
  }
]
```

**用途**：
- 溯源：事后排查算子问题时看"agent 拿到了什么知识"
- 回流依据：对比"注入了什么" vs "实际遇到了什么问题"，差异即知识缺口
- 会话恢复：中断恢复时不用重新检索

## 8. 新增与修改文件

### 新增

| 文件 | 作用 |
|------|------|
| `scripts/fusion_ops/knowledge/search_knowledge.py` | 统一检索接口（Stage 1-3） |
| `scripts/fusion_ops/knowledge/build_index.py` | 全量构建 knowledge_index.json |
| `scripts/fusion_ops/knowledge/reflux.py` | 会话知识回流（提取 → 去重 → 写入） |
| `scripts/fusion_ops/knowledge/assemble.py` | 按需临时聚合（替代 compile 的人工阅读场景） |
| `docs/knowledge/knowledge_index.json` | 索引 + 关联图 |
| `docs/knowledge/notes/_pending/` | 待审核区 |

### 修改

| 文件 | 改动 |
|------|------|
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | 知识注入方式从 Read compiled/ 改为 search_knowledge() |
| `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | 每个 Step 的知识注入模板改为检索式 |
| `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | 同上 |
| `agents/ascendc-fusion-ops/*.md` | 子 Agent prompt 中添加 search_knowledge 工具说明 |
| `scripts/fusion_ops/knowledge_match.py` | 关键词提取逻辑迁入新模块，原文件废弃 |
| `scripts/fusion_ops/compile_knowledge.py` | 废弃，功能由 build_index.py + assemble.py 替代 |

### 不变

- `notes/` 下所有已有笔记内容不动（仅补充缺失的 frontmatter 字段）
- `validate_op.py`、`precision_test.py` 等脚本不动
- 子 Agent 核心逻辑不变，仅知识输入方式变化

## 9. 实现分期

| Phase | 内容 | 依赖 |
|-------|------|------|
| **Phase 0** | 补全 notes/ frontmatter + 构建 knowledge_index.json（build_index.py 首次运行，LLM 批量生成 summary） | 无 |
| **Phase 1** | 实现 search_knowledge.py + 修改 workflow 注入方式（compiled/ 仍保留作为 fallback） | Phase 0 |
| **Phase 2** | 实现 reflux.py + _pending/ 机制（Recording 上线） | Phase 1 |
| **Phase 3** | 确认全流程跑通后，删除 compiled/ 和 compile_knowledge.py | Phase 1+2 验证通过 |

## 10. 设计约束

- **纯 LLM + 文件系统**：不引入向量数据库或 embedding 模型，用 LLM 做语义匹配 + frontmatter 标签做结构化过滤
- **notes/ 是唯一持久源**：knowledge_index.json 可随时从 notes/ 重建
- **compiled/ 不再是永久目录**：如需聚合视图，运行时临时生成到 `.cache/`
- **向后兼容**：Phase 1 期间 compiled/ 作为 fallback 保留，Phase 3 确认后删除

## 11. note_id 生成与稳定性

**生成规则**：`{type_prefix}_{filename_stem}`
- type_prefix：`kc`(knowledge_card), `oc`(operator_card), `pit`(pitfall), `api`(api_behavior), `hw`(hardware), `conv`(convention)
- filename_stem：文件名去 `.md` 后缀，保留原始 snake_case
- 示例：`notes/pitfalls/910b-membase/atomic_add_alignment.md` → `pit_atomic_add_alignment`

**稳定性保证**：
- note_id 由 `build_index.py` 从文件路径派生，不依赖文件内容
- 文件重命名 = note_id 变更。`build_index.py` 在重建时检测 id 变更（旧 id 在 index 中存在但路径不匹配），输出迁移日志并自动更新 relations 中的引用
- 笔记 frontmatter 中的 `related_notes` 引用旧 id 时，build_index.py 发出 warning 但不阻断

## 12. assemble.py 职责边界

`assemble.py` 和 `search_knowledge.py` 的职责明确分离：

| | search_knowledge.py | assemble.py |
|---|---|---|
| **消费者** | Agent（MasterAgent + 子 Agent） | 人（开发者浏览知识库） |
| **触发方式** | workflow 中自动调用 / agent 按需调用 | 命令行手动运行 |
| **输出** | stdout（markdown）+ sources.json 记录 | `.cache/` 临时文件 |
| **过滤逻辑** | 语义检索（Stage 1-3） | 纯结构化：按 type + platform 聚合全部笔记 |
| **token 预算** | 有 | 无（面向人，不受限） |

`assemble.py` 仅在以下场景使用：
- 开发者想通读某平台全部 pitfalls：`python assemble.py --type pitfall --platform 950-regbase`
- 输出到 `.cache/assembled_pitfalls_950_regbase.md`，不 commit，`.gitignore` 排除

如果未来无人使用 assemble.py，可直接废弃。它是 compiled/ 的最小替代品，不是核心组件。

## 13. Phase Gate 验收条件

| Phase | 验收条件 | 判定方式 |
|-------|---------|---------|
| **Phase 0** | knowledge_index.json 覆盖 notes/ 下 100% 笔记；每条都有 summary 和完整 tags | `build_index.py --verify` 输出零 warning |
| **Phase 1** | 用 search_knowledge 对 3 个已完成算子（不同 pattern）做回归：检索结果覆盖原 compiled/ 注入的关键知识点（人工比对） | 人工确认：原 workflow 注入的核心 pitfall/API 信息在新检索结果 top-10 中出现 |
| **Phase 1** | 子 Agent 注入的平均 token 数 ≤ 原 compiled/ 拼接的 60% | 对比 sources.json 中 total_tokens vs 原 compiled/ 文件 token 数 |
| **Phase 2** | 对 1 个算子做完整开发流程，reflux 至少提取出 1 条有效新知识（写入 notes/ 或 _pending/） | 人工确认提取质量 |
| **Phase 2** | reflux 去重准确：不产生与已有笔记重复的新条目 | 人工审核 _pending/ 和新写入的笔记 |
| **Phase 3** | Phase 1+2 验收通过 + 连续 2 个算子开发全程未触发 compiled/ fallback | grep 日志确认无 fallback |

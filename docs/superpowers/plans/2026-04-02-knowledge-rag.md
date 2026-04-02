# Knowledge RAG System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a knowledge retrieval agent + improve knowledge_match.py matching quality, creating an agentic RAG system for the knowledge base.

**Architecture:** Two complementary components: (1) `ascendc-fusion-ops-knowledge` agent for complex queries dispatched by MasterAgent, (2) improved `knowledge_match.py` with synonym expansion and fuzzy matching for sub-agent proactive use.

**Spec:** `docs/superpowers/specs/2026-04-02-knowledge-rag-design.md`

**Key paths:**
- Knowledge agent: `agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md`
- Match script: `scripts/fusion_ops/knowledge_match.py`
- Knowledge files: `docs/knowledge/` (common/, 910b/, 950/)
- Workflow: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`
- MasterAgent: `teams/ascendc-fusion-ops-team/CLAUDE.md`

---

### Task 1: Improve knowledge_match.py — add synonym table and fuzzy matching

**Files:**
- Modify: `scripts/fusion_ops/knowledge_match.py`
- Test: `tests/fusion_ops/test_knowledge_match.py`

- [ ] **Step 1: Read current test file**

Read `tests/fusion_ops/test_knowledge_match.py` to understand existing test patterns.

- [ ] **Step 2: Add synonym expansion test**

Add test to `tests/fusion_ops/test_knowledge_match.py`:
```python
def test_synonym_expansion():
    """Keywords should be expanded via synonym table."""
    from scripts.fusion_ops.knowledge_match import expand_synonyms
    expanded = expand_synonyms({"rsqrt"})
    assert "Newton-Raphson" in expanded or "倒数平方根" in expanded
    expanded2 = expand_synonyms({"fp8"})
    assert "e4m3" in expanded2
```

- [ ] **Step 3: Run test to verify it fails**

```bash
python -m pytest tests/fusion_ops/test_knowledge_match.py::test_synonym_expansion -v
```
Expected: FAIL (expand_synonyms not defined)

- [ ] **Step 4: Implement synonym table and expand_synonyms**

Add to `scripts/fusion_ops/knowledge_match.py` after STOP_WORDS:

```python
SYNONYMS = {
    "rsqrt": ["倒数平方根", "Newton-Raphson", "reciprocal_sqrt", "Rsqrt"],
    "fp8": ["e4m3", "e5m2", "float8", "mxfp8", "fp8e4m3_t", "fp8_e4m3fn_t"],
    "reduce": ["归约", "ReduceSum", "WholeReduceSum", "累加", "ReduceMax"],
    "broadcast": ["广播", "BroadcastTo"],
    "cast": ["类型转换", "Cast", "CAST_B16_TO_B32", "CAST_B32_TO_B16", "dtype转换"],
    "tiling": ["切分", "分片", "TilingData", "tileLength", "TilingKey"],
    "contiguous": ["连续", "IgnoreContiguous", "non_contiguous"],
    "double_buffer": ["双缓冲", "TQue", "EnQue", "DeQue"],
    "norm": ["归一化", "RmsNorm", "LayerNorm", "BatchNorm"],
    "quant": ["量化", "Quantize", "MxQuant", "DynamicQuant"],
    "softmax": ["SoftMax", "LogSoftmax", "safe_softmax"],
    "mask": ["掩码", "MaskReg", "UpdateMask", "MASK_PLACEHOLDER"],
    "sync": ["同步", "SetFlag", "WaitFlag", "PipeBarrier", "HardEvent"],
    "workspace": ["工作空间", "Workspace", "GetWorkspace"],
}

# Build reverse lookup: synonym_value -> set of all related terms
_SYNONYM_INDEX: dict[str, set[str]] = {}
for _key, _vals in SYNONYMS.items():
    _all = {_key.lower()} | {v.lower() for v in _vals}
    for _term in _all:
        _SYNONYM_INDEX.setdefault(_term, set()).update(_all)


def expand_synonyms(keywords: set[str]) -> set[str]:
    """Expand keywords using synonym table."""
    expanded = set(keywords)
    for kw in keywords:
        kw_lower = kw.lower()
        if kw_lower in _SYNONYM_INDEX:
            expanded.update(_SYNONYM_INDEX[kw_lower])
    return expanded
```

- [ ] **Step 5: Integrate synonym expansion into match_sections**

In `match_sections()`, before the matching loop, expand keywords:
```python
keywords = expand_synonyms(keywords)
```

- [ ] **Step 6: Add fuzzy matching — prefix + camelCase/snake_case interop**

Add helper and modify the keyword matching in `match_sections()`:

```python
def _normalize_case(s: str) -> str:
    """Convert CamelCase to snake_case for comparison."""
    return re.sub(r'(?<=[a-z])(?=[A-Z])', '_', s).lower()

# In match_sections, replace exact match with:
def _fuzzy_match(kw: str, target: str) -> bool:
    kw_l, tgt_l = kw.lower(), target.lower()
    if kw_l in tgt_l:  # substring (existing)
        return True
    if tgt_l.startswith(kw_l) and len(kw_l) >= 3:  # prefix
        return True
    if _normalize_case(kw) == _normalize_case(target):  # camelCase ↔ snake_case
        return True
    return False
```

- [ ] **Step 7: Add fuzzy matching test**

```python
def test_fuzzy_matching():
    from scripts.fusion_ops.knowledge_match import _fuzzy_match
    assert _fuzzy_match("ReduceSum", "reduce_sum")
    assert _fuzzy_match("reduce", "ReduceSum")  # prefix
    assert not _fuzzy_match("ab", "abstract")  # too short prefix
```

- [ ] **Step 8: Run all tests**

```bash
python -m pytest tests/fusion_ops/test_knowledge_match.py -v
```
Expected: all PASS

- [ ] **Step 9: Commit**

```bash
git add scripts/fusion_ops/knowledge_match.py tests/fusion_ops/test_knowledge_match.py
git commit -m "feat: add synonym expansion and fuzzy matching to knowledge_match.py"
```

---

### Task 2: Write knowledge retrieval agent prompt

**Files:**
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md`
- Reference: `agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md` (copy S2/S3 shared sections)

- [ ] **Step 1: Write the agent prompt with S1-S7 structure**

Create `agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md`:

**Frontmatter:**
```yaml
---
name: ascendc-fusion-ops-knowledge
description: "知识库检索。根据自然语言问题从知识库中查找精确答案，返回答案+出处+置信度。MasterAgent 在设计前/设计后/调试/咨询时调度。"
model: sonnet
disallowedTools: Edit, Write, NotebookEdit
---
```

**S1**: Role (知识检索专家) + boundaries:
- ❌ 不修改任何文件
- ❌ 不猜测知识库没有的信息（找不到就返回 not_found）
- ❌ 不执行编译/测试/代码生成
- ❌ 不使用预训练知识回答（必须有知识库出处）

**S2**: Copy shared behavior section EXACTLY from `ascendc-fusion-ops-architect.md`

**S3**: Copy shared discipline section EXACTLY from `ascendc-fusion-ops-architect.md`

**S4**: Resource protocol:
- 入口：Read `docs/knowledge/INDEX.md` 确定搜索范围
- 搜索范围：`${platform_dir}/` 下所有 .md + `docs/knowledge/common/` + `docs/knowledge/operator_cards/`
- 扩展范围（fallback）：`docs/ascendc_dev_guide/`、`docs/op_dev_tool_guide/`

**S5**: Core workflow (6 steps from spec):
1. 从 query 提取搜索关键词
2. Read INDEX.md 定位候选文件
3. Grep 候选文件搜索关键词
4. Read 匹配的章节（精确行号）
5. 没找到 → 扩展同义词重搜 → 搜 common/ → 搜 CANN 官方文档
6. 组装答案

**S6**: Output format (JSON with answers/not_found/suggested_keywords, confidence levels)

**S7**: Agent-specific discipline:
- HARD-GATE: 必须先 Read INDEX.md
- Red Flags: 找不到 → 必须返回 not_found，不猜
- Rationalizations: "我记得这个 API 是..." → 不行，必须有文件出处

- [ ] **Step 2: Run lint to verify S2/S3 consistency**

```bash
python -m pytest tests/fusion_ops/test_agent_consistency.py -v
```
Expected: PASS (S2/S3 match other agents)

- [ ] **Step 3: Commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md
git commit -m "feat: add knowledge retrieval agent (ascendc-fusion-ops-knowledge)"
```

---

### Task 3: Update CLAUDE.md — add knowledge agent to role table + dispatch rules

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`
- Modify: `teams/ascendc-fusion-ops-team/agent.md` (regenerate via gen_agent_md.py)

- [ ] **Step 1: Read CLAUDE.md, find Agent role table**

- [ ] **Step 2: Add knowledge agent to role table**

Add row after spec-reviewer:
```
| 12 | ascendc-fusion-ops-knowledge | Sonnet | 知识库检索 | answers JSON |
```

- [ ] **Step 3: Add knowledge agent dispatch rules to 调度行为准则**

Add to the dispatch section:
```markdown
### 知识检索 Agent 调度时机
- **设计前（Step 2.1）**：根据 spec.json 查 pitfalls、tiling 模式、编程约束
- **设计后（Step 2.3）**：根据 design 草稿查 API 白名单确认可用指令
- **调试阶段**：根据错误信息查 pitfalls 找根因
- **咨询模式（模式 3）**：回答用户具体技术问题
```

- [ ] **Step 4: Regenerate agent.md**

```bash
python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-fusion-ops-team/agent.md
git commit -m "feat: add knowledge agent to CLAUDE.md role table and dispatch rules"
```

---

### Task 4: Update workflow — add knowledge agent dispatch to Step 2.1 and 2.3

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

- [ ] **Step 1: Read new_operator.md Step 2.1a section**

- [ ] **Step 2: Add knowledge agent dispatch to Step 2.1a parallel gather**

Add as an additional parallel agent in the `并行 dispatch M+4 个子 agent` section:

```markdown
**子 agent K1 — 知识检索（设计前风险排查）**：
**调度**：ascendc-fusion-ops-knowledge (sonnet)
**传入**：
- query: "根据以下 spec，查找相关的 pitfalls、tiling 约束、编程模式限制：{op_name}，{op_description}，dtype={dtypes}，kernel_mode={kernel_mode}"
- platform_dir: {PLATFORM_DIR}
- context: output/{op_name}/spec.json
**完成判定**：检查返回的 answers 和 not_found 列表
```

- [ ] **Step 3: Verify Step 2.3 (API query) already has knowledge agent dispatch**

Step 2.3 already dispatches an API query agent. Confirm it references the knowledge agent or update if needed.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: add knowledge agent dispatch to workflow Step 2.1"
```

---

### Task 5: Audit and fix @keywords coverage in knowledge files

This is the largest task — 304 sections missing @keywords tags (out of 413 total, 26% coverage → target 80%+).

**Files:**
- Modify: all `docs/knowledge/**/*.md` files that lack @keywords

- [ ] **Step 1: Generate list of files needing @keywords**

```bash
for f in docs/knowledge/950/*.md docs/knowledge/950/regbase/*.md docs/knowledge/950/dag/*.md docs/knowledge/910b/*.md docs/knowledge/common/*.md; do
    [ -f "$f" ] || continue
    kw=$(grep -c "@keywords" "$f")
    sections=$(grep -c "^## " "$f")
    if [ "$kw" -lt "$sections" ] && [ "$sections" -gt 0 ]; then
        echo "NEEDS TAGS ($kw/$sections): $f"
    fi
done
```

- [ ] **Step 2: Tag 950/ root files (16 files)**

For each file, read the content, add `<!-- @keywords: ... -->` before each `## N.` header. Keywords should include:
- API names mentioned in the section
- Error codes or messages
- dtype names (fp16, bf16, fp32, etc.)
- Chinese + English terms
- 5-15 keywords per section

Priority order: api_whitelist.md, hardware_spec.md, tiling_strategies.md, coding_conventions.md, then remaining.

- [ ] **Step 3: Tag 950/regbase/ untagged files (api_whitelist.md, tiling_manual.md)**

- [ ] **Step 4: Tag 910b/ files (24 files, many untagged)**

Copy keyword patterns from corresponding 950/ files where structure matches, then adjust for 910b-specific terms.

- [ ] **Step 5: Tag common/ files (7 files)**

- [ ] **Step 6: Verify coverage**

```bash
python scripts/fusion_ops/knowledge_match.py --platform-dir docs/knowledge/950 --keywords "ReduceSum fp8 Cast" --format json | python -c "import json,sys; d=json.load(sys.stdin); print(f'Scanned {d[\"total_sections_scanned\"]} sections, matched {len(d[\"matched\"])}')"
```

Expected: significantly more matches than before.

- [ ] **Step 7: Commit**

```bash
git add docs/knowledge/
git commit -m "feat: add @keywords metadata to knowledge files (26% → 80%+ coverage)"
```

---

### Task 6: Verification — test knowledge agent + improved matching

- [ ] **Step 1: Test knowledge_match.py improvements**

```bash
# Synonym test: "rsqrt" should match Newton-Raphson sections
python scripts/fusion_ops/knowledge_match.py --platform-dir docs/knowledge/950 --keywords "rsqrt" --format json

# Fuzzy test: "ReduceSum" should match "reduce_sum" tagged sections
python scripts/fusion_ops/knowledge_match.py --platform-dir docs/knowledge/950 --keywords "ReduceSum" --format json
```

- [ ] **Step 2: Test knowledge agent dispatch**

Dispatch the knowledge agent with 3 test queries:
```
Query 1 (should find): "ascend950 regbase 上 fp32→fp8 Cast 怎么做"
Query 2 (should find): "编译报错 static_assert vcvt 什么原因"
Query 3 (should not find): "ascend950 上怎么用 MoE expert routing"
```

Verify: Q1/Q2 return `confidence: high` with sources, Q3 returns `not_found`.

- [ ] **Step 3: Run full test suite**

```bash
python -m pytest tests/fusion_ops/ -v
```

- [ ] **Step 4: Commit verification results (if any fixes needed)**

# API Notes Enrichment Design Spec

**Date:** 2026-04-07
**Scope:** Enrich 407 API atomic notes with signatures, parameters, usage docs, and cross-links
**Depends on:** atomic-notes (completed)
**Out of scope:** Agent architecture changes, workflow changes, pitfall/hardware enrichment

---

## 1. Background

API atomic notes currently contain only the API name and SDK header file location. This is insufficient for AI to write correct code — it needs parameter signatures, usage patterns, and platform-specific constraints.

Current state: 228 notes in `notes/api/950-regbase/`, 179 in `notes/api/910b-membase/`, each ~5 lines.

## 2. Data Sources

| Source | Path | Coverage | Extractable by script |
|--------|------|----------|----------------------|
| SDK header files | `$ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/` | Both platforms, signatures + @param/@brief | Yes |
| CANN official docs | `docs/ascendc_dev_guide/04_API参考/*.md` | 910b (membase) only, full docs | No (format irregular, agent needed) |

Key constraint: CANN docs cover membase (910b) 100%, regbase (950) 0%.

## 3. Enrichment Strategy Per Platform

### 910b-membase (179 APIs) — Full enrichment

Sources: SDK headers + CANN docs

Content to add:
- One-line description (from CANN docs)
- `## 签名` — all overloads from headers
- `## 参数` — table from @param annotations + CANN docs
- `## 使用说明` — from CANN docs
- `## 注意事项` — from CANN docs
- `## 相关` — wikilinks to related APIs, pitfalls, hardware notes

### 950-regbase (228 APIs) — Signature + inferred description

Sources: SDK headers only (+ AI inference)

Content to add:
- One-line description (AI inferred from name + signature, marked `<!-- source: inferred -->`)
- `## 签名` — all overloads from headers
- `## 参数` — table from @param annotations
- `## 相关` — wikilinks to related APIs and pitfalls

No `## 使用说明` or `## 注意事项` (no source docs for regbase).

## 4. Target Note Format

```markdown
---
type: api
platform: {platform}
verified: true
sdk_source: "{header_path}:{line}"
verified_date: "2026-04-07"
tags: [api, {category}, verified]
---

# {ApiName}

{One-line description.} <!-- source: inferred --> (for 950-regbase only if from AI)

## 签名

\`\`\`cpp
template <typename T>
void ApiName(const LocalTensor<T>& dst, const LocalTensor<T>& src, ...);

// Overload 2
template <typename T>
void ApiName(const LocalTensor<T>& dst, const LocalTensor<T>& src, const uint64_t mask[], ...);
\`\`\`

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | 输出 LocalTensor |
| src | in | 输入 LocalTensor |
| ... | ... | ... |

## 使用说明 (910b only)

- Usage patterns from CANN docs
- Computation method details

## 注意事项 (910b only)

- Constraints, edge cases
- Product support info

## 相关

- [[RelatedApi]] — why related
- [[P001-some-pitfall]] — relevant pitfall
```

## 5. Implementation Pipeline

### Step 1: enrich_signatures.py (script, automated)

```
Path: scripts/fusion_ops/enrich_signatures.py

Input:
  - docs/knowledge/notes/api/**/*.md (all 407 notes)
  - $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/ (SDK headers)

Output:
  - Updated notes with ## 签名 and ## 参数 sections

Algorithm:
  1. For each API note, read frontmatter to get api name and sdk_source
  2. Parse the SDK header file at sdk_source path
  3. Find all function declarations matching the API name
  4. For each declaration, extract:
     - Full template + signature
     - @brief comment (if present, from preceding comment block)
     - @param annotations (name, direction, description)
  5. Write ## 签名 section with all overloads in a code block
  6. Write ## 参数 section as a markdown table
  7. Preserve existing frontmatter and ## 相关 section (if any)

CLI:
  python scripts/fusion_ops/enrich_signatures.py
  python scripts/fusion_ops/enrich_signatures.py --notes-dir docs/knowledge/notes/api --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include
  python scripts/fusion_ops/enrich_signatures.py --dry-run
  python scripts/fusion_ops/enrich_signatures.py --api ReduceSum  # single API
```

### Step 2: Agent enriches 910b-membase (179 APIs)

Agent reads:
- Each API note (now has signatures from Step 1)
- CANN docs: `docs/ascendc_dev_guide/04_API参考/04_基础API.md` and `05_高阶API.md`

Agent adds:
- One-line description (from CANN docs)
- `## 使用说明` section
- `## 注意事项` section
- `## 相关` wikilinks

Processing: Agent processes APIs in batches (~20-30 per dispatch) to stay within context. Each batch:
1. Read the CANN doc section for the batch's API category
2. For each API in batch, match CANN doc content, write enriched note
3. Commit batch

### Step 3: Agent enriches 950-regbase (228 APIs)

Agent reads:
- Each API note (has signatures from Step 1)
- No CANN docs available

Agent adds:
- One-line description inferred from function name + signature (marked `<!-- source: inferred -->`)
- `## 相关` wikilinks

Processing: Same batch approach. Simpler since no doc matching needed.

### Step 4: Recompile

Run `python scripts/fusion_ops/compile_knowledge.py` to update compiled/ files.

## 6. CANN Doc Matching Strategy

The CANN docs (`04_基础API.md`, `05_高阶API.md`) use a consistent section structure per API:

```
##### N.N.N.N ApiName
产品支持情况 (table)
功能说明 (text)
使用示例 or 计算方式 (text + code)
注意事项 (list, optional)
```

Matching algorithm for agent:
1. Search CANN doc for `##### .*{ApiName}` heading
2. Extract everything until the next `#####` heading
3. Parse subsections: 产品支持, 功能说明, etc.
4. If API name not found in docs → skip doc sections, note `<!-- no CANN doc entry -->`

## 7. Quality Controls

- Signatures are script-extracted (deterministic, high quality)
- Parameters are from @param annotations (deterministic)
- 910b descriptions are from official CANN docs (authoritative)
- 950-regbase descriptions are AI-inferred (marked as such)
- Wikilinks may not all be valid (some linked notes may not exist) — this is acceptable, Obsidian shows broken links visually

## 8. Deliverables

| Deliverable | Description |
|-------------|-------------|
| `scripts/fusion_ops/enrich_signatures.py` | Auto-extract signatures from SDK headers |
| 179 enriched 910b API notes | Full docs from CANN |
| 228 enriched 950-regbase API notes | Signatures + inferred descriptions |
| Updated `compiled/api_whitelist_*.md` | Recompiled with enriched content |

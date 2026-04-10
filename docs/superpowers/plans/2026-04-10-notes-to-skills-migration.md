# Notes → Skills Migration (Dual-Mode) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On the PR branch, replace `docs/knowledge/notes/` with skills references while keeping the knowledge toolchain for future repo-mode switching via config.yaml.

**Architecture:** Work in a git worktree on `pr/ascendc-fusion-ops`. Delete knowledge notes (not toolchain), move 22 irreplaceable files to `references/`, rewrite CLAUDE.md + workflows + agent prompts with dual-mode conditional (skills/repo). All path changes use `replace_all` on `docs/knowledge/notes/` → new paths.

**Tech Stack:** Git worktree, bash, sed for bulk replacements, text editing

**Key convention:** In CLAUDE.md and workflows, dual-mode sections use this pattern:
```
**Skills 模式**（`knowledge.mode == "skills"`，默认）：...
**Repo 模式**（`knowledge.mode == "repo"`）：...
```

---

## File Map

**Files to create/modify:**

| File | Action | Responsibility |
|------|--------|----------------|
| `/tmp/pr-trim` | Create (worktree) | Task 1 |
| `teams/.../references/api_reference/` | Create (move from notes) | Task 2 |
| `teams/.../references/conventions/` | Create (move from notes) | Task 2 |
| `teams/.../references/operator_cards/` | Create (move from notes) | Task 2 |
| `teams/.../references/process/` | Create (move from notes) | Task 2 |
| `teams/.../references/knowledge_cards/operator_classification_common.md` | Create (move from notes) | Task 2 |
| `docs/knowledge/` | Delete (entire dir) | Task 3 |
| `teams/.../CLAUDE.md` | Modify | Task 4 |
| `teams/.../references/workflows/new_operator.md` | Modify | Task 5 |
| `teams/.../references/workflows/kernel_direct_invoke.md` | Modify | Task 5 |
| `teams/.../references/workflows/modify_operator.md` | Modify | Task 5 |
| `agents/ascendc-fusion-ops/*.md` (10 files) | Modify | Task 6 |
| `teams/.../agent.md` | Regenerate | Task 7 |

**Files kept unchanged:**
- `scripts/fusion_ops/knowledge/` — entire toolchain (for repo mode)
- `tests/fusion_ops/test_search_knowledge.py` — tests for above

---

### Task 1: Set Up Worktree

**Files:**
- Create: `/tmp/pr-trim` (git worktree)

- [ ] **Step 1: Create worktree**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree add /tmp/pr-trim pr/ascendc-fusion-ops
```

- [ ] **Step 2: Verify state**

```bash
cd /tmp/pr-trim
git log --oneline -1
find docs/knowledge/notes -name "*.md" | wc -l
```
Expected: PR branch, ~519 note files exist.

---

### Task 2: Move Irreplaceable Files to `references/`

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/api_reference/{950,910b}/`
- Create: `teams/ascendc-fusion-ops-team/references/conventions/{950,910b,common}/`
- Create: `teams/ascendc-fusion-ops-team/references/operator_cards/`
- Create: `teams/ascendc-fusion-ops-team/references/process/`
- Create: `teams/ascendc-fusion-ops-team/references/knowledge_cards/`

- [ ] **Step 1: Create directories and copy files**

```bash
cd /tmp/pr-trim
REF=teams/ascendc-fusion-ops-team/references

# api_reference (9 files)
mkdir -p $REF/api_reference/950 $REF/api_reference/910b
cp docs/knowledge/notes/api_reference/950/*.md $REF/api_reference/950/
cp docs/knowledge/notes/api_reference/910b/*.md $REF/api_reference/910b/

# conventions (8 files)
mkdir -p $REF/conventions/950 $REF/conventions/910b $REF/conventions/common
cp docs/knowledge/notes/conventions/950/*.md $REF/conventions/950/
cp docs/knowledge/notes/conventions/910b/*.md $REF/conventions/910b/
cp docs/knowledge/notes/conventions/common/*.md $REF/conventions/common/

# operator_cards (2 files)
mkdir -p $REF/operator_cards
cp docs/knowledge/notes/operator_cards/*.md $REF/operator_cards/

# process (3 files)
mkdir -p $REF/process
cp docs/knowledge/notes/process/*.md $REF/process/

# knowledge_cards (1 file - operator_classification only, no skill equivalent)
mkdir -p $REF/knowledge_cards
cp docs/knowledge/notes/knowledge_cards/operator_classification_common.md $REF/knowledge_cards/
```

- [ ] **Step 2: Verify file count**

```bash
find $REF/api_reference $REF/conventions $REF/operator_cards $REF/process $REF/knowledge_cards -name "*.md" | wc -l
```
Expected: 23 files (9 + 8 + 2 + 3 + 1).

- [ ] **Step 3: Commit**

```bash
git add $REF/api_reference/ $REF/conventions/ $REF/operator_cards/ $REF/process/ $REF/knowledge_cards/
git commit -m "refactor: move irreplaceable knowledge files to references/"
```

---

### Task 3: Delete `docs/knowledge/`

**Files:**
- Delete: `docs/knowledge/` (entire directory — notes, index, verification)

- [ ] **Step 1: Delete**

```bash
cd /tmp/pr-trim
git rm -rf docs/knowledge/
```

- [ ] **Step 2: Commit**

```bash
git commit -m "refactor: delete docs/knowledge/ (notes replaced by skills, toolchain kept)"
```

Note: `scripts/fusion_ops/knowledge/` and `tests/fusion_ops/test_search_knowledge.py` are intentionally NOT deleted — they're needed for repo mode.

---

### Task 4: Rewrite CLAUDE.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`

This task rewrites all knowledge-related sections to dual-mode. Read the file, then apply each edit.

- [ ] **Step 1: Read CLAUDE.md**

```bash
cd /tmp/pr-trim
cat teams/ascendc-fusion-ops-team/CLAUDE.md
```

- [ ] **Step 2: Replace 项目资源 table (lines ~22-35)**

Replace the rows for 知识索引, 知识卡片, 算子卡片 with:

```markdown
| API 最佳实践 | `skills/ascendc-api-best-practices/references/` | API 用法指南（11 个文件） |
| 硬件架构 | `skills/ascendc-npu-arch/references/` | NPU 架构和硬件规格 |
| Tiling 设计 | `skills/ascendc-tiling-design/references/` | Tiling 策略和模式 |
| 精度调试 | `skills/ascendc-precision-debug/references/` | 常见陷阱和调试方法 |
| Kernel 开发 | `skills/ascendc-kernel-develop-workflow/references/` | 开发流程和编码规范 |
| 算子模板 | `skills/ascendc-custom-op-template/references/` | 算子开发模板和示例 |
| API 白名单 | `teams/ascendc-fusion-ops-team/references/api_reference/` | 平台 API 白名单和签名参考 |
| 编码规范 | `teams/ascendc-fusion-ops-team/references/conventions/` | 算子工程结构和编码约定 |
| 算子卡片 | `teams/ascendc-fusion-ops-team/references/operator_cards/` | 具体算子实现方案（按需单读） |
```

- [ ] **Step 3: Delete 环境检测 §4 (pending knowledge)**

Delete the block starting `4. **检查待审核知识**` through `空或不存在 → 跳过`. Renumber §5 → §4.

- [ ] **Step 4: Add 知识源配置 section (after 环境检测)**

Insert new section:

```markdown
## 知识源配置

系统支持两种知识源模式，通过 `config.yaml` 切换：

```yaml
knowledge:
  mode: skills       # "skills"（默认） | "repo"
  repo_path: ""      # mode=repo 时必填，知识库仓库路径（含 notes/ + knowledge_index.json）
```

MasterAgent 在会话开始时读取 `knowledge.mode`：
- **Skills 模式**（默认）：子 Agent 自行 Read `skills/*/references/` 下的文件获取知识
- **Repo 模式**：MasterAgent 调用 `search_knowledge.py` 检索知识库，主动注入子 Agent prompt

环境检测时：
- `mode: skills` → 无额外检查
- `mode: repo` → 检查 `repo_path` 可达，`knowledge_index.json` 存在
```

- [ ] **Step 5: Replace 知识库路径约定 section (lines ~148-167)**

Delete the entire section from `**知识库路径约定**` through `**所有知识通过 search_knowledge.py 检索获取**`. Replace with:

```markdown
**知识来源**：

**Skills 模式**（`knowledge.mode == "skills"`，默认）：
- **API 用法与最佳实践**：`skills/ascendc-api-best-practices/references/`
- **硬件架构与规格**：`skills/ascendc-npu-arch/references/`
- **已知陷阱与精度问题**：`skills/ascendc-precision-debug/references/`
- **Tiling 策略与模式**：`skills/ascendc-tiling-design/references/`
- **Kernel 开发流程**：`skills/ascendc-kernel-develop-workflow/references/`
- **算子模板与示例**：`skills/ascendc-custom-op-template/references/`
- **API 白名单与签名**：`teams/ascendc-fusion-ops-team/references/api_reference/{950,910b}/`
- **编码规范与工程结构**：`teams/ascendc-fusion-ops-team/references/conventions/{950,910b,common}/`
- **算子卡片**：`teams/ascendc-fusion-ops-team/references/operator_cards/{name}.md`（按需单读）
- **API 签名查询**：`$ASCEND_HOME_PATH/include/` 下 Grep SDK 头文件

子 Agent 按需自行 Read 相关 skill references 目录下的文件。MasterAgent 不主动注入知识。

**Repo 模式**（`knowledge.mode == "repo"`）：
通过 `search_knowledge.py` 按需语义检索：
```bash
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "{查询关键词}" \
    --platform "{PLATFORM}" \
    --budget {TOKEN_BUDGET} \
    --index-path {repo_path}/knowledge_index.json \
    --notes-base {repo_path}
```
MasterAgent 检索后注入子 Agent prompt。详见 workflow 文件中每个 Step 的注入模板。
```

- [ ] **Step 6: Rewrite 知识回流 section (lines ~232-258)**

Prefix the entire section with `**仅 Repo 模式**（`knowledge.mode == "repo"`）：` and update paths to use `{repo_path}`:

```markdown
### 知识回流（仅 Repo 模式）

> **仅当 `knowledge.mode == "repo"` 时执行。** Skills 模式下跳过此步骤。

（keep existing content but replace `docs/knowledge/notes` with `{repo_path}/notes` and `docs/knowledge/knowledge_index.json` with `{repo_path}/knowledge_index.json`）
```

- [ ] **Step 7: Update 调度协议 - 知识注入 (line ~277)**

Replace the `**知识注入**` paragraph with:

```markdown
**知识来源**：
- **Skills 模式**：子 Agent 自行 Read 相关 `skills/*/references/` 下的文件。MasterAgent 在 dispatch 时告知目标平台和 skill 路径。
- **Repo 模式**：MasterAgent 调用 search_knowledge.py 检索相关知识，在 dispatch 时将检索结果注入子 agent prompt。详见 workflow 文件中每个 Step 的注入模板。
```

- [ ] **Step 8: Update 知识注入时机 (lines ~317-321)**

Replace with conditional version:

```markdown
### 知识来源
**Skills 模式**：子 Agent 按需自行 Read：
- **设计阶段**：`skills/ascendc-npu-arch/references/`、`skills/ascendc-tiling-design/references/`
- **实现阶段**：`skills/ascendc-api-best-practices/references/`、`skills/ascendc-kernel-develop-workflow/references/`、`references/conventions/`、`references/api_reference/`
- **调试阶段**：`skills/ascendc-precision-debug/references/`、`references/api_reference/`
- **咨询模式**：按问题类型 Read 对应 skill references

**Repo 模式**：MasterAgent 调用 search_knowledge.py：
- **设计阶段（Step 2.1）**：查询硬件约束、陷阱、API 索引
- **实现阶段（Step 3）**：筛选相关条目注入 implementer
- **调试阶段**：查询 pitfalls、hardware、API 信息并全量注入 debugger
- **咨询模式（模式 3）**：检索后回答用户问题
```

- [ ] **Step 9: Update 关键规则**

Rule 2 — replace with:
```markdown
2. **知识加载**：Skills 模式下子 Agent 自行 Read `skills/*/references/` 获取知识，MasterAgent 不主动注入；Repo 模式下 MasterAgent 调用 search_knowledge.py 主动注入。
```

Rule 10 — change `通过 search_knowledge.py 检索 api_whitelist、hardware、pitfalls 等知识` to:
```
通过 Read skill references 或 search_knowledge.py（按 knowledge.mode）获取文档依据
```

Rule 14 — replace with:
```markdown
14. **知识加载方式取决于模式**：Skills 模式下子 Agent 自行 Read skill references；Repo 模式下 MasterAgent 已注入知识，子 Agent 不需要自行搜索。
```

Rule 16 — replace with:
```markdown
16. **调试修复后必须回流知识（仅 Repo 模式）**：knowledge.mode == "repo" 时，compile_debugger 或 precision_debugger 修复成功后，MasterAgent 必须执行 reflux.py。Skills 模式下跳过。
```

- [ ] **Step 10: Update 模式流程表 (line ~182)**

Change `docs/knowledge/notes/process/process_cards.md` to `teams/ascendc-fusion-ops-team/references/process/process_cards.md`.

- [ ] **Step 11: Update 调试 Step 2.5 (lines ~218-225)**

Replace with conditional:
```markdown
**Step 2.5：知识加载（调试前）**

**Skills 模式**：precision_debugger 自行 Read：
- `skills/ascendc-precision-debug/references/common-traps.md`（已知陷阱）
- `skills/ascendc-npu-arch/references/npu-arch-guide.md`（硬件约束）
- `teams/ascendc-fusion-ops-team/references/api_reference/{platform}/api_whitelist*.md`（API 校验）

**Repo 模式**：MasterAgent 调用 search_knowledge.py 检索 pitfalls + hardware 并注入。
```

- [ ] **Step 12: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "refactor: rewrite CLAUDE.md with dual-mode knowledge source (skills/repo)"
```

---

### Task 5: Rewrite Workflow Files

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md`

- [ ] **Step 1: Read all three workflow files**

- [ ] **Step 2: Bulk replace `docs/knowledge/notes/` paths in all three files**

These paths have been moved to `references/` and are the same in both modes:

```bash
cd /tmp/pr-trim
# In all workflow files, replace docs/knowledge/notes/ paths with references/ paths
for f in teams/ascendc-fusion-ops-team/references/workflows/*.md; do
  sed -i 's|docs/knowledge/notes/conventions/|teams/ascendc-fusion-ops-team/references/conventions/|g' "$f"
  sed -i 's|docs/knowledge/notes/api_reference/|teams/ascendc-fusion-ops-team/references/api_reference/|g' "$f"
  sed -i 's|docs/knowledge/notes/operator_cards/|teams/ascendc-fusion-ops-team/references/operator_cards/|g' "$f"
  sed -i 's|docs/knowledge/notes/knowledge_cards/|teams/ascendc-fusion-ops-team/references/knowledge_cards/|g' "$f"
done
```

- [ ] **Step 3: Wrap search_knowledge.py blocks with mode conditional**

For each `search_knowledge.py` call block in all three files, wrap it:

```markdown
**Skills 模式**：子 Agent 自行 Read 相关 skill references（见知识来源映射表）。

**Repo 模式**：
```bash
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "..." --platform "{PLATFORM}" --budget N \
    --index-path {repo_path}/knowledge_index.json \
    --notes-base {repo_path}
```

Also update all `docs/knowledge/knowledge_index.json` to `{repo_path}/knowledge_index.json` and `docs/knowledge` (as notes-base) to `{repo_path}`.

- [ ] **Step 4: Wrap reflux/build_index blocks with mode conditional**

In `new_operator.md`, wrap the reflux section (around lines 1075-1090):
```markdown
**仅 Repo 模式**（`knowledge.mode == "repo"`）：
（existing reflux.py and build_index.py commands with paths updated to {repo_path}）

**Skills 模式**：跳过知识回流。
```

- [ ] **Step 5: Add knowledge source mapping table to each workflow**

Near the top of each workflow file, after the intro, add:

```markdown
### 知识来源映射（Skills 模式）

| 知识类别 | Skill 路径 |
|---------|-----------|
| API 用法 | `skills/ascendc-api-best-practices/references/` |
| 硬件约束 | `skills/ascendc-npu-arch/references/` |
| 已知陷阱 | `skills/ascendc-precision-debug/references/` |
| Tiling 策略 | `skills/ascendc-tiling-design/references/` |
| 开发规范 | `skills/ascendc-kernel-develop-workflow/references/` |
| 算子模板 | `skills/ascendc-custom-op-template/references/` |
| API 签名 | `$ASCEND_HOME_PATH/include/` (Grep SDK 头文件) |
```

- [ ] **Step 6: Replace `{从 search_knowledge.py 结果提取的...}` placeholders**

In `new_operator.md`, these injection placeholders (lines ~496-509, ~1001-1010) need to be wrapped:

```markdown
**Skills 模式**：子 Agent 自行 Read 上述 skill references 获取知识。

**Repo 模式**：
{从 search_knowledge.py 结果提取的关键条目}
{从 search_knowledge.py 结果提取的通用约束}
```

- [ ] **Step 7: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/
git commit -m "refactor: rewrite workflows with dual-mode knowledge source"
```

---

### Task 6: Rewrite Agent Prompts

**Files:**
- Modify: All 10 files in `agents/ascendc-fusion-ops/`

Every agent has a `### PLATFORM_DIR 说明` block mapping to `docs/knowledge/{950,910b}/`. This needs to become a dual-mode block.

- [ ] **Step 1: Read each agent file to understand its PLATFORM_DIR usage**

- [ ] **Step 2: Replace PLATFORM_DIR block in all agents**

In every agent file, find the block:
```markdown
### PLATFORM_DIR 说明
- ascend950: `docs/knowledge/950/`（含 `regbase/` 和 `dag/` 子目录）
- ascend910b: `docs/knowledge/910b/`
```

Replace with:
```markdown
### 知识来源

**Skills 模式**（`knowledge.mode == "skills"`，默认）：
- API 用法：`skills/ascendc-api-best-practices/references/`
- 硬件架构：`skills/ascendc-npu-arch/references/`
- 已知陷阱：`skills/ascendc-precision-debug/references/`
- API 白名单：`teams/ascendc-fusion-ops-team/references/api_reference/{950,910b}/`
- 编码规范：`teams/ascendc-fusion-ops-team/references/conventions/{950,910b,common}/`
- API 签名：`$ASCEND_HOME_PATH/include/`（Grep SDK 头文件）

**Repo 模式**（`knowledge.mode == "repo"`）：
- ascend950: `{repo_path}/notes/` 下按 `950-regbase` 平台检索
- ascend910b: `{repo_path}/notes/` 下按 `910b-membase` 平台检索
- 知识由 MasterAgent 通过 search_knowledge.py 注入 Task prompt
```

- [ ] **Step 3: Replace `${PLATFORM_DIR}/` file references in each agent**

For each agent, replace platform-specific file references. The mapping:

| Old PLATFORM_DIR path | Skills mode replacement |
|----------------------|----------------------|
| `${PLATFORM_DIR}/regbase/api_whitelist.md` | `teams/ascendc-fusion-ops-team/references/api_reference/950/api_whitelist_regbase.md` |
| `${PLATFORM_DIR}/api_whitelist.md` (910b) | `teams/ascendc-fusion-ops-team/references/api_reference/910b/api_whitelist.md` |
| `${PLATFORM_DIR}/regbase/api_reference.md` | `teams/ascendc-fusion-ops-team/references/api_reference/950/api_reference_regbase.md` |
| `${PLATFORM_DIR}/api_reference.md` (910b) | `teams/ascendc-fusion-ops-team/references/api_reference/910b/api_reference.md` |
| `${PLATFORM_DIR}/api_reference_host.md` | `teams/ascendc-fusion-ops-team/references/api_reference/{platform}/api_reference_host.md` |
| `${PLATFORM_DIR}/api_reference_sync.md` | `teams/ascendc-fusion-ops-team/references/api_reference/{platform}/api_reference_sync.md` |
| `${PLATFORM_DIR}/dag/api_reference.md` | `teams/ascendc-fusion-ops-team/references/api_reference/950/api_reference_dag.md` |
| `${PLATFORM_DIR}/hardware_spec.md` | `skills/ascendc-npu-arch/references/npu-arch-guide.md` |
| `${PLATFORM_DIR}/regbase/pitfalls_*.md` | `skills/ascendc-precision-debug/references/common-traps.md` |
| `${PLATFORM_DIR}/pitfalls_*.md` (910b) | `skills/ascendc-precision-debug/references/common-traps.md` |
| `${PLATFORM_DIR}/coding_conventions.md` | `teams/ascendc-fusion-ops-team/references/conventions/{platform}/coding_conventions.md` |
| `${PLATFORM_DIR}/op_structure_guide*.md` | `teams/ascendc-fusion-ops-team/references/conventions/{platform}/op_structure_guide*.md` |
| `${PLATFORM_DIR}/ops_math_build_guide.md` | `skills/ascendc-custom-op-template/references/build-deploy-guide.md` |
| `${PLATFORM_DIR}/tiling_checklist.md` | `skills/ascendc-tiling-design/references/` |
| `docs/knowledge/INDEX.md` | Delete reference (no longer needed) |
| `docs/knowledge/common/operator_classification.md` | `teams/ascendc-fusion-ops-team/references/knowledge_cards/operator_classification_common.md` |

Apply per agent. Each agent has different usage patterns — read each file and apply the appropriate replacements.

Note: For Repo mode, add a note: "Repo 模式下由 MasterAgent 注入对应知识，路径由 search_knowledge.py 自动解析。"

- [ ] **Step 4: Update `docs/knowledge/` table row in each agent**

Each agent has:
```
| `docs/knowledge/` | 知识文件根目录... |
```
Replace with:
```
| `skills/*/references/` | 知识文件（Skills 模式）；Repo 模式使用 {repo_path} |
```

- [ ] **Step 5: Remove or update knowledge_match.py references**

Several agents mention `knowledge_match.py` in S3 HARD-GATE. Replace with mode-conditional:
```
- [ ] Skills 模式：已 Read 相关 skill references
- [ ] Repo 模式：已确认 MasterAgent 注入了知识
```

- [ ] **Step 6: Update designer.md operator_cards path**

Change `docs/knowledge/notes/operator_cards/{ref_op}.md` to `teams/ascendc-fusion-ops-team/references/operator_cards/{ref_op}.md`.

- [ ] **Step 7: Update designer.md search_knowledge.py call**

Wrap the search_knowledge call (line ~202) with mode conditional.

- [ ] **Step 8: Commit**

```bash
git add agents/ascendc-fusion-ops/
git commit -m "refactor: rewrite agent prompts with dual-mode knowledge source"
```

---

### Task 7: Regenerate agent.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/agent.md`

- [ ] **Step 1: Regenerate**

```bash
cd /tmp/pr-trim
python scripts/fusion_ops/gen_agent_md.py
```

If `gen_agent_md.py` fails (e.g., missing deps), manually copy CLAUDE.md content and apply the headless adaptations per the script's logic.

- [ ] **Step 2: Verify no stale references**

```bash
grep -c "docs/knowledge/notes" teams/ascendc-fusion-ops-team/agent.md
grep -c "PLATFORM_DIR" teams/ascendc-fusion-ops-team/agent.md
```
Expected: Both return 0 (or only in Repo mode context).

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/agent.md
git commit -m "chore: regenerate agent.md"
```

---

### Task 8: Clean Up and Verify

- [ ] **Step 1: Grep for stale references**

```bash
cd /tmp/pr-trim
echo "=== docs/knowledge/notes (should be 0 outside repo-mode blocks) ==="
grep -rn "docs/knowledge/notes" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" | grep -v "repo_path\|repo 模式\|Repo 模式\|knowledge.mode.*repo\|superpowers/" | head -20

echo "=== PLATFORM_DIR (should be 0 outside repo-mode blocks) ==="
grep -rn 'PLATFORM_DIR' teams/ agents/ --include="*.md" | grep -v "repo_path\|repo 模式\|Repo 模式\|knowledge.mode.*repo" | head -20

echo "=== docs/knowledge/ without notes/ ==="
grep -rn "docs/knowledge/" teams/ agents/ --include="*.md" | grep -v "repo_path\|repo 模式\|Repo 模式\|knowledge.mode.*repo\|superpowers/" | head -20
```

- [ ] **Step 2: Fix any remaining stale references**

For each hit from Step 1, update or wrap with mode conditional.

- [ ] **Step 3: Commit fixes if any**

```bash
git add -A
git commit -m "fix: clean up remaining stale knowledge path references"
```

---

### Task 9: Push and Verify PR Impact

- [ ] **Step 1: Check final stats**

```bash
cd /tmp/pr-trim
git diff upstream/master --stat | tail -1
git diff upstream/master --name-only | wc -l
```
Expected: ~160 files, ~44K lines.

- [ ] **Step 2: Force push**

```bash
git push origin pr/ascendc-fusion-ops --force
```

- [ ] **Step 3: Clean up worktree**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree remove /tmp/pr-trim
```

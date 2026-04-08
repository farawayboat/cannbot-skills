# UX Improvement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve user onboarding for the ascendc-fusion-ops-team — move Quick Start to the top of README, add capability overview and usage examples, support custom repo selection for new operators.

**Architecture:** Restructure README.md (reorder sections + add new content), delete redundant quickstart.md, extend config schema and workflow to support custom repos.

**Tech Stack:** Markdown, Bash (configure.sh), YAML (config)

---

### Task 1: Rewrite README.md — structure and Quick Start

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/README.md`

- [ ] **Step 1: Rewrite README with new section order**

Replace the entire `teams/ascendc-fusion-ops-team/README.md` with the new structure. The key changes:

1. Keep the one-line intro (line 1-3)
2. Insert **Quick Start** immediately after intro (3-step minimal version)
3. Insert **System Capabilities** table (5 modes)
4. Insert **Usage Examples** section with "what to say" guide, 4 scenario examples, full input template (from quickstart.md), and FAQ (merged from quickstart.md + 2 new entries)
5. Then the **Table of Contents** (updated to reflect new sections)
6. Then all existing sections in original order (architecture through environment), but **remove the old "Quick Start" section** (lines 300-353)
7. Update the directory tree in "System Architecture" to remove `quickstart.md` line

New content to insert after the intro:

```markdown
## Quick Start

```bash
cd teams/ascendc-fusion-ops-team
claude   # or opencode
```

Then describe your operator:

```
Help me implement a leaky_relu operator on ascend950, supporting fp16/fp32/bf16, with configurable alpha
```

The system automatically enters a 5-stage pipeline: requirement analysis + design + implementation + validation + summary.

> First time setup? See [Environment Setup Guide](references/setup/setup_guide.md).

---

## System Capabilities

| Mode | You can say | System behavior |
|------|------------|----------------|
| **New operator** | "Help me implement XXX operator" | Full 5-stage automated pipeline |
| **Debug/Fix** | "Compilation error: xxx" | Dispatches specialized debug Agent |
| **Analysis** | "What tiling strategy should I use?" | Queries knowledge base and responds |
| **Modify operator** | "Add bf16 support to XXX" | Reads existing code, incremental changes |
| **Simulation/Tuning** | `/cannsim xxx` `/perf-tuning xxx` | Runs simulation or performance analysis |

---

## Usage Examples

You only need to describe your requirement in natural language. The system will guide you to fill in missing information.

**Minimal input:** `Help me implement a leaky_relu operator`
**Complete input:** Provide operator name + platform + dtype + formula + constraints (skips requirement confirmation, goes directly to design)

### Scenario Examples

**New simple operator:**
```
Help me implement a mish operator on ascend950, supporting fp16/fp32
```
System enters 5-stage pipeline: analyzes requirements, designs architecture, generates code, validates and tests.

**New fusion operator (complete input):**
```
● Operator name: rmsnorm_dynamic_mx_quant
  Formula: y_norm = x / sqrt(mean(x²) + epsilon) * gamma; y = mxfp8_e4m3_quantize(y_norm, block_size=32)
  Platform: ascend950
  kernel_mode: regbase
  Inputs:
    - x, required, bf16, shape [M, K] (K is hidden_size)
    - gamma, required, bf16, shape [K] (RmsNorm learnable scale)
  Outputs:
    - y, required, uint8 (mxfp8 E4M3 encoded), shape same as x
    - scale, required, fp32, shape [M, ceil(K/32)] (per-block dynamic scale)
  Attributes: epsilon, float, default 1e-6
  Data scale: full-load
  Constraints:
    - Normalization: per-row along last dimension
    - Quantization: mxfp8 E4M3, block_size=32, dynamic scale
```
Complete input skips requirement collection and goes directly to architecture design.

**Debug/Fix:**
```
leaky_relu compilation error: error: no matching function for call to 'DoTiling'
```
System dispatches compile_debugger to locate root cause and fix code directly.

**Analysis/Consultation:**
```
In ascend950 regbase paradigm, what tiling strategy should I use for a Gather operator?
```
System queries knowledge base and returns analysis with documentation references.

### Advanced: Complete Input Template

```
● Operator name: <name, e.g. mish>
  Formula: <math expression, e.g. y = x * tanh(ln(1 + exp(x)))>
  Platform: ascend950 | ascend910b
  kernel_mode: regbase | dag | membase
  Inputs: <name, required/optional, dtype range>
  Outputs: <name, required/optional, dtype constraint>
  Attributes: <attribute list, or "none">
  Data scale: <full-load / non-full-load / both>
  Constraints:
    - <precision constraints>
    - <numerical stability requirements>
    - <tiling strategy requirements>
```

---

## FAQ

**Q: How to choose kernel_mode?**
- `regbase`: Suitable for element-wise operators, simple programming model, recommended for ascend950
- `dag`: Suitable for simple elementwise with 1-3 Vec operations, ascend950 only, framework handles scheduling
- `membase`: For operators needing fine-grained memory management, ascend910b

**Q: What's the difference between 910b and 950?**
- 910b uses AIC/AIV dual-core architecture, note data transfer path differences
- 950 uses unified register architecture (regbase/dag/membase), larger UB capacity

**Q: Compilation can't find build.sh?**
Confirm ops-* repo exists in the parent directory of workspace, and the repo contains build.sh.

**Q: Precision test keeps failing?**
Check `failure_type` in precision_report.json:
- `env_error`: Environment issue, check CANN and SoC config
- `compile_error`: Compilation issue, check build.sh output
- `precision_mismatch`: Algorithm issue, system auto-enters precision debug loop (up to 10 rounds)

**Q: Can I use my own private repository?**
Yes. When creating a new operator, the system will ask you to choose a target repo. You can select a pre-configured custom repo or provide a git URL + branch to clone on the spot. See `config.yaml` for custom_repos configuration.

**Q: First time — what's the minimum I need?**
CANN Toolkit installed + at least one operator repository (official ops-* or your own custom repo). See [Environment Setup Guide](references/setup/setup_guide.md) for details.
```

The directory tree in "System Architecture" section — change line 57-58 from:
```
│       ├── quickstart.md              # Quick start guide
```
to remove this line entirely.

The old "Quick Start" section (lines 300-353) is removed entirely.

- [ ] **Step 2: Review the rewritten README**

Read the file end-to-end, check:
- Quick Start appears within first 20 lines of content
- All internal anchor links in TOC resolve
- No references to quickstart.md remain
- Original sections (architecture through environment) are intact

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/README.md
git commit -m "feat: restructure README — move Quick Start to top, add capabilities and examples"
```

---

### Task 2: Delete quickstart.md

**Files:**
- Delete: `teams/ascendc-fusion-ops-team/references/quickstart.md`

- [ ] **Step 1: Verify no other references to quickstart.md**

```bash
cd /mnt/workspace/code/opensource_skill
grep -r "quickstart.md" teams/ascendc-fusion-ops-team/ --include="*.md" --include="*.py" --include="*.sh" --include="*.yaml"
```

Expected: only the old README reference (already removed in Task 1). If other references found, update them first.

- [ ] **Step 2: Delete the file**

```bash
git rm teams/ascendc-fusion-ops-team/references/quickstart.md
```

- [ ] **Step 3: Commit**

```bash
git commit -m "chore: remove redundant quickstart.md (content merged into README)"
```

---

### Task 3: Extend config.example.yaml with custom_repos

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/setup/config.example.yaml`

- [ ] **Step 1: Add custom_repos section**

Append the following after the existing `direct_invoke` block (after line 31):

```yaml

# Custom operator repositories (optional)
# Add your own repos here, or configure interactively via ./references/setup/configure.sh
# custom_repos:
#   my_ops:
#     path: my-private-ops            # Relative to workspace_root, or absolute path
#     url: https://gitcode.com/user/my-ops.git   # Optional, records origin
#     branch: dev                     # Optional, records branch
```

- [ ] **Step 2: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/setup/config.example.yaml
git commit -m "feat: add custom_repos example to config template"
```

---

### Task 4: Extend configure.sh with custom repo setup

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/setup/configure.sh`

- [ ] **Step 1: Add custom repo collection loop**

Insert the following after line 99 (after the `YAML` heredoc closing but before the final echo block). The new code collects custom repos interactively, then appends them to config.yaml:

```bash
# --- 3. Custom repos (optional) ---

echo ""
echo "自定义算子仓库配置（可选，直接回车跳过）"
echo ""

CUSTOM_REPOS=""
while true; do
    read -rp "自定义仓库名称 (直接回车结束): " REPO_NAME
    if [ -z "$REPO_NAME" ]; then
        break
    fi
    read -rp "  仓库路径 (相对于 workspace_root): " REPO_PATH
    read -rp "  Git URL (可选，直接回车跳过): " REPO_URL
    read -rp "  分支 (可选，直接回车跳过): " REPO_BRANCH
    CUSTOM_REPOS="${CUSTOM_REPOS}  ${REPO_NAME}:\n    path: ${REPO_PATH}\n"
    if [ -n "$REPO_URL" ]; then
        CUSTOM_REPOS="${CUSTOM_REPOS}    url: \"${REPO_URL}\"\n"
    fi
    if [ -n "$REPO_BRANCH" ]; then
        CUSTOM_REPOS="${CUSTOM_REPOS}    branch: \"${REPO_BRANCH}\"\n"
    fi
    echo "  ✓ 已添加 $REPO_NAME"
    echo ""
done

if [ -n "$CUSTOM_REPOS" ]; then
    cat >> "$CONFIG_FILE" << CUSTOM

# Custom operator repositories
custom_repos:
$(echo -e "$CUSTOM_REPOS")
CUSTOM
fi
```

- [ ] **Step 2: Test the script manually**

```bash
cd /mnt/workspace/code/opensource_skill/teams/ascendc-fusion-ops-team
# Dry run: enter values, then check config.yaml for custom_repos section
bash references/setup/configure.sh
cat config.yaml
```

Verify: config.yaml contains `custom_repos:` section with entered values when custom repos are provided, and no `custom_repos:` section when skipped.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/setup/configure.sh
git commit -m "feat: add custom repo configuration to setup script"
```

---

### Task 5: Add repo selection to new_operator.md workflow

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

- [ ] **Step 1: Insert repo selection question in Step 1.1**

In `new_operator.md`, after question 3 (开发模式选择, around line 51) and before question 4 (输入输出 dtype), insert a new question. Renumber subsequent questions accordingly.

Insert after the "Kernel 直调" bullet (line 51):

```markdown
4. **目标代码仓库**（确认开发模式为"完整算子"后追问）：
   - **A) 官方仓库（默认）**：自动根据算子类别选择 ops-math/nn/cv/transformer
   - **B) 自定义仓库**：从 config.yaml 的 `custom_repos` 中选择已配置的仓库
   - **C) 克隆新仓库**：输入 git URL + 分支名，现场 clone 到 workspace_root 并自动追加到 config.yaml 的 `custom_repos`
   - 选择 A → 沿用现有 category→repo 映射逻辑
   - 选择 B → 列出 `custom_repos` 中所有仓库供用户选择，将选中的仓库路径作为 `repo`
   - 选择 C → AskUserQuestion 收集 git URL 和分支名 → 执行 `git clone -b <branch> <url>` 到 `{workspace_root}/` 下 → 将新仓库追加到 config.yaml 的 `custom_repos` → 将新仓库路径作为 `repo`
   - 选择 B/C 时，spec.json 的 `repo` 字段填写 custom_repos 的 key 值（如 `"my_ops"`）
```

Renumber old question 4 → 5, old 5 → 6.

Update the "第一批" header from "5 个问题" to "6 个问题".

Update the "第二批" question numbers: old 6→7, old 7→8, old 8→9.

- [ ] **Step 2: Verify numbering consistency**

Read the modified file and verify all question numbers are sequential (1-9), no duplicates, no gaps.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: add repo selection question to new operator workflow"
```

---

### Task 6: Update spec-guidelines.md repo field

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md`

- [ ] **Step 1: Expand repo field description**

In `spec-guidelines.md`, change line 12 from:

```markdown
| `repo` | string | 是 | 目标仓库（ops-math/ops-nn/ops-cv/ops-transformer） |
```

to:

```markdown
| `repo` | string | 是 | 目标仓库：官方仓库（ops-math/ops-nn/ops-cv/ops-transformer）或 config.yaml 中 custom_repos 的 key 值 |
```

- [ ] **Step 2: Update the category mapping table note**

After the category mapping table (around line 84), add:

```markdown

> 以上映射仅适用于官方仓库（选项 A）。用户选择自定义仓库（选项 B/C）时，`repo` 字段填写 custom_repos 的 key 值，不受类别限制。
```

- [ ] **Step 3: Update the spec.json example**

The existing example on line 136 shows `"repo": "ops-math"`. Add a comment in the surrounding text noting that custom repo keys are also valid values. After the example JSON block (after line 178), add:

```markdown

> `repo` 字段也支持自定义仓库的 key 值（如 `"my_ops"`），对应 config.yaml 中 `custom_repos.my_ops.path` 指定的仓库路径。
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md
git commit -m "feat: extend repo field to support custom repos in spec guidelines"
```

---

### Task 7: Update CLAUDE.md repo-related descriptions

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`

- [ ] **Step 1: Check if CLAUDE.md needs updates**

Search for repo-related hardcoded descriptions in CLAUDE.md:

```bash
grep -n "ops-math\|ops-nn\|ops-cv\|ops-transformer\|目标代码仓库\|不覆盖现有" teams/ascendc-fusion-ops-team/CLAUDE.md
```

Review each match. Only update lines that would be incorrect with custom repos.

- [ ] **Step 2: Update config.yaml description in the project resources table**

If the project resources table references config.yaml content, add a note that `custom_repos` is now supported.

In the `config.example.yaml` 示例 section within CLAUDE.md (if it exists), or in the 路径约定 section, add after the line about `{workspace_root}`:

```markdown
- 自定义仓库通过 `config.yaml` 的 `custom_repos` 字段配置，路径规则同 `repos`
```

- [ ] **Step 3: Regenerate agent.md**

Per CLAUDE.md rule #12, run:

```bash
python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git add teams/ascendc-fusion-ops-team/AGENT.md 2>/dev/null || true
git commit -m "docs: update CLAUDE.md with custom_repos support"
```

---

### Task 8: Final verification

- [ ] **Step 1: Verify no dangling references to quickstart.md**

```bash
cd /mnt/workspace/code/opensource_skill
grep -r "quickstart" teams/ascendc-fusion-ops-team/ --include="*.md" --include="*.sh" --include="*.yaml" --include="*.py"
```

Expected: zero matches.

- [ ] **Step 2: Verify README structure**

```bash
grep "^## " teams/ascendc-fusion-ops-team/README.md
```

Expected output should show Quick Start and System Capabilities near the top, before the architecture sections.

- [ ] **Step 3: Verify config.example.yaml is valid YAML**

```bash
python3 -c "import yaml; yaml.safe_load(open('teams/ascendc-fusion-ops-team/references/setup/config.example.yaml'))" && echo "YAML valid"
```

Expected: "YAML valid"

- [ ] **Step 4: Verify all modified files are committed**

```bash
git status
```

Expected: clean working tree.

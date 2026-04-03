# Kernel Direct Invoke Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a "Kernel Direct Invoke" sub-option to Mode 1 (New Operator) in ascendc-fusion-ops-team, enabling single `.asc` file projects that compile and run directly via `<<<>>>` kernel launch syntax.

**Architecture:** Template-based skeleton generation (MasterAgent reads `.tpl` files, does `{{var}}` string replacement, writes output) + a new standalone workflow file (`kernel_direct_invoke.md`) with D-prefixed Step numbering. Reuses existing spec/design/knowledge flows, replaces only code generation and build/test steps.

**Tech Stack:** Markdown (workflow/prompts), Bash (build.sh), CMake (ASC compilation), Python (gen_data/verify_result templates), AscendC (.asc kernel skeletons)

**Spec:** `docs/superpowers/specs/2026-04-01-kernel-direct-invoke-mode-design.md`

---

## File Structure

### New Files (9 templates + 1 workflow)

| File | Responsibility |
|------|---------------|
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/CMakeLists.txt.tpl` | CMake project template with `{{op_name}}` and `{{npu_arch}}` params |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/build.sh.tpl` | Build/run wrapper with `--run`, `--clean` flags |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/data_utils.h` | ReadFile/WriteFile utilities (copied from probe reference) |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts/gen_data.py.tpl` | Test data generation framework |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts/verify_result.py.tpl` | Precision verification framework |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/950_regbase.asc.tpl` | Regbase kernel skeleton (SetFlag/WaitFlag sync) |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/950_dag.asc.tpl` | DAG kernel skeleton (OpDag framework) |
| `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/910b_membase.asc.tpl` | Membase kernel skeleton (TPipe/TQue) |
| `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | Complete D1-D8 workflow with inline dispatch |

### Modified Files (4)

| File | Change |
|------|--------|
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | Add direct invoke sub-option to Mode 1, add to mode flow table |
| `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | Add branch point after platform confirmation in Step 1.1 |
| `teams/ascendc-fusion-ops-team/references/setup/config.example.yaml` | Add optional `direct_invoke.output_dir` field |
| `teams/ascendc-fusion-ops-team/agent.md` | Regenerate from CLAUDE.md via gen_agent_md.py |

---

## Task Dependency Graph

```
Task 1 (infra templates) ──┐
Task 2 (.asc skeletons) ───┤
Task 3 (script templates) ─┼──► Task 4 (workflow) ──► Task 5 (CLAUDE.md) ──► Task 6 (new_operator.md) ──► Task 7 (config + agent.md) ──► Task 8 (verify)
```

Tasks 1-3 are independent and can run in parallel. Task 4 depends on all templates existing. Tasks 5-7 are sequential (each modifies files that downstream tasks reference).

---

### Task 1: Infrastructure Templates (CMakeLists + build.sh + data_utils.h)

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/CMakeLists.txt.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/build.sh.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/data_utils.h`

- [ ] **Step 1: Create template directory structure**

```bash
mkdir -p teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts
mkdir -p teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton
```

- [ ] **Step 2: Create CMakeLists.txt.tpl**

Write to `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/CMakeLists.txt.tpl`:

```cmake
cmake_minimum_required(VERSION 3.16)
find_package(ASC REQUIRED)
project({{op_name}} LANGUAGES ASC CXX)

add_executable({{op_name}} {{op_name}}.asc)
target_compile_options({{op_name}} PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch={{npu_arch}}>
)
```

Reference: `teams/ascendc-ops-dev-team/ops/add_rms_norm/probe/probe_bf16/CMakeLists.txt` — same structure but with hardcoded values.

- [ ] **Step 3: Create build.sh.tpl**

Write full `build.sh.tpl` with:
- `--run` flag: build then execute binary
- `--clean` flag: remove build directory
- `-j[N]` flag: parallel build threads (default: auto-detect from `/proc/cpuinfo`, cap at 8)
- Binary check after build: `build/{{op_name}}` must exist
- Arg parsing via `while [[ $# -gt 0 ]]` + `case` statement

The spec shows the outline at §3.4. Fill in the complete `# ... 参数解析 ...` placeholder with real parsing code. Reference `teams/ascendc-ops-dev-team/ops/add_rms_norm/build.sh` for parsing style (but much simpler — no `--soc`, no `--pkg`, no UT/ST).

- [ ] **Step 4: Copy data_utils.h from reference probe**

```bash
cp teams/ascendc-ops-dev-team/ops/add_rms_norm/probe/probe_bf16/data_utils.h \
   teams/ascendc-fusion-ops-team/references/templates/direct_invoke/data_utils.h
```

Strip the Huawei copyright header (this is an internal template, not a redistributed file).

- [ ] **Step 5: Verify all 3 files exist**

```bash
ls -la teams/ascendc-fusion-ops-team/references/templates/direct_invoke/
```

Expected: `CMakeLists.txt.tpl`, `build.sh.tpl`, `data_utils.h`

- [ ] **Step 6: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/templates/direct_invoke/
git commit -m "feat: add infrastructure templates for kernel direct invoke mode"
```

---

### Task 2: Kernel Skeleton Templates (3 .asc.tpl files)

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/950_regbase.asc.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/950_dag.asc.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/910b_membase.asc.tpl`

Each `.asc.tpl` is a complete, independent skeleton with 6 Sections. They share Sections 1, 5, 6 verbatim but differ in Sections 3-4.

- [ ] **Step 1: Create 950_regbase.asc.tpl**

Write the complete skeleton. Key characteristics:
- Section 3: Kernel class uses `LocalMemAllocator` for UB, `DataCopyPad` + manual `SetFlag`/`WaitFlag` synchronization
- Section 4: `__global__ __vector__` entry, manual tiling struct copy from GM

Reference implementation: `teams/ascendc-ops-dev-team/ops/add_rms_norm/probe/probe_bf16/add_rms_norm_bf16.asc` — this IS a 950 regbase probe. Use its exact structure as the template, replacing concrete types/logic with `// TODO: implementer fills` placeholders.

The spec §3.5 shows the shared skeleton code. Section 5 (KernelCall) and Section 6 (main) are verbatim from the spec. Section 2 (TilingData struct) uses `{{OpName}}TilingData` with TODO placeholder.

- [ ] **Step 2: Create 910b_membase.asc.tpl**

Key differences from regbase:
- Section 3: Kernel class uses `TPipe` + `TQue<QuePosition::VECIN/VECOUT>` for buffer management, `DataCopy` + `EnQue/DeQue` pattern
- Section 4: `__global__ __vector__` entry (same modifier as regbase), tiling from GM

Reference: `docs/knowledge/910b/` knowledge files for membase API patterns. No direct probe reference exists for 910b, so construct from knowledge + the regbase probe structure.

- [ ] **Step 3: Create 950_dag.asc.tpl**

Key differences from regbase:
- Section 3: Kernel class extends DAG framework — uses `OpDag` base class, declares compute graph rather than manual sync
- Section 4: `__global__ __aicore__` entry (NOT `__vector__`), tiling uses `ElewiseBaseTiling`

Reference: `docs/knowledge/950/dag/` knowledge files for DAG framework patterns.

- [ ] **Step 4: Verify all 3 skeletons have correct template variables**

```bash
grep -c '{{op_name}}\|{{OpName}}\|{{npu_arch}}' \
  teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/*.asc.tpl
```

Each file should contain at least 5+ `{{OpName}}` and 2+ `{{op_name}}` occurrences. No `{{npu_arch}}` in .asc files (that's only in CMakeLists.txt.tpl).

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/templates/direct_invoke/kernel_skeleton/
git commit -m "feat: add kernel skeleton templates for 3 platform modes"
```

---

### Task 3: Script Templates (gen_data.py.tpl + verify_result.py.tpl)

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts/gen_data.py.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts/verify_result.py.tpl`

- [ ] **Step 1: Create gen_data.py.tpl**

Write per spec §3.6. Add `{{OpName}}` in the docstring. The body is all TODO placeholders — tester agent fills the actual math. Include the `os.makedirs` calls, `np.random.seed(42)`, and clear section markers.

- [ ] **Step 2: Create verify_result.py.tpl**

Write per spec §3.7. The `CHECKS` list and `verify_one()` function are complete code (not TODO). Only the CHECKS list entries are TODO for tester to fill. Include `{{OpName}}` in docstring and banner.

- [ ] **Step 3: Verify template variables**

```bash
grep '{{OpName}}' teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts/*.tpl
```

Each should have at least 1 `{{OpName}}` occurrence.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/templates/direct_invoke/scripts/
git commit -m "feat: add gen_data and verify_result script templates"
```

---

### Task 4: Workflow File (kernel_direct_invoke.md)

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`

This is the most complex deliverable. It must be a standalone workflow (MasterAgent reads only this file) with D-prefixed Steps and inline dispatch information.

- [ ] **Step 1: Write kernel_direct_invoke.md**

Structure per spec §6.1. The file must include:

1. **Header**: Title, applicable conditions, explicit "do not execute" list (Step 2.2, 2.3, gates post_plan/post_implement/post_compile/pre_test)
2. **Pre-requisite variables**: op_name, OpName, kernel_mode, PLATFORM_DIR, invoke_mode, output_dir. Include **output_dir 三级优先级**（spec §1.2）：用户消息 > config.yaml `direct_invoke.output_dir` > AskUserQuestion
3. **D1 (Spec)**: Reference new_operator.md Step 1, but include enough inline context for MasterAgent to execute without reading new_operator.md. Mention reading `references/guidelines/spec-guidelines.md`, gate post_spec.
4. **D2 (Design)**: Reference new_operator.md Step 2.1, mention parallel resource agents, Step B API query, Step 2.1b knowledge agent, gate post_design. Include reading `references/guidelines/design-guidelines.md`.
5. **D2.5 (Cross Review)**: Dispatch ascendc-fusion-ops-cross-reviewer (Sonnet).
6. **D3 (Plan)**: Simplified single-task plan. Read `references/guidelines/planning-guidelines.md` but generate simplified plan without Phase 1/Phase 2. Gate post_plan SKIPPED.
7. **D4 (Skeleton)**: MasterAgent reads `.tpl` files from `references/templates/direct_invoke/`, does `{{var}}` replacement, writes to `{output_dir}/{op_name}/`. List exact steps and npu_arch mapping table.
8. **D5 (Implementer)**: Full inline dispatch for ascendc-fusion-ops-implementer (Opus). Include the complete override directive from spec §4.2 (the "重要 - 直调模式" block). List all input paths, expected output, self-compile verification.
9. **D5.1 (Compile)**: MasterAgent runs `bash build.sh`, checks exit code + binary existence. On failure → dispatch ascendc-fusion-ops-compile-debugger with invoke_mode context.
10. **D6 (Tester)**: Full inline dispatch for ascendc-fusion-ops-tester (Sonnet). List input paths, precision thresholds, self-test verification.
11. **D7 (Precision Test)**: MasterAgent runs gen_data.py → build.sh --run → verify_result.py. Parse output for PASSED/FAILED.
12. **D7.1 (Debug Loop)**: Precision debugger dispatch with direct invoke command mapping. Knowledge agent for pitfalls. Max 10 rounds.
13. **D8 (Summary)**: Reference new_operator.md Step 5.

Key quality checks:
- Every dispatch must specify: agent name, model (Opus/Sonnet), input file paths, output file paths, key prompt points
- Every gate must be explicitly marked as "execute" or "skip"
- The "do not execute" list at the top must be complete

- [ ] **Step 2: Verify workflow completeness**

Check that all D-steps are present:

```bash
grep -c "^## D" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

Expected: 11 headers (D1, D2, D2.5, D3, D4, D5, D5.1, D6, D7, D7.1, D8).

Verify gate skip/retain list is complete:

```bash
grep -E "post_spec|post_design|post_plan|post_implement|post_compile|pre_test" \
  teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

Expected: `post_spec` and `post_design` marked "执行/execute", the other 4 marked "跳过/skip".

Verify no references to deleted dispatch-templates.md:

```bash
grep -i "dispatch-templates" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

Expected: 0 matches.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
git commit -m "feat: add kernel direct invoke workflow (D1-D8)"
```

---

### Task 5: Modify CLAUDE.md (Mode 1 Branch Point)

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md:55-57`

- [ ] **Step 1: Read current Mode 1 section**

Read `teams/ascendc-fusion-ops-team/CLAUDE.md` around lines 55-57 to see the exact current text for Mode 1.

- [ ] **Step 2: Update Mode 1 to include direct invoke sub-option**

Replace the current Mode 1 entry:

```markdown
### 模式 1：新建算子
**触发条件**："帮我实现 XXX 算子"、"开发一个 XXX 功能的算子"、"新建算子"
**流程**：Read `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`
```

With:

```markdown
### 模式 1：新建算子
**触发条件**："帮我实现 XXX 算子"、"开发一个 XXX 功能的算子"、"新建算子"
**子选项**：确认目标平台和 kernel_mode 后，追问开发模式：
  - **完整算子模式**（默认）→ Read `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`
  - **Kernel 直调模式**（生成单 .asc 文件，<<<>>> 直接编译运行）→ Read `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`
记录 `invoke_mode`：完整模式为 `"full"`，直调模式为 `"direct"`。
```

- [ ] **Step 3: Add `invoke_mode` to 术语约定 section**

In the 术语约定 section (near the top of CLAUDE.md), add:

```markdown
- 两种 invoke_mode：`"full"`（完整算子，输出算子包）、`"direct"`（kernel 直调，单 .asc 文件）
```

- [ ] **Step 4: Add direct invoke output path to 模式详细流程 table**

In the 模式详细流程（按需加载）table, add a new row:

```markdown
| Kernel 直调 | `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | 模式 1 中用户选择直调模式后 |
```

- [ ] **Step 5: Verify no broken references**

```bash
grep "kernel_direct_invoke" teams/ascendc-fusion-ops-team/CLAUDE.md
```

Expected: 2+ matches (Mode 1 section + flow table).

- [ ] **Step 6: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "feat: add kernel direct invoke sub-option to Mode 1 in CLAUDE.md"
```

---

### Task 6: Modify new_operator.md (Branch Point in Step 1.1)

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md:40-57`

- [ ] **Step 1: Read current Step 1.1 platform confirmation section**

Read `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` lines 38-60.

- [ ] **Step 2: Add development mode question after platform confirmation**

After the DAG framework question (currently question 2 in Step 1.1), add a new question:

```markdown
**开发模式选择**（确认平台和 kernel_mode 后追问）：
   - **完整算子模式（默认）**：生成 op_host + op_kernel + op_api 多文件结构，输出算子包
   - **Kernel 直调模式**：生成单 .asc 文件，<<<>>> 直接编译运行，无需 aclnn 接口
   - 选择"Kernel 直调" → 设置 `invoke_mode = "direct"`，MasterAgent 转到 Read `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`，**后续 Step 不再执行本文件**
```

Important: This must be clear that choosing direct invoke **exits** new_operator.md entirely. The MasterAgent switches to kernel_direct_invoke.md and follows its D1-D8 flow.

- [ ] **Step 3: Verify the branch point is clear**

Read the modified section to confirm:
1. The question comes after platform/kernel_mode confirmation
2. The default is "full" (existing workflow continues)
3. Choosing "direct" causes an explicit exit to kernel_direct_invoke.md

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: add direct invoke branch point to new_operator.md Step 1.1"
```

---

### Task 7: Config + Agent.md Sync

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/setup/config.example.yaml`
- Regenerate: `teams/ascendc-fusion-ops-team/agent.md`

- [ ] **Step 1: Read current config.example.yaml**

```bash
cat teams/ascendc-fusion-ops-team/references/setup/config.example.yaml
```

- [ ] **Step 2: Add direct_invoke section to config.example.yaml**

Append to the end of the file:

```yaml

# Kernel 直调模式配置（可选）
direct_invoke:
  output_dir: ""    # 直调模式输出目录，为空时交互询问用户
```

- [ ] **Step 3: Regenerate agent.md from CLAUDE.md**

> **Spec deviation note**: Spec §7.2 lists `gen_agent_md.py` as needing modification for "headless invoke_mode routing". However, the script simply strips `INTERACTIVE_ONLY` blocks and adds a headless header — the Mode 1 branch point text passes through unchanged. In headless mode, the driver prompt specifies `invoke_mode = "direct"` directly. **No script modification needed.**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/gen_agent_md.py
```

Verify the script completes without error.

- [ ] **Step 4: Verify agent.md contains direct invoke references**

```bash
grep "直调" teams/ascendc-fusion-ops-team/agent.md
grep "kernel_direct_invoke" teams/ascendc-fusion-ops-team/agent.md
```

Expected: Both should return matches (inherited from CLAUDE.md).

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/setup/config.example.yaml \
       teams/ascendc-fusion-ops-team/agent.md
git commit -m "feat: add direct_invoke config + regenerate agent.md"
```

---

### Task 8: End-to-End Verification

**Files:** None (read-only verification)

- [ ] **Step 1: Verify complete template set**

```bash
find teams/ascendc-fusion-ops-team/references/templates/direct_invoke/ -type f | sort
```

Expected 9 files:
```
.../CMakeLists.txt.tpl
.../build.sh.tpl
.../data_utils.h
.../kernel_skeleton/910b_membase.asc.tpl
.../kernel_skeleton/950_dag.asc.tpl
.../kernel_skeleton/950_regbase.asc.tpl
.../scripts/gen_data.py.tpl
.../scripts/verify_result.py.tpl
```

- [ ] **Step 2: Verify all template variables are consistent**

```bash
grep -rh '{{[a-zA-Z_]*}}' teams/ascendc-fusion-ops-team/references/templates/direct_invoke/ | sort -u
```

Expected variables: `{{op_name}}`, `{{OpName}}`, `{{npu_arch}}` — no others.

- [ ] **Step 3: Verify workflow references are valid**

```bash
# All workflow files referenced in CLAUDE.md must exist
grep -oP 'references/workflows/\S+\.md' teams/ascendc-fusion-ops-team/CLAUDE.md | while read f; do
  test -f "teams/ascendc-fusion-ops-team/$f" && echo "OK: $f" || echo "MISSING: $f"
done
```

Expected: All OK, including `kernel_direct_invoke.md`.

- [ ] **Step 4: Verify CLAUDE.md and agent.md are in sync**

The key Mode 1 section should appear in both:

```bash
grep "Kernel 直调模式" teams/ascendc-fusion-ops-team/CLAUDE.md
grep "Kernel 直调模式" teams/ascendc-fusion-ops-team/agent.md
```

Both should return matches.

- [ ] **Step 5: Verify no stale references**

```bash
# No references to deleted dispatch-templates.md
grep -r "dispatch-templates" teams/ascendc-fusion-ops-team/references/ || echo "Clean"

# No double-prefix bug
grep -r "ascendc-ascendc" teams/ascendc-fusion-ops-team/ || echo "Clean"
```

Expected: Both "Clean".

- [ ] **Step 6: Final commit (if any fixes needed)**

Only if verification steps revealed issues that needed fixing.

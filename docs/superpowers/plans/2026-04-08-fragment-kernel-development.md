# Fragment-Based Kernel Development Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable complex kernels to be developed and verified as independent fragments via direct invoke mode, then assembled into the final operator.

**Architecture:** Extends the existing implementer Phase system with three new modes (skeleton, fragment, assembly). Fragment projects reuse existing direct invoke templates. Workflow files gain a conditional branch in Step 3 that triggers when design.md declares >= 2 compute fragments.

**Tech Stack:** Markdown (workflow/agent prompts), AscendC .asc templates, Python (gen_data/verify_result templates)

**Spec:** `docs/superpowers/specs/2026-04-08-fragment-kernel-development-design.md`

---

## File Map

| Action | File | Responsibility |
|--------|------|----------------|
| Create | `references/templates/direct_invoke/fragment/950_regbase.asc.tpl` | Fragment .asc template for ascend950 regbase |
| Create | `references/templates/direct_invoke/fragment/950_dag.asc.tpl` | Fragment .asc template for ascend950 DAG |
| Create | `references/templates/direct_invoke/fragment/910b_membase.asc.tpl` | Fragment .asc template for ascend910b membase |
| Create | `references/templates/direct_invoke/fragment/scripts/gen_data.py.tpl` | Fragment-specific test data generator template |
| Create | `references/templates/direct_invoke/fragment/scripts/verify_result.py.tpl` | Fragment-specific golden comparator template |
| Create | `references/guidelines/kernel-decomposition-guidelines.md` | Guidelines for MasterAgent to write Kernel Decomposition section in design.md |
| Modify | `references/guidelines/design-guidelines.md` | Add chapter 15: Kernel Decomposition |
| Modify | `agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md` | Add skeleton/fragment/assembly phase definitions |
| Modify | `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | Add Step 3.2-3.4 fragment mode branch |
| Modify | `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | Add D5-fragment mode branch |
| Modify | `teams/ascendc-fusion-ops-team/CLAUDE.md` | Add fragment dispatch protocol to 调度协议 section |

> Path convention: all paths are relative to project root (`/mnt/workspace/code/opensource_skill`). Template paths under `references/` are physically at `teams/ascendc-fusion-ops-team/references/`.

---

### Task 1: Create fragment .asc templates (regbase)

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/950_regbase.asc.tpl`

- [ ] **Step 1: Create regbase fragment template**

This template derives from the full `kernel_skeleton/950_regbase.asc.tpl` but is scoped to a single fragment. Key differences: fragment-specific naming, minimal TilingData, single-purpose kernel class.

```cpp
/**
 * {{OpName}} / {{FragmentName}} — Fragment Direct Invoke (ascend950 regbase)
 *
 * Fragment: {{fragment_name}} (type: {{fragment_type}})
 * Parent operator: {{op_name}}
 * Platform: ascend950 (regbase)
 * Style: TPipe + TBuf + __VEC_SCOPE__ + MicroAPI (RegTensor)
 *
 * This is an isolated fragment for independent verification.
 * After verification, the core logic will be extracted and assembled
 * into the parent operator's kernel file.
 */

#include <cstdint>
#include <cmath>
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"

// ============================================================================
// Section 2: Fragment TilingData (minimal — only fields needed for this fragment)
// ============================================================================

struct {{FragmentName}}TilingData {
    // TODO: implementer fills only the tiling fields this fragment needs
    // Example: uint32_t tileLen; uint32_t totalLen;
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Fragment Kernel Class — single-purpose computation
// ============================================================================

class Kernel{{FragmentName}} {
public:
    __aicore__ inline Kernel{{FragmentName}}() = default;

    __aicore__ inline void Init(
        // TODO: implementer fills GM_ADDR parameters for this fragment's inputs/outputs
        // GM_ADDR inputGm, GM_ADDR outputGm,
        const {{FragmentName}}TilingData& tiling)
    {
        // TODO: implementer sets up GlobalTensors and allocates buffers
        // Only allocate buffers needed for THIS fragment
        //
        // pipe.InitBuffer(inBuf, TILE_LENGTH * sizeof(half));
        // pipe.InitBuffer(outBuf, TILE_LENGTH * sizeof(half));
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills the fragment's computation loop
        // Pattern: CopyIn -> Compute -> CopyOut (self-contained)
        //
        // for (int32_t i = 0; i < loopCount; i++) {
        //     CopyIn(i);
        //     Compute(i);
        //     CopyOut(i);
        // }
    }

private:
    __aicore__ inline void CopyIn(int32_t idx)
    {
        // TODO: implementer fills data movement GM -> UB
        // This fragment must self-contain its data movement for verification
    }

    __aicore__ inline void Compute(int32_t idx)
    {
        // TODO: implementer fills THIS fragment's core computation
        // Only the specific VF/operation defined in the fragment table
        //
        // __VEC_SCOPE__ {
        //     RegTensor<float> vregIn, vregOut;
        //     MaskReg mask;
        //     // ... fragment-specific MicroAPI calls ...
        // }
    }

    __aicore__ inline void CopyOut(int32_t idx)
    {
        // TODO: implementer fills data movement UB -> GM
    }

    // TPipe + TBuf (NOT LocalMemAllocator)
    AscendC::TPipe pipe;
    AscendC::TBuf<AscendC::TPosition::VECCALC> inBuf, outBuf;

    // GlobalTensors — only what this fragment needs
    // TODO: implementer fills GlobalTensor members
};

// ============================================================================
// Section 4: Kernel Entry
// ============================================================================

__global__ __vector__ void {{fragment_name}}_kernel(
    // TODO: implementer fills GM_ADDR parameters matching Init
    GM_ADDR tiling)
{
    __gm__ {{FragmentName}}TilingData *td = (__gm__ {{FragmentName}}TilingData *)tiling;
    {{FragmentName}}TilingData t;
    // TODO: implementer copies each tiling field
    // t.fieldName = td->fieldName;

    Kernel{{FragmentName}} op;
    op.Init(/* inputGm, outputGm, */ t);
    op.Process();
}

// ============================================================================
// Section 5: Host KernelCall (fixed boilerplate — identical to full template)
// ============================================================================

struct ArgInfo {
    std::string fileName;
    size_t length;
};

void KernelCall(uint32_t blockDim, aclrtStream stream,
    std::vector<ArgInfo> &inputsInfo, std::vector<ArgInfo> &outputsInfo,
    uint8_t *tilingData, size_t tilingSize)
{
    std::vector<uint8_t *> inputHost(inputsInfo.size());
    std::vector<uint8_t *> inputDevice(inputsInfo.size());
    std::vector<uint8_t *> outputHost(outputsInfo.size());
    std::vector<uint8_t *> outputDevice(outputsInfo.size());
    uint8_t *tilingDevice;

    aclrtMalloc((void **)&tilingDevice, tilingSize, ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMemcpy(tilingDevice, tilingSize, tilingData, tilingSize, ACL_MEMCPY_HOST_TO_DEVICE);

    for (size_t i = 0; i < inputsInfo.size(); i++) {
        aclrtMallocHost((void **)&inputHost[i], inputsInfo[i].length);
        aclrtMalloc((void **)&inputDevice[i], inputsInfo[i].length, ACL_MEM_MALLOC_HUGE_FIRST);
        ReadFile(inputsInfo[i].fileName, inputsInfo[i].length, inputHost[i], inputsInfo[i].length);
        aclrtMemcpy(inputDevice[i], inputsInfo[i].length, inputHost[i],
            inputsInfo[i].length, ACL_MEMCPY_HOST_TO_DEVICE);
    }

    for (size_t i = 0; i < outputsInfo.size(); i++) {
        aclrtMallocHost((void **)&outputHost[i], outputsInfo[i].length);
        aclrtMalloc((void **)&outputDevice[i], outputsInfo[i].length, ACL_MEM_MALLOC_HUGE_FIRST);
    }

    {{fragment_name}}_kernel<<<blockDim, nullptr, stream>>>(
        /* inputDevice[0], ..., */
        /* outputDevice[0], ..., */
        tilingDevice);
    aclrtSynchronizeStream(stream);

    for (size_t i = 0; i < outputsInfo.size(); i++) {
        aclrtMemcpy(outputHost[i], outputsInfo[i].length, outputDevice[i],
            outputsInfo[i].length, ACL_MEMCPY_DEVICE_TO_HOST);
        WriteFile(outputsInfo[i].fileName, outputHost[i], outputsInfo[i].length);
        aclrtFree(outputDevice[i]);
        aclrtFreeHost(outputHost[i]);
    }

    for (size_t i = 0; i < inputsInfo.size(); i++) {
        aclrtFree(inputDevice[i]);
        aclrtFreeHost(inputHost[i]);
    }
    aclrtFree(tilingDevice);
}

// ============================================================================
// Section 6: Host main
// ============================================================================

int32_t main(int32_t argc, char *argv[])
{
    // TODO: implementer fills shape constants, tiling computation, blockDim, ArgInfo vectors
    // Use SINGLE CORE (blockDim=1) for fragment verification unless fragment tests multi-core

    aclInit(nullptr);
    aclrtSetDevice(0);
    aclrtStream stream;
    aclrtCreateStream(&stream);

    KernelCall(blockDim, stream, inputsInfo, outputsInfo,
        (uint8_t *)&tiling, sizeof(tiling));

    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();

    return 0;
}
```

- [ ] **Step 2: Verify template placeholder consistency**

Check that all placeholders are consistent: `{{op_name}}`, `{{OpName}}`, `{{fragment_name}}`, `{{FragmentName}}`, `{{fragment_type}}`. Grep the file:

Run: `grep -c '{{' teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/950_regbase.asc.tpl`

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/950_regbase.asc.tpl
git commit -m "feat: add regbase fragment .asc template for fragment-based kernel development"
```

---

### Task 2: Create fragment .asc templates (DAG + membase)

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/950_dag.asc.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/910b_membase.asc.tpl`

- [ ] **Step 1: Create DAG fragment template**

Same structure as regbase template but with DAG-style kernel class. Key differences: no `__VEC_SCOPE__`, uses `Vec::` API style, `OpDag` pattern.

```cpp
/**
 * {{OpName}} / {{FragmentName}} — Fragment Direct Invoke (ascend950 DAG)
 *
 * Fragment: {{fragment_name}} (type: {{fragment_type}})
 * Parent operator: {{op_name}}
 * Platform: ascend950 (DAG)
 * Style: OpDag + Vec:: API
 *
 * This is an isolated fragment for independent verification.
 */

#include <cstdint>
#include <cmath>
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"

// ============================================================================
// Section 2: Fragment TilingData
// ============================================================================

struct {{FragmentName}}TilingData {
    // TODO: implementer fills minimal tiling fields
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Fragment Kernel Class — DAG style
// ============================================================================

class Kernel{{FragmentName}} {
public:
    __aicore__ inline Kernel{{FragmentName}}() = default;

    __aicore__ inline void Init(
        // TODO: implementer fills GM_ADDR parameters
        const {{FragmentName}}TilingData& tiling)
    {
        // TODO: implementer sets up GlobalTensors and buffers
        // DAG style uses TPipe + TBuf<TPosition::VECCALC>
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills fragment computation
        // DAG pattern: DataCopy in -> Vec:: operations -> DataCopy out
    }

private:
    __aicore__ inline void CopyIn(int32_t idx) { /* TODO */ }
    __aicore__ inline void Compute(int32_t idx) { /* TODO */ }
    __aicore__ inline void CopyOut(int32_t idx) { /* TODO */ }

    AscendC::TPipe pipe;
    AscendC::TBuf<AscendC::TPosition::VECCALC> inBuf, outBuf;
};

// Sections 4-6: derive from existing 950_dag.asc.tpl, replacing {{op_name}} → {{fragment_name}}
// Each platform template independently derives its own Sections 4-6 from
// the corresponding full direct invoke template (kernel_skeleton/950_dag.asc.tpl)

__global__ __vector__ void {{fragment_name}}_kernel(
    GM_ADDR tiling)
{
    __gm__ {{FragmentName}}TilingData *td = (__gm__ {{FragmentName}}TilingData *)tiling;
    {{FragmentName}}TilingData t;
    Kernel{{FragmentName}} op;
    op.Init(t);
    op.Process();
}

// Section 5: KernelCall — derive from kernel_skeleton/950_dag.asc.tpl Section 5
// Section 6: main — derive from kernel_skeleton/950_dag.asc.tpl Section 6
// Replace all {{op_name}}/{{OpName}} with {{fragment_name}}/{{FragmentName}}
```

Each platform's fragment template derives Sections 4-6 independently from its own full direct invoke template (`kernel_skeleton/{platform}.asc.tpl`). Do not assume cross-platform Section 5-6 identity — kernel entry conventions and host-side parameters may differ.

- [ ] **Step 2: Create membase fragment template**

Key differences from regbase: uses `TQue<VECIN/VECOUT>` instead of `TBuf<VECCALC>`, `DataCopy` + `EnQue/DeQue` pattern instead of `__VEC_SCOPE__` + `MicroAPI`.

```cpp
/**
 * {{OpName}} / {{FragmentName}} — Fragment Direct Invoke (ascend910b membase)
 *
 * Fragment: {{fragment_name}} (type: {{fragment_type}})
 * Parent operator: {{op_name}}
 * Platform: ascend910b (membase)
 * Style: TPipe + TQue (VECIN/VECOUT) + DataCopy + EnQue/DeQue
 *
 * This is an isolated fragment for independent verification.
 */

#include <cstdint>
#include <cmath>
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"

// ============================================================================
// Section 2: Fragment TilingData
// ============================================================================

struct {{FragmentName}}TilingData {
    // TODO: implementer fills minimal tiling fields
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Fragment Kernel Class — membase (TQue + DataCopy + EnQue/DeQue)
// ============================================================================

class Kernel{{FragmentName}} {
public:
    __aicore__ inline Kernel{{FragmentName}}() {}

    __aicore__ inline void Init(
        // TODO: implementer fills GM_ADDR parameters
        const {{FragmentName}}TilingData& tiling)
    {
        // TODO: implementer sets up GlobalTensors and TQue buffers
        // Example:
        //   pipe.InitBuffer(inQueue, 1, bufferSize);
        //   pipe.InitBuffer(outQueue, 1, bufferSize);
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills fragment computation
        // Pattern: CopyIn -> Compute -> CopyOut using TQue
    }

private:
    __aicore__ inline void CopyIn(int32_t idx)
    {
        // TODO: AllocTensor -> DataCopy -> EnQue
    }

    __aicore__ inline void Compute(int32_t idx)
    {
        // TODO: DeQue -> vector ops -> EnQue + FreeTensor
    }

    __aicore__ inline void CopyOut(int32_t idx)
    {
        // TODO: DeQue -> DataCopy -> FreeTensor
    }

private:
    AscendC::TPipe pipe;
    AscendC::TQue<AscendC::QuePosition::VECIN, 1> inQueue;
    AscendC::TQue<AscendC::QuePosition::VECOUT, 1> outQueue;
};

// Sections 4-6: derive from existing 910b_membase.asc.tpl
// Each platform template independently derives from its own full direct invoke template

__global__ __vector__ void {{fragment_name}}_kernel(
    GM_ADDR tiling)
{
    __gm__ {{FragmentName}}TilingData *td = (__gm__ {{FragmentName}}TilingData *)tiling;
    {{FragmentName}}TilingData t;
    Kernel{{FragmentName}} op;
    op.Init(t);
    op.Process();
}

// Section 5: KernelCall — identical to 950_regbase fragment template
// Section 6: main — identical to 950_regbase fragment template
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/
git commit -m "feat: add DAG and membase fragment .asc templates"
```

---

### Task 3: Create fragment test script templates

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/scripts/gen_data.py.tpl`
- Create: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/scripts/verify_result.py.tpl`

- [ ] **Step 1: Create fragment gen_data.py template**

Derived from the full `scripts/gen_data.py.tpl` with fragment-specific metadata header.

```python
#!/usr/bin/env python3
"""Generate test data for {{OpName}} fragment: {{fragment_name}} ({{fragment_type}}).

Fragment inputs:  {{fragment_inputs}}
Fragment outputs: {{fragment_outputs}}
Math definition:  {{fragment_math}}
"""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# ===== Fragment shape & dtype parameters =====
# TODO: implementer fills from fragment table in design.md
# shape = (...)
# dtype = np.float16

# ===== Generate fragment input data =====
# np.random.seed(42)
# TODO: implementer generates input data matching fragment's input tensors

# ===== Golden computation (implements fragment's math definition) =====
# TODO: implementer writes Python reference matching the fragment's math_definition
# For data_move fragments: golden = input (bit-exact copy)
# For compute fragments: golden = math_definition(input)

# ===== Save files =====
# TODO: implementer saves input/*.bin and output/golden_*.bin
```

- [ ] **Step 2: Create fragment verify_result.py template**

```python
#!/usr/bin/env python3
"""Verify {{OpName}} fragment: {{fragment_name}} ({{fragment_type}}).

Verification mode: {{verify_mode}}
  - data_move: bit-exact (atol=0, rtol=0)
  - compute:   precision tolerance per dtype
"""

import numpy as np
import sys

# Fragment verification mode
FRAGMENT_TYPE = "{{fragment_type}}"  # "data_move" or "compute"

# Precision thresholds — data_move uses strict, compute uses dtype-based
DTYPE_THRESHOLDS = {
    "float16": (0.001, 0.001),
    "float32": (0.0001, 0.0001),
    "bfloat16": (0.004, 0.004),
}
DATA_MOVE_THRESHOLD = (0, 0)  # bit-exact

# TODO: implementer fills check list
CHECKS = [
    # ("output_name", "output/output_xxx.bin", "output/golden_xxx.bin", np.float16),
]

def verify_one(name, output_path, golden_path, dtype):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    if FRAGMENT_TYPE == "data_move":
        atol, rtol = DATA_MOVE_THRESHOLD
    else:
        dtype_key = str(dtype).replace("numpy.", "")
        atol, rtol = DTYPE_THRESHOLDS.get(dtype_key, (0.001, 0.001))

    out_f32 = output.astype(np.float32)
    gld_f32 = golden.astype(np.float32)
    diff = np.abs(out_f32 - gld_f32)

    passed = np.allclose(out_f32, gld_f32, rtol=rtol, atol=atol)
    status = "PASSED" if passed else "FAILED"
    print(f"[{name}] Fragment Verification {status}")
    print(f"  Type: {FRAGMENT_TYPE}, Elements: {len(golden)}")
    print(f"  Max diff: {np.max(diff):.6f}, Mean diff: {np.mean(diff):.6f}")
    print(f"  Threshold: atol={atol}, rtol={rtol}")

    if not passed:
        mismatches = np.where(diff > atol + rtol * np.abs(gld_f32))[0]
        for i in mismatches[:5]:
            print(f"    [{i}]: output={float(output[i]):.6f}, golden={float(golden[i]):.6f}, diff={diff[i]:.6f}")

    return passed

def main():
    print("=" * 70)
    print("{{OpName}} / {{FragmentName}} Fragment Verification")
    print(f"Fragment type: {FRAGMENT_TYPE}")
    print("=" * 70)

    results = {}
    for name, out_path, gld_path, dtype in CHECKS:
        results[name] = verify_one(name, out_path, gld_path, dtype)
        print()

    all_passed = all(results.values())
    print("=" * 70)
    print(f"Overall: {'PASSED' if all_passed else 'FAILED'}")
    for name, passed in results.items():
        print(f"  {name}: {'PASSED' if passed else 'FAILED'}")
    print("=" * 70)
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/scripts/
git commit -m "feat: add fragment gen_data.py and verify_result.py templates"
```

---

### Task 4: Create kernel decomposition guidelines

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md`
- Modify: `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md:58-60`

- [ ] **Step 1: Create kernel-decomposition-guidelines.md**

```markdown
# Kernel Decomposition 指南

MasterAgent 在编写 design.md 时，根据算子复杂度决定是否启用分段开发模式。

## 触发条件

当以下任一条件满足时，design.md 必须包含 Kernel Decomposition 章节：
- 计算流程中独立 VF（向量函数）≥ 2 个（ascend950 regbase/dag）
- 计算流程中独立计算函数 ≥ 2 个（ascend910b membase）
- MasterAgent 判断算子计算逻辑复杂度较高，分段验证有明确收益

不触发时（如简单 elementwise 仅 1 个 VF），不写此章节，走原有 Phase 2 流程。

## Fragment Table 格式

```markdown
## Kernel Decomposition

### 触发判定
- VF/计算函数数量: {N}（>= 2，启用分段模式）

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | {name} | {data_move|compute} | {tensor_spec} | {tensor_spec} | {API list} | {formula} |

### 依赖关系
{列出 fragment 间是否可以并行，以及原因}
```

## 字段说明

### fragment_name
- snake_case，描述该 fragment 的核心操作
- 约定前缀：`copy_in`/`copy_out` 用于数据搬运，`vf_` 前缀用于 950 的 VF，`compute_` 前缀用于 910b 的计算函数
- 示例：`copy_in`, `vf_cast`, `vf_mul_add`, `compute_reduce`, `copy_out`

### type
- `data_move`：纯数据搬运（DataCopy、DataCopyPad），验证时使用 bit-exact 比较
- `compute`：包含计算操作（Cast、Mul、Add、Reduce 等），验证时使用精度容差

### input/output tensors
- 格式：`name[shape](dtype)`，如 `x_local[tile_len](half)`
- 标明数据所在空间：GM 空间写 `x[M,K]`，UB 空间写 `x_local[tile_len]`
- 这定义了 fragment 的**验证边界**：gen_data.py 按此生成数据

### core APIs
- 列出该 fragment 使用的主要 AscendC API
- 用于知识注入时筛选相关 pitfalls 和 API 文档

### math definition
- 该 fragment 的数学定义，verify_result.py 的 golden 脚本实现此公式
- data_move 类型固定写 `memcpy`
- compute 类型写具体公式，如 `float(x)`、`y * scale`、`sum(x) / N`

## 依赖关系判定

**默认规则**：所有 fragment 可并行开发验证。
- 原因：每个 fragment 的直调验证使用独立构造的输入数据，不依赖其他 fragment 的输出
- 数据流上的先后关系不影响并行性（CopyIn 的输出是 VF 的输入，但 VF 的验证用独立构造的 UB 数据）

**例外**：如果某个 fragment 的正确性依赖另一个 fragment 的特定输出格式（如特殊对齐、padding 模式），需标注依赖。

## 组装契约（Assembly Contract）

Fragment 代码必须遵循以下约定，确保 assembly 阶段可稳定组装：

### 方法签名固定
- 骨架中的 stub 方法签名即为最终签名，fragment 实现必须匹配
- `data_move` 类型：`void CopyIn(int32_t idx)` 或 `void CopyOut(int32_t idx)`
- `compute` 类型：`void Compute_{FragmentName}(int32_t idx)`
- fragment .asc 中的同名方法签名必须一致（参数类型、返回值）

### 变量命名规范
- Fragment .asc 中的局部变量使用 `frag_` 前缀：`frag_inLocal`, `frag_outLocal`, `frag_tmpBuf`
- assembly 时将 `frag_` 前缀替换为骨架中的实际成员变量名（纯文本替换，不做语义分析）
- 骨架 skeleton 的成员变量命名在 design.md 的 Kernel Decomposition 章节中预定义

### TilingData 字段前缀化
- 每个 fragment 在 design.md 中声明自己需要的 TilingData 字段
- skeleton 阶段已将所有字段合并到完整 TilingData struct 中
- fragment .asc 的最小 TilingData 字段名必须与骨架一致（不需要前缀化——字段名在 design 阶段已统一）

### assembly 只做 stub 填充
- assembly agent 只替换 `// FRAGMENT_STUB: {fragment_name}` 标记的方法体
- 不修改 Init()、Process()、成员变量声明、TilingData struct
- 不修改 tiling 文件或 host 侧代码

## 示例

### ascend950 regbase — rms_norm 算子

```markdown
## Kernel Decomposition

### 触发判定
- VF 数量: 4（>= 2，启用分段模式）

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x[tile_len](bf16 GM) | x_local[tile_len](bf16 UB) | DataCopyPad | memcpy |
| 2 | vf_square_reduce | compute | x_local[tile_len](bf16) | mean_sq(fp32 scalar) | Cast(B16_TO_B32), Mul, WholeReduceSum, Muls | mean(x^2) = sum(x*x)/N |
| 3 | vf_normalize | compute | x_local[tile_len](bf16), rsqrt_val(fp32), gamma[tile_len](bf16) | y_local[tile_len](bf16) | Mul, Cast | x * rsqrt(mean_sq + eps) * gamma |
| 4 | copy_out | data_move | y_local[tile_len](bf16 UB) | y[tile_len](bf16 GM) | DataCopy | memcpy |

### 依赖关系
无。所有 fragment 可并行开发验证。
```

### ascend910b membase — fused_add_layernorm 算子

```markdown
## Kernel Decomposition

### 触发判定
- 计算函数数量: 3（>= 2，启用分段模式）

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | compute_add | compute | x[tile_len](half), residual[tile_len](half) | sum_local[tile_len](half) | Add | x + residual |
| 2 | compute_mean_var | compute | sum_local[tile_len](half) | mean(fp32), var(fp32) | ReduceSum, Muls, Mul, Sub | mean=sum/N, var=sum(x-mean)^2/N |
| 3 | compute_norm | compute | sum_local[tile_len](half), mean(fp32), var(fp32), gamma[K](half), beta[K](half) | y[tile_len](half) | Sub, Muls, Mul, Add | (x-mean)/sqrt(var+eps)*gamma+beta |

### 依赖关系
无。所有 fragment 可并行开发验证。
```
```

- [ ] **Step 2: Add chapter 15 to design-guidelines.md**

Append after existing chapter 14 in `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`:

```markdown
15. **Kernel Decomposition**（分段开发模式，条件必填）— 必须包含：
    - 触发判定（VF/计算函数数量，是否 >= 2）
    - Fragment Table（每个 fragment 的 name、type、input/output tensors、core APIs、math definition）
    - 依赖关系（是否可并行）
    - 详细格式见 `references/guidelines/kernel-decomposition-guidelines.md`
    - **触发条件**：VF/计算函数 >= 2 时必填，否则省略此章节
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md
git add teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
git commit -m "feat: add kernel decomposition guidelines and update design-guidelines"
```

---

### Task 5: Modify implementer agent — add skeleton/fragment/assembly phases

**Files:**
- Modify: `agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md:192-238`

- [ ] **Step 1: Read current phase definitions**

Read the implementer agent's S5 section to understand exact insertion point:
```
Read agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md (lines 192-240)
```

- [ ] **Step 2: Add new phase definitions after existing phase=2 block**

Insert the following after the `#### 无 phase 参数` section (after line ~238) and before `### 工作流程详细步骤`:

```markdown
#### phase="skeleton"（Kernel 骨架 — 分段开发模式）

**触发**：design.md 包含 Kernel Decomposition 章节，MasterAgent 决定使用分段开发模式。

**读取 design.md**：看 "Phase 2: Kernel Implementation" 章节 + "Kernel Decomposition" 章节。

**目标**：生成完整的 kernel 文件，但计算函数体只写 stub（空实现或 return）。stub 位置用注释标记 fragment_name，便于 assembly 阶段定位。

**允许写的文件（regbase / ascend950，invoke_mode="full"）**：
- `op_kernel/arch35/<op>_regbase.h` — 类声明 + 方法签名 + stub 函数体

**允许写的文件（pipeline / ascend910b，invoke_mode="full"）**：
- `op_kernel/<op>.h` — 类定义 + 方法签名 + stub
- `op_kernel/<op>.cpp` — 空 Init/Process/Compute 实现

**允许写的文件（invoke_mode="direct"）**：
- `{output_dir}/{op_name}/{op_name}.asc` — Section 3 kernel class 含 stub

**Stub 标记格式**：
```cpp
__aicore__ inline void Compute_VfCast(int32_t idx)
{
    // FRAGMENT_STUB: vf_cast
    // Will be filled by verified fragment code during assembly
}
```

**硬性禁止**：
- 禁止在 stub 中写任何计算逻辑
- 禁止遗漏 fragment table 中列出的任何 fragment 的 stub

#### phase="fragment"（单 Fragment 直调开发）

**触发**：MasterAgent 在分段开发模式的 Step 3.3 中并行 dispatch。

**工作范围**：在 `output/{op_name}/fragments/{fragment_name}/` 下创建独立直调项目并完成验证。

**输入**（MasterAgent 通过 Task prompt 传入）：
- `fragment_name`: 当前 fragment 名称
- `fragment_type`: `data_move` 或 `compute`
- `fragment_inputs`: 输入 tensor 规格
- `fragment_outputs`: 输出 tensor 规格
- `fragment_apis`: 核心 API 列表
- `fragment_math`: 数学定义
- `kernel_mode`: `regbase` / `dag` / `membase`
- `template_dir`: `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/`
- `knowledge_injection`: MasterAgent 注入的硬件约束 + API + 陷阱

**执行步骤**：
1. 从模板创建 fragment 直调项目（.asc + CMakeLists.txt + build.sh + gen_data.py + verify_result.py）
   - .asc 模板选择：`{template_dir}/{kernel_mode_to_template}.asc.tpl`（regbase→950_regbase, dag→950_dag, membase→910b_membase）
   - CMakeLists.txt 和 build.sh 复用 `references/templates/direct_invoke/` 的模板
   - data_utils.h 复制自 `references/templates/direct_invoke/data_utils.h`
2. 填充 .asc 文件的 TODO 区域（仅实现该 fragment 的计算逻辑）
3. 填充 gen_data.py（按 fragment_inputs 生成数据 + 按 fragment_math 生成 golden）
4. 填充 verify_result.py（按 fragment_type 设置验证阈值）
5. 自行编译验证：
   ```bash
   cd output/{op_name}/fragments/{fragment_name}
   python scripts/gen_data.py
   bash build.sh
   bash build.sh --run
   python scripts/verify_result.py
   ```
6. 验证通过 → 返回成功报告
7. 验证失败 → 自行修复（最多 2 轮），仍失败 → 返回失败报告

**允许写的文件**：仅 `output/{op_name}/fragments/{fragment_name}/` 下的文件。
**硬性禁止**：禁止修改 ops-* 仓库的任何文件，禁止修改其他 fragment 的文件。

#### phase="assembly"（Fragment 组装）

**触发**：所有 fragment 验证通过后，MasterAgent dispatch。

**输入**：
- `fragments_dir`: `output/{op_name}/fragments/`（包含所有已验证的 fragment 子目录）
- `skeleton_path`: 骨架代码路径（ops-* 仓库的 kernel 文件 或 直调 .asc）
- `design_path`: `output/{op_name}/design.md`（含 Kernel Decomposition 章节）
- `invoke_mode`: `"full"` 或 `"direct"`

**执行步骤**：
1. Read 骨架代码，定位所有 `// FRAGMENT_STUB: {fragment_name}` 标记
2. 对每个 fragment：Read `output/{op_name}/fragments/{fragment_name}/{fragment_name}.asc`
   - 提取 Section 3 中对应方法的核心代码（Compute_{FragmentName} 或 CopyIn/CopyOut 方法体）
   - 不提取 fragment .asc 中自包含的辅助搬运代码（骨架有自己的数据搬运流程）
3. 将提取的代码填入骨架中对应 stub 位置
4. 变量名适配：将 fragment 代码中的 `frag_` 前缀变量替换为骨架成员变量名（纯文本替换）
5. 验证 TilingData 完整性：确认骨架的 TilingData struct 已包含所有 fragment 需要的字段（skeleton 阶段已生成完整 struct，此处只检查不修改）
6. 编译验证（由 MasterAgent 在 assembly agent 返回后执行，不是本 agent 的职责）

**允许写的文件（invoke_mode="full"）**：
- `op_kernel/arch35/<op>_regbase.h`（regbase）
- `op_kernel/<op>.h` + `op_kernel/<op>.cpp`（membase）

**允许写的文件（invoke_mode="direct"）**：
- `{output_dir}/{op_name}/{op_name}.asc`

**硬性禁止**：
- 禁止修改 fragment 的核心计算逻辑（只做 stub 填充 + 变量名适配）
- 禁止修改 TilingData struct（skeleton 阶段已定义完整）
- 禁止修改 tiling 文件（`_tiling_arch35.*`、`_tiling_pipeline.*`）
- 禁止修改 `_struct.h`
```

- [ ] **Step 3: Update S1 description to mention new phases**

In `agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md` line 11, change:

```markdown
**算子实现者**：根据 spec.json 和 design.md 生成算子代码。支持按 Phase 分步实现（Phase 1 骨架 + Phase 2 计算逻辑），也支持一次性全量生成。
```

to:

```markdown
**算子实现者**：根据 spec.json 和 design.md 生成算子代码。支持按 Phase 分步实现（Phase 1 骨架 + Phase 2 计算逻辑），也支持分段开发模式（skeleton + fragment + assembly），以及一次性全量生成。
```

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md
git commit -m "feat: add skeleton/fragment/assembly phases to implementer agent"
```

---

### Task 6: Modify new_operator.md — add fragment mode branch

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

- [ ] **Step 1: Read the current Step 3.1b section**

```
Read teams/ascendc-fusion-ops-team/references/workflows/new_operator.md (lines 481-530)
```

Identify the exact insertion point: after Step 3.1a-review and before Step 3.1b (Phase 2).

- [ ] **Step 2: Insert fragment mode decision point**

Between the Step 3.1a-review section and Step 3.1b, insert:

```markdown
### Step 3.1a-fragment：分段开发模式判定

**前置条件**：Phase 1 编译通过 + Phase 1 骨架审查通过。

**判定**：MasterAgent 检查 `output/{op_name}/design.md` 是否包含 `## Kernel Decomposition` 章节。

- **包含** → 进入分段开发模式（Step 3.1b-skeleton → Step 3.1b-fragment → Step 3.1b-assembly）
- **不包含** → 走原流程 Step 3.1b（Phase 2 直接实现）

---

### Step 3.1b-skeleton：Kernel 骨架生成（分段模式）

**前置条件**：Phase 1 编译通过 + design.md 包含 Kernel Decomposition 章节。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "skeleton"
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- op_issues: output/{op_name}/op_issues.json
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/（invoke_mode="full"）
          或 {output_dir}/{op_name}/{op_name}.asc（invoke_mode="direct"）
- knowledge_injection: {knowledge_injection}

**Task prompt**：
```
请生成 Kernel 骨架（分段开发模式）。

phase: "skeleton"
Spec: output/{op_name}/spec.json
Design: output/{op_name}/design.md（请读取 Kernel Decomposition 章节获取 fragment 列表）
目标: {code_dir 或 .asc 路径}

{knowledge_injection}

要求：
1. 生成完整的 kernel 文件结构（类声明、成员变量、方法签名）
2. 每个 fragment 对应的方法体写 stub，用 // FRAGMENT_STUB: {fragment_name} 标记
3. Process() 方法包含完整的调用序列（CopyIn → Compute_VfXxx → CopyOut 等）
4. Init() 方法包含完整的 buffer 分配和 GlobalTensor 设置
5. 编译必须通过（stub 为空实现即可）
```

**编译验证**（MasterAgent 自行执行）：
- invoke_mode="full": `bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16`
- invoke_mode="direct": `cd {output_dir}/{op_name} && bash build.sh`

编译失败 → implementer 修复（最多 2 轮）→ 升级到 compile-debugger。

---

### Step 3.1b-fragment：并行 Fragment 开发与验证

**前置条件**：骨架编译通过。

**知识注入准备**（MasterAgent 执行）：
MasterAgent 从 design.md 的 Kernel Decomposition 章节提取 fragment 表，为每个 fragment 准备知识注入：
- 从已读的 knowledge 中筛选与该 fragment 的 core APIs 相关的 pitfalls 和硬件约束
- 从 API 查询结果中提取该 fragment 用到的 API 签名

**调度策略**（依赖感知）：

MasterAgent 读取 Kernel Decomposition 的"依赖关系"章节：
- **无依赖**（默认）→ 一条消息内并行 dispatch 所有 fragment
- **有依赖** → 按拓扑层次分批 dispatch：同一层内并行，层间串行。例如 fragment A 依赖 B，则先 dispatch B，B 通过后再 dispatch A

```
# 无依赖时：一条消息并行 dispatch 全部
for each fragment in design.md Kernel Decomposition Fragment Table:
    并行调度 ascendc-fusion-ops-implementer（每个 fragment 一个独立 Agent() 调用）

# 有依赖时：按拓扑层次分批
for each layer in topological_sort(fragments, dependencies):
    并行调度该 layer 内的所有 fragment
    等待全部返回
    有 FAIL → 停止，不 dispatch 下一层

    **调度**：ascendc-fusion-ops-implementer
    **传入**：
    - phase: "fragment"
    - fragment_name: {fragment_name}
    - fragment_type: {type}（data_move / compute）
    - fragment_inputs: {input tensors}
    - fragment_outputs: {output tensors}
    - fragment_apis: {core APIs}
    - fragment_math: {math definition}
    - kernel_mode: {kernel_mode}
    - template_dir: teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/
    - output_dir: output/{op_name}/fragments/{fragment_name}/
    - design: output/{op_name}/design.md
    - spec: output/{op_name}/spec.json
    - op_issues: output/{op_name}/op_issues.json
    - knowledge_injection: {per-fragment knowledge injection}（MasterAgent 已从 search_knowledge.py 结果中筛选）

    **Task prompt**：
    ```
    请开发并验证 fragment: {fragment_name}（分段开发模式）。

    phase: "fragment"
    Fragment: {fragment_name}
    Type: {fragment_type}
    Input: {fragment_inputs}
    Output: {fragment_outputs}
    APIs: {fragment_apis}
    Math: {fragment_math}
    kernel_mode: {kernel_mode}

    模板目录: teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/
    输出目录: output/{op_name}/fragments/{fragment_name}/
    Design: output/{op_name}/design.md
    Spec: output/{op_name}/spec.json

    {knowledge_injection}

    【重要 — Fragment 直调验证】
    1. 在输出目录下创建独立直调项目（.asc + CMakeLists.txt + build.sh + gen_data.py + verify_result.py）
    2. .asc 文件只实现该 fragment 的计算逻辑，自包含 CopyIn/CopyOut
    3. gen_data.py 按 fragment 的 input tensors 生成测试数据
    4. verify_result.py 按 fragment 的 math definition 生成 golden 并对比
    5. 编译并验证：
       python scripts/gen_data.py && bash build.sh && bash build.sh --run && python scripts/verify_result.py
    6. 验证通过后返回成功报告，失败后自行修复（最多 2 轮）
    ```
```

**所有 fragment 返回后**：
- MasterAgent 检查每个 fragment 的结果
- 全部 PASS → 进入 Step 3.1b-assembly
- 有 FAIL → 向用户报告失败的 fragment 及原因，询问是否重试或调整设计

---

### Step 3.1b-assembly：Fragment 组装

**前置条件**：所有 fragment 验证通过。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "assembly"
- fragments_dir: output/{op_name}/fragments/
- skeleton_path: {骨架代码路径}
- design: output/{op_name}/design.md
- spec: output/{op_name}/spec.json
- invoke_mode: {invoke_mode}
- knowledge_injection: {knowledge_injection}

**Task prompt**：
```
请将已验证的 fragment 组装进 kernel 骨架（分段开发模式）。

phase: "assembly"
Fragments 目录: output/{op_name}/fragments/
骨架路径: {skeleton_path}
Design: output/{op_name}/design.md（Kernel Decomposition 章节有 fragment 列表）
invoke_mode: {invoke_mode}

{knowledge_injection}

【重要 — 组装规则（遵循组装契约）】
1. Read 骨架代码，定位所有 // FRAGMENT_STUB: {fragment_name} 标记
2. 对每个 fragment：Read 其 .asc 文件，提取对应方法体
   - compute 类型：提取 Compute_{FragmentName}() 方法体
   - data_move 类型：提取 CopyIn() 或 CopyOut() 方法体
3. 填入骨架对应 stub 位置（只替换 stub 标记的方法体，不改其他代码）
4. 变量名适配：将 frag_ 前缀变量替换为骨架成员变量名
5. 验证 TilingData 完整性（只检查，不修改 TilingData struct）
6. 不修改 fragment 的核心计算逻辑，不修改 Init/Process/成员变量声明
```

**编译验证**（MasterAgent 自行执行，assembly agent 返回后）：
- invoke_mode="full": `bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16`
- invoke_mode="direct": `cd {output_dir}/{op_name} && bash build.sh`

编译失败 → implementer 修复（最多 2 轮）→ 升级到 compile-debugger。

**编译通过 → 进入 Step 3.1c + 3.2（代码审查），后续流程不变。**
```

- [ ] **Step 3: Update Step 3.1b header to clarify it's the non-fragment path**

Change the existing Step 3.1b title from:
```markdown
### Step 3.1b：Phase 2 实现（Kernel Implementation）— per-Task 调度循环
```
to:
```markdown
### Step 3.1b：Phase 2 实现（Kernel Implementation，非分段模式）— per-Task 调度循环
```

And add at the top of this section:
```markdown
> **前置条件**：Step 3.1a-fragment 判定为非分段模式（design.md 无 Kernel Decomposition 章节）。如果是分段模式，此 Step 被跳过，改走 Step 3.1b-skeleton → 3.1b-fragment → 3.1b-assembly。
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: add fragment mode branch (Step 3.1b-skeleton/fragment/assembly) to new_operator workflow"
```

---

### Task 7: Modify kernel_direct_invoke.md — add fragment mode

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`

- [ ] **Step 1: Read D5 section to find insertion point**

```
Read teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md (lines 195-280)
```

- [ ] **Step 2: Insert fragment mode decision after D4 and before D5**

Insert between D4 (skeleton generation) and D5 (implementer dispatch):

```markdown
## D4.5：分段开发模式判定

**判定**：MasterAgent 检查 `output/{op_name}/design.md` 是否包含 `## Kernel Decomposition` 章节。

- **包含** → 进入分段模式（D4.5a-skeleton → D4.5b-fragment → D4.5c-assembly → D6）
- **不包含** → 走原流程 D5（一次性填充 .asc）

---

### D4.5a：Skeleton 填充（分段模式）

**职责边界**：D4 负责从模板创建空项目结构（文件创建 + 占位符替换），D4.5a 负责将空项目填充为第一个可编译的骨架（TilingData 完整 + 方法签名 + stub）。D4 的产物是"模板实例化的空壳"，D4.5a 的产物是"编译通过的骨架"。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "skeleton"
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- target: {output_dir}/{op_name}/{op_name}.asc
- invoke_mode: "direct"
- knowledge_injection: {knowledge_injection}

**Task prompt**：
```
请将 D4 创建的空 .asc 项目填充为可编译骨架（分段开发模式）。

phase: "skeleton"
目标文件: {output_dir}/{op_name}/{op_name}.asc（D4 已从模板创建，所有 Section 含 TODO 标记）
Design: output/{op_name}/design.md（请读取 Kernel Decomposition 章节）

{knowledge_injection}

要求：
1. 填充 Section 2（TilingData struct 完整字段 — 包含所有 fragment 需要的字段，由 design.md 定义）
2. 填充 Section 3（Kernel class）：Init() 完整实现，Process() 含完整调用序列
3. 每个 fragment 对应的方法体写 stub：// FRAGMENT_STUB: {fragment_name}
4. 填充 Section 4-6（kernel entry、KernelCall 参数、main shape 常量）
5. 编译必须通过（bash build.sh）
```

**编译验证**：`cd {output_dir}/{op_name} && bash build.sh`

---

### D4.5b：并行 Fragment 开发与验证

流程与 `new_operator.md` 的 Step 3.1b-fragment 完全相同。
MasterAgent 并行 dispatch N 个 implementer（phase="fragment"），每个在 `output/{op_name}/fragments/{fragment_name}/` 下创建独立直调项目并验证。

所有 fragment 返回后：全部 PASS → D4.5c；有 FAIL → 报告用户。

---

### D4.5c：Fragment 组装

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "assembly"
- fragments_dir: output/{op_name}/fragments/
- skeleton_path: {output_dir}/{op_name}/{op_name}.asc
- design: output/{op_name}/design.md
- invoke_mode: "direct"

组装完成后 MasterAgent 编译验证：`cd {output_dir}/{op_name} && bash build.sh`

**编译通过 → 跳过 D5（已完成），直接进入 D6（Tester 调度）。**
```

- [ ] **Step 3: Add note to D5 that it's skipped in fragment mode**

At the beginning of existing D5 section, add:

```markdown
> **注意**：如果 D4.5 判定为分段模式，D5 被跳过（.asc 已由 D4.5a-skeleton + D4.5c-assembly 完成）。
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
git commit -m "feat: add fragment mode (D4.5a/b/c) to kernel direct invoke workflow"
```

---

### Task 8: Update CLAUDE.md — fragment dispatch protocol

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`

- [ ] **Step 1: Read 调度行为准则 section**

```
Read teams/ascendc-fusion-ops-team/CLAUDE.md (lines 265-310)
```

- [ ] **Step 2: Add fragment dispatch protocol to 调度行为准则**

After the existing "### 知识注入时机" subsection, add:

```markdown
### 分段开发模式（Fragment Mode）

**触发**：design.md 包含 `## Kernel Decomposition` 章节（VF/计算函数 >= 2）。

**流程**（嵌入 Step 3，替代 Phase 2 一次性生成）：
1. **Skeleton**：dispatch implementer (phase="skeleton") 生成 kernel 骨架 + stub
2. **Fragment**：从 design.md 提取 fragment 表，**并行 dispatch** N 个 implementer (phase="fragment")
   - 每个 fragment 在 `output/{op_name}/fragments/{fragment_name}/` 下独立直调验证
   - 全部 PASS 后进入组装
3. **Assembly**：dispatch implementer (phase="assembly") 将验证过的 fragment 填入骨架

**调度策略**：
- **无依赖**（默认）：所有 fragment agent 在**同一条消息**中 dispatch（多个 Agent() 调用），实现真正并行
- **有依赖**：按 Kernel Decomposition 的依赖关系做拓扑排序，同层并行、层间串行

**invoke_mode 适配**：
- `"full"`（完整算子）：骨架在 ops-* 仓库的 kernel 文件中
- `"direct"`（直调）：骨架在 output/{op_name}/{op_name}.asc 中

**失败处理**：单个 fragment 失败不影响其他 fragment。全部返回后统一处理失败项。
```

- [ ] **Step 3: Update Agent 角色表 to mention fragment phases**

In the Agent 角色表 (line ~103), update implementer row description. Change:

```markdown
| 3 | ascendc-fusion-ops-implementer | **Opus** | 代码生成 | 写入 ops-* 仓库 |
```

to:

```markdown
| 3 | ascendc-fusion-ops-implementer | **Opus** | 代码生成（含 skeleton/fragment/assembly 分段模式） | 写入 ops-* 仓库或 fragment 直调项目 |
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "feat: add fragment dispatch protocol and update agent role table in CLAUDE.md"
```

---

### Task 9: Regenerate AGENT.md

**Files:**
- Modify: `agents/ascendc-fusion-ops/AGENT.md` (auto-generated)

- [ ] **Step 1: Run gen_agent_md.py**

Per CLAUDE.md rule 12, any modification to CLAUDE.md requires regenerating AGENT.md:

Run: `python scripts/fusion_ops/gen_agent_md.py`
Expected: AGENT.md updated successfully

- [ ] **Step 2: Verify AGENT.md contains fragment protocol**

Run: `grep -c "fragment" agents/ascendc-fusion-ops/AGENT.md`
Expected: non-zero count

- [ ] **Step 3: Commit**

```bash
git add agents/ascendc-fusion-ops/AGENT.md
git commit -m "chore: regenerate AGENT.md after CLAUDE.md fragment mode update"
```

---

### Task 10: Verification — structural checks

- [ ] **Step 1: Verify all new template files exist**

```bash
ls -la teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/
ls -la teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/scripts/
```

Expected: 950_regbase.asc.tpl, 950_dag.asc.tpl, 910b_membase.asc.tpl, gen_data.py.tpl, verify_result.py.tpl

- [ ] **Step 2: Verify placeholder consistency across all templates**

```bash
grep -rh '{{[^}]*}}' teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/ | sort -u
```

Expected placeholders: `{{op_name}}`, `{{OpName}}`, `{{fragment_name}}`, `{{FragmentName}}`, `{{fragment_type}}`, `{{fragment_inputs}}`, `{{fragment_outputs}}`, `{{fragment_math}}`, `{{npu_arch}}`, `{{verify_mode}}`

- [ ] **Step 3: Verify workflow files reference correct phase names**

```bash
grep -n 'phase.*=.*"skeleton"\|phase.*=.*"fragment"\|phase.*=.*"assembly"' teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
grep -n 'phase.*=.*"skeleton"\|phase.*=.*"fragment"\|phase.*=.*"assembly"' teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
grep -n 'phase.*=.*"skeleton"\|phase.*=.*"fragment"\|phase.*=.*"assembly"' agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md
```

Expected: consistent phase names across all three files

- [ ] **Step 4: Verify CLAUDE.md mentions fragment mode in dispatch protocol**

```bash
grep -c "分段开发模式" teams/ascendc-fusion-ops-team/CLAUDE.md
```

Expected: >= 1

- [ ] **Step 5: Commit structural verification**

No commit needed if all checks pass. If issues found, fix and commit.

---

### Task 11: Smoke test — generate and build a minimal fragment project

**Files:**
- Create (temporary): `output/_fragment_smoke_test/copy_in/`

This task validates the entire fragment template pipeline end-to-end with a trivial copy_in fragment.

- [ ] **Step 1: Instantiate fragment template into a real project**

Manually substitute placeholders in the regbase fragment template to create a real .asc file:

```bash
mkdir -p output/_fragment_smoke_test/copy_in/scripts

# Substitute placeholders in the regbase template
sed -e 's/{{op_name}}/smoke_test/g' \
    -e 's/{{OpName}}/SmokeTest/g' \
    -e 's/{{fragment_name}}/copy_in/g' \
    -e 's/{{FragmentName}}/CopyIn/g' \
    -e 's/{{fragment_type}}/data_move/g' \
    teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/950_regbase.asc.tpl \
    > output/_fragment_smoke_test/copy_in/copy_in.asc

# Substitute CMakeLists and build.sh from existing direct invoke templates
sed -e 's/{{op_name}}/copy_in/g' -e 's/{{npu_arch}}/dav-3510/g' \
    teams/ascendc-fusion-ops-team/references/templates/direct_invoke/CMakeLists.txt.tpl \
    > output/_fragment_smoke_test/copy_in/CMakeLists.txt

sed -e 's/{{op_name}}/copy_in/g' \
    teams/ascendc-fusion-ops-team/references/templates/direct_invoke/build.sh.tpl \
    > output/_fragment_smoke_test/copy_in/build.sh
chmod +x output/_fragment_smoke_test/copy_in/build.sh

# Copy data_utils.h
cp teams/ascendc-fusion-ops-team/references/templates/direct_invoke/data_utils.h \
   output/_fragment_smoke_test/copy_in/
```

- [ ] **Step 2: Fill the .asc with a trivial copy_in implementation**

Edit `output/_fragment_smoke_test/copy_in/copy_in.asc` to implement a minimal copy_in:
- TilingData: `uint32_t totalLen;`
- Kernel: DataCopyPad from GM to UB, then DataCopy from UB to GM output
- main(): totalLen=256, blockDim=1, single input/output ArgInfo

This is a manual edit to prove the template produces compilable code.

- [ ] **Step 3: Attempt compilation (requires CANN environment)**

```bash
cd output/_fragment_smoke_test/copy_in && bash build.sh
```

Expected:
- If CANN configured: exit 0, `build/copy_in` binary exists
- If CANN not configured: build fails with missing toolchain (acceptable — confirms template structure is correct up to toolchain dependency)

- [ ] **Step 4: Write gen_data.py and verify_result.py for the smoke test**

```python
# gen_data.py
import numpy as np, os
os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)
x = np.random.randn(256).astype(np.float16)
x.tofile("input/input_x.bin")
x.tofile("output/golden_y.bin")  # copy_in: output == input
```

```python
# verify_result.py
import numpy as np, sys
output = np.fromfile("output/output_y.bin", dtype=np.float16)
golden = np.fromfile("output/golden_y.bin", dtype=np.float16)
passed = np.array_equal(output, golden)
print(f"copy_in fragment: {'PASSED' if passed else 'FAILED'}")
sys.exit(0 if passed else 1)
```

- [ ] **Step 5: Run end-to-end if CANN available**

```bash
cd output/_fragment_smoke_test/copy_in
python scripts/gen_data.py
bash build.sh --run
python scripts/verify_result.py
```

Expected: "copy_in fragment: PASSED" (only if CANN environment available)

- [ ] **Step 6: Clean up smoke test**

```bash
rm -rf output/_fragment_smoke_test
```

- [ ] **Step 7: Commit (no code changes — smoke test was temporary)**

No commit needed. This task validates the template pipeline works end-to-end.

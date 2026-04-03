# Kernel 直调模式设计文档

## 概述

在 ascendc-fusion-ops-team 的模式 1（新建算子）中新增 **Kernel 直调模式**子选项。该模式生成单 `.asc` 文件的自包含算子项目，支持 `<<<>>>` 语法直接编译运行，无需 aclnn 接口包装和算子包打包。

### 目标

- 在用户指定目录下生成可直接编译运行的 kernel 直调项目
- 复用现有 spec → design → plan 流程和知识体系
- 通过骨架模板系统保证项目结构正确性，implementer 只填充核心逻辑
- 支持 ascend950（regbase / DAG）和 ascend910b（membase）三种 kernel_mode

### 参考实现

- `teams/ascendc-ops-dev-team/ops/add_rms_norm/probe/` — kernel 直调项目的完整示例
- `.asc` 单文件结构：tiling struct + kernel class + kernel 入口 + host main
- `CMakeLists.txt`：`find_package(ASC)` + `add_executable` + `--npu-arch=`

> **注意**：参考 probe 目录中没有 `build.sh`，其编译通过直接运行 cmake 命令完成。本设计新增 `build.sh` 作为便利封装，统一编译/运行入口，便于 MasterAgent 自动化调用和 compile_debugger 复用。

### 前置修复（已完成 ✓）

~~`scripts/fusion_ops/gen_agent_md.py` 路径双前缀 bug~~ — 已在 commit 6d775c7 修复（214 处 `ascendc-ascendc-` → `ascendc-`，涉及 33 个文件）。CLAUDE.md → agent.md 同步管线现已正常工作。

---

## 1. 入口与模式路由

### 1.1 CLAUDE.md 变更

在模式 1（新建算子）流程中，确认目标平台和 kernel_mode 之后，新增开发模式选择：

```
确认平台 → 确认 kernel_mode → 追问开发模式：
  - 完整算子模式（生成 op_host + op_kernel + op_api，输出算子包）
  - Kernel 直调模式（生成单 .asc 文件，<<<>>> 直接编译运行）
```

- 选择"完整算子" → 走现有 `references/workflows/new_operator.md`
- 选择"kernel 直调" → 走新增 `references/workflows/kernel_direct_invoke.md`
- 记录 `invoke_mode = "direct"` 传递给后续所有 dispatch

### 1.2 输出路径确定

优先级：
1. 用户消息中指定的目标路径
2. `config.yaml` 新增字段 `direct_invoke.output_dir`
3. 都没有 → AskUserQuestion 询问

最终输出到 `{output_dir}/{op_name}/`。

---

## 2. 流程复用与裁剪

### 2.1 Step 对照表

| Step | 现有模式 1 | 直调模式 | 变化 |
|------|-----------|---------|------|
| 1.1 信息收集 | spec 生成 | **复用** | 无变化 |
| 1.2-1.3 快速通道/交互 | spec.json 生成 | **复用** | `reference_operators` 字段正常填充（用于知识匹配和 design 参考），但 implementer 不读取参考算子的多文件源码 |
| 1.4 Spec Review | spec_reviewer | **复用** | 无变化 |
| 1.5 Gate post_spec | gate check | **复用** | 无变化 |
| 2.1 设计 | 并行资料搜集 + design.md | **复用** | 无变化 |
| 2.1a 资料搜集 | 5 个并行 sub-agent | **复用** | 无变化 |
| 2.1 Step B API 查询 | 并行 API 签名确认 | **复用** | 无变化 |
| 2.1b Knowledge Agent | ascendc-fusion-ops-knowledge 确认 API 可用性 | **复用** | 无变化 |
| 2.1.5 Design Cross Review | cross_reviewer | **复用** | 无变化 |
| 2.5 实施计划 | implementation_plan.md | **裁剪** | 不分 Phase1/Phase2，单 Task 描述 |
| 3 代码生成 | implementer 逐 Task | **替换** | 骨架模板 + 2 次调度 |
| 4.1-4.3 编译验证 | build.sh --pkg + validate_op.py | **替换** | cmake build 直接编译 |
| 4.4 精度测试 | tester + TTK | **替换** | gen_data.py → run → verify_result.py |
| 4.6 精度调试 | precision_debugger 循环 | **复用** | 编译/测试命令替换，循环协议不变 |
| 5 汇总 | summary | **复用** | 无变化 |

### 2.2 显式跳过的 Step

以下现有 Step 在直调模式中 **不执行**：

| Step | 现有用途 | 跳过原因 |
|------|---------|---------|
| 2.2 骨架生成（skeleton.py） | 生成 op_host/op_kernel 多文件结构 | 直调模式使用自己的模板系统生成单 .asc 骨架 |
| 2.3 测试先行（golden.py, smoke_cases.py, unit_tests.py） | 生成 TTK 测试用例和 UT | 直调模式使用 gen_data.py + verify_result.py 替代 |

`kernel_direct_invoke.md` 流程中不包含这两个 Step，MasterAgent 不应尝试运行 skeleton.py 或 golden.py。

### 2.3 Gate 兼容性——显式跳过的 Gate

现有 `scripts/fusion_ops/gate/check.py` 中的部分 gate 节点 **硬编码了完整算子模式的假设**，在直调模式下不兼容。以下 gate 在 `kernel_direct_invoke.md` 中 **不执行**：

| Gate | 不兼容原因 | 直调模式处理 |
|------|-----------|------------|
| `post_plan` | 硬检查 `## Phase 1` 和 `## Phase 2` 标题 + `Task N.M` 编号，直调模式单 Task 计划无此结构 | **跳过** |
| `post_implement` | 构造 `op_dir = WORKSPACE/repo/category/op_name` 并检查 `op_kernel/` 目录，直调模式无此结构 | **跳过** |
| `post_compile` | 检查 `_binary.json`、kernel `.o`、`.run` 算子包，直调模式无此产物 | **跳过** |
| `pre_test` | 检查 TTK / cannsim 环境，直调模式使用 gen_data.py + verify_result.py | **跳过** |

**保留执行的 gate**：

| Gate | 说明 |
|------|------|
| `post_spec` | spec.json 结构校验，与开发模式无关，**保留** |
| `post_design` | design.md 结构校验，与开发模式无关，**保留** |

直调模式用自己的编译验证逻辑替代跳过的 gate：
- 编译验证：`bash build.sh` 退出码 + 二进制文件存在检查
- 精度验证：`verify_result.py` 输出解析

### 2.4 核心变化点

共 4 处需要新建/修改：

1. **Step 2.5**：实施计划简化为单 Task（不需要 Phase1/Phase2 拆分）
2. **Step 3**：骨架模板生成 + 2 次 Agent 调度（implementer + tester）
3. **Step 4**：编译测试命令替换（cmake + scripts）
4. **Gate**：跳过 post_plan / post_implement / post_compile / pre_test

---

## 3. 骨架模板系统

### 3.1 模板文件结构

```
teams/ascendc-fusion-ops-team/references/templates/direct_invoke/
├── CMakeLists.txt.tpl              # 按平台参数化
├── data_utils.h                    # 直接复用，无需模板化
├── build.sh.tpl                    # cmake configure + build + run 封装
├── scripts/
│   ├── gen_data.py.tpl             # 数据生成框架（数学逻辑待填充）
│   └── verify_result.py.tpl        # 精度验证框架（tolerance 待填充）
└── kernel_skeleton/
    ├── 950_regbase.asc.tpl         # ascend950 regbase 骨架
    ├── 950_dag.asc.tpl             # ascend950 DAG 骨架
    └── 910b_membase.asc.tpl        # ascend910b membase 骨架
```

### 3.2 生成的项目结构

```
{output_dir}/{op_name}/
├── {op_name}.asc                   # 单文件：tiling struct + kernel + host main
├── CMakeLists.txt                  # 平台感知的 cmake
├── data_utils.h                    # 文件 I/O 工具
├── build.sh                        # 一键编译/运行
├── scripts/
│   ├── gen_data.py                 # 生成输入数据 + golden 参考
│   └── verify_result.py            # 精度对比验证
├── input/                          # 运行时由 gen_data.py 生成
└── output/                         # 运行时由 kernel 输出 + golden
```

### 3.3 CMakeLists.txt 模板

参数化点：

| 参数 | 950 regbase | 950 DAG | 910b membase |
|------|-------------|---------|-------------|
| `--npu-arch` | `dav-3510` | `dav-3510` | `dav-2201` |
| 项目名 | `{op_name}` | `{op_name}` | `{op_name}` |
| 源文件 | `{op_name}.asc` | `{op_name}.asc` | `{op_name}.asc` |

模板内容（参考 probe 的 CMakeLists.txt）：

```cmake
cmake_minimum_required(VERSION 3.16)
find_package(ASC REQUIRED)
project({{op_name}} LANGUAGES ASC CXX)

add_executable({{op_name}} {{op_name}}.asc)
target_compile_options({{op_name}} PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch={{npu_arch}}>
)
```

### 3.4 build.sh 模板

```bash
#!/bin/bash
set -e

BASE_PATH=$(cd "$(dirname $0)" && pwd)
BUILD_PATH="${BASE_PATH}/build"

usage() {
    echo "Usage: bash build.sh [OPTIONS]"
    echo "  --run       Build and run the kernel"
    echo "  --clean     Clean build artifacts"
    echo "  -j[n]       Parallel build threads (default: auto)"
}

# ... 参数解析 ...

# Configure
cmake -S "${BASE_PATH}" -B "${BUILD_PATH}"

# Build
cmake --build "${BUILD_PATH}" -j${THREAD_NUM}

# Check binary
BINARY="${BUILD_PATH}/{{op_name}}"
if [ ! -f "$BINARY" ]; then
    echo "[ERROR] Binary not found: $BINARY"
    exit 1
fi
echo "[INFO] Build succeeded: $BINARY"

# Run (if --run)
if [ "$RUN_MODE" = true ]; then
    cd "${BASE_PATH}"
    "${BINARY}"
    echo "[INFO] Kernel execution completed."
fi
```

### 3.5 .asc 骨架结构

三种模板共享相同的文件框架，差异在 kernel 实现部分：

```cpp
// ===== Section 1: Includes =====
#include <cstdint>
#include <cmath>
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"

// ===== Section 2: Tiling Struct =====
// [implementer 填充] 根据 design.md 的 tiling 策略定义字段
struct {{OpName}}TilingData {
    // TODO: implementer fills tiling fields
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ===== Section 3: Kernel Class =====
// [implementer 填充] 核心计算逻辑
class Kernel{{OpName}} {
public:
    __aicore__ inline Kernel{{OpName}}() = default;

    __aicore__ inline void Init(GM_ADDR /* inputs */, GM_ADDR /* outputs */,
                                 const {{OpName}}TilingData& tiling)
    {
        // TODO: implementer fills Init
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills Process
    }

private:
    // TODO: implementer fills member variables
};

// ===== Section 4: Kernel Entry =====
__global__ __vector__ void {{op_name}}_kernel(GM_ADDR /* inputs */, GM_ADDR /* outputs */,
                                               GM_ADDR tiling)
{
    __gm__ {{OpName}}TilingData *td = (__gm__ {{OpName}}TilingData *)tiling;
    {{OpName}}TilingData t;
    // TODO: implementer fills tiling copy

    Kernel{{OpName}} op;
    op.Init(/* inputs, outputs, */ t);
    op.Process();
}

// ===== Section 5: Host - KernelCall (固定模式) =====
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

    {{op_name}}_kernel<<<blockDim, nullptr, stream>>>(
        /* inputDevice[0], inputDevice[1], ..., */
        /* outputDevice[0], outputDevice[1], ..., */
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

// ===== Section 6: Host - main =====
// [implementer 填充] tiling 计算 + 参数设置
int32_t main(int32_t argc, char *argv[])
{
    // TODO: implementer fills shape constants, tiling computation, ArgInfo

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

**三种模板的差异点：**

| 区域 | 950 regbase | 950 DAG | 910b membase |
|------|-------------|---------|-------------|
| Kernel Entry 修饰符 | `__global__ __vector__` | `__global__ __aicore__` | `__global__ __vector__` |
| Kernel Class 风格 | 手动 SetFlag/WaitFlag 同步 | OpDag 框架回调 | TPipe + TQue 自动调度 |
| UB 分配 | `LocalMemAllocator` | DAG 框架管理 | `TPipe.InitBuffer` |
| 数据搬运 | `DataCopyPad` + 手动事件 | DAG 框架自动 | `DataCopy` + `EnQue/DeQue` |
| Tiling 传递 | GM_ADDR → 手动 copy struct | GM_ADDR → ElewiseBaseTiling | GM_ADDR → 手动 copy struct |

> **重要**：上述差异意味着三个 `.asc.tpl` 骨架文件的 **Section 3（Kernel Class）和 Section 4（Kernel Entry）内容各不相同**。上方展示的 Section 3/4 代码仅为 regbase/membase 示意。`950_dag.asc.tpl` 的 Kernel Entry 必须使用 `__global__ __aicore__`，Kernel Class 必须基于 OpDag 框架而非手动同步。每个 `.asc.tpl` 文件是独立的完整骨架，不共享 Section 3/4 代码。

### 3.6 gen_data.py 模板

```python
#!/usr/bin/env python3
"""Generate test data for {{OpName}} kernel direct invoke."""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# ===== Shape & dtype parameters =====
# TODO: tester fills from spec.json
# shape = (...)
# dtype = np.float16

# ===== Generate input data =====
# np.random.seed(42)
# TODO: tester fills input generation

# ===== Golden computation =====
# TODO: tester fills golden computation matching kernel's data path

# ===== Save files =====
# TODO: tester fills file save
```

### 3.7 verify_result.py 模板

```python
#!/usr/bin/env python3
"""Verify {{OpName}} kernel output against golden reference."""

import numpy as np
import sys

# Precision thresholds (from spec.json)
# TODO: tester fills per-dtype thresholds
CHECKS = [
    # ("output_name", "output/output_xxx.bin", "output/golden_xxx.bin", dtype, atol, rtol),
]

def verify_one(name, output_path, golden_path, dtype, atol, rtol):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    out_f32 = output.astype(np.float32)
    gld_f32 = golden.astype(np.float32)
    diff = np.abs(out_f32 - gld_f32)

    passed = np.allclose(out_f32, gld_f32, rtol=rtol, atol=atol)
    status = "PASSED" if passed else "FAILED"
    print(f"[{name}] Verification {status}")
    print(f"  Elements: {len(golden)}, Max diff: {np.max(diff):.6f}, Mean diff: {np.mean(diff):.6f}")
    print(f"  strict (atol={atol}, rtol={rtol}): "
          f"{np.sum(diff <= atol + rtol * np.abs(gld_f32))}/{len(golden)} "
          f"({np.sum(diff <= atol + rtol * np.abs(gld_f32)) / len(golden) * 100:.1f}%)")

    if not passed:
        mismatches = np.where(diff > atol + rtol * np.abs(gld_f32))[0]
        for i in mismatches[:5]:
            print(f"    [{i}]: output={float(output[i]):.6f}, golden={float(golden[i]):.6f}, diff={diff[i]:.6f}")

    return passed

def main():
    print("=" * 70)
    print("{{OpName}} Kernel Direct Invoke Verification")
    print("=" * 70)

    results = {}
    for name, out_path, gld_path, dtype, atol, rtol in CHECKS:
        results[name] = verify_one(name, out_path, gld_path, dtype, atol, rtol)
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

### 3.8 data_utils.h

直接复用 `ascendc-ops-dev-team/ops/add_rms_norm/probe/probe_bf16/data_utils.h`，包含 `ReadFile()` 和 `WriteFile()` 两个工具函数。无需模板化。

### 3.9 骨架生成机制

**生成时机**：MasterAgent 在 Step 2.5（实施计划）完成后、Step 3（implementer 调度）之前执行。

**生成方式**：MasterAgent 直接执行，不委托给 sub-agent。具体步骤：

1. Read 对应的 `.tpl` 模板文件
2. 对模板内容做字符串替换：`{{op_name}}` → 实际算子名（snake_case）、`{{OpName}}` → PascalCase 名、`{{npu_arch}}` → 平台对应的 arch 值
3. 使用 Write 工具将替换后的内容写入目标目录
4. 复制 `data_utils.h`（无需替换）

**完整生成步骤**：

1. 创建目标目录 `{output_dir}/{op_name}/` 及 `scripts/`、`input/`、`output/` 子目录
2. 根据 kernel_mode 选择 `.asc.tpl`（`950_regbase` / `950_dag` / `910b_membase`）→ 替换后写入 `{op_name}.asc`
3. 读取 `CMakeLists.txt.tpl` → 替换后写入 `CMakeLists.txt`
4. 读取 `build.sh.tpl` → 替换后写入 `build.sh`，赋予执行权限
5. 读取 `gen_data.py.tpl` → 替换后写入 `scripts/gen_data.py`
6. 读取 `verify_result.py.tpl` → 替换后写入 `scripts/verify_result.py`
7. 复制 `data_utils.h` → `data_utils.h`

**npu_arch 映射**：

| kernel_mode | npu_arch 值 |
|-------------|------------|
| regbase | `dav-3510` |
| dag | `dav-3510` |
| membase | `dav-2201` |

---

## 4. Implementer 调度设计

### 4.1 调度策略

分 2 次调度，不同 Agent 角色：

| 调度 | Agent | 模型 | 输入 | 输出 | 职责 |
|------|-------|------|------|------|------|
| 第一次 | ascendc-fusion-ops-implementer | Opus | spec.json + design.md + 骨架 .asc + PLATFORM_DIR | 完整 .asc 文件 | 填充 tiling struct、kernel class、main 中的 tiling 计算 |
| 第二次 | ascendc-fusion-ops-tester | Sonnet | spec.json + 已填充 .asc | gen_data.py + verify_result.py | 填充数学 golden 逻辑和精度阈值 |

### 4.2 Dispatch 信息（内嵌在 workflow 中）

调度信息内嵌在 `references/workflows/kernel_direct_invoke.md` 的对应 Step 中（与现有 workflow 的内嵌 dispatch 模式一致，不再使用已删除的 dispatch-templates.md）。

**Step 3.1 Dispatch：ascendc-fusion-ops-implementer**

```
Task prompt 要点：
- invoke_mode = "direct"
- 目标文件：{output_dir}/{op_name}/{op_name}.asc
- 骨架已生成，只需填充 TODO 标记的区域
- 必须 Read spec.json 和 design.md
- 必须 Read PLATFORM_DIR 下的知识文件（自助加载协议）
- 运行 knowledge_match.py 做 proactive 知识匹配
- 填充内容：Section 2（TilingData struct）、Section 3（Kernel class）、
  Section 4（kernel entry 的 tiling copy 和参数传递）、Section 6（main 中的常量和 tiling 计算）
- Section 5（KernelCall）已由模板生成，只需调整 kernel 调用的参数列表
- 编写完成后自行运行 bash build.sh 验证编译
```

**关键：dispatch template 必须包含以下覆盖指令**（避免 implementer 按默认多文件模式工作）：

```
【重要 - 直调模式】
本次任务为 Kernel 直调模式（invoke_mode = "direct"）。
与完整算子模式不同，你的全部工作在一个 .asc 文件中完成：
  {output_dir}/{op_name}/{op_name}.asc

该文件已由骨架模板生成，包含 6 个 Section（Includes / TilingData / Kernel Class /
Kernel Entry / KernelCall / main）。你需要填充标记为 TODO 的区域。

禁止：
- 创建 op_host/、op_kernel/、op_api/ 等目录
- 生成 _apt.cpp、_regbase.h、_def.cpp 等多文件结构
- 调用 build.sh --pkg（直调模式无算子包）

编译验证：bash build.sh（不是 build.sh --pkg --soc=xxx）
```

这段覆盖指令确保 implementer agent 不会按其默认 prompt 中的多文件假设工作，无需修改 agent prompt 文件本身。

**Step 3.3 Dispatch：ascendc-fusion-ops-tester**

```
Task prompt 要点：
- invoke_mode = "direct"
- 目标文件：{output_dir}/{op_name}/scripts/gen_data.py 和 verify_result.py
- 必须 Read spec.json 了解算子数学定义、输入输出 dtype
- 必须 Read 已填充的 .asc 文件了解 tiling struct 字段和测试 shape
- gen_data.py：生成随机输入 + 按算子数学公式计算 golden（需匹配 kernel 的计算路径，包括 Cast 精度损失）
- verify_result.py：填充 CHECKS 列表，per-output 指定 dtype 和精度阈值
- 精度阈值标准：fp16 atol/rtol=0.001, fp32 atol/rtol=0.0001, bf16 atol/rtol=0.004, int atol/rtol=0
- 编写完成后自行运行 python scripts/gen_data.py 验证脚本能正常生成数据
```

---

## 5. 编译与测试流程

### 5.1 编译

MasterAgent 执行（不委托给 sub-agent）：

```bash
cd {output_dir}/{op_name} && bash build.sh
```

验证条件：
- 退出码 == 0
- `build/{op_name}` 二进制文件存在且非空

失败 → 调度 compile_debugger（复用现有编译调试循环，传入 `invoke_mode = "direct"` 和编译命令差异）。

### 5.2 测试

```bash
cd {output_dir}/{op_name}
python scripts/gen_data.py              # 生成 input/ + output/golden_*.bin
bash build.sh --run                     # 编译（如需）+ 运行二进制
python scripts/verify_result.py         # 精度对比
```

verify_result.py 标准化输出格式（供 MasterAgent 解析）：
```
[output_name] Verification PASSED/FAILED
  Elements: N, Max diff: x.xxxxxx, Mean diff: x.xxxxxx
  strict (atol=x, rtol=x): pass_count/total (xx.x%)
Overall: PASSED/FAILED
```

### 5.3 精度调试循环

与现有 Step 4.6 复用，差异点：

| 项目 | 完整算子模式 | 直调模式 |
|------|------------|---------|
| 编译命令 | `bash build.sh --pkg --soc=xxx` | `bash build.sh` |
| 测试命令 | TTK cannsim/onboard | `gen_data.py` + `build.sh --run` + `verify_result.py` |
| debugger 修改目标 | op_kernel/ 下多文件 | 单个 `.asc` 文件 |
| 循环协议 | 最多 10 轮 | 最多 10 轮（不变） |
| 产物 | precision_fix_summary.json | precision_fix_summary.json（不变） |

**ascendc-fusion-ops-precision-debugger dispatch 适配**：在 `kernel_direct_invoke.md` Step 4.6 的内嵌 dispatch 中，当 `invoke_mode = "direct"` 时包含以下上下文：

```
【直调模式命令映射】
- 编译：cd {output_dir}/{op_name} && bash build.sh
- 运行：cd {output_dir}/{op_name} && bash build.sh --run
- 精度验证：cd {output_dir}/{op_name} && python scripts/verify_result.py
- 修改目标：{output_dir}/{op_name}/{op_name}.asc（单文件）
- 禁止创建 op_host/op_kernel 等目录结构
```

---

## 6. kernel_direct_invoke.md 工作流内容规格

`references/workflows/kernel_direct_invoke.md` 是直调模式的完整工作流定义，MasterAgent 在判定为直调模式后 Read 该文件执行。它是一个 **独立的完整流程文件**（不是 new_operator.md 的 delta）。

> **Step 编号约定**：直调模式使用 `D` 前缀（D1、D2、D3...）以避免与 new_operator.md 的 Step 编号（3.1a、3.1b、3.2 等）混淆。括号中标注对应的 new_operator.md Step 以便对照。

### 6.1 文件结构大纲

```markdown
# Kernel 直调模式工作流

## 适用条件
模式 1 新建算子 → 用户选择 "Kernel 直调模式"

## 不执行的 Step（显式禁止）
- new_operator.md Step 2.2（skeleton.py）— 直调模式有自己的骨架模板
- new_operator.md Step 2.3（golden.py / smoke_cases.py / unit_tests.py）— 直调模式用 gen_data.py + verify_result.py
- Gate: post_plan / post_implement / post_compile / pre_test — 与直调产物结构不兼容

## 前置变量
- op_name, OpName (snake_case / PascalCase)
- kernel_mode (regbase / dag / membase)
- PLATFORM_DIR
- invoke_mode = "direct"
- output_dir（用户指定 / config.yaml）

## D1：Spec 生成（= new_operator.md Step 1）
与完整算子模式完全相同。引用：new_operator.md Step 1.1 ~ 1.5。
Gate: post_spec（保留执行）。
产出：output/{op_name}/spec.json

## D2：设计（= new_operator.md Step 2.1 ~ 2.1b）
与完整算子模式完全相同，包括：
- Step 2.1a 并行资料搜集（5 个 sub-agent）
- Step B API 签名查询（并行，ascendc-fusion-ops-gatherer）
- Step 2.1b Knowledge Agent API 确认（ascendc-fusion-ops-knowledge 检索知识库验证 API 可用性）
- MasterAgent 综合生成 design.md
Gate: post_design（保留执行）。
产出：output/{op_name}/design.md

## D2.5：Design Cross Review（= new_operator.md Step 2.1.5）
与完整算子模式相同。ascendc-fusion-ops-cross-reviewer 审查 design ↔ spec 一致性。

## D3：实施计划（简化版，= new_operator.md Step 2.5 的简化）
不分 Phase1/Phase2，生成单 Task 实施计划。
Gate: post_plan 跳过（单 Task 无 Phase 结构）。
产出：output/{op_name}/implementation_plan.md

## D4：骨架生成（直调模式特有）
MasterAgent 自行执行（见本设计文档 §3.9 骨架生成机制）。
产出：{output_dir}/{op_name}/ 完整骨架项目

## D5：Implementer 调度（替代 new_operator.md Step 3.1a/3.1b）
Dispatch ascendc-fusion-ops-implementer（Opus），dispatch 信息内嵌在本 Step 中。
包含直调模式覆盖指令（见本设计文档 §4.2）。
产出：已填充的 {op_name}.asc

## D5.1：编译验证（替代 new_operator.md Step 4.1-4.3 + gate post_compile）
MasterAgent 运行 bash build.sh，检查退出码和二进制文件。
Gate: post_compile 跳过，改用直接二进制检查。
失败 → 调度 ascendc-fusion-ops-compile-debugger（传入 invoke_mode = "direct"）。

## D6：Tester 调度（直调模式特有）
Dispatch ascendc-fusion-ops-tester（Sonnet），dispatch 信息内嵌在本 Step 中。
产出：已填充的 gen_data.py + verify_result.py

## D7：精度测试（替代 new_operator.md Step 4.4-4.5）
MasterAgent 执行：
  python scripts/gen_data.py
  bash build.sh --run
  python scripts/verify_result.py
解析 verify_result.py 输出判断 PASSED/FAILED。

## D7.1：精度调试循环（复用 new_operator.md Step 4.6 协议，替换命令）
编译命令：bash build.sh
测试命令：gen_data.py + build.sh --run + verify_result.py
ascendc-fusion-ops-precision-debugger dispatch 追加 invoke_mode = "direct" 和命令映射。
可调度 ascendc-fusion-ops-knowledge 查询 pitfalls 辅助定位（与完整模式一致）。
最多 10 轮。

## D8：汇总（= new_operator.md Step 5）
与完整算子模式相同。
```

### 6.2 关键设计原则

- **独立完整**：MasterAgent Read 此文件后能独立执行全流程，不需要同时 Read new_operator.md
- **引用而非复制**：对于复用的 Step（1、2.1、2.1.5），写明"与 new_operator.md Step X 相同"并引用 Step 编号，但给出足够的上下文让 MasterAgent 知道该做什么
- **显式禁止**：在文件开头明确列出"本流程不执行的 Step"（2.2 skeleton.py、2.3 golden.py/smoke_cases.py/unit_tests.py）
- **内嵌 dispatch**：所有 sub-agent 调度信息直接写在对应 Step 中（与现有 workflow 的内嵌模式一致），不引用外部 dispatch-templates 文件

---

## 7. 需要新增/修改的文件清单

### 7.1 新增文件

| 文件 | 说明 |
|------|------|
| `references/workflows/kernel_direct_invoke.md` | 直调模式完整工作流定义（内容见上方 §6） |
| `references/templates/direct_invoke/CMakeLists.txt.tpl` | CMake 模板 |
| `references/templates/direct_invoke/build.sh.tpl` | 构建脚本模板 |
| `references/templates/direct_invoke/data_utils.h` | 文件 I/O 工具（从 probe 复制） |
| `references/templates/direct_invoke/scripts/gen_data.py.tpl` | 数据生成模板 |
| `references/templates/direct_invoke/scripts/verify_result.py.tpl` | 精度验证模板 |
| `references/templates/direct_invoke/kernel_skeleton/950_regbase.asc.tpl` | 950 regbase 骨架 |
| `references/templates/direct_invoke/kernel_skeleton/950_dag.asc.tpl` | 950 DAG 骨架 |
| `references/templates/direct_invoke/kernel_skeleton/910b_membase.asc.tpl` | 910b membase 骨架 |

### 7.2 修改文件

| 文件 | 变更内容 |
|------|---------|
| `CLAUDE.md` | 模式 1 新增直调子选项路由 + `invoke_mode` 变量说明 |
| `agent.md` | 通过 `python scripts/fusion_ops/gen_agent_md.py` 自动从 CLAUDE.md 重新生成（不手动编辑） |
| `references/workflows/new_operator.md` | 在 Step 1.1 平台确认后增加开发模式分支点，引导至 `kernel_direct_invoke.md` |
| `references/setup/config.example.yaml` | 新增 `direct_invoke` section 示例（见下方 §7.5） |
| `scripts/fusion_ops/gen_agent_md.py` | ~~路径 bug 已修复 (6d775c7)~~；添加 headless 模式对 `invoke_mode` 路由的处理 |

> **注意**：`dispatch-templates.md` 已在近期重构中删除，调度信息现在内嵌在各 workflow 文件中。直调模式的 dispatch 信息直接写在 `kernel_direct_invoke.md` 的对应 Step 中。

### 7.3 不需要修改的文件

- Agent prompt 文件（`agents/ascendc-fusion-ops/ascendc-fusion-ops-*.md`）：通过 workflow 内嵌 dispatch 的 `invoke_mode` 参数传递差异，Agent 自行适配
- 知识文件（`docs/knowledge/`）：直调模式完全复用
- gate 脚本（`scripts/fusion_ops/gate/`）：spec/design gate 不变；编译 gate 需要在 workflow 中用不同命令替代，不改脚本本身
- `references/guidelines/`（spec-guidelines.md / design-guidelines.md / planning-guidelines.md）：直调模式复用同样的规范
- `references/setup/init.sh`：agent 注册逻辑不受影响（新增的 workflow 文件不需要注册）

### 7.4 agent.md 同步说明

`agent.md` 现在通过 `python scripts/fusion_ops/gen_agent_md.py` 从 CLAUDE.md 自动生成，**不再手动编辑**。修改 CLAUDE.md 后运行该脚本即可。

脚本会自动处理 headless 适配差异：
- 输出路径确定：无 AskUserQuestion，从 config.yaml 读取；未配置时使用默认路径
- 开发模式选择：headless 模式下通过 driver prompt 中 `invoke_mode = "direct"` 控制（不依赖 config.yaml 字段）

### 7.5 config.yaml 新增字段

```yaml
# 在现有 config.yaml 结构中新增（可选）：
direct_invoke:
  output_dir: ""    # 直调模式输出目录，为空时交互询问用户
```

此字段为可选。config loader（`scripts/fusion_ops/config.py`）需做兼容处理：字段不存在时返回空字符串，不报错。避免对已有 config.yaml 造成破坏性变更。

---

## 8. 设计决策记录

| 决策 | 选项 | 选择 | 理由 |
|------|------|------|------|
| 入口方式 | 新增模式 8 vs 模式 1 子选项 | 模式 1 子选项 | 直调本质是新建算子的一种开发方式 |
| 代码结构 | 多文件 vs 单文件 | 单 `.asc` 文件 | 简洁，适合快速迭代 |
| 骨架生成 | LLM 生成 vs 模板 | 模板 + LLM 填充 | 模板保证结构正确，LLM 专注核心逻辑 |
| 测试脚本编写 | implementer vs tester | tester（Sonnet） | 与现有角色分工一致 |
| 输出路径 | 固定 vs 用户指定 | 用户指定（config.yaml 兜底） | 灵活性 |
| 平台支持 | 仅 950 vs 全平台 | 950 regbase/DAG + 910b membase | 全覆盖 |

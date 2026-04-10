#!/usr/bin/env python3
"""Lightweight operator generation pipeline.

Replaces the deprecated driver (scripts/driver/main.py) with a clean,
single-file pipeline.  Prompts reference agents/*.md and docs/knowledge/{950,910b}/*.md
by path — sub-agents Read() them at runtime.  No prompt content is copied.

Usage (programmatic):
    from scripts.fusion_ops.generate.pipeline import run_pipeline, PipelineConfig
    result = run_pipeline("rsqrt", config=PipelineConfig(), repo="ops-math", category="math")

Usage (from experiment framework):
    See scripts/experiment/generator.py
"""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

# Lock to serialize build.sh calls across parallel pipelines.
# AI generation stages (spec/design/implement) run concurrently;
# only compile steps acquire this lock to avoid build_out/ conflicts.
_build_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

from scripts.fusion_ops.config import cfg

AGENT_DIR = cfg.project_root
WORKSPACE = cfg.workspace_root
OUTPUT_DIR = cfg.output_dir
LOGS_DIR = cfg.project_root / "logs" / "generate"
REPOS = dict(cfg.repos)

# OpenCode settings
OPENCODE_BIN = cfg.opencode_bin or "opencode"
OPENCODE_AGENT = "build"
OPENCODE_FORMAT = "json"
OPENCODE_WORK_DIR = str(cfg.workspace_root)

# Backend → OpenCode model mapping
OPENCODE_MODELS = {
    "glm": "zai-coding-plan/glm-5",
    "kimi": "kimi-for-coding/k2p5",
    "minimax": "siliconflow/Pro/MiniMaxAI/MiniMax-M2.5",
}
OPENCODE_MODEL = OPENCODE_MODELS["glm"]  # legacy default

# Claude settings
CLAUDE_ALLOWED_TOOLS = "Read,Write,Edit,Bash,Glob,Grep"
CLAUDE_MAX_TURNS = 50
CLAUDE_MAX_TURNS_COMPILE_FIX = 80

# Stage → model mapping (Claude backend only)
CLAUDE_STAGE_MODELS = {
    "spec": "claude-sonnet-4-6",
    "design": "claude-sonnet-4-6",
    "implement": "claude-opus-4-6",
    "compile_fix": "claude-opus-4-6",
}

# Stage → default timeout (seconds)
STAGE_TIMEOUTS = {
    "spec": 600,
    "design": 900,
    "implement": 1200,
    "skeleton": 120,
    "compile": 600,
    "compile_fix": 1500,
}

# Idle detection: kill process if no output for this many seconds
IDLE_EXIT = 600


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class PipelineConfig:
    """Configuration for a single pipeline run."""
    backend: str = "glm"                          # "glm", "kimi", or "claude"
    cann_path: str = "/home/developer/Ascend/cann-9.0.0/"
    target_soc: str = "ascend950"
    kernel_mode: str | None = None                # "regbase", "dag", or None
    ref_ops: list[tuple[str, str, str]] | None = None  # [(repo, category, op_name), ...]
    max_retries: int = 2
    max_compile_fix: int = 3
    hide_original: bool = False
    anti_reference: bool = False
    description: str = ""                         # operator functional description
    skip_compile: bool = False                    # skip compile-fix loop


@dataclass
class StepResult:
    """Outcome of a single pipeline step."""
    stage: str
    success: bool
    errors: list[str] = field(default_factory=list)
    duration: float = 0.0
    log_file: str = ""


@dataclass
class PipelineResult:
    """Final outcome of run_pipeline()."""
    op_name: str
    status: str          # "OK", "FAILED", "TIMEOUT"
    failed_stage: str | None = None
    steps: list[StepResult] = field(default_factory=list)
    duration: float = 0.0


# ---------------------------------------------------------------------------
# Path helpers (match driver/prompts.py conventions)
# ---------------------------------------------------------------------------

def _knowledge_path(filename: str, soc: str = "") -> str:
    """Return path to a knowledge file, preferring platform-specific subdirectory.

    Resolution order:
      1. docs/knowledge/{platform_dir}/{filename}  (if soc given and file exists)
      2. docs/knowledge/{filename}                  (root fallback)

    For soc="" (no platform context), always returns the root path.
    """
    if soc:
        platform_dir = _get_platform_knowledge_dir(soc)
        platform_path = AGENT_DIR / platform_dir / filename
        if platform_path.exists():
            return str(platform_path)
    return str(AGENT_DIR / "docs" / "knowledge" / filename)


def _get_platform_knowledge_dir(soc: str) -> str:
    """Map SoC name to the platform-specific knowledge subdirectory."""
    if "ascend950" in soc:
        return "docs/knowledge/950"
    elif "ascend910b" in soc:
        return "docs/knowledge/910b"
    return "docs/knowledge"


def _pitfalls_paths(soc: str) -> list[str]:
    """Return list of platform-specific pitfall file paths for the given SoC.

    Platform dirs (and their subdirs like regbase/, dag/) contain split pitfall
    files (pitfalls_api.md, pitfalls_dtype.md, etc.) instead of a monolithic
    common_pitfalls.md.
    Falls back to root common_pitfalls.md if platform dir has no pitfall files.
    """
    platform_dir = _get_platform_knowledge_dir(soc)
    pitfall_dir = AGENT_DIR / platform_dir
    # Search both the platform dir and its subdirectories
    pitfall_files = sorted(pitfall_dir.glob("pitfalls_*.md"))
    pitfall_files.extend(sorted(pitfall_dir.glob("*/pitfalls_*.md")))
    if pitfall_files:
        return [str(f) for f in pitfall_files]
    # Fallback to root monolithic file
    return [str(AGENT_DIR / "docs" / "knowledge" / "common_pitfalls.md")]


def _pitfalls_for_phase(soc: str, phase: int | None) -> list[str]:
    """Return pitfall files filtered by implementation phase.

    Phase 1 (host + tiling + skeleton): pitfalls_structure, pitfalls_tiling
    Phase 2 (kernel compute):           pitfalls_api, pitfalls_dtype, pitfalls_runtime
    Phase None:                         all pitfalls (backward compat)
    """
    all_pitfalls = _pitfalls_paths(soc)
    if phase is None:
        return all_pitfalls
    if phase == 1:
        keywords = ("pitfalls_structure", "pitfalls_tiling")
    elif phase == 2:
        keywords = ("pitfalls_api", "pitfalls_dtype", "pitfalls_runtime")
    else:
        return all_pitfalls
    filtered = [p for p in all_pitfalls if any(kw in Path(p).name for kw in keywords)]
    return filtered if filtered else all_pitfalls


def _prompt_path(filename: str) -> str:
    return str(AGENT_DIR / "agents" / filename)


def _guidelines_path(filename: str) -> str:
    # Deprecated: guidelines directory removed. Kept as stub for legacy callers.
    return str(AGENT_DIR / "teams" / "ascendc-fusion-ops-team" / "references" / "workflows" / "kernel_direct_invoke.md")


def _workflow_path(filename: str) -> str:
    return str(AGENT_DIR / "teams" / "ascendc-fusion-ops-team" / "references" / "workflows" / filename)


def _output_path(op_name: str, filename: str) -> str:
    return str(AGENT_DIR / "output" / op_name / filename)


# ---------------------------------------------------------------------------
# Constraint sections (migrated from driver/prompts.py)
# ---------------------------------------------------------------------------

def _verification_errors_section(verification_errors: list | None) -> str:
    if not verification_errors:
        return ""
    lines = [
        "## PREVIOUS ATTEMPT FAILED — Verification Gate Errors:",
        "The following issues were detected by the automated verification system.",
        "Fix these SPECIFIC issues before resubmitting.",
        "",
    ]
    for e in verification_errors:
        lines.append(f"- {e}")
    lines.append("")
    return "\n".join(lines)


def _kernel_mode_section(kernel_mode: str | None) -> str:
    if not kernel_mode:
        return ""
    if kernel_mode == "regbase":
        return """
## 强制约束：kernel_mode = regbase（最高优先级，覆盖所有其他指令）

**重要**：regbase 模式 = 运行时用 regbase 执行，tiling 仍需 DAG 类型别名。
每个 regbase 算子同时需要 `_dag.h`（tiling 用）+ `_regbase.h`（kernel 运行时用）。

### 禁止（违反任何一条即为失败）：
- 禁止在 `_apt.cpp` 中使用 `ElementwiseSch` 或 `DAGSch` 作为运行时调度器
- 禁止在 `_regbase.h` 中 include DAG 调度头文件
- 禁止参考 abs、sqrt、reciprocal 等使用 DAG 调度执行的算子

### 必须创建的文件（regbase 模式共需 2 个 kernel 文件）：

**文件 1：`arch35/{op}_regbase.h`** — 运行时 kernel 计算
- 使用 `RegTensor<T>`、`MaskReg`、`__VEC_SCOPE__` 编写向量计算
- 使用 `DataCopy<T, LoadDist::DIST_NORM>` / `DataCopy<T, StoreDist::DIST_NORM_B32>` 搬运
- 使用 `UpdateMask<T>(size)` 管理掩码
- `_apt.cpp` 中通过 `TILING_KEY_IS(N)` 分发实例化：`XxxRegbase<float> op; op.Init(...); op.Process();`

**文件 2：`arch35/{op}_dag.h`** — 纯类型别名（仅供 tiling 使用）
- 必须 include `atvoss/elewise/elewise_sch.h`、`atvoss/util/dag.h`、`atvoss/util/placeholder.h`
- 只包含 `using OpXxx = Bind<Vec::Xxx<T>, ...>` 和 `using OpDag = DAGSch<...>`
- **不包含任何函数体或运行时逻辑**
- Vec 算子名必须在 api_whitelist.md 中确认存在

### 正确的参考算子（regbase 模式，分工参考）：

**结构 + tiling 参考**（_dag.h, _apt.cpp, _struct.h, tiling_arch35）：
- `{WORKSPACE}/ops-math/math/atan/` — DAG tiling + kernel 入口结构
  - `op_host/arch35/atan_tiling_arch35.h` + `.cpp` — tiling（DoTiling<AtanDag<U,T>::OpDag>）
  - `op_kernel/arch35/atan_dag.h` — DAG 类型别名
  - `op_kernel/atan_apt.cpp` — kernel 入口（TILING_KEY_IS 分发）
  - `op_kernel/atan_struct.h` — TilingData 结构体
  - ⚠️ `atan_regbase.h` 的计算部分使用高阶 `AscendC::Atan(LocalTensor)` API，**不是 MicroAPI 范式，禁止模仿其计算风格**

**regbase 计算参考**（_regbase.h 的 `__VEC_SCOPE__` + MicroAPI 写法）：
- `{WORKSPACE}/ops-math/math/cosh/op_kernel/arch35/cosh_regbase.h` — **MicroAPI 计算范式，优先参考**：
  - `__VEC_SCOPE__` 内使用 `RegTensor<float>` + `MaskReg` + `UpdateMask<float>(size)`
  - MicroAPI 计算指令：`Exp`, `Reciprocal`, `Add`, `Muls`
  - 数据搬运用 `DataCopy<float, LoadDist::DIST_NORM>` / `DataCopy<float, StoreDist::DIST_NORM_B32>`

### regbase 计算强制约束（design 和 implement 阶段均适用）：
- regbase `_regbase.h` 的 Compute 方法**必须**使用 `__VEC_SCOPE__` + `RegTensor` + `MicroAPI::` 指令
- **禁止**在 regbase kernel 中使用 `AscendC::XXX(LocalTensor)` 高阶 API 做计算（如 `AscendC::LeakyRelu`、`AscendC::Atan`）
- 如果 `AscendC::XXX` 存在对应的 `MicroAPI::XXX`，必须使用 MicroAPI 版本
- 数据搬运（GM↔UB）可以用 TQue 或 TBuf，两者均合法

### regbase 类结构模板：
```cpp
template <typename T>
class XxxRegbase {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR workspace,
        const XxxTilingData* tilingDataPtr, TPipe* pipePtr);
    __aicore__ inline void Process();  // 循环：CopyIn → Compute → CopyOut
private:
    __aicore__ inline void CopyIn(int64_t extent, int64_t gmOffset);
    __aicore__ inline void Compute(int64_t extent);  // __VEC_SCOPE__ + RegTensor + MicroAPI
    __aicore__ inline void CopyOut(int64_t extent, int64_t gmOffset);
};
```

### regbase Compute 核心模板（必须遵循此模式）：
```cpp
__VEC_SCOPE__
{
    RegTensor<float> vregIn, vregOut;
    MaskReg mask;
    uint32_t sreg = extent;
    constexpr uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(float);
    uint16_t loopNum = (extent + VL - 1) / VL;

    for (uint16_t i = 0; i < loopNum; i++) {
        mask = UpdateMask<float>(sreg);
        DataCopy<float, LoadDist::DIST_NORM>(vregIn, inAddr + i * VL);

        // 使用 MicroAPI 指令计算（如 Mul, Add, Exp, Muls, LeakyRelu 等）
        // 禁止使用 AscendC::XXX(LocalTensor) 高阶 API

        DataCopy<float, StoreDist::DIST_NORM_B32>(outAddr + i * VL, vregOut, mask);
    }
}
```
"""
    elif kernel_mode == "dag":
        return """
## 强制约束：kernel_mode = dag
- 此算子必须使用 **DAG 框架** 实现
- spec.json 中必须设置 `"kernel_mode": "dag"`
- kernel 文件使用 `_dag.h`（不是 `_regbase.h`）
- 必须 include `atvoss/elewise/elewise_sch.h` 和 `atvoss/util/dag.h`
"""
    return ""


def _platform_docs_section(target_soc: str, for_debugger: bool = False) -> str:
    lines = []
    if "ascend950" in target_soc:
        lines.append("")
        lines.append("## 平台专用文档（ascend950 — 必须执行以下 Read，不可跳过）")
        lines.append(f'- Read("{_prompt_path("implementer/950.md")}")  ← regbase 编程规范：MicroAPI 用法、循环变量类型(uint16_t)、禁止模式(RegLayout::NORMAL/CeilDiv/取地址)')
        lines.append(f'- Read("{_knowledge_path("api_reference_regbase.md", target_soc)}")  ← regbase API 完整参考')
        if for_debugger:
            lines.append(f'- Read("{_knowledge_path("api_whitelist.md", target_soc)}")  ← API 是否存在的快速验证')
        lines.append("")
    if "ascend910b" in target_soc:
        lines.append("")
        lines.append("## 平台专用文档（ascend910b — 必须执行以下 Read，不可跳过）")
        lines.append(f'- Read("{_knowledge_path("api_reference_membase.md", target_soc)}")  ← membase API 完整参考')
        if for_debugger:
            lines.append(f'- Read("{_knowledge_path("api_whitelist.md", target_soc)}")  ← API 是否存在的快速验证')
        lines.append("")
    return "\n".join(lines)


def _ref_ops_section(ref_ops: list | None) -> str:
    if not ref_ops:
        return ""
    lines = ["## 参考算子（请自行浏览以下目录，阅读关键文件：_regbase.h, _tiling_arch35.cpp, _apt.cpp, _def.cpp, config/*/_binary.json）"]
    for repo, cat, name in ref_ops:
        lines.append(f"- {WORKSPACE / repo / cat / name}/")
    return "\n".join(lines)


def _anti_reference_section(op_name: str, repo: str, category: str) -> str:
    target_dir = WORKSPACE / repo / category / op_name
    return f"""
## 严格限制：禁止参考目标算子已有实现
- 禁止读取、浏览、搜索目录：{target_dir}/
- 你只能参考【其他算子】的实现作为示例，不能参考本算子的已有代码
- 违反此限制将导致评估失败
"""


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _spec_prompt(
    op_name: str,
    target_soc: str,
    kernel_mode: str | None,
    description: str,
    cann_path: str,
    verification_errors: list | None = None,
) -> str:
    verify = _verification_errors_section(verification_errors)
    km = _kernel_mode_section(kernel_mode)
    return f"""{verify}你是算子需求分析师。请先读取需求分析指南：
Read("{_guidelines_path('spec-guidelines.md')}")

## 知识资源（请自行读取）
- {AGENT_DIR / 'data' / 'operator_catalog.json'}（用 Grep 搜索"{op_name}"及相似算子，不要全文读取）
- {_knowledge_path('hardware_spec.md', target_soc)}
{km}
## 任务
请分析并生成以下算子的需求规格：
- 算子名称：{op_name}
- 功能描述：{description or op_name}
- 目标平台：{target_soc}
- 数据类型：由你推荐
- CANN 环境：{cann_path}

## 输出
写入：{_output_path(op_name, 'spec.json')}
"""


def _design_prompt(
    op_name: str,
    repo: str,
    category: str,
    ref_ops: list | None,
    kernel_mode: str | None,
    anti_reference: bool,
    verification_errors: list | None = None,
    target_soc: str = "",
) -> str:
    verify = _verification_errors_section(verification_errors)
    ref_section = _ref_ops_section(ref_ops)
    anti_ref = _anti_reference_section(op_name, repo, category) if anti_reference else ""
    km = _kernel_mode_section(kernel_mode)

    return f"""{verify}## 绝对禁止事项（违反将导致输出被拒绝并重试）
- design.md 中禁止出现以下任何标记词（大小写均禁止）：TODO、TBD、PLACEHOLDER、placeholder、"to be determined"、"to be implemented"、"fill in"、"insert here"
- 所有章节必须有实质性技术内容。如果某个设计决策尚未确定，直接给出你的最佳推荐方案
- 违反以上任何一条，输出将被自动拒绝并消耗一次重试机会

你是算子架构师。请参考工作流文档末尾的附录 A (design.md 规范)：
Read("{_workflow_path('kernel_direct_invoke.md')}")

## 知识资源（请自行读取）
- {_knowledge_path('ascendc_programming_guide.md', target_soc)}
- {_knowledge_path('tiling_strategies.md', target_soc)}
- {_knowledge_path('hardware_spec.md', target_soc)}
- {_knowledge_path('op_structure_guide.md', target_soc)}

## 输入文件（请自行读取）
- {_output_path(op_name, 'spec.json')}

{ref_section}
{anti_ref}
{km}
## 任务
根据 spec.json 设计算子技术架构方案。

**重要：文件清单章节只列本算子目录下需要创建的文件**
- 不要在文件清单中列出框架头文件（如 atvoss/*.h、kernel_operator.h）
- 不要在文件清单中列出参考算子的文件（如 atan_apt.cpp、atan_regbase.h、atan_dag.h）
- 不要在文件清单中列出模板引擎已生成的样板文件（_def.cpp、_infershape.cpp、config/、CMakeLists.txt）
- 不要列出 UT 测试文件（test_*.cpp）——测试文件由测试框架单独生成
- 只列出需要手动编写的计算逻辑文件（{op_name}_apt.cpp、{op_name}_regbase.h、{op_name}_dag.h、{op_name}_tiling_arch35.cpp/.h、{op_name}_struct.h 等）
- 文件名必须包含本算子名 '{op_name}'，不得出现其他算子的名字
- 不要在文件清单中列出 spec.json 或 design.md —— 这些是流水线中间产物，不属于算子代码目录

### ascend950 文件命名标准（文件清单必须严格遵循）
- tiling: `op_host/arch35/{op_name}_tiling_arch35.cpp` + `op_host/arch35/{op_name}_tiling_arch35.h`
- kernel 入口: `op_kernel/{op_name}_apt.cpp`
- 计算逻辑: `op_kernel/arch35/{op_name}_regbase.h` 或 `op_kernel/arch35/{op_name}_dag.h`
- 结构体: `op_kernel/{op_name}_struct.h`
- **禁止使用非标准名称**（如 `{op_name}_tiling.h` 缺少 `_arch35` 后缀，或省略算子名的一部分）
- 文件名中的算子名必须是完整的 `{op_name}`，不能缩写

## 输出
写入：{_output_path(op_name, 'design.md')}

"""


def _implement_prompt(
    op_name: str,
    target_soc: str,
    repo: str,
    category: str,
    ref_ops: list | None,
    kernel_mode: str | None,
    cann_path: str,
    anti_reference: bool,
    attempt: int = 1,
    verification_errors: list | None = None,
    phase: int | None = None,
) -> str:
    verify = _verification_errors_section(verification_errors)
    ref_section = _ref_ops_section(ref_ops)
    anti_ref = _anti_reference_section(op_name, repo, category) if anti_reference else ""
    km = _kernel_mode_section(kernel_mode)
    platform_docs = _platform_docs_section(target_soc)
    target_dir = WORKSPACE / repo / category / op_name

    retry_prefix = ""
    if attempt >= 2:
        retry_prefix = f"""## 重试注意事项（第 {attempt} 次尝试）
注意：这是重试执行。代码可能已存在于 {target_dir}。
请检查现有代码是否完整，只修复缺失或损坏的文件。
不要从头阅读所有参考代码，直接检查已有文件并修复问题。
生成完所有必要文件后立即停止，不要做额外的代码走查。

"""

    # Phase-specific sections
    phase_section = ""
    if phase == 1:
        phase_section = """## Phase 1 约束（最高优先级）
此阶段只写 tiling 逻辑 + kernel 骨架，**禁止写任何 kernel 计算逻辑**。
- _regbase.h 中 Compute 方法写空实现（保留函数签名 + 空函数体 `{ (void)extent; }`）
- CopyIn/CopyOut 可以写完整的 DataCopy 实现
- __VEC_SCOPE__ 内不要写任何计算指令
- 此阶段目标：所有文件能通过 build.sh 编译

"""
    elif phase == 2:
        phase_section = f"""## Phase 2 约束（最高优先级）
Phase 1 代码已编译通过。先 Read 已有代码文件（特别是 {op_name}_regbase.h）了解骨架结构后再填充。
- 只修改 _regbase.h，填充 Compute 方法中的 __VEC_SCOPE__ + MicroAPI 计算逻辑
- 禁止修改 tiling 文件（*_tiling_arch35.cpp/.h）和 *_struct.h 和 *_dag.h
- 禁止修改 _apt.cpp（除非需要增加 TILING_KEY_IS 分支）

"""

    if phase == 1:
        task_desc = (
            "## 任务\n"
            f"Phase 1：根据 spec.json 和 design.md 编写 tiling 逻辑 + kernel 骨架（空 Compute 方法体）。\n"
            f"- 目标平台：{target_soc}\n"
            f"- CANN 环境：{cann_path}\n"
            "- 样板文件已存在于目标目录，请检查并只添加缺失文件\n"
            "- 禁止写 kernel 计算逻辑，确保代码能编译通过\n"
        )
    elif phase == 2:
        task_desc = (
            "## 任务\n"
            f"Phase 2：在已编译通过的骨架基础上填充 kernel 计算逻辑。\n"
            f"- 目标平台：{target_soc}\n"
            f"- CANN 环境：{cann_path}\n"
            "- 先 Read 已有的 _regbase.h 文件了解骨架结构\n"
            "- 禁止修改 tiling 文件和 _struct.h\n"
        )
    else:
        task_desc = (
            "## 任务\n"
            f"根据 spec.json 和 design.md 生成完整算子代码。\n"
            f"- 目标平台：{target_soc}\n"
            f"- CANN 环境：{cann_path}\n"
            "- 样板文件已存在于目标目录，请检查并只添加缺失的计算逻辑文件\n"
        )

    return f"""{verify}{retry_prefix}{phase_section}你是算子实现工程师。请先读取你的系统指令：
Read("{_prompt_path('implementer/main.md')}")

## 必读知识文件（跳过任何一项 = 输出被拒绝）

在写任何代码之前，你必须依次执行以下 Read() 命令。这不是建议，是硬性要求：
1. **[强制]** Read("{_knowledge_path('api_reference_host.md', target_soc)}")  ← host 侧 tiling API，不读此文件 host 代码必报错
2. **[强制]** Read("{_knowledge_path('coding_conventions.md', target_soc)}")  ← 命名规则、版权头、include guard
3. **[强制]** Read("{_knowledge_path('api_whitelist.md', target_soc)}")  ← 生成 kernel 代码前必须核对 API 存在性
4. Read("{_knowledge_path('op_structure_guide.md', target_soc)}")
5. 常见陷阱文档（按标签选择性读取，详见 implementer/main.md §条件模块加载）：
{"".join(f'   - Read("{p}")' + chr(10) for p in _pitfalls_for_phase(target_soc, phase))}
{platform_docs}
## 平台提示（用于条件模块加载）
- target_soc: {target_soc}
- category: {category}

## 输入文件（请自行读取）
- {_output_path(op_name, 'spec.json')}
- {_output_path(op_name, 'design.md')}

{ref_section}
{anti_ref}
{km}
## 重要：样板文件已由模板引擎生成
以下文件已确定性生成，保证结构正确，**禁止重写或删除**：
- CMakeLists.txt
- op_host/{op_name}_def.cpp
- op_host/{op_name}_infershape.cpp
- op_host/config/*/_binary.json
- op_host/config/*/_simplified_key.ini
- CI YAML 注册

你只需实现以下计算逻辑文件：
- op_host/arch35/{op_name}_tiling_arch35.cpp + {op_name}_tiling_arch35.h（tiling 实现 + 声明，ascend950，两个文件必须成对创建）
- op_kernel/{op_name}_apt.cpp（kernel 入口，ascend950）
- op_kernel/arch35/{op_name}_dag.h 或 {op_name}_regbase.h（计算逻辑）
- op_kernel/{op_name}_struct.h（TilingData 结构体定义 + 命名空间声明，kernel 和 host 共用）
- op_kernel/arch35/{op_name}_tiling_struct.h（tiling 数据结构，如 ElewiseBaseTiling wrapper）

### 命名空间约定（致命 — 不一致会导致 undeclared identifier 编译错误）
_struct.h 和 _dag.h 必须使用**同一个**命名空间，tiling.cpp 通过 `using namespace` 引入。
- _struct.h 命名空间统一用 `{ClassName}Ns`（如 `EluNs`、`LeakyReluNs`、`CeluV2Ns`）
- _dag.h 命名空间与参考算子保持一致：如参考算子用 `{ClassName}Ns` 则用 Ns，用 `{ClassName}Op` 则用 Op
- tiling.cpp 必须 `using namespace {与_dag.h一致的命名空间};`
- _apt.cpp 必须 `using namespace {与_struct.h一致的命名空间};`
如果目标包含 ascend910b，还需：
- op_host/pipeline/{op_name}_tiling.cpp
- op_kernel/{op_name}.cpp + {op_name}.h（pipeline 风格）

如果模板生成的文件有问题（如 dtype 不全、input/output 不对），可以修改但需保持格式规范。

## Tiling 文件模板（host 侧 GCC 编译，禁止包含 kernel 头文件）

### tiling_arch35.h 必须包含：
```cpp
#include "register/tilingdata_base.h"
#include "atvoss/elewise/elewise_tiling.h"  // ElewiseBaseTiling 类定义
#include "../../op_kernel/{op_name}_struct.h"     // TilingData 结构体
```

### tiling_arch35.cpp 必须包含：
```cpp
#include "{op_name}_tiling_arch35.h"
#include <graph/utils/type_utils.h>
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"
#include "register/op_def_registry.h"
#include "register/tilingdata_base.h"
#include "../../op_kernel/arch35/{op_name}_dag.h"  // DAG 类型，用于 DoTiling<>
```

### DoTiling 调用模板（按 dtype 分别实例化）：
**重要**：Dag 类型的命名空间前缀必须与 _dag.h 文件中的 namespace 声明一致：
- 如果 _dag.h 声明 `namespace {{Op}}Ns {{ struct {{Op}}Dag ... }}`，则用 `{{Op}}Ns::{{Op}}Dag<>` 或 `using namespace {{Op}}Ns;` 后直接 `{{Op}}Dag<>`
- 如果 _dag.h 声明 `namespace {{Op}}Op {{ struct {{Op}}Dag ... }}`，则用 `{{Op}}Op::{{Op}}Dag<>`

```cpp
// 示例 1：ops-nn activation（EluNs 命名空间，tiling.cpp 中 using namespace EluNs;）
elewiseBaseTiling.DoTiling<EluDag<half, float>::OpDag>(tiling->baseTiling);
elewiseBaseTiling.DoTiling<EluDag<float, float>::OpDag>(tiling->baseTiling);
elewiseBaseTiling.DoTiling<EluDag<bfloat16_t, float>::OpDag>(tiling->baseTiling);

// 示例 2：ops-math（AtanOp 命名空间，无 using namespace）
elewiseBaseTiling.DoTiling<AtanOp::AtanDag<half, float>::OpDag>(tiling->baseTiling);
elewiseBaseTiling.DoTiling<AtanOp::AtanDag<float, float>::OpDag>(tiling->baseTiling);
elewiseBaseTiling.DoTiling<AtanOp::AtanDag<bfloat16_t, float>::OpDag>(tiling->baseTiling);
```

### 致命陷阱：
- **禁止在 tiling 中 include `kernel_operator.h`** — kernel-only 头文件，host GCC 找不到
- **禁止在 tiling 中 include `*_regbase.h`** — regbase 包含 kernel API，会引入 kernel_operator.h
- tiling 只能通过 `*_dag.h`（纯类型别名）引用 kernel 计算图

## Reduce 算子特殊注意事项
如果算子名包含 'reduce'（如 reduce_sum, reduce_max, reduce_mean, reduce_prod）：
- Reduce 算子通常有 2 个输入：`x`（数据）和 `axes`（规约轴），**不要遗漏 axes 输入**
- _def.cpp 中必须声明与 spec.json 一致的 Input() 数量（通常 2 个）
- kernel 函数签名通常为：`(GM_ADDR x, GM_ADDR axes, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)`
- 原始算子使用 `atvoss/reduce/reduce_sch.h` 框架，请参考已有 reduce 算子的 _apt.cpp 和 _dag.h
- Reduce 算子的 tiling 使用 `atvoss/reduce/reduce_tiling.h`，不是 elewise_tiling.h
- **参考算子**：`{WORKSPACE}/ops-math/math/reduce_sum_v2/` 或同仓库的其他 reduce_* 算子

## 致命陷阱提醒（必读）
## 代码质量硬性要求（违反 = 输出被拒绝，与致命陷阱同等严重）
- **禁止空函数体**：_regbase.h 中的 Process()、Compute()、CopyIn()、CopyOut() 方法必须有实质性计算/搬运逻辑
  - `void Process() {{}}` 或 `void Process() {{ (void)extent; }}` 都是禁止的
  - 如果选择 regbase 方案，_regbase.h 必须包含完整的 __VEC_SCOPE__ 计算代码
  - 如果选择 DAG 方案，_dag.h 必须包含完整的 DAG 定义和 Vec:: 操作
- **禁止只创建文件框架而不填充逻辑** — 每个 TILING_KEY_IS 分支对应的类必须有完整的 Init + Process 实现
- **_struct.h 必须创建** — 包含 TilingData 结构体和命名空间声明，被 _apt.cpp 和 tiling.cpp 共同引用


- 生成 DAG 文件前，Vec::XXX 必须在白名单中确认存在。Vec::Ln/Vec::Neg/Vec::Sign 均不存在！详见 implementer/main.md "生成前强制检查" 章节。
- 禁止创建 op_api/ 目录，使用 ACLNNTYPE aclnn 自动生成接口。
- Tiling Key 编号约定：每个 spec.json dtype 对应一个唯一的 TILING_KEY。标准编号为 101=fp16(half), 102=fp32(float), 103=bf16(bfloat16_t)。_apt.cpp 中的 TILING_KEY_IS 分支必须与 tiling_arch35.cpp 中的 key 分配一致，且覆盖 spec.json 中所有 dtype。
- CMakeLists 只列有实际实现的平台。
- 所有函数参数必须使用（-Werror），未使用的加 (void)param;

{task_desc}
## 输出
写入：{target_dir}/

## 完成前自检清单（必须执行，不执行 = 输出被拒绝）

生成所有文件后、停止工作前，你必须逐条检查：
1. **文件完整性**：Read design.md 的「文件清单」章节，逐一确认每个文件是否已创建在目标目录下。缺少任何一个就立即补充
2. **无空函数体**：检查 _regbase.h 或 _dag.h 中的 Process/Compute 方法是否有实质性计算逻辑（不能是空的 `{{}}`）
3. **_apt.cpp 分支完整**：每个 TILING_KEY_IS 分支都必须有完整的类实例化 → Init → Process 调用链
4. **_struct.h 存在**：确认 op_kernel/{op_name}_struct.h 已创建，包含 TilingData 结构体和 BEGIN_TILING_DATA_DEF / END_TILING_DATA_DEF
5. **tiling .h + .cpp 成对**：确认 op_host/arch35/ 下同时存在 _tiling_arch35.h 和 _tiling_arch35.cpp
6. 如果有任何缺失或空实现，立即修复后再停止

"""


def _compile_fix_prompt(
    op_name: str,
    repo: str,
    category: str,
    target_soc: str,
    compile_errors: str,
    cann_path: str,
    verification_errors: list | None = None,
    phase: int | None = None,
) -> str:
    target_dir = WORKSPACE / repo / category / op_name
    debugger_platform_docs = _platform_docs_section(target_soc, for_debugger=True)

    phase_constraint = ""
    if phase == 1:
        phase_constraint = """
## Phase 1 编译修复约束（最高优先级）
此阶段只修复 host tiling 和 kernel 骨架代码。
- 禁止写入任何 kernel 计算逻辑（__VEC_SCOPE__ 内的 MicroAPI 调用）
- _regbase.h 中 Compute 方法体应保持为空实现
- 只修复 include 路径、类型声明、tiling 逻辑等编译问题

"""

    verify_section = ""
    if verification_errors:
        lines = [
            "## 实现验证门发现的问题（编译前自动检测）",
            "以下结构性问题在编译前已被自动检测到，很可能是编译失败的根因。",
            "请**优先修复这些问题**，再处理编译错误。",
            "",
        ]
        has_kernel_missing = False
        for ve in verification_errors:
            lines.append(f"- {ve}")
            if "kernel" in ve.lower() and ("missing" in ve.lower() or "not found" in ve.lower()):
                has_kernel_missing = True
        lines.append("")

        if has_kernel_missing:
            lines.extend([
                "### 诊断提示：kernel binary 缺失",
                "kernel binary 缺失通常由以下 3 个原因导致（按检查优先级）：",
                "1. simplified_key.ini 为空 → 检查 op_host/config/{soc}/*_simplified_key.ini，",
                "   必须至少包含 [ClassName]\\ndefault=0",
                "2. binary.json dtype 与 _def.cpp 不一致 → 对比两者的 dtype 列表",
                "3. CMakeLists SUPPORT_COMPUTE_UNIT 缺少目标 SoC → 检查是否包含所有目标平台",
                "",
            ])

        verify_section = "\n".join(lines)

    return f"""{verify_section}{phase_constraint}你是算子编译修复工程师。请先读取你的系统指令：
Read("{_prompt_path('compile_debugger.md')}")

## 知识资源（必须读取 — 直接执行以下 Read）
- 常见陷阱文档（用 Grep("@agents:.*comp", ...) 按标签搜索编译相关章节）：
{"".join(f"  - {p}" + chr(10) for p in _pitfalls_paths(target_soc))}- {_knowledge_path('api_whitelist.md', target_soc)}（验证报错 API 是否存在）
{debugger_platform_docs}
## 输入文件（请自行读取）
- {_output_path(op_name, 'spec.json')}
- {_output_path(op_name, 'design.md')}

## 代码目录（请自行读取所有源文件）
- {target_dir}/

## 编译错误信息
目标平台：{target_soc}
CANN 环境：{cann_path}

```
{compile_errors}
```

## 结构性诊断（在逐行修复前先执行）

**不要直接修复报错行。先做结构性对比：**

1. 读取参考算子 `{WORKSPACE}/ops-math/math/atan/` 中对应文件，对比 include 列表：
   - 参考的 tiling.h 包含：`register/tilingdata_base.h` + `atvoss/elewise/elewise_tiling.h` + `../../op_kernel/atan_struct.h`
   - 参考的 tiling.cpp 包含：`tiling_api.h` + `platform_ascendc.h` + `../../op_kernel/arch35/atan_dag.h`
   - 当前文件缺了哪些？有哪些多余的（尤其是 kernel_operator.h、*_regbase.h）？

2. 对比 DoTiling 调用：
   - 正确写法：`elewiseBaseTiling.DoTiling<AtanOp::AtanDag<half, float>::OpDag>(tiling->baseTiling)`
   - 当前是否缺少 `<DagType>` 模板参数？

3. 如果 kernel binary 缺失：
   - 检查 `*_dag.h` 中的 Vec 算子是否在 api_whitelist.md 中
   - 检查 simplified_key.ini 是否非空
   - 检查 binary.json 的 tiling_key 是否与 tiling 代码中 SetTilingKey 一致

## 任务
按 compile_debugger.md 的工作流程修复上述编译错误。

## Driver 严禁操作（违反将导致流水线中断）
- **禁止删除算子目录**（rm -rf、shutil.rmtree 等）
- **禁止重新生成整个算子**（不要重写全部文件，只修改有错误的文件）
- **禁止修改 CMakeLists.txt 中的 COMPUTE_UNIT/TILING_DIR 以移除平台**（除非错误明确指向平台配置）
- 如果错误是"目录不存在"(dir_missing)，**不要尝试修复**，直接报告失败

## 输出
- 修复日志写入：{_output_path(op_name, 'compile_fix_log.md')}
- 调试报告写入：{_output_path(op_name, 'debug_report.md')}
"""


# ---------------------------------------------------------------------------
# AI call wrappers
# ---------------------------------------------------------------------------

def _make_log_path(op_name: str, stage: str, attempt: int) -> Path:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return LOGS_DIR / f"{op_name}_{stage}_a{attempt}_{ts}.log"


def _run_claude(
    prompt: str, op_name: str, stage: str,
    timeout: int | None = None, model: str | None = None,
) -> dict:
    """Invoke ``claude -p`` with logging and timeout."""
    if timeout is None:
        timeout = STAGE_TIMEOUTS.get(stage, 600)

    log_path = _make_log_path(op_name, stage, 1)
    max_turns = CLAUDE_MAX_TURNS_COMPILE_FIX if stage == "compile_fix" else CLAUDE_MAX_TURNS

    env = os.environ.copy()
    env.pop("CLAUDECODE", None)
    env.pop("CLAUDE_CODE_SESSION", None)

    cmd = [
        "claude", "-p", prompt,
        "--allowedTools", CLAUDE_ALLOWED_TOOLS,
        "--max-turns", str(max_turns),
        "--model", model or CLAUDE_STAGE_MODELS.get(stage, "claude-opus-4-6"),
    ]

    start = time.time()
    timed_out = False
    output_chunks: list[str] = []

    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=str(AGENT_DIR),
        )
        with open(log_path, "w") as log_f:
            log_f.write(f"# {op_name} / {stage}\n# Started: {datetime.now().isoformat()}\n# Timeout: {timeout}s\n\n")
            while True:
                if time.time() - start > timeout:
                    timed_out = True
                    proc.kill()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                    break
                try:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    text = chunk.decode("utf-8", errors="replace")
                    output_chunks.append(text)
                    log_f.write(text)
                    log_f.flush()
                except Exception:
                    break

            if proc.poll() is None:
                try:
                    rem, _ = proc.communicate(timeout=30)
                    if rem:
                        text = rem.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

            exit_code = proc.returncode or 0
            duration = time.time() - start
            log_f.write(f"\n\n# Exit: {exit_code}  Duration: {duration:.1f}s  Timeout: {timed_out}\n")

    except FileNotFoundError:
        return {"success": False, "output": "'claude' not found", "log_file": str(log_path),
                "timed_out": False, "duration": round(time.time() - start, 1)}
    except Exception as e:
        return {"success": False, "output": f"EXCEPTION: {e}", "log_file": str(log_path),
                "timed_out": False, "duration": round(time.time() - start, 1)}

    full = "".join(output_chunks)
    rate_limited = "hit your limit" in full.lower() or "rate limit" in full.lower()
    return {
        "success": exit_code == 0 and not timed_out and not rate_limited,
        "output": full,
        "log_file": str(log_path),
        "timed_out": timed_out,
        "duration": round(duration, 1),
    }


def _run_opencode(
    prompt: str, op_name: str, stage: str,
    timeout: int | None = None,
    model: str | None = None,
) -> dict:
    """Invoke ``opencode run`` (GLM/Kimi backend) with logging and timeout."""
    if timeout is None:
        # OpenCode backends are slower than Claude; apply 1.5x multiplier
        timeout = int(STAGE_TIMEOUTS.get(stage, 600) * 1.5)

    if model is None:
        model = OPENCODE_MODEL

    log_path = _make_log_path(op_name, stage, 1)
    env = os.environ.copy()

    cmd = [
        OPENCODE_BIN, "run", prompt,
        "--model", model,
        "--agent", OPENCODE_AGENT,
        "--format", OPENCODE_FORMAT,
    ]

    start = time.time()
    timed_out = False
    output_chunks: list[str] = []

    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=OPENCODE_WORK_DIR,
        )
        with open(log_path, "w") as log_f:
            log_f.write(f"# {op_name} / {stage} ({model})\n# Started: {datetime.now().isoformat()}\n# Timeout: {timeout}s\n\n")
            stdout_fd = proc.stdout.fileno()
            idle_since: float | None = None

            while True:
                elapsed = time.time() - start
                if elapsed > timeout:
                    timed_out = True
                    proc.kill()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                    break

                ready, _, _ = select.select([stdout_fd], [], [], 5.0)
                if ready:
                    try:
                        chunk = os.read(stdout_fd, 4096)
                        if not chunk:
                            break
                        text = chunk.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                        log_f.flush()
                        idle_since = None
                    except Exception:
                        break
                else:
                    if proc.poll() is not None:
                        break
                    if idle_since is None:
                        idle_since = time.time()
                    elif time.time() - idle_since > IDLE_EXIT:
                        log_f.write(f"\n# Killing idle process after {IDLE_EXIT}s\n")
                        proc.kill()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.terminate()
                        break

            if proc.poll() is None:
                try:
                    rem, _ = proc.communicate(timeout=30)
                    if rem:
                        text = rem.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

            exit_code = proc.returncode or 0
            duration = time.time() - start
            log_f.write(f"\n\n# Exit: {exit_code}  Duration: {duration:.1f}s  Timeout: {timed_out}\n")

    except FileNotFoundError:
        return {"success": False, "output": f"'{OPENCODE_BIN}' not found", "log_file": str(log_path),
                "timed_out": False, "duration": round(time.time() - start, 1)}
    except Exception as e:
        return {"success": False, "output": f"EXCEPTION: {e}", "log_file": str(log_path),
                "timed_out": False, "duration": round(time.time() - start, 1)}

    full = "".join(output_chunks)
    rate_limited = _detect_rate_limit(full)
    return {
        "success": exit_code == 0 and not timed_out and not rate_limited,
        "output": full,
        "log_file": str(log_path),
        "timed_out": timed_out,
        "duration": round(duration, 1),
    }


def _detect_rate_limit(output: str) -> bool:
    import re
    lower = output.lower()
    keywords = ["rate limit", "too many requests", "请求过于频繁", "频率限制", "quota exceeded"]
    if any(kw in lower for kw in keywords):
        return True
    if re.search(r'\b429\b', lower):
        return True
    return False


def _run_ai(
    prompt: str, op_name: str, stage: str,
    backend: str, timeout: int | None = None,
) -> dict:
    """Route to GLM, Kimi, or Claude based on backend setting."""
    if backend in OPENCODE_MODELS:
        return _run_opencode(prompt, op_name, stage, timeout,
                             model=OPENCODE_MODELS[backend])
    else:
        return _run_claude(prompt, op_name, stage, timeout)


# ---------------------------------------------------------------------------
# Isolation (simplified from driver/isolation.py)
# ---------------------------------------------------------------------------

def _hide_original(op_name: str, repo: str, category: str) -> bool:
    """Remove target operator directory, keeping git safety sentinel."""
    repo_path = REPOS.get(repo)
    if not repo_path:
        return False
    target_dir = repo_path / category / op_name
    if not target_dir.is_dir():
        return False

    sentinel_path = OUTPUT_DIR / op_name / "hide_sentinel.json"
    sentinel_path.parent.mkdir(parents=True, exist_ok=True)

    rel_path = f"{category}/{op_name}"
    # Check git tracking
    try:
        r = subprocess.run(
            ["git", "-C", str(repo_path), "ls-tree", "-r", "--name-only", "HEAD", rel_path],
            capture_output=True, text=True, timeout=30,
        )
        tracked = r.returncode == 0 and r.stdout.strip() != ""
    except Exception:
        tracked = False

    sentinel = {
        "op_name": op_name, "status": "hiding", "repo": repo,
        "category": category, "original_path": str(target_dir),
        "rel_path": rel_path, "tracked_in_git": tracked,
        "timestamp": datetime.now().isoformat(),
    }
    with open(sentinel_path, "w") as f:
        json.dump(sentinel, f, indent=2)

    shutil.rmtree(target_dir)

    sentinel["status"] = "hidden"
    with open(sentinel_path, "w") as f:
        json.dump(sentinel, f, indent=2)

    print(f"  [isolation] deleted {op_name} (git-tracked={tracked})")
    return True


def _restore_original(op_name: str) -> None:
    """Restore original from git into output/{op}/original/ for comparison."""
    sentinel_path = OUTPUT_DIR / op_name / "hide_sentinel.json"
    if not sentinel_path.exists():
        return
    with open(sentinel_path) as f:
        sentinel = json.load(f)
    if sentinel.get("status") == "restored":
        return
    if not sentinel.get("tracked_in_git"):
        sentinel["status"] = "restored"
        with open(sentinel_path, "w") as f:
            json.dump(sentinel, f, indent=2)
        return

    repo_path = REPOS.get(sentinel.get("repo", ""))
    if not repo_path:
        sentinel["status"] = "restored"
        with open(sentinel_path, "w") as f:
            json.dump(sentinel, f, indent=2)
        return

    original_dir = OUTPUT_DIR / op_name / "original"
    if original_dir.exists():
        shutil.rmtree(original_dir)
    original_dir.mkdir(parents=True, exist_ok=True)

    rel_path = sentinel["rel_path"]
    try:
        r = subprocess.run(
            ["git", "-C", str(repo_path), "ls-tree", "-r", "--name-only", "HEAD", rel_path],
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode == 0 and r.stdout.strip():
            prefix = f"{rel_path}/"
            for rel_file in r.stdout.strip().splitlines():
                if not rel_file.startswith(prefix):
                    continue
                inner = rel_file[len(prefix):]
                cr = subprocess.run(
                    ["git", "-C", str(repo_path), "show", f"HEAD:{rel_file}"],
                    capture_output=True, text=True, timeout=30,
                )
                if cr.returncode == 0:
                    dest = original_dir / inner
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(cr.stdout)
    except Exception:
        pass

    sentinel["status"] = "restored"
    with open(sentinel_path, "w") as f:
        json.dump(sentinel, f, indent=2)
    print(f"  [isolation] restored original {op_name} to output/{op_name}/original/")


# ---------------------------------------------------------------------------
# Step functions
# ---------------------------------------------------------------------------

def _step_spec(
    op_name: str, config: PipelineConfig,
    verification_errors: list | None = None,
) -> StepResult:
    """Step 1.4: Generate spec.json."""
    from scripts.fusion_ops.gate.check import gate_post_spec

    prompt = _spec_prompt(
        op_name=op_name,
        target_soc=config.target_soc,
        kernel_mode=config.kernel_mode,
        description=config.description,
        cann_path=config.cann_path,
        verification_errors=verification_errors,
    )
    start = time.time()
    r = _run_ai(prompt, op_name, "spec", config.backend)
    duration = time.time() - start

    if not r["success"]:
        return StepResult("spec", False, [f"AI call failed: timed_out={r.get('timed_out')}"],
                          duration, r.get("log_file", ""))

    passed, gate_output = gate_post_spec(op_name)
    if not passed:
        errors = [line for line in gate_output.splitlines() if line.strip().startswith("✗")]
        return StepResult("spec", False, errors or [gate_output], duration, r.get("log_file", ""))

    return StepResult("spec", True, [], duration, r.get("log_file", ""))


def _step_design(
    op_name: str, repo: str, category: str, config: PipelineConfig,
    verification_errors: list | None = None,
) -> StepResult:
    """Step 2.1: Generate design.md."""
    from scripts.fusion_ops.gate.check import gate_post_design

    prompt = _design_prompt(
        op_name=op_name,
        repo=repo,
        category=category,
        ref_ops=config.ref_ops,
        kernel_mode=config.kernel_mode,
        anti_reference=config.anti_reference,
        verification_errors=verification_errors,
        target_soc=config.target_soc,
    )
    start = time.time()
    r = _run_ai(prompt, op_name, "design", config.backend)
    duration = time.time() - start

    if not r["success"]:
        return StepResult("design", False, [f"AI call failed: timed_out={r.get('timed_out')}"],
                          duration, r.get("log_file", ""))

    passed, gate_output = gate_post_design(op_name)
    if not passed:
        errors = [line for line in gate_output.splitlines() if line.strip().startswith("✗")]
        return StepResult("design", False, errors or [gate_output], duration, r.get("log_file", ""))

    return StepResult("design", True, [], duration, r.get("log_file", ""))


def _step_skeleton(op_name: str, repo: str, category: str) -> StepResult:
    """Step 2.2: Deterministic skeleton generation."""
    spec_path = OUTPUT_DIR / op_name / "spec.json"
    target_dir = WORKSPACE / repo / category / op_name

    start = time.time()
    cmd = [
        sys.executable,
        str(AGENT_DIR / "scripts" / "generate_skeleton.py"),
        str(spec_path),
        "--output-dir", str(target_dir),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(AGENT_DIR))
        duration = time.time() - start
        if proc.returncode != 0:
            return StepResult("skeleton", False,
                              [f"generate_skeleton.py failed: {proc.stderr or proc.stdout}"],
                              duration)
        return StepResult("skeleton", True, [], duration)
    except subprocess.TimeoutExpired:
        return StepResult("skeleton", False, ["Skeleton generation timed out"], time.time() - start)
    except Exception as e:
        return StepResult("skeleton", False, [str(e)], time.time() - start)


def _step_implement(
    op_name: str, repo: str, category: str, config: PipelineConfig,
    attempt: int = 1,
    verification_errors: list | None = None,
    phase: int | None = None,
) -> StepResult:
    """AI code generation.

    phase=1: Host + tiling + kernel skeleton (no compute). No gate check.
    phase=2: Kernel compute logic. Runs gate_post_implement.
    phase=None: Full implement (backward compat). Runs gate_post_implement.
    """
    stage_name = f"implement_p{phase}" if phase else "implement"

    prompt = _implement_prompt(
        op_name=op_name,
        target_soc=config.target_soc,
        repo=repo,
        category=category,
        ref_ops=config.ref_ops,
        kernel_mode=config.kernel_mode,
        cann_path=config.cann_path,
        anti_reference=config.anti_reference,
        attempt=attempt,
        verification_errors=verification_errors,
        phase=phase,
    )
    start = time.time()
    r = _run_ai(prompt, op_name, stage_name, config.backend)
    duration = time.time() - start

    if not r["success"]:
        return StepResult(stage_name, False, [f"AI call failed: timed_out={r.get('timed_out')}"],
                          duration, r.get("log_file", ""))

    # Phase 1: no gate check (compile will verify)
    if phase == 1:
        return StepResult(stage_name, True, [], duration, r.get("log_file", ""))

    # Phase 2 or full implement: run structural gate
    from scripts.fusion_ops.gate.check import gate_post_implement
    passed, gate_output = gate_post_implement(op_name, repo, category)
    if not passed:
        errors = [line for line in gate_output.splitlines() if line.strip().startswith("✗")]
        return StepResult(stage_name, False, errors or [gate_output], duration, r.get("log_file", ""))

    return StepResult(stage_name, True, [], duration, r.get("log_file", ""))


def _step_auto_fix(op_name: str, repo: str, category: str) -> StepResult:
    """Run validate_op.py --auto-fix (non-fatal)."""
    target_dir = WORKSPACE / repo / category / op_name
    start = time.time()
    cmd = [
        sys.executable,
        str(AGENT_DIR / "scripts" / "validate_op.py"),
        str(target_dir), "--auto-fix",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(AGENT_DIR))
        duration = time.time() - start
        # Non-fatal: always return success (auto-fix is best-effort)
        return StepResult("auto_fix", True, [], duration)
    except Exception:
        return StepResult("auto_fix", True, [], time.time() - start)


def _step_compile(
    op_name: str, repo: str, category: str,
    target_soc: str, cann_path: str,
) -> StepResult:
    """Step 4.2: Compile via build.sh."""
    from scripts.fusion_ops.gate.check import gate_post_compile

    repo_path = REPOS.get(repo)
    if not repo_path:
        return StepResult("compile", False, [f"Unknown repo: {repo}"])

    start = time.time()
    env = os.environ.copy()
    env["ASCEND_HOME_PATH"] = cann_path

    cmd = [
        "bash", "build.sh",
        "--pkg", f"--soc={target_soc}", f"--ops={op_name}", "-j16",
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True,
            timeout=600, cwd=str(repo_path), env=env,
        )
        duration = time.time() - start
        build_output = (proc.stdout or "") + (proc.stderr or "")

        if proc.returncode != 0:
            return StepResult("compile", False,
                              [f"build.sh exit code {proc.returncode}",
                               build_output[-2000:]],
                              duration)

        # build.sh exit 0 does NOT mean kernel .o exists — run gate
        passed, gate_output = gate_post_compile(
            op_name, str(repo_path), target_soc, build_output,
        )
        if not passed:
            errors = [line for line in gate_output.splitlines() if line.strip().startswith("✗")]
            return StepResult("compile", False,
                              errors or [gate_output, build_output[-1000:]],
                              duration)

        return StepResult("compile", True, [], duration)

    except subprocess.TimeoutExpired:
        return StepResult("compile", False, ["Compile timed out (600s)"], time.time() - start)
    except Exception as e:
        return StepResult("compile", False, [str(e)], time.time() - start)


def _step_compile_fix(
    op_name: str, repo: str, category: str,
    config: PipelineConfig,
    compile_errors: str,
    verification_errors: list | None = None,
    phase: int | None = None,
) -> StepResult:
    """AI-driven compile error fix."""
    stage_name = f"compile_fix_p{phase}" if phase else "compile_fix"
    prompt = _compile_fix_prompt(
        op_name=op_name,
        repo=repo,
        category=category,
        target_soc=config.target_soc,
        compile_errors=compile_errors,
        cann_path=config.cann_path,
        verification_errors=verification_errors,
        phase=phase,
    )
    start = time.time()
    r = _run_ai(prompt, op_name, stage_name, config.backend)
    duration = time.time() - start

    if not r["success"]:
        return StepResult(stage_name, False,
                          [f"AI call failed: timed_out={r.get('timed_out')}"],
                          duration, r.get("log_file", ""))

    return StepResult(stage_name, True, [], duration, r.get("log_file", ""))


# ---------------------------------------------------------------------------
# Pipeline orchestration
# ---------------------------------------------------------------------------

def run_pipeline(
    op_name: str,
    *,
    config: PipelineConfig,
    repo: str,
    category: str,
) -> PipelineResult:
    """Run the full generation pipeline: spec → design → skeleton → implement → compile.

    Returns a PipelineResult with per-step details.
    """
    pipeline_start = time.time()
    steps: list[StepResult] = []

    # Ensure output directory exists
    (OUTPUT_DIR / op_name).mkdir(parents=True, exist_ok=True)

    print(f"=== Pipeline: {op_name} (backend={config.backend}, soc={config.target_soc}) ===")

    # --- Optional: hide original code ---
    if config.hide_original:
        _hide_original(op_name, repo, category)

    try:
        # --- Step 1: spec ---
        for attempt in range(1, config.max_retries + 2):
            print(f"  [spec] attempt {attempt}...")
            errs = steps[-1].errors if steps and steps[-1].stage == "spec" else None
            result = _step_spec(op_name, config, verification_errors=errs)
            steps.append(result)
            if result.success:
                print(f"  [spec] OK ({result.duration:.0f}s)")
                break
            print(f"  [spec] FAILED: {result.errors[:2]}")
            if attempt > config.max_retries:
                return PipelineResult(op_name, "FAILED", "spec", steps, time.time() - pipeline_start)

        # --- Step 2: design ---
        for attempt in range(1, config.max_retries + 2):
            print(f"  [design] attempt {attempt}...")
            errs = steps[-1].errors if steps and steps[-1].stage == "design" else None
            result = _step_design(op_name, repo, category, config, verification_errors=errs)
            steps.append(result)
            if result.success:
                print(f"  [design] OK ({result.duration:.0f}s)")
                break
            print(f"  [design] FAILED: {result.errors[:2]}")
            if attempt > config.max_retries:
                return PipelineResult(op_name, "FAILED", "design", steps, time.time() - pipeline_start)

        # --- Step 3: skeleton (deterministic, no retry) ---
        print("  [skeleton]...")
        result = _step_skeleton(op_name, repo, category)
        steps.append(result)
        if not result.success:
            print(f"  [skeleton] FAILED: {result.errors[:2]}")
            return PipelineResult(op_name, "FAILED", "skeleton", steps, time.time() - pipeline_start)
        print(f"  [skeleton] OK ({result.duration:.0f}s)")

        # --- Step 4: implement Phase 1 (host + tiling + kernel skeleton) ---
        for attempt in range(1, config.max_retries + 2):
            print(f"  [implement_p1] attempt {attempt}...")
            errs = steps[-1].errors if steps and steps[-1].stage == "implement_p1" else None
            result = _step_implement(op_name, repo, category, config, attempt=attempt,
                                     verification_errors=errs, phase=1)
            steps.append(result)
            if result.success:
                print(f"  [implement_p1] OK ({result.duration:.0f}s)")
                break
            print(f"  [implement_p1] FAILED: {result.errors[:2]}")
            if attempt > config.max_retries:
                return PipelineResult(op_name, "FAILED", "implement_p1", steps, time.time() - pipeline_start)

        # --- Step 5: compile Phase 1 (verify host + skeleton compiles) ---
        if not config.skip_compile:
            for fix_cycle in range(config.max_compile_fix + 1):
                label = "compile_p1" if fix_cycle == 0 else f"compile_p1 (after fix #{fix_cycle})"
                print(f"  [{op_name}][{label}] waiting for build lock...")
                with _build_lock:
                    print(f"  [{op_name}][{label}] building...")
                    compile_result = _step_compile(op_name, repo, category, config.target_soc, config.cann_path)
                compile_result.stage = "compile_p1"
                steps.append(compile_result)

                if compile_result.success:
                    print(f"  [{op_name}][{label}] OK ({compile_result.duration:.0f}s)")
                    break

                print(f"  [{op_name}][{label}] FAILED: {compile_result.errors[:2]}")

                if fix_cycle >= config.max_compile_fix:
                    return PipelineResult(op_name, "FAILED", "compile_p1", steps, time.time() - pipeline_start)

                compile_errors_text = "\n".join(compile_result.errors)
                print(f"  [{op_name}][compile_fix_p1 #{fix_cycle + 1}]...")
                fix_result = _step_compile_fix(
                    op_name, repo, category, config,
                    compile_errors=compile_errors_text,
                    phase=1,
                )
                steps.append(fix_result)
                if not fix_result.success:
                    print(f"  [{op_name}][compile_fix_p1] AI fix failed")
                    return PipelineResult(op_name, "FAILED", "compile_fix_p1", steps, time.time() - pipeline_start)
                print(f"  [{op_name}][compile_fix_p1] done ({fix_result.duration:.0f}s), recompiling...")

        # --- Step 6: implement Phase 2 (kernel compute logic) ---
        for attempt in range(1, config.max_retries + 2):
            print(f"  [implement_p2] attempt {attempt}...")
            errs = steps[-1].errors if steps and steps[-1].stage == "implement_p2" else None
            result = _step_implement(op_name, repo, category, config, attempt=attempt,
                                     verification_errors=errs, phase=2)
            steps.append(result)
            if result.success:
                print(f"  [implement_p2] OK ({result.duration:.0f}s)")
                break
            print(f"  [implement_p2] FAILED: {result.errors[:2]}")
            if attempt > config.max_retries:
                return PipelineResult(op_name, "FAILED", "implement_p2", steps, time.time() - pipeline_start)

        # --- Step 7: auto_fix (non-fatal) ---
        print("  [auto_fix]...")
        result = _step_auto_fix(op_name, repo, category)
        steps.append(result)

        # --- Step 8: final compile-fix loop ---
        if config.skip_compile:
            print(f"  [{op_name}] compile skipped (skip_compile=True)")
            total_duration = time.time() - pipeline_start
            return PipelineResult(op_name, "OK", None, steps, total_duration)

        for fix_cycle in range(config.max_compile_fix + 1):
            label = "compile" if fix_cycle == 0 else f"compile (after fix #{fix_cycle})"
            print(f"  [{op_name}][{label}] waiting for build lock...")
            with _build_lock:
                print(f"  [{op_name}][{label}] building...")
                compile_result = _step_compile(op_name, repo, category, config.target_soc, config.cann_path)
            steps.append(compile_result)

            if compile_result.success:
                print(f"  [{op_name}][{label}] OK ({compile_result.duration:.0f}s)")
                break

            print(f"  [{op_name}][{label}] FAILED: {compile_result.errors[:2]}")

            if fix_cycle >= config.max_compile_fix:
                return PipelineResult(op_name, "FAILED", "compile", steps, time.time() - pipeline_start)

            compile_errors_text = "\n".join(compile_result.errors)
            print(f"  [{op_name}][compile_fix #{fix_cycle + 1}]...")
            fix_result = _step_compile_fix(
                op_name, repo, category, config,
                compile_errors=compile_errors_text,
            )
            steps.append(fix_result)
            if not fix_result.success:
                print(f"  [{op_name}][compile_fix] AI fix failed")
                return PipelineResult(op_name, "FAILED", "compile_fix", steps, time.time() - pipeline_start)
            print(f"  [{op_name}][compile_fix] done ({fix_result.duration:.0f}s), recompiling...")

        total_duration = time.time() - pipeline_start
        print(f"=== Pipeline {op_name}: OK ({total_duration:.0f}s) ===")
        return PipelineResult(op_name, "OK", None, steps, total_duration)

    finally:
        # --- Restore original (if hidden) ---
        if config.hide_original:
            _restore_original(op_name)

# Ascend C 算子开发多智能体系统

面向昇腾 NPU 的算子开发多 Agent 系统。通过 MasterAgent（直接完成需求分析、架构设计、计划编写）+ 专业子 Agent + 12 个 Skill 的流水线协作，覆盖算子需求分析、架构设计、代码生成、编译调试、精度验证和性能调优的全流程。

## 目录

- [系统架构](#系统架构)
- [工作模式](#工作模式)
- [Agent 角色表](#agent-角色表)
- [新建算子流程](#新建算子流程)
- [调试修复流程](#调试修复流程)
- [Benchmark 对比系统](#benchmark-对比系统)
- [Skill 命令](#skill-命令)
- [平台与编程范式](#平台与编程范式)
- [知识资源](#知识资源)
- [脚本工具](#脚本工具)
- [环境要求](#环境要求)
- [快速开始](#快速开始)

---

## 系统架构

```
opencann-skills/
├── CLAUDE.md                          # 平台级配置
│
├── agents/
│   └── fusion-ops/                    # 专业 Agent 的 system prompt（kebab-case）
│       ├── implementer/               #   代码生成（含子专家）
│       ├── spec-reviewer.md           #   Spec 合规审查
│       ├── validator.md               #   代码验证
│       ├── tester.md                  #   测试验证
│       ├── compile-debugger.md        #   编译调试
│       ├── precision-debugger.md      #   精度调试
│       ├── cross-reviewer.md          #   交叉审查
│       └── architect.md               #   系统变更审查
│
├── skills/                            # Skill 模块（可通过 /命令 调用）
│   ├── cannsim/                       #   /cannsim — 仿真测试
│   ├── ascendc-compile/               #   /compile — 编译构建
│   ├── ascendc-perf-tuning/           #   /perf-tuning — 性能调优
│   ├── ascendc-precision-verify/      #   /precision-verify — 精度验证
│   ├── ascendc-ttk/                   #   /ttk — TBEToolkits 测试
│   ├── gitcode/                       #   /gitcode — GitCode 平台交互
│   ├── ascendc-log-analyze/           #   /log-analyze — 日志分析
│   ├── ascendc-whitebox-design/       #   /whitebox-design — 白盒测试
│   └── skill-creator/                 #   /skill-creator — Skill 创建向导
│
├── teams/ascendc-fusion-ops-team/     # 团队配置
│   ├── CLAUDE.md                      # MasterAgent 编排逻辑（系统入口）
│   ├── AGENT.md                       # Agent 定义
│   ├── ARCHITECTURE.md                # 架构说明
│   ├── README.md                      # 本文件
│   └── references/
│       ├── dispatch-templates.md      # 子 Agent 调度模板
│       ├── operator_catalog.json      # 694 个算子的结构化元数据
│       ├── quickstart.md              # 快速上手指南
│       ├── guidelines/                # Agent 指南文件（spec/design/plan 等）
│       ├── workflows/                 # 工作流定义
│       └── setup/                     # 环境搭建
│           ├── setup_guide.md         # 环境配置指南
│           ├── configure.sh           # 交互式配置脚本
│           ├── init.sh                # 自动检测初始化脚本
│           ├── config.example.yaml    # 配置模板
│           └── requirements.txt       # Python 依赖
│
├── docs/
│   ├── knowledge/                     # 领域知识文档
│   │   ├── 950/                       #   Ascend 950 平台知识
│   │   ├── 910b/                      #   Ascend 910B 平台知识
│   │   └── *.md                       #   平台无关知识
│   ├── ascendc_dev_guide/             # CANN 开发指南（29 份 MD）
│   └── op_dev_tool_guide/             # 工具用户指南（58 份 MD）
│
├── scripts/
│   └── fusion_ops/                    # 团队脚本
│       ├── config.py                  # 配置加载模块（读取 config.yaml）
│       ├── validate_op.py             # 算子目录结构验证
│       ├── precision_test.py          # 精度测试统一入口
│       ├── compile_test.py            # 编译测试
│       ├── knowledge_match.py         # 知识匹配引擎
│       ├── gate/                      # Harness 门禁脚本
│       ├── generate/                  # 代码生成脚本
│       ├── hooks/                     # Git hooks
│       ├── experiment/                # 实验评测框架
│       └── benchmark_compare/         # Benchmark 对比引擎
│
└── output/                            # Agent 中间产物（运行时生成，不入库）
```

目标代码仓库位于上级目录：

| 仓库 | 路径 | 说明 |
|------|------|------|
| ops-math | `../ops-math/` | 数学算子（abs, exp, sqrt, softmax 等） |
| ops-nn | `../ops-nn/` | 神经网络算子（relu, gelu, layernorm 等） |
| ops-cv | `../ops-cv/` | 计算机视觉算子（resize, crop 等） |
| ops-transformer | `../ops-transformer/` | Transformer 算子（attention, embedding 等） |

---

## 工作模式

系统根据用户意图自动判断工作模式：

| 模式 | 触发条件 | 说明 |
|------|---------|------|
| **新建算子** | "帮我实现 XXX 算子" | 完整 5 阶段流水线 |
| **调试修复** | "编译报错"、"精度不对" | 调度专项调试 Agent |
| **分析咨询** | "这个算子怎么工作的" | 仅分析，不生成代码 |
| **Benchmark 对比** | "benchmark"、"对比算子" | AI 生成 vs 原始算子对比 |
| **系统变更审查** | 修改 agents/、CLAUDE.md 等 | architect Agent 审查 |

---

## Agent 角色表

| # | Agent | 模型 | 角色 | 输出 |
|---|-------|------|------|------|
| 0 | MasterAgent | **Opus** | 需求分析 + 架构设计 + 计划编写（含资料搜集子agent） | spec.json, design.md, implementation_plan.md |
| 1 | implementer | **Opus** | 代码生成 | 写入 ops-* 仓库 |
| 2 | spec_reviewer | Sonnet | Spec 合规审查 | spec_review.json |
| 3 | validator | Sonnet | 代码验证（结构 + 一致性） | validation_report.md |
| 4 | tester | Sonnet | 用例生成 + 精度测试 | precision_report.json |
| 5 | compile_debugger | **Opus** | 编译 / 运行时调试 | debug_report.md |
| 6 | precision_debugger | **Opus** | 精度问题定位 | precision_debug_report.md |
| 7 | architect | Sonnet | 系统变更审查 | reviews/review_N.json |

**调度规则**：Opus Agent 使用默认模型，Sonnet Agent 指定 `model = "sonnet"`。

---

## 新建算子流程

```
用户请求："帮我在 ascend950 上实现一个 leaky_relu 算子"
  │
  ▼
┌─ Step 1: 需求 + 设计 + 计划阶段（MasterAgent 直接完成）──────┐
│                                                              │
│  1.1 MasterAgent 收集需求（平台/dtype/规模/约束/CANN路径）    │
│  1.2 MasterAgent 歧义检测，用户确认                           │
│  1.3 MasterAgent → 规格生成 → spec.json                      │
│      ◄── 用户确认 spec                                       │
│  1.4 资料搜集子agent 并行读取平台知识、API 参考、陷阱库       │
│  1.5 MasterAgent → 架构设计 → design.md                      │
│      ◄── 用户确认设计                                        │
│  1.6 MasterAgent → 实施计划 → implementation_plan.md         │
│  1.7 generate_skeleton.py → CMakeLists/_def/_infershape 骨架 │
│  1.8 generate_golden/smoke/ut → 测试先行                     │
└──────────┬───────────────────────────────────────────────────┘
           ▼
┌─ Step 2: 实现阶段 ─────────────────────────────────────────┐
│                                                              │
│  2.1 implementer → 代码生成（写入 ops-* 仓库）               │
│  2.2 spec_reviewer → 合规审查                                │
│      PASS → 继续 │ DEVIATION → 修复后重审（上限 3 次）        │
└──────────┬───────────────────────────────────────────────────┘
           ▼
┌─ Step 3: 验证阶段 ─────────────────────────────────────────┐
│                                                              │
│  3.1 validator → 结构验证 + 跨文件一致性检查                  │
│  3.2 编译：build.sh → 失败则 compile_debugger 修复           │
│  3.3 UT 测试：InferShape + Tiling 单元测试                   │
│  3.4 冒烟测试：TTK → 失败则 precision_debugger 修复          │
│  3.5 tester → 精度测试 → precision_report.json               │
└──────────┬───────────────────────────────────────────────────┘
           ▼
┌─ Step 4: 汇总 ─────────────────────────────────────────────┐
│  文件清单 + 验证结果 + 精度报告 + 编译命令 + 后续建议         │
└──────────────────────────────────────────────────────────────┘
```

每个 Step 之间默认暂停等用户确认。用户说"全自动"时跳过确认。

---

## 调试修复流程

```
错误信息 ──→ MasterAgent 判断错误类型
              │
              ├─ 编译/运行时错误 → compile_debugger
              │                    直接修改代码 → 重新编译验证
              │
              └─ 精度错误 ────→ precision_debugger
                                 定位根因 → 修复 → 重新测试
```

调试 Agent 自动加载 `common_pitfalls.md`、`hardware_spec.md` 和对应平台的 API 参考文档。

---

## Benchmark 对比系统

对比 AI 生成的算子与仓库原始算子，支持代码差异、编译验证、精度和性能对比。

```bash
# 仅代码对比
python -m scripts.benchmark_compare <op_name> --code-only

# 完整对比（编译 + 仿真 + 精度 + 性能）
python -m scripts.benchmark_compare <op_name>

# 指定 shape 和 dtype
python -m scripts.benchmark_compare <op_name> --shapes "1024,2048" --dtypes "fp16,fp32"
```

产出：`output/<op>/comparison_report.json` + `comparison_report.md`

---

## Skill 命令

在 Claude Code 中通过 `/命令` 调用：

| 命令 | 用途 |
|------|------|
| `/compile` | 编译算子（build.sh） |
| `/cannsim` | Ascend950 仿真（cannsim） |
| `/ttk` | TBEToolkits 真机/仿真测试 |
| `/precision-verify` | 精度验证（cannsim 输出 vs golden） |
| `/perf-tuning` | 性能分析与调优 |
| `/gitcode` | GitCode 平台操作（PR、Issue 等） |
| `/skill-creator` | 创建新 Skill |

---

## 平台与编程范式

| 平台 | 范式 | Kernel 文件 | 关键 API |
|------|------|------------|---------|
| **ascend950** | regbase (arch35) | `_apt.cpp` + `_regbase.h` | MicroAPI, RegTensor, LoadDist/StoreDist |
| **ascend910b** | membase | `<op>.cpp` + `<op>.h` | TQue, TBuf, GlobalTensor, DataCopy |

**关键约束**：
- 两种范式指令集不兼容，不能混用
- `_def.cpp` 的 `AddConfig` 必须与 `CMakeLists.txt` 的 `SUPPORT_COMPUTE_UNIT` 一致
- 流程开始前必须先确认目标平台

---

## 知识资源

### 领域知识（docs/knowledge/）

27 份专题文档，按用途分组：

| 类别 | 文件 | 说明 |
|------|------|------|
| API 参考 | `api_reference_{regbase,membase,host,dag,sync}.md`, `api_whitelist.md` | 按平台和层级拆分的 API 文档 |
| 硬件 | `hardware_spec.md` | SoC 型号、UB 容量、dtype 支持 |
| 编程指南 | `ascendc_programming_guide.md`, `coding_conventions.md` | 编程范式、命名规范 |
| Tiling | `tiling_strategies.md`, `tiling_checklist.md`, `tiling_pattern_*.md` | Tiling 策略与模式库 |
| 算子结构 | `op_structure_guide.md`, `kernel_code_patterns.md` | 文件结构、代码模式 |
| 避坑 | `common_pitfalls.md` | 已知错误模式 |

### CANN 官方文档

| 来源 | 目录 | 文件数 |
|------|------|-------|
| Ascend C 算子开发指南 | `docs/ascendc_dev_guide/` | 29 |
| 算子开发工具用户指南 | `docs/op_dev_tool_guide/` | 58 |

### 算子目录

`teams/ascendc-fusion-ops-team/references/operator_catalog.json` 包含 694 个算子的结构化元数据（输入输出定义、dtype、文件路径等），由 `scripts/fusion_ops/build_catalog.py` 从各仓库 `_def.cpp` 解析生成。

---

## 脚本工具

| 脚本 | 用途 |
|------|------|
| `validate_op.py` | 验证算子目录结构完整性 |
| `precision_test.py` | 精度测试统一入口 |
| `compile_test.py` | 编译测试 |
| `test_integrity.py` | 测试完整性门禁（前置/后置检查） |
| `build_catalog.py` | 从各仓库生成算子目录 |
| `generate_skeleton.py` | 生成算子骨架（CMakeLists、_def、_infershape 等） |
| `generate_golden.py` | 生成 Python golden 参考 |
| `generate_smoke_cases.py` | 生成 TTK 冒烟测试用例 |
| `generate_ut.py` | 生成 InferShape / Tiling 单元测试 |

---

## 环境要求

| 项目 | 要求 |
|------|------|
| CPU | AArch64（ARM64） |
| Python | 3.8+（推荐 3.11） |
| CANN SDK | 9.0.0+（Toolkit + OPS 包） |
| 算子仓库 | ops-math / ops-nn / ops-cv / ops-transformer，与本仓库同级 |
| NPU（可选） | Ascend 910B / 950，无硬件可用 cannsim 仿真 |

首次搭建环境请参考 **[环境配置指南](references/setup/setup_guide.md)**，包含 CANN 安装、算子仓库获取、项目配置的完整步骤。

---

## 快速开始

### 1. 克隆与配置

```bash
git clone <repo-url> ascendc-agent
cd ascendc-agent

# 交互式配置（检测 CANN 路径、算子仓库位置等）
./references/setup/configure.sh

# 或手动配置
cp references/setup/config.example.yaml config.yaml
# 编辑 config.yaml 中的路径
```

### 2. 安装依赖

```bash
pip install -r references/setup/requirements.txt
```

### 3. 新建算子

```
帮我在 ascend950 上实现一个 leaky_relu 算子，支持 fp16/fp32/bf16，alpha 参数可配
```

系统自动进入 4 阶段流水线：MasterAgent 完成需求分析+设计+计划 → 实现 → 验证 → 汇总。

### 4. 调试算子

```
leaky_relu 编译报错：error: no matching function for call to 'DoTiling'
```

系统调度 compile_debugger 定位根因并直接修复代码。

### 5. 仿真测试

```
/cannsim leaky_relu ascend950
```

在无 NPU 环境下对算子进行 cycle 级精确仿真。

### 6. 性能调优

```
/perf-tuning leaky_relu
```

分析仿真结果，识别性能瓶颈，给出优化建议。

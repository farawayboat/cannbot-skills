---
name: ascendc-whitebox-design
description: Ascend C 算子测试用例生成系统，支持白盒和组合覆盖两种测试模式。触发场景：(1) "为 X 算子生成白盒/组合覆盖测试用例" (2) "算子白盒/组合覆盖用例生成" (3) "generate whitebox/combinatorial-coverage test cases for operator"。
---

## 当用户触发此 skill 时

CRITICAL: 先检测用户请求中是否已明确指定测试模式：
- 若包含「组合覆盖」「combinatorial-coverage」「组合覆盖用例」等关键词 → 直接路由到组合覆盖模式
- 若包含「白盒」「white-box」「whitebox」等关键词 → 直接路由到白盒模式
- 若请求模糊（如"生成测试用例""算子用例生成"），则使用 question 工具让用户选择测试模式

选择/路由完成后，按下方「路由规则」处理。禁止在选择模式之前展示任何模式的具体细节（如输入表、产物清单等）。

## 路由规则

- **智能路由（关键词检测）**：用户请求中已明确包含模式关键词时，跳过模式选择，直接进入对应模式。
- **模糊请求**：使用 question 工具，header 为"选择测试模式"，options 为：
  - white-box: 白盒测试用例生成（分析算子源码提取参数维度，自动枚举参数组合，生成可执行的白盒测试用例，支持 low/medium/high 三档覆盖级别）
  - combinatorial-coverage: 组合覆盖测试用例生成（基于算子描述文档，覆盖所有参数组合）

各模式的详细执行流程见下方对应章节。

### 当用户选择白盒模式时

直接展示以下内容，不要展示内部步骤细节：

```
Ascend C 算子白盒测试用例生成系统。

请提供以下信息：
- 算子名称（operator_name）（必选）
- 目标平台（默认 ascend950）
- 覆盖档位（默认 medium）：
  · low —— 常见网络 shape，~10-30 个，快速冒烟
  · medium —— Pairwise 组合 + 常见网络 shape，~100-300 个，简单自测
  · high —— 全笛卡尔积 + 常见网络 shape，~1000+ 个，全量覆盖
```

确认信息后先读取工作流[`references/white-box/workflow.md`](references/white-box/workflow.md), 按照工作流进行执行。

#### 执行约束（必须遵守）

- **Step 4 闸门**：完成 Step 3（产出 `verification_report.json` 并更新 `test_design.md` 验证结论）后，**必须先停下来**，按 `workflow.md` 中模板向用户展示摘要并**等待用户明确确认**，不得在同一轮对话中自动进入 Step 5。
- **禁止抢跑**：在用户确认之前，**不得**运行 `scripts/run.py`、不得生成或覆盖 `cases.json` / `coverage_report.json`；不得生成依赖 `cases.json` 的最终 `review_report.json` 与 `test_*.py`（除非用户明确声明跳过闸门或「一次跑完全流程」）。
- 详细禁止项与例外见 `references/white-box/workflow.md` 中 **「Step 4 闸门（强制，防止跳过）」** 小节。

#### 输入

缺失项主动询问，一次性问完。

| 输入 | 必选/可选 | 默认值 | 说明 |
|------|----------|--------|------|
| 算子名称（operator_name） | 必选 | 无 | |
| 目标平台 | 可选 | ascend950 | |
| 覆盖档位 | 可选 | medium | **low**：常见网络 shape（~10-30 个）；**medium**：Pairwise + 常见网络 shape（~100-300 个）；**high**：全笛卡尔积 + 常见网络 shape（~1000+ 个） |
| 输出目录 | 可选 | `{operator_name}/tests/whitebox/` | |

用户输入后，展示即将执行的完整参数并等待确认：

> "即将为 {op_name} 生成白盒测试用例：
> - 平台：ascend950（64 核, 240KB UB）
> - npuarch：DAV_3510
> - 覆盖档位：medium（Pairwise + 常见网络 shape，~100-300 个）
> - 输出目录：{operator_name}/tests/whitebox/
>
> 如需修改核数、UB 大小，或有额外特殊条件需添加，请告知。确认后开始分析。"

#### 最终产物

```
{operator_name}/tests/whitebox/
├── path_list.json           # Step 2 (Agent A + Agent D)
├── param_def.json          # Step 2
├── test_design.md           # Step 2 + Step 3 验证结论（用户检视文档）
├── verification_report.json # Step 3
├── cases.json              # Step 5（用户确认后枚举）
├── coverage_report.json    # Step 5
├── review_report.json       # Step 6
└── test_{op_name}.py        # Step 7
```

#### 资源文件

| 文件 | 何时加载 | 用途 |
|------|----------|------|
| `references/white-box/workflow.md` | 首次使用 | 详细执行流程 |
| `references/white-box/prompts/code-analyzer.md` | Step 2 Phase 1 | 源码分析提示词 (Agent A) |
| `references/white-box/prompts/param-derivation.md` | Step 2 Phase 2 | 路径分析 + 参数推导提示词 (Agent D) |
| `references/white-box/prompts/test-design-template.md` | Step 2 | test_design.md 模板 |
| `references/white-box/prompts/test-design-checker.md` | Step 3 | 验证提示词 |
| `references/white-box/prompts/result-checker.md` | Step 5 | 审查提示词 |
| `references/white-box/prompts/pytest-generator.md` | Step 6 | pytest 生成提示词 |
| `references/white-box/scripts/run.py` | Step 5（**仅用户确认 Step 4 后**） | CLI 入口 |

#### 运行前提

- Python 3.7+
- 算子源码（tiling 代码 + kernel 代码，或 torch 接口）
- 无额外 pip 依赖（仅 stdlib）

### 当用户选择组合覆盖模式时

直接展示以下内容，不要展示内部步骤细节：

```
Ascend C 算子组合覆盖测试用例生成系统。

请提供算子名称（operator_name），其余参数（描述文档路径、目标平台、输出目录、用例数上限等）将在确认后按工作流逐步收集。
```

确认信息后先读取工作流[`references/combinatorial-coverage/workflow.md`](references/combinatorial-coverage/workflow.md), 从 Step 0 开始完整执行。

CRITICAL: 必须使用 question 工具确认算子名称，header 为"确认算子名称"，options 包含从用户请求中提取的算子名称（如有）及"其他"选项。用户确认后，才可读取工作流并开始执行。

#### 执行约束（必须遵守）

- **禁止提前探索**：在用户确认参数之前，**不得**搜索算子目录、读取算子源码、读取描述文档、读取工作流文件或执行任何文件操作。仅允许展示模式介绍文本和收集用户输入。
- **禁止抢跑**：用户确认参数后，才可读取 `references/combinatorial-coverage/workflow.md` 并从 Step 0 开始执行。在 Step 0 的参数确认环节完成之前，**不得**进入 Step 1 及后续步骤。
- **Step 0 衔接（强制）**：读取 workflow.md 后，**第一件事**必须是按 Step 0 要求用 question 工具一次性收集所有缺失的可选参数（描述文档路径/目标平台/输出目录/用例数上限/其他描述文件），然后将完整参数声明展示给用户并**等待用户确认**。用户确认完整参数之前，**不得**执行任何文件搜索、代码读取或进入 Step 1。

#### 最终产物

```
result/combinatorial-coverage/{operator_name}/
├── s1_参数定义.yaml              # Step 1
├── s2_约束定义.yaml              # Step 2（完整版）
├── is_valid() 规则文档           # Step 2（供 Step 4 gen 脚本使用）
├── s3_参数关系拓扑图.yaml        # Step 3（管线单一事实来源）
├── gen_{operator}_cases.py       # Step 4（用例生成脚本）
├── cases.json                    # Step 4（gen 脚本输出）
├── test_{operator}.py            # Step 5（独立 pytest 脚本）
├── cases_tool.py                 # Step 6（覆盖率分析工具）
└── s6_覆盖率报告.md              # Step 6（综合覆盖率报告）
```

#### 运行前提

- Python 3.7+
- 算子描述文档（aclnn md 或用户自定义文档，需包含输入/输出/参数间约束信息）
- 算子源码（def.cpp，用于参数注册信息提取）
- 无额外 pip 依赖（仅 stdlib + pyyaml）

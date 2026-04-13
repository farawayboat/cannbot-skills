# Ascend C 算子开发多智能体系统 — 架构说明

> 本文档面向外部评审与系统维护者，提供系统架构的精炼概览。
> 技术术语保留英文，叙述主体使用中文。

---

## 目录

1. [背景与愿景](#1-背景与愿景)
2. [工程困境与挑战](#2-工程困境与挑战)
3. [架构全景](#3-架构全景)
4. [Agent 协作体系](#4-agent-协作体系)
5. [知识体系](#5-知识体系)
6. [数据流与产物管理](#6-数据流与产物管理)
7. [工具链与基础设施](#7-工具链与基础设施)
8. [批量实验与迭代自优化](#8-批量实验与迭代自优化)
9. [关键设计决策](#9-关键设计决策)
10. [系统边界与约束](#10-系统边界与约束)

---

## 1. 背景与愿景

Ascend C 是华为昇腾 AI 处理器的算子开发框架，支撑着从训练到推理的全场景 AI 计算。算子开发是 AI 基础设施中最底层、最精密的工作之一——开发者需要理解硬件存储层次、指令集约束、数据对齐规则，并在严格的性能和精度要求下完成实现。

本项目旨在打造一个 **基于 LLM 的 Ascend C 算子开发多智能体（Multi-Agent）系统**，实现算子从需求分析、架构设计、代码生成，到编译验证、精度测试和调试修复的全生命周期自动化。

---

## 2. 工程困境与挑战

用 LLM 自动化算子开发，面对两类根本性挑战。

### 2.1 LLM 固有缺陷（通用问题）

即使使用最先进的 LLM，以下问题仍然系统性地存在：

**幻觉（Hallucination）**：LLM 会自信地生成不存在的 API、编造函数签名、虚构参数含义。在通用编程语言中，这类错误通常能被编译器快速捕获；但在 Ascend C 这种文档稀缺的专有框架中，幻觉的隐蔽性极高——生成的代码"看起来合理"但实际不可用。

**不确定性（Non-determinism）**：相同的 prompt 多次执行会产生不同结果。这意味着一个"测试通过"的 prompt 并不能保证下次运行也会通过，传统的"调试一次、修复永久"的开发模式不适用。

**迎合倾向（Sycophancy）**：LLM 倾向于给出用户"想听的"答案。当被指出错误时，它可能声称"已修复"但实际只是换了一种说法复述原始错误，或者承认所有批评（即使批评本身是错的）。

**伪造结果（Fabrication）**：LLM 可能声称"编译通过""测试全部通过"，但实际上并未执行任何命令，或者选择性忽略失败的输出。这在无人值守的自动化任务中尤其危险。

**上下文相关问题**：LLM 的上下文窗口是有限的，这在多步骤长任务中引发一系列连锁问题：

- **上下文污染（Context Pollution）**：随着对话推进，早期的错误信息、无关的调试日志、冗余的中间产物不断累积在上下文中，干扰后续推理。Agent 可能被早期的错误假设"带偏"，即使该假设已被推翻
- **迷失在中间（Lost in the Middle）**：研究表明 LLM 对上下文中间位置的信息关注度显著低于开头和结尾。在长流程中，关键的设计约束或 API 限制如果出现在上下文中段，极易被忽略
- **上下文折叠失忆（Context Compression Amnesia）**：当上下文接近窗口上限时，系统会对早期消息进行压缩或截断。这可能导致 Agent "遗忘"先前确立的设计决策、已修复的 bug、或已确认的约束条件，从而重复犯错或推翻已有工作

**概率衰减效应（Probability Decay）**：当 LLM 需要完成多步串联任务时，单步正确率看起来很高，但整体正确率急剧下降：

| 单步正确率 | 10 步串联后系统正确率 | 含义 |
|-----------|---------------------|------|
| 99% | 90.4% | 接近完美，仍有 ~10% 的任务失败 |
| 95% | 59.9% | 近一半的任务会出错 |
| 80% | 10.7% | 近 9/10 的任务失败，系统形同虚设 |

串联是乘法逻辑：所有环节都正确，任务才成功。一次完整的算子开发涉及需求分析、设计、实现、验证、测试等多个环节串联，概率衰减问题不容忽视。

### 2.2 Ascend C 领域特殊性（专有问题）

在通用编程任务上，LLM 的上述缺陷可以通过"大量训练数据 + 社区反馈"部分缓解。但 Ascend C 不具备这些条件：

**训练数据空白**：Ascend C 是华为专有编程框架，公开语料极少。LLM 在预训练阶段几乎没有接触过 regbase、membase、DAG 等编程范式的代码，无法依赖"见过类似代码"来生成正确实现。

**API 体系封闭**：regbase / membase / DAG 三套编程范式各有独立的 API 集合，API 语义无法从命名推断，存在大量"看起来合理但语义完全不同"的接口。LLM 没有相关训练数据，极易产生语义错误的调用。

**平台差异隐蔽**：ascend950 与 ascend910b 的指令集不兼容，但代码层面的 API 命名高度相似。LLM 容易混用两个平台的 API，生成的代码在目标平台上无法编译或运行，且错误信息不会直接指向"平台混用"。

**硬件约束不可见**：Ascend NPU 的多级存储层次（UB / L1 / GM）、数据对齐要求（32B 对齐）、dtype 限制（不同指令支持的数据类型不同）等硬件约束，无法从代码表面推断。LLM 生成的代码可能在语法上完全正确，但在硬件执行时因违反对齐或存储空间约束而失败。

**错误定位困难**：由于 LLM 缺乏 Ascend C 领域知识，面对编译错误或精度偏差时，无法像处理主流语言那样快速理解错误含义并定位根因，调试效率远低于有经验的开发者。

### 2.3 挑战叠加 → 架构需求

这两类挑战叠加的结果是：**直接让 LLM 写 Ascend C 算子几乎不可行**。LLM 既缺乏领域知识（不知道该写什么），又缺乏可靠性保证（即使给了足够知识，也不能确保每次都正确使用）。

要让 LLM 在这一领域真正可用，需要一套系统性的工程架构同时解决这两个问题——对冲概率性缺陷、补充领域知识空白、将复杂任务分解为可独立验证的原子步骤。下文将展开这套架构的设计。

---

## 3. 架构全景

**系统规模**：

| 维度 | 规模 |
|------|------|
| Agent 体系 | 14 个专业子 Agent |
| 知识库 | 70+ 平台隔离知识文件，**20,000+ 行**领域专有知识 |
| 文档体系 | CANN 官方文档 + 工作流 + 调度模板，合计 **18 万行** |
| 工具链 | Python 脚本 **2.7 万行**，14 个 Agent / Skill 扩展 |
| Harness 门禁 | **145 个**独立检查点（6 个流程门禁 + 48 项结构验证 + 22 项字段与格式校验 + 69 项跨阶段一致性/编译产物/精度/行为检查），贯穿全流程 |
| 工作模式 | 新建算子 / 修改已有算子 / 调试算子精度 / 分析算子性能 / 批量实验与迭代自优化 |

**核心能力**：

- 自动完成算子 需求分析 → 设计 → 实现 → 验证 → 测试 → 调试 全流程
- 支持多平台：Ascend 950（regbase / DAG 两种范式）、Ascend 910B（membase 范式）
- 知识驱动：内置 70+ 平台知识文件，弥补 LLM 对专有框架的知识盲区
- 工程化约束（Harness）：通过多层校验机制对冲 LLM 的概率性输出

### 3.1 分层架构

系统分为三层：调度层、执行层、资源层。

**调度层**

```mermaid
graph LR
    MA["MasterAgent<br/>意图识别 / 模式路由 / 流程控制"]
    MA -->|调度| E["执行层"]
    MA -.->|按需| D["调试环路"]
```

**执行层**

```mermaid
graph LR
    MA_EXEC["MasterAgent<br/>spec + design + plan"] -- G3 --> IM["代码生成"]
    IM -- G4 --> SR["合规审查"]
    SR --> VL["结构验证"]
    VL -- G5 --> TS["精度测试"]
    VL -. 编译失败 .-> CD["编译调试"]
    CD -. 修复 .-> VL
    TS -. 精度失败 .-> PD["精度调试"]
    PD -. 修复 .-> TS
```

> G1~G5 = Harness 门禁（`gate_check.py` 确定性校验，不依赖 LLM）

**资源层**

```mermaid
graph LR
    KB["知识库<br/>950/ · 910b/ · 共享"]
    TOOLS["工具链<br/>gate_check · validate_op · knowledge_match"]
    REPOS["目标仓库<br/>ops-math · ops-nn · ops-cv · ops-transformer"]
```

**调度层**：MasterAgent 是唯一的用户入口，负责意图识别、模式路由、子 Agent 调度和流程控制。MasterAgent **直接生成 spec.json、design.md 和 implementation_plan.md**（通过资料搜集子agent并行读取知识），之后调度子 Agent 完成实现和验证。

**开发流水线**：MasterAgent 完成前三阶段产物后，按序调度后续 Agent，每步产出经 Harness 门禁校验后才能进入下一步。门禁是 `gate_check.py` 的确定性调用，不依赖 LLM 判断，失败即阻断。

**调试环路**：compile_debugger 和 precision_debugger 按需触发，分别处理编译失败和精度偏差，修复后回到对应的门禁重新校验。

**资源层**：知识库、工具链和目标代码仓库。子 Agent 通过"自助加载协议"自行访问所需资源，MasterAgent 只传递路径。

### 3.2 Harness 约束体系

Harness 是贯穿系统全生命周期的可靠性约束机制。其设计目标是将 LLM 的概率性输出约束在工程可接受的确定性范围内。

#### 3.2.1 Pre-guard（输入约束）

在 Agent 执行前，确保它拿到正确的知识和指令：

**知识注入 — 三级检索机制**：

| 级别 | 时机 | 机制 | 作用 |
|------|------|------|------|
| **Proactive** | Agent 启动时 | `knowledge_match.py` 从 spec/design 提取关键词，匹配知识库 `@keywords` 元数据，返回 top-N 章节 | 确保 Agent 在写代码前已读取最相关的平台知识（陷阱、API 约束、编码规范） |
| **Reactive** | 执行过程中 | Agent 遇到不确定项时，Grep 知识库按需检索 | 处理 proactive 未覆盖的长尾问题 |
| **Agentic RAG** | 上述两级未命中时 | Agent 自主决策检索策略，通过向量语义检索在 RAG 数据库中查找相关知识 | 语义层面的兜底，覆盖关键词匹配遗漏的情况 |

**输入校验**：
- **流程文件强制 Read**：禁止 Agent 凭记忆执行流程，每次必须读取最新版本的 workflow 文件
- **API 白名单二次确认**：引用 `api_whitelist.md` 断言某 API 不存在时，必须 Grep CANN 头文件 (`$ASCEND_HOME_PATH/include/`) 二次确认，防止白名单滞后导致的误判
- **spec_reviewer 前置拦截**：在实现阶段之前检查需求规格偏差

#### 3.2.2 In-process guard（过程约束）

在 Agent 执行过程中，约束其行为模式：

- **Path-Only Dispatch**：MasterAgent 只向子 Agent 传递文件路径，不传递文件内容。子 Agent 自行 Read() 所需文件。这避免了 MasterAgent 在转述过程中引入信息损耗或幻觉
- **结构化文件交接**：Agent 间通过 `output/{op_name}/` 下的 JSON/Markdown 文件传递信息，不通过自然语言复述。文件是可审计、可回溯的
- **代码判定必须引用文档**：对代码做编译性、正确性、性能判定时，必须引用具体文档出处（api_whitelist.md、api_reference.md、hardware_spec.md 等），禁止仅凭预训练知识下结论
- **校验脚本动态加载规则**：`gate_check.py` 等脚本从 `api_whitelist.md` 等权威源动态加载检查规则，不在代码中硬编码领域知识——知识只存一份，脚本去读它

#### 3.2.3 Post-guard（输出约束）

在 Agent 产出结果后，通过多路独立检查验证正确性：

- **`validate_op.py`**：结构验证，检查目录结构、文件命名、跨文件一致性
- **`gate_check.py`**：6 个门禁节点（post_spec / post_design / post_plan / post_implement / post_compile / pre_test），涵盖 schema 校验、completeness 检查、跨阶段一致性
- **编译产物检查**：`build.sh` 的 exit code 不可信（exit 0 不代表 kernel .o 已生成），必须通过 `build_verify.py` 检查 `build_out/` 下的实际产物
- **精度闭环测试**：cannsim / TTK 对比 golden reference，且 `GOLD:UNSUPPORTED` 不等于精度通过
- **`cross_reviewer`**：产物-输入交叉审查。design_review 模式检查 design.md 是否覆盖 spec 语义约束和已知陷阱；code_review 模式检查代码是否踩了知识库中记录的已知坑。审查规则从知识文档动态加载，不硬编码

#### 3.2.4 交叉检查 — 串联转并联

概率衰减的根因是串联（所有环节都正确才算成功）。Harness 的核心设计思想之一，是在关键节点将**串联检查转化为并联检查**：多个独立手段同时验证同一环节，所有手段都漏检时任务才会失败。

**示例 — API 合法性验证（三路并联）**：

```
api_whitelist.md 静态检查  ──┐
                              ├── 三路独立验证，全部漏检才通过（漏检率 p³）
CANN 头文件 Grep 二次确认  ──┤
                              │
编译器实际编译验证          ──┘
```

如果单路检出率为 90%（漏检率 10%），三路并联后漏检率降至 **0.1%**（0.1³ = 0.001）。

**示例 — 代码正确性验证（四路并联）**：

```
validate_op.py 结构检查    ──┐
                              ├── 四路并联
gate_check 规则检查         ──┤
                              │
build.sh 编译验证           ──┤
                              │
precision_test 精度测试     ──┘
```

这种并联设计使得即使单个检查手段不完美（受限于规则覆盖度或测试用例覆盖度），组合后的系统可靠性仍然可以达到工程可用水平。

### 3.3 Harness 检查点分布图

下图展示 Harness 检查点在算子开发全流程中的分布位置：

```dot
digraph harness_flow {
    rankdir=LR;
    node [shape=box, style=rounded];

    spec [label="spec.json\n(需求规格)"];
    design [label="design.md\n(架构设计)"];
    plan [label="implementation\n_plan.md"];
    code [label="算子代码\n(ops-* 仓库)"];
    binary [label="编译产物\n(kernel .o)"];
    result [label="精度报告\n(precision_report)"];

    gate1 [label="GATE\npost_spec", shape=diamond, style=filled, fillcolor="#FFD700"];
    gate2 [label="GATE\npost_design", shape=diamond, style=filled, fillcolor="#FFD700"];
    gate2p [label="GATE\npost_plan", shape=diamond, style=filled, fillcolor="#FFD700"];
    gate3 [label="GATE\npost_implement", shape=diamond, style=filled, fillcolor="#FFD700"];
    gate4 [label="GATE\npost_compile", shape=diamond, style=filled, fillcolor="#FFD700"];
    gate5 [label="GATE\npre_test", shape=diamond, style=filled, fillcolor="#FFD700"];

    km [label="knowledge_match\n(Proactive 知识注入)", shape=ellipse, style=filled, fillcolor="#87CEEB"];
    sr [label="spec_reviewer\n(交叉审查)", shape=ellipse, style=filled, fillcolor="#87CEEB"];

    spec -> gate1 -> design;
    design -> gate2 -> plan;
    plan -> gate2p -> code;
    code -> gate3 -> binary;
    binary -> gate4 -> gate5 -> result;

    km -> code [style=dashed, label="注入知识"];
    sr -> code [style=dashed, label="交叉审查"];
}
```

每个 GATE 是一个确定性校验脚本（`gate_check.py`），属于 Harness 门禁检查的一部分，不依赖 LLM 判断。GATE 失败会阻断流程，要求修复后重新通过。

---

## 4. Agent 协作体系

### 4.1 Agent 角色总表

| # | Agent | 模型 | 职责 | 输入 | 输出 |
|---|-------|------|------|------|------|
| 0 | MasterAgent | **Opus** | 需求分析 + 架构设计 + 计划编写（含资料搜集子agent并行读取知识） | 用户需求 + catalog + 知识库 | spec.json, design.md, implementation_plan.md |
| 0.5 | 资料搜集子agent | Sonnet | 并行读取平台知识、API 参考、陷阱库等资料 | PLATFORM_DIR + 知识库路径 | 结构化知识摘要 |
| 1 | implementer | **Opus** | 代码生成（含 6 个子专家） | plan + design + 知识库 | 写入 ops-* 仓库 |
| 2 | validator | Sonnet | 代码结构验证（5 阶段） | 算子代码 | validation_report.md |
| 3 | tester | Sonnet | 测试用例生成 + TTK 执行 | 算子代码 + golden | precision_report.json |
| 4 | compile_debugger | **Opus** | 编译错误诊断与修复 | 错误日志 + 代码 + 陷阱库 | debug_report.md |
| 5 | precision_debugger | **Opus** | 精度错误定位与修复 | precision_report + 代码 | precision_fix_summary.json |
| 6 | cross_reviewer | Sonnet | 产物-输入交叉审查 | spec+design+知识库 | cross_review_*.json |
| 7 | spec_reviewer | Sonnet | Spec 合规 + 设计一致性审查 | spec + design + 代码 | spec_review.json |
| 8 | architect | Sonnet | 系统变更审查 | 变更请求 + 受保护路径 | review_N.json |

**模型分层原则**：复杂推理（设计、实现、调试）使用 Opus；结构化检查（验证、测试、资料搜集）使用 Sonnet。Opus 推理能力更强但成本更高，Sonnet 在模式匹配和规则执行上效率更高。MasterAgent 直接完成需求分析、架构设计和计划编写，通过资料搜集子agent并行读取知识资料。

### 4.2 Agent 调用链

一次完整的算子开发遵循以下调用链：

```mermaid
graph LR
    MA["0. MasterAgent<br/>→ spec.json + design.md + plan.md"] --> CR_D["1. cross_reviewer<br/>(design_review)"]
    CR_D --> IM["2. implementer<br/>→ 算子代码"]
    IM --> CR_C["3. cross_reviewer<br/>(code_review)"]
    CR_C --> SR["4. spec_reviewer<br/>→ spec_review.json"]
    SR --> VL["5. validator<br/>→ validation_report.md"]
    VL --> COMPILE["6. 编译验证"]
    COMPILE --> TS["7. tester<br/>→ precision_report.json"]

    COMPILE -.->|失败| CD["compile_debugger"]
    CD -.-> COMPILE
    TS -.->|精度失败| PD["precision_debugger"]
    PD -.-> TS
```

**不可跳步**：即使算子看起来很简单，也必须按顺序逐步执行，因为每个 Step 的产物是下一个 Step 的输入依赖（spec.json → design.md → implementation_plan.md → 代码）。MasterAgent 直接生成前三个产物，之后调度 implementer 生成代码。

### 4.3 调度协议

**交互模式 vs 全自动模式**：默认情况下，每个 Agent 完成后 MasterAgent 展示摘要，等待用户确认后再调用下一个。用户说"全自动"时连续调用。

**Path-Only Dispatch**：MasterAgent 只传文件路径，不读取知识文件、参考代码或 Agent prompt 内容。子 Agent 自行 Read() 所需资源。这是 In-process guard 的关键组成部分。

**模板化调度**：所有 Agent 的 Task prompt 模板集中管理在 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` 中。MasterAgent 执行到对应 Step 时读取模板、填入变量后调度，禁止凭记忆直接写 prompt。

### 4.4 平台路由

系统支持三种 kernel_mode，在 Step 1 确定目标平台后，后续所有调度都携带 PLATFORM_DIR：

| 平台 | kernel_mode | PLATFORM_DIR | Implementer 子专家 |
|------|------------|-------------|-------------------|
| Ascend 950 (regbase) | `"regbase"` | `docs/knowledge/950/` | `950_regbase` |
| Ascend 950 (DAG) | `"dag"` | `docs/knowledge/950/` | `950_dag` |
| Ascend 910B | `"membase"` | `docs/knowledge/910b/` | `910b` |

子 Agent 使用 `${PLATFORM_DIR}/` 前缀读取知识文件，实现平台知识的物理隔离。

---

## 5. 知识体系

### 5.1 知识库架构

```mermaid
graph TB
    subgraph "平台无关知识"
        SHARED["operator_classification.md<br/>process_cards.md<br/>ascendc_programming_guide.md<br/>repo_cmake_conventions.md"]
    end

    subgraph "Ascend 950 知识"
        direction TB
        HW950["hardware_spec.md<br/>coding_conventions.md"]
        subgraph "regbase/"
            REG["api_reference.md<br/>api_whitelist.md<br/>kernel_code_patterns.md<br/>pitfalls_api/dtype/runtime/<br/>structure/tiling.md<br/>tiling_manual.md"]
        end
        subgraph "dag/"
            DAG["api_reference.md<br/>pitfalls_dag.md"]
        end
        TILING950["tiling_strategies.md<br/>tiling_checklist.md<br/>tiling_pattern_*.md (5)"]
    end

    subgraph "Ascend 910B 知识"
        direction TB
        HW910["hardware_spec.md<br/>coding_conventions.md<br/>api_reference.md<br/>pitfalls_*.md<br/>tiling_*.md"]
    end

    subgraph "CANN 官方文档"
        CANN["入门教程 (4)<br/>编程指南 (10)<br/>算子实践参考 (8)<br/>API 参考 (10)"]
    end
```

**物理隔离**：950 和 910B 的知识文件在不同目录下，子 Agent 通过 PLATFORM_DIR 前缀访问，从根本上避免跨平台知识混用。

### 5.2 知识维护规则

- **api_whitelist 是人工维护的**：可能滞后于实际 CANN 版本，因此任何"API 不存在"的判定都需要 Grep CANN 头文件二次确认
- **校验脚本动态加载**：`gate_check.py` 从 `api_whitelist.md` 动态读取 Vec:: 白名单，不在代码中硬编码 API 列表。知识只存一份

---

## 6. 数据流与产物管理

### 6.1 算子生命周期数据流

```mermaid
graph LR
    CATALOG["operator_catalog.json<br/>(694 ops 元数据)"] --> SPEC["spec.json<br/>(需求规格)"]
    SPEC --> DESIGN["design.md<br/>(架构设计)"]
    DESIGN --> PLAN["implementation_plan.md<br/>(实施计划)"]
    PLAN --> CODE["算子代码<br/>(ops-* 仓库)"]
    CODE --> VALIDATE["validation_report.md"]
    CODE --> PRECISION["precision_report.json"]

    subgraph "output/{op_name}/"
        SPEC
        DESIGN
        PLAN
        VALIDATE
        PRECISION
        ISSUES["op_issues.json"]
    end
```

### 6.2 产物文件说明

| 文件 | 生成者 | 用途 |
|------|--------|------|
| `spec.json` | MasterAgent | 算子需求规格（I/O、dtype、attrs、平台） |
| `design.md` | MasterAgent | 架构设计（算法、数据流、文件清单、API 选择） |
| `implementation_plan.md` | MasterAgent | 分 Phase/Task 的实施计划 |
| `validation_report.md` | validator | 5 阶段静态检查结果 |
| `precision_report.json` | tester | 精度测试结果（含各 dtype 通过率） |
| `spec_review.json` | spec_reviewer | 8 项合规审查结果 |
| `op_issues.json` | 所有子 Agent | 流程内即时问题共享（结构化 JSON） |

### 6.3 问题共享机制

- **`op_issues.json`**（即时共享）：子 Agent 遇到编译失败、API 陷阱、非显然决策时追加。所有子 Agent 启动时必须读取此文件，避免同一算子开发过程中重复踩坑。**面向 Agent 消费**

---

## 7. 工具链与基础设施

### 7.1 核心工具

| 工具 | 路径 | 功能 |
|------|------|------|
| `validate_op.py` | `scripts/` | 算子目录结构验证（平台感知、跨文件一致性、auto-fix） |
| `gate_check.py` | `scripts/` | 6 个 Harness 门禁节点的统一入口（调用 contracts / completeness / cross_stage / build_verify / test_integrity） |
| `knowledge_match.py` | `scripts/` | Proactive 知识匹配（从 spec/design 提取关键词 → 匹配知识库 @keywords 元数据） |
| `generate_skeleton.py` | `scripts/` | 算子骨架生成（CMakeLists / _def.cpp / _infershape.cpp / binary.json） |
| `precision_test.py` | `scripts/` | 精度测试统一入口 |
| `env_check.py` | `scripts/` | 环境预检（CANN 路径、仓库完整性） |

### 7.2 质量保障机制

- **Pre-commit Hook**：`scripts/fusion_ops/hooks/pre-commit` 在提交前执行检查
- **Protected Paths**：`scripts/fusion_ops/hooks/protected_paths.conf` 定义受保护文件，修改需经 architect Agent 审查
- **Batch Validation Reports**：`reports/` 下存储批量验证报告，跟踪不同类别算子的通过率

### 7.3 CLI 运行时集成

系统可运行在 Claude Code 或 Codex 上：

- **Claude Code**：入口文件为 `CLAUDE.md`，可选使用 `.claude/agents/` 注册专业子 Agent
- **Codex**：入口文件为 `AGENTS.md`，直接在团队目录启动即可，不依赖 `.claude/agents/`

两种运行时共享同一套 `references/`、`agents/`、`scripts/fusion_ops/` 和 `output/` 资产。下表列出的能力由本仓库的脚本和技能模块提供：

| Skill | 功能 |
|-------|------|
| `compile` | 编译算子 |
| `cannsim` | Ascend 950 仿真（无需物理硬件） |
| `ttk` | TBEToolkits 真机/仿真测试 |
| `optest` | 功能正确性测试 |
| `precision-verify` | 精度验证（cannsim 输出 vs golden） |
| `perf-tuning` | 性能分析与调优 |
| `benchmark` | AI 生成算子 vs 原始算子对比 |
| `validate` | 算子目录结构验证 |
| `evaluate-pipeline` | 流水线执行质量评估 |
| `gitcode` | GitCode 平台交互（PR/Issue） |

---

## 8. 批量实验与迭代自优化

除了逐个开发算子，系统还支持**批量实验与迭代自优化**模式——批量运行多个算子的端到端开发流程，量化评估生成质量，并基于评估结果反哺系统改进。

### 8.1 实验流程

```
实验清单(experiment.json) → 批量生成(generator) → 多维评测(evaluator)
    → 里程碑评分(scorer) → 汇总报告(report) → 发现薄弱环节 → 改进系统
```

实验清单定义待评测的算子列表、目标平台、测试矩阵（shape × dtype 组合）和评分标准。系统对每个算子自动执行完整开发流程（需求分析 → 设计 → 实现 → 编译 → 精度测试 → 性能测试），在每个阶段打分。

### 9.2里程碑评分体系

M0-M6 共 7 个里程碑，满分 100 分：

| 里程碑 | 分值 | 通过条件 |
|--------|------|---------|
| M0 Spec | 5 | post_spec 门禁通过 |
| M1 Design | 5 | post_design 门禁通过 |
| M2 Code | 10 | post_implement 门禁通过 |
| M3 Compile | 20 | post_compile 门禁通过，kernel .o 存在 |
| M4 Precision | 35 | 所有测试用例 cos_sim ≥ 0.999 |
| M5 Perf OK | 15 | 平均 cycle ratio < 1.50x（vs 原始算子） |
| M6 Perf Good | 10 | 平均 cycle ratio < 1.05x（vs 原始算子） |

每个里程碑对应开发流水线中的一个阶段，分值按难度递增。编译通过（M3）是基本门槛，精度达标（M4）是核心指标，性能追平原始算子（M6）是最高目标。

### 9.3迭代自优化闭环

实验结果不仅是评分报告，更是系统改进的输入：

1. **批量实验**：对 N 个算子运行端到端流程，收集各里程碑通过率和失败原因
2. **共性分析**：识别失败算子的共性模式（某类 API 调用频繁出错？某个 tiling 模式总是精度不达标？）
3. **系统改进**：据此更新知识库（补充 pitfalls）、优化 Agent prompt、调整 Harness 检查规则
4. **回归验证**：再跑一轮实验，验证改进效果，形成闭环

### 9.4多模型对比

支持 Claude / GLM / Kimi 等多个后端，同一实验清单可在不同模型上运行并对比评分，定位各模型在不同算子类型和复杂度上的能力差异。

---

## 9. 关键设计决策

### 10.1为什么是多 Agent 而非单 Agent？

单 Agent 将所有职责（分析、设计、实现、验证）集中在一个上下文中，面临三个核心问题：

1. **上下文污染与失忆**：随着流程推进，调试日志、中间产物、错误信息不断累积，污染上下文。当窗口接近上限时触发压缩，导致早期设计决策和约束被"遗忘"，Agent 重复犯错或推翻已有工作
2. **迷失在中间**：关键约束出现在上下文中段时关注度下降，长流程中极易被忽略
3. **验证独立性丧失**：职责混合导致 Agent 不会否定自己刚写的代码，自验自证形同虚设

多 Agent 设计让每个 Agent 拥有独立的、干净的上下文空间，只加载当前任务所需的信息。Agent 间通过文件（而非上下文）传递状态，既避免了上下文膨胀，又确保了验证 Agent 独立于实现 Agent 的交叉检查。

### 9.2为什么 Opus / Sonnet 模型分层？

设计、实现和调试需要深度推理能力（理解算法语义、定位精度根因），使用 Opus。需求分析、结构验证和测试执行主要是模式匹配和规则执行，Sonnet 足够且更高效。分层使用节省成本，同时确保关键路径的推理质量。

### 9.3为什么 Path-Only Dispatch？

MasterAgent 如果读取知识文件再转述给子 Agent，会引入两个风险：(1) 信息损耗——MasterAgent 可能遗漏关键细节；(2) 幻觉注入——MasterAgent 在转述中可能引入错误理解。Path-Only 让子 Agent 直接读取原始文件，消除中间环节的失真。

### 9.4为什么平台知识物理隔离？

ascend950 和 ascend910b 的 API 命名高度相似但语义和约束不同。如果知识混存在同一文件中，LLM 极易混用。物理隔离（不同目录）+ PLATFORM_DIR 路由，从文件系统层面杜绝跨平台知识污染。

### 9.5为什么 Harness 是横切层而非各 Agent 自治？

如果让每个 Agent 自行决定"是否验证""如何验证"，验证质量将不可控——LLM 可能跳过验证、伪造验证结果或用宽松标准验证。Harness 作为系统级的横切约束层，由确定性脚本（非 LLM）执行，不可被 Agent 绕过或降级。这是"不信任 LLM 判断，只信任确定性校验"的工程原则。

---

## 10. 系统边界与约束

### 10.1平台约束

- ascend950 kernel binary **不能**在 ascend910b 上运行（指令集不兼容）
- `_def.cpp` 中的 `AddConfig("ascendXXX", ...)` 必须包含目标 SoC
- `CMakeLists.txt` 中的 `SUPPORT_COMPUTE_UNIT` 必须与 `_def.cpp` 的 AddConfig 一致

### 10.2流程约束

- MasterAgent 直接生成 spec.json、design.md、implementation_plan.md；代码生成及后续步骤必须调度子 Agent
- 编译验证由 MasterAgent 执行（编译器的 exit code 不可被子 Agent 伪造）
- MasterAgent 禁止直接修改代码，编译修复必须通过 dispatch 子 Agent 完成
- 修改后必须验证，禁止未经验证就向用户汇报"已完成"

### 10.3关键规则摘要

系统运行遵循 15 条关键规则（完整版见 `CLAUDE.md`，Codex 入口见 `AGENTS.md`），核心包括：

1. 不可跳步：spec → design → plan → 代码，严格按序
2. 代码判定必须有文档依据，不得凭预训练知识下结论
3. API 存在性二次确认：api_whitelist + CANN 头文件 Grep
4. 不确定时必须确认，禁止盲猜
5. `build.sh` 报成功不代表 kernel .o 已生成，必须检查 `build_out/`
6. `GOLD:UNSUPPORTED` ≠ 精度通过

---

> 本文档最后更新：2026-04-11
> 完整系统指令：`AGENTS.md`（Codex） / `CLAUDE.md`（Claude Code） | 工作流详情：`teams/ascendc-fusion-ops-team/references/workflows/` | 调度模板：`teams/ascendc-fusion-ops-team/references/dispatch-templates.md`

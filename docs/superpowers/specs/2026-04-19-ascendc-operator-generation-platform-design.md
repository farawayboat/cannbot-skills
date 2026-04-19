# AscendC 算子生成生产平台设计规格

**日期**: 2026-04-19
**状态**: Draft（待评审）
**目标**: 设计一个面向 AscendC 算子生成的全新生产平台。主入口为 IDE/Codex，CI/批处理为辅，优先级为 `编译/精度成功率 > 迭代修复效率 > 极致性能`。
**范围假设**: 不考虑现有工程迁移成本，按绿地新建方式设计。

---

## 1. TL;DR

建议新平台采用 **`LangGraph 编排内核 + 结构化领域模型 + 可验证执行后端`** 的总体架构。

平台目标不是“把聊天式 agent 换个框架”，而是把 AscendC 算子生成沉淀成一个**强状态、强门禁、强评测**的工程系统：

- **交互层**：以 IDE/Codex 为主入口，用户通过对话提交意图，但平台内部始终落成结构化 `job`
- **编排层**：使用 `LangGraph` 表达生成、修复、调优三条主图，不使用自由协作式 agent 漫游
- **领域建模层**：所有关键信息先进入 `RequestSpec -> OperatorSpec -> DesignIR -> CodegenPlan`，再生成代码
- **执行层**：编译、精度、性能分别由独立 runner/sandbox 执行
- **验证层**：每个关键阶段都必须经过 hard gate，失败立即进入专门 repair graph
- **评测层**：围绕 compile/precision/perf 构建持续 A/B、回归与 failure taxonomy 闭环

这套设计的核心价值：

1. 把 **首轮与最终编译/精度成功率** 做稳
2. 把 **修复回路** 做快、可重复、可归因
3. 把 **性能优化** 与正确性主链路隔离，避免相互污染

---

## 2. 设计目标与优先级

### 2.1 核心目标

平台需要同时支持以下能力：

- 新建 AscendC 算子
- 修改已有算子
- 针对编译失败、运行时失败、精度失败做自动修复
- 在编译和精度通过后继续做性能调优
- 在 IDE/Codex 中给工程师高质量协作体验
- 在 CI/批处理环境中做大规模回归、对比与准入

### 2.2 硬优先级

平台的整体优化目标按以下顺序固定：

1. **编译/精度成功率**
2. **迭代修复效率**
3. **极致性能**

这意味着：

- 没有通过 compile 和 precision 的版本，不允许进入 perf 调优链路
- 任何激进性能策略都必须在正确性达标后独立尝试
- 平台在默认生成模式下必须偏保守，而不是一开始就追求最优性能

### 2.3 主入口与辅助入口

- **主入口**：IDE / Codex 插件
- **辅助入口**：CI / Batch Runner

IDE 负责日常开发与协作体验，CI 负责回归评测、版本比较和准入门禁。

---

## 3. 方案比较与拍板

### 3.1 方案 A：门禁驱动的 LangGraph 平台

把 `需求分析 -> spec -> design -> codegen -> compile -> precision -> perf` 做成显式状态图，每一步都有硬 gate，失败进入对应修复分支。

- 优点：
  - 最符合 AscendC 的强约束工程特征
  - 编译率和精度率最容易做稳
  - 可观测性、恢复、审计、A/B 评测天然清晰
- 缺点：
  - 前期状态设计和节点设计较重

### 3.2 方案 B：多 Agent 自由协作平台

通过 planner 和多个专职 agent 动态协作完成工作流，流程较松，更多依赖 agent 自主判断。

- 优点：
  - 灵活，探索非常规融合算子时更自由
- 缺点：
  - 结果波动大
  - 很难稳定 compile/precision 指标
  - 生产场景下排障和追责成本高

### 3.3 方案 C：编译器 IR 优先平台

先让系统产出结构化 `Operator IR / Schedule IR / Memory IR`，代码生成只做后端渲染，LLM 主要参与 IR 生成和修复。

- 优点：
  - 长期控制力最强
  - 理论上最有机会把编译率和平台复用做高
- 缺点：
  - 建设成本最大
  - 前期会拖慢覆盖面与交付速度

### 3.4 推荐方案

推荐采用：

- **外层**：方案 A，使用 `LangGraph` 做强流程、强状态、强门禁编排
- **内层**：吸收方案 C 的结构化思想，把关键领域知识逐步沉淀到 IR 中

不推荐把平台建立在“自由协作式 agent”之上。

---

## 4. 总体架构

```mermaid
flowchart TB
    U[IDE / Codex 插件] --> G[API Gateway / Session Service]
    CI[CI / Batch Runner] --> G

    G --> O[LangGraph Orchestrator]
    O --> P[Planner / Intent Router]
    O --> S[Spec-Design-Code State Graph]
    O --> R[Repair Graph]
    O --> T[Perf Tuning Graph]

    S --> K[Knowledge Service]
    S --> M[Reference Op Retriever]
    S --> IR[Operator IR / Design IR]
    S --> CG[Code Generator]

    R --> C[Compile Runner]
    R --> Q[Precision Runner]
    T --> B[Benchmark Runner]

    C --> V[Hard Gates]
    Q --> V
    B --> V

    V --> A[Artifact Store]
    O --> A
    A --> OBS[Trace / Metrics / Review UI]
```

### 4.1 分层原则

- **交互层**：承接 IDE/Codex 与 CI 的请求，不直接决定底层执行逻辑
- **编排层**：只做状态迁移、节点调度、预算控制与回路切换
- **领域建模层**：所有关键信息先结构化，再交给模型与模板系统
- **能力层**：知识检索、参考算子检索、代码生成、编译、精度测试、性能测试全部服务化
- **验证层**：以 hard gate 形式卡住质量，不靠 prompt 自觉
- **资产层**：统一保存 spec、design、IR、代码、日志、报告、trace

### 4.2 总体设计原则

- 对话只是意图入口，平台内部永远运行结构化 job
- 正确性链路与性能链路分离
- 失败必须结构化归因
- 任一 attempt 都必须可回放
- 平台规则要落在状态机和 gate 中，而不是只写在 prompt 中

---

## 5. 三条主图与核心状态机

平台拆分为三条主图，共享同一份 `OperatorJobState`。

```mermaid
flowchart LR
    A[Intake] --> B[Normalize Request]
    B --> C[Platform / Kernel Mode Route]
    C --> D[Knowledge + Reference Retrieval]
    D --> E[Build Spec]
    E --> F[Gate: post_spec]
    F --> G[Build Design IR]
    G --> H[Gate: post_design]
    H --> I[Generate Code]
    I --> J[Gate: post_implement]
    J --> K[Compile]
    K --> L[Gate: post_compile]
    L --> M[Precision Test]
    M --> N[Gate: precision]
    N --> O[Perf Benchmark]
    O --> P[Gate: perf]
    P --> Q[Finalize]
```

### 5.1 GenerationGraph

职责：从用户需求到首个“可用版本”。

目标：

- 能编译
- 精度过线
- 给出基础性能基线

默认策略：

- 优先参考成熟模板与参考算子
- 优先稳定 API 组合
- 优先保守 tiling
- 避免在首轮生成就追求激进性能

### 5.2 RepairGraph

任何 gate 失败，直接切到修复图。

按失败类型分支：

- `spec/design inconsistency`
- `compile failure`
- `runtime failure`
- `precision failure`
- `perf regression`

```mermaid
flowchart TB
    A[Gate Failed] --> B{Failure Type}
    B --> C[Spec / Design Repair]
    B --> D[Compile Repair]
    B --> E[Precision Repair]
    B --> F[Perf Repair]

    D --> G[Recompile]
    E --> H[Retest Precision]
    F --> I[Rebenchmark]

    G --> J{Pass?}
    H --> J
    I --> J

    J -->|Yes| K[Return to Main Graph]
    J -->|No, budget remains| B
    J -->|No, budget exhausted| L[Escalate / Human Review]
```

关键约束：

- repair graph 只允许改动与当前 failure type 对应的状态片段
- 不允许失败后回到“自由重新生成”
- 每轮修复都要消费结构化证据，而不是只消费原始日志文本

### 5.3 TuningGraph

进入条件：

- compile 通过
- precision 达标

输出多个性能候选：

- `safe`
- `balanced`
- `aggressive`

调优图独立存在，避免性能优化污染正确性主链路。

---

## 6. 核心状态对象

建议统一定义 `OperatorJobState`，至少包含以下字段：

- `request`
  - 用户原始需求、追问补充、目标平台、操作类型
- `normalized_spec`
  - 结构化需求规范
- `design_ir`
  - 结构化设计与 tiling/memory/pipeline 决策
- `source_artifacts`
  - 代码快照、patch、候选版本
- `knowledge_context`
  - 命中的知识、参考算子、API 白名单、风险点
- `evidence`
  - 编译日志、精度报告、性能报告、gate 结果
- `quality`
  - compile/precision/perf 分数与当前状态
- `budgets`
  - token、时间、修复轮数、benchmark 次数
- `review_flags`
  - 需要人工确认的风险点
- `lineage`
  - session、job、attempt、candidate 之间的关系

设计要求：

- 状态对象必须序列化保存
- 任何节点输入输出都要基于同一状态对象做局部变换
- 状态变化必须具备审计轨迹

---

## 7. 结构化领域模型与 IR

平台不允许模型直接从自然语言跳到 `.cpp/.h` 代码，必须经过以下 4 层。

```mermaid
flowchart LR
    A[User Request] --> B[RequestSpec]
    B --> C[OperatorSpec]
    C --> D[DesignIR]
    D --> E[CodegenPlan]
    E --> F[Rendered AscendC Project]
```

### 7.1 RequestSpec

只保留用户意图，不掺实现细节。

关键字段：

- `op_name`
- `goal_type`
  - `create / modify / repair / tune / fuse`
- `target_soc`
  - `ascend950 / ascend910b`
- `kernel_mode`
  - `regbase / dag / membase`
- `io_signature`
- `math_definition`
- `constraints`
- `priority_profile`

作用：把对话输入稳定下来，避免后续节点反复猜测。

### 7.2 OperatorSpec

定义算子的语义真相层。

关键字段：

- `op_family`
  - `elementwise / reduction / norm / quant / fusion / foreach`
- `shape_semantics`
- `dtype_matrix`
- `numerical_contract`
- `platform_constraints`
- `test_contract`

作用：把“算子语义”与“如何实现”分离。

### 7.3 DesignIR

这是决定 AscendC 生成效果的核心层。

关键字段：

- `compute_pattern`
- `tiling_strategy`
- `memory_plan`
- `pipeline_plan`
- `api_plan`
- `kernel_layout`
- `reference_bindings`
- `risk_points`

作用：

- 把经验、知识、平台约束沉淀成可检查、可修复、可比较的结构
- 为后续 compile/precision/perf 修复提供稳定抓手

### 7.4 CodegenPlan

这是代码生成器直接消费的计划层。

关键字段：

- `file_plan`
- `symbol_plan`
- `template_selection`
- `patch_units`
- `verification_hooks`

作用：让最终代码生成尽量退化为“受约束渲染”，减少自由发挥。

### 7.5 平台特异性建模要求

以下内容必须结构化，不能只留在 prompt 或文档里：

- `950-regbase / 950-dag / 910b-membase` 路由规则
- API 白名单与禁用模式
- tiling 约束与经验规则
- memory/buffer 规划规则
- 常见 precision pitfalls
- 性能启发式策略
- 参考算子模式库

---

## 8. 服务拆分与运行时组件

建议采用 `控制面 + 执行面 + 评测面` 三层架构。

```mermaid
flowchart TB
    IDE[IDE / Codex Plugin] --> API[API Gateway]
    CI[CI / Batch API] --> API

    API --> SESS[Session & Job Service]
    API --> AUTH[Auth / Policy]
    SESS --> ORCH[LangGraph Orchestrator]
    SESS --> EVT[Event Bus]

    ORCH --> RET[Retrieval Workers]
    ORCH --> GEN[Generation Workers]
    ORCH --> REP[Repair Workers]
    ORCH --> TUNE[Tuning Workers]

    GEN --> SANDBOX[Execution Sandbox Manager]
    REP --> SANDBOX
    TUNE --> SANDBOX

    SANDBOX --> BUILD[Compile Pool]
    SANDBOX --> SIM[Simulator / ESL Pool]
    SANDBOX --> NPU[NPU Benchmark Pool]

    ORCH --> GATE[Gate Service]
    GATE --> META[(Postgres Metadata)]
    ORCH --> OBJ[(Artifact Store)]
    EVT --> OBS[Tracing / Metrics / Review UI]
    META --> OBS
    OBJ --> OBS
```

### 8.1 控制面

#### API Gateway

- 向 IDE/Codex 与 CI 暴露统一入口
- 管理鉴权、速率限制、路由与协议版本

#### Session & Job Service

- 管会话、job、attempt、candidate、人工确认点
- 会话与 job 必须分离：
  - `session` 是人机协作上下文
  - `job` 是一次结构化执行

#### LangGraph Orchestrator

- 驱动三条主图
- 做状态迁移、预算控制、失败回路切换
- 不直接执行底层 shell 命令

#### Auth / Policy

- 负责租户、权限、仓库白名单、NPU 资源权限、预算策略

### 8.2 执行面

worker 建议按职责硬拆：

- `Retrieval Workers`
  - 查知识、参考算子、API 白名单、历史修复案例
- `Generation Workers`
  - 生成 spec、design IR、codegen plan、patch
- `Repair Workers`
  - 专做 compile/precision/perf 修复
- `Tuning Workers`
  - 只在正确性达标后产出性能候选版本
- `Gate Service`
  - 执行所有硬门禁，输出结构化 failure code

### 8.3 执行沙箱

必须区分不同类型的执行环境：

- `Static / Text Sandbox`
  - 跑 schema 校验、模板渲染、静态规则检查
- `Compile Pool`
  - 装好 CANN 工具链，只负责编译与 build verify
- `Simulator Pool`
  - 跑精度、ESL/CA 或功能验证
- `NPU Benchmark Pool`
  - 跑真实性能测试

每个 attempt 都应得到独立工作目录：

- 优先 `git worktree + ephemeral workspace`
- 各 attempt 产物不可互相覆盖
- 所有日志、patch、测试报告都与 attempt 绑定

### 8.4 存储层

建议至少分 3 类存储：

- `Postgres Metadata`
  - 存状态、gate 结果、分数、版本关系
- `Artifact Store`
  - 存 spec、design、IR、代码快照、日志、报告
- `Trace / Event Store`
  - 存节点输入输出摘要、耗时、失败分类、重试路径

---

## 9. Hard Gates 与失败分类

平台必须把所有关键门禁服务化。

### 9.1 推荐门禁点

- `post_spec`
- `post_design`
- `post_implement`
- `post_compile`
- `precision`
- `perf`

### 9.2 失败分类体系

所有失败都必须归入固定 taxonomy，而不是只保留原始日志。

推荐初始 failure code：

- `SPEC_MISSING_CONSTRAINT`
- `DESIGN_PLATFORM_MISMATCH`
- `API_ILLEGAL`
- `FILE_LAYOUT_INCOMPLETE`
- `TILING_INVALID`
- `BUILD_LINK_ERROR`
- `RUNTIME_HANG`
- `PRECISION_ACCUMULATION_ERROR`
- `PRECISION_CAST_ERROR`
- `PERF_PIPELINE_UNDERUTILIZED`

作用：

- repair graph 按失败类型选策略
- dashboard 可看到高频问题
- 知识库、规则库、repair policy 可按频次与严重度演进

### 9.3 硬规则

- 任一 gate 失败都必须返回结构化 failure code
- 没有通过 compile 和 precision 的版本，不允许进入 perf 调优
- repair graph 达到预算上限后必须上升为人工确认点

---

## 10. 质量闭环与评测体系

平台质量不以“能不能生成代码”为标准，而以是否能持续提升以下指标为标准：

- 首轮编译通过率
- 首轮精度通过率
- 修复后最终通过率
- 平均修复轮数
- 平均交付耗时
- 相对人工基线的性能比
- 各平台/模式下的稳定性分布

```mermaid
flowchart LR
    A[User Job / CI Batch] --> B[Generation + Repair + Tuning]
    B --> C[Compile / Precision / Perf Reports]
    C --> D[Evaluation Engine]
    D --> E[Scorecards]
    D --> F[Failure Taxonomy]
    D --> G[Regression Dashboard]
    F --> H[Repair Policy Updates]
    F --> I[Knowledge / Pattern Library Updates]
    E --> J[Model / Prompt / Tool A-B Tests]
```

### 10.1 分层评测

#### 阶段质量

- spec 合法率
- design 完整率
- code structure 完整率

#### 执行质量

- 编译通过率
- 运行稳定率
- 精度通过率

#### 优化质量

- 平均 `cycle ratio`
- 最差 `cycle ratio`
- 性能优化是否破坏精度或稳定性

### 10.2 核心指标

建议平台级 KPI 顺序固定为：

1. `FINAL compile / precision`
2. `FP compile / precision`
3. `RTA / TTG`
4. `Perf`

指标定义：

- `FP-C`：首轮编译通过率
- `FP-P`：首轮精度通过率
- `FINAL-C/P`：修复后最终编译/精度通过率
- `RTA`：平均修复轮数
- `TTG`：从提交到可交付版本的平均时长
- `Perf@safe / Perf@best`
- `Regression Rate`

### 10.3 Benchmark 数据集设计

数据集至少按以下维度分层：

- 算子家族：
  - `elementwise`
  - `reduction`
  - `norm`
  - `quant / dequant`
  - `fusion`
  - `foreach / irregular`
- 平台：
  - `950-regbase`
  - `950-dag`
  - `910b-membase`
- 难度：
  - `L0-L4`
- 来源：
  - `模板型`
  - `参考算子改写型`
  - `真新算子`
- 目标：
  - `生成功能`
  - `编译修复`
  - `精度修复`
  - `性能调优`

### 10.4 在线闭环

每个 job 自动产出：

- `job scorecard`
- `failure taxonomy`
- `repair trace`
- `final artifact package`

平台定期执行：

- 高频失败模式转知识规则或 repair policy
- 优秀人工修复案例沉淀成 pattern/template
- 对模型、prompt、检索策略、repair policy 做 A/B 实验

这形成完整的：

`评测 -> 归因 -> 策略更新 -> 再评测`

### 10.5 发布准入

新的模型配置、prompt 版本或 repair policy 只有在满足以下条件后才能晋级：

- `FINAL compile / precision` 不低于当前稳定版
- 核心 benchmark 集无显著退化
- 高频 failure category 不上升
- 至少一个关键场景有可验证提升

---

## 11. IDE / Codex 主入口设计

对话是入口，但平台内部执行的永远是结构化 job。

```mermaid
sequenceDiagram
    participant U as Engineer in IDE
    participant P as Plugin
    participant S as Session Service
    participant G as LangGraph Runtime
    participant E as Exec/Gate Services

    U->>P: 描述算子需求 / 修改请求 / 修复问题
    P->>S: 创建或续接 session
    S->>G: 创建 generation / repair / tuning job
    G->>E: 检索、生成、编译、测试、benchmark
    E-->>G: 结构化结果 + artifacts + failure codes
    G-->>S: job 状态更新
    S-->>P: diff / 报告 / 人工确认点
    P-->>U: 展示候选方案、失败原因、修复建议
```

### 11.1 IDE 视图建议

主界面固定展示 5 个视图：

- `Conversation`
- `Plan`
- `Artifacts`
- `Diff`
- `Quality`

### 11.2 支持的任务类型

IDE 主入口至少支持：

- `Create`
- `Modify`
- `Repair`
- `Tune`

这些请求在平台内部必须映射到不同 graph 与不同 job type。

### 11.3 人工介入点

建议仅保留以下 5 类人工确认点：

- `需求歧义确认`
- `高风险平台选择`
- `大改动确认`
- `修复预算耗尽`
- `性能候选选择`

其他场景尽量自动化，不要频繁打断工程师。

### 11.4 结果呈现要求

每次 job 结束后，至少展示：

- 当前状态
- 关键证据
- 平台结论
- 下一步建议

原则：用户必须能在 30 秒内判断是否继续自动修复、切换策略或人工接管。

---

## 12. 安全性、隔离与可审计性

生产平台需要把以下能力视为必选项：

- **租户与仓库隔离**
  - 不同项目、不同用户的代码与 artifacts 必须隔离
- **硬件资源隔离**
  - NPU benchmark 池的分配必须由策略控制
- **命令执行最小权限**
  - worker 不应默认拿到完整宿主机权限
- **全链路审计**
  - 记录谁发起了 job、平台如何路由、模型读了什么、写了什么、为什么失败
- **成本预算控制**
  - session/job 层级都有 token、时间、重试次数配额

---

## 13. 交付阶段建议

虽然本设计不考虑迁移成本，但实现顺序仍应强调效果优先。

### Phase 1：正确性生产链路

交付：

- IDE/Codex 主入口
- GenerationGraph + RepairGraph
- 结构化 `RequestSpec / OperatorSpec / DesignIR`
- compile/precision hard gates
- artifact store 与基础 trace

目标：

- 稳定提升 `FINAL compile / precision`

### Phase 2：修复效率与观测

交付：

- failure taxonomy
- repair policy
- scorecards
- dashboard
- 历史案例检索

目标：

- 降低 `RTA / TTG`

### Phase 3：性能调优与准入

交付：

- TuningGraph
- 多候选性能优化
- NPU benchmark pool
- CI 回归准入

目标：

- 提升 `Perf@best`
- 控制回归率

### Phase 4：深度结构化与模式沉淀

交付：

- 更完整的 `CodegenPlan`
- 高质量 pattern/template 库
- 失败到规则的自动回流

目标：

- 让平台逐步从“prompt 驱动系统”演进为“领域编译器 + LLM”

---

## 14. 非目标

本设计明确不做以下承诺：

- 不追求首版就覆盖所有 AscendC 算子类别与极端场景
- 不把自由协作式 agent 作为核心路径
- 不要求性能优化与正确性优化共用同一条图
- 不把“更换框架”本身当作效果提升手段

---

## 15. 最终结论

对 AscendC 算子生成这一特定领域，长期最优方向不是“把现有 prompt 系统原样搬进新框架”，而是：

1. 使用 **LangGraph** 作为强编排底座
2. 使用 **结构化领域模型与 IR** 固化平台约束
3. 使用 **独立 gate + runner + sandbox** 稳住 compile/precision/perf
4. 使用 **IDE/Codex 主入口 + CI 辅助入口** 兼顾工程师体验与大规模回归
5. 使用 **评测闭环** 让系统持续演进

最终，这个平台应当表现得不像“会聊天的代码生成器”，而更像：

**一个针对 AscendC 算子生成的领域工程系统。**

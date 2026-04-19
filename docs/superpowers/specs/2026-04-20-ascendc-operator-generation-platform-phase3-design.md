# AscendC 算子生成平台 Phase 3 设计规格

**日期**: 2026-04-20  
**状态**: Draft（待评审）  
**目标**: 将当前 Phase 2 的同步闭环平台升级为支持原生 LangGraph 持久化、暂停、恢复与完整人工介入的 durable execution 平台。  
**范围假设**: 本阶段只做 `persistence + HITL`，不包含 `TuningGraph + benchmark`、IDE 页面、CI 批量编排和生产部署。

---

## 1. TL;DR

Phase 3 采用 **原生 LangGraph 持久化 + API 化 HITL** 方案：

- **Graph 编译时挂 checkpointer**
  - 本地开发默认用 `SQLite`
  - 后续生产可切到 `Postgres`
- **所有 graph 调用强制带 `thread_id=job_id`**
  - `job_id` 既是平台任务 ID，也是 LangGraph durable execution 的线程 ID
- **5 类人工介入点全部改为原生 `interrupt()`**
  - 恢复通过 `Command(resume=payload)` 完成
- **平台继续保留 metadata/artifact store**
  - checkpoint 是执行真相
  - metadata 是 API 查询和运营索引真相

Phase 3 的交付标准不是“多几个审批接口”，而是：

1. 同一个 `job_id` 可暂停、恢复、继续执行
2. `GET /jobs/{job_id}` 能返回 paused 状态和当前 interrupt 摘要
3. `POST /jobs/{job_id}/resume` 能用结构化 decision payload 恢复执行
4. 5 类人工介入点都能通过 API-only 方式完成
5. 本地默认 SQLite 可用，未来切 `PostgresSaver` 不改 graph 节点逻辑

---

## 2. 现状与问题

Phase 2 已经具备：

- `RequestSpec / OperatorSpec / DesignIR / CodegenPlan / OperatorJobState`
- `GenerationGraph`
- `RepairGraph`
- 真实 `render -> compile -> precision -> repair`
- 最小 `FastAPI` API

但当前平台仍然是**同步一次跑完模型**：

- `JobOrchestrator` 仍把 graph 当作一次性 `invoke()` 来调用
- graph 没有挂 checkpointer
- 没有 `thread_id` 级 durable state
- 没有原生 `interrupt()` / `Command(resume=...)`
- `MetadataStore` 目前承担了过多“完整 job state 真相”的角色

这导致几个明显缺口：

- 平台无法在图中途暂停并等待人工决策
- 无法原生 resume 同一 job 的 graph 执行
- 无法稳定提供 checkpoint/history 摘要
- 后续 IDE/CI 接入缺少稳定的运行时语义

所以 Phase 3 的本质是：  
**把 Phase 2 从“同步工作流平台”升级为“原生 durable execution 平台”。**

---

## 3. 方案比较与拍板

### 3.1 方案 A：平台外持久化，图内最少改动

做法：

- 保持 graph 仍为一次性 `invoke()`
- 在 orchestrator/metadata 层模拟暂停状态
- 人工介入点通过平台自定义状态机恢复

优点：

- 改动较小
- API 可以较快补出来

缺点：

- 不是真正的 LangGraph durable execution
- `interrupt()` / resume / history 都会变成平台自造语义
- 后续切 `PostgresSaver`、time-travel、history 会很别扭

### 3.2 方案 B：原生 LangGraph 持久化 + API 化 HITL

做法：

- graph 编译时挂 checkpointer
- 本地默认 `SQLite`
- 所有 graph 调用都带 `configurable.thread_id=job_id`
- 5 类人工介入点都用 `interrupt()`
- API 用 `Command(resume=payload)` 恢复

优点：

- 和官方 `langgraph-persistence` / `langgraph-human-in-the-loop` 模式一致
- 未来切 `PostgresSaver` 成本低
- 暂停、恢复、历史、审批都是原生语义

缺点：

- 需要重构 orchestrator 和 API
- 不再是简单同步壳

### 3.3 方案 C：独立审批服务，graph 轮询审批结果

做法：

- graph 不直接 `interrupt()`
- graph 只落审批请求，再轮询审批结果

优点：

- 对接外部审批系统更直观

缺点：

- 复杂度高
- 绕开 LangGraph 原生暂停/恢复能力
- 当前阶段没有必要

### 3.4 拍板

Phase 3 采用 **方案 B：原生 LangGraph 持久化 + API 化 HITL**。

---

## 4. 总体架构

```mermaid
flowchart TB
    API[FastAPI]
    API --> ORCH[Job Orchestrator]
    ORCH --> GR[Graph Runtime]

    GR --> GEN[GenerationGraph]
    GR --> REP[RepairGraph]

    GEN --> CP[LangGraph Checkpointer]
    REP --> CP

    ORCH --> META[Metadata Store]
    ORCH --> ART[Artifact Store]

    API --> RESUME[Resume API]
    RESUME --> ORCH

    CP --> SQLITE[Local SQLite Saver]
    CP -. future .-> PG[Postgres Saver]
```

### 4.1 状态分层

Phase 3 把状态拆成 3 层：

1. **LangGraph checkpoint state**
   - 保存 graph 当前执行点和中间状态
   - `thread_id` 固定用 `job_id`
2. **MetadataStore**
   - 保存 job 索引、session 关系、paused 摘要、history 摘要
   - 它不再是完整 graph 执行状态真相
3. **ArtifactStore**
   - 继续保存 workspace、渲染文件、compile/precision 证据

一句话：
**checkpoint 保存执行真相，metadata 保存查询真相。**

### 4.2 Orchestrator 职责变化

当前 `JobOrchestrator` 偏同步壳。  
Phase 3 后它需要变成 runtime facade，职责包括：

- 创建 `job_id`
- 选择 graph
- 统一附带 `configurable.thread_id=job_id`
- 调 graph 的 `invoke()`
- 识别 `__interrupt__`
- 将 paused 摘要写入 metadata
- 用 `Command(resume=payload)` 恢复执行

### 4.3 本阶段非目标

以下内容不在 Phase 3 范围：

- `TuningGraph`
- Benchmark / NPU 调度
- IDE/Codex UI
- Trace dashboard
- 多租户权限
- 生产部署

---

## 5. 核心数据模型

Phase 3 不推翻 `OperatorJobState`，但新增运行时索引模型。

### 5.1 `OperatorJobState`

继续作为 graph 内业务状态，保持：

- request/spec/design/codegen
- compile/precision evidence
- attempt/failure/status

必要时可补：

- `paused_reason`
- `cancel_requested`

但 Phase 3 不建议让它承担所有 API 查询责任。

### 5.2 `JobRuntimeRecord`

新增一个轻量运行时索引模型：

- `job_id`
- `session_id`
- `graph_type`
- `thread_id`
- `status_summary`
- `is_paused`
- `pending_interrupt`
- `last_checkpoint_id`
- `resume_count`
- `created_at`
- `updated_at`

用途：

- 给 `GET /jobs/{job_id}` 提供稳定查询视图
- 给 history/listing 提供索引
- 避免每次 API 都直接扫描 checkpoint 内部结构

### 5.3 Interrupt Payload Envelope

5 类人工介入点全部统一成一个中断 envelope：

```json
{
  "interrupt_type": "platform_selection",
  "job_id": "job-123",
  "title": "High-risk platform choice required",
  "message": "Select the target platform before generation continues.",
  "options": [
    {"id": "ascend950-regbase", "label": "Ascend950 RegBase"},
    {"id": "ascend950-dag", "label": "Ascend950 DAG"},
    {"id": "ascend910b-membase", "label": "Ascend910B MemBase"}
  ],
  "context": {
    "op_name": "demo",
    "goal_type": "create"
  }
}
```

要求：

- JSON serializable
- 结构稳定
- 能被 API 直接返回

### 5.4 Resume Decision Payload

所有恢复动作统一使用一个结构：

```json
{
  "decision": {
    "action": "approve",
    "selected_option": "ascend950-regbase",
    "fields": {
      "target_soc": "ascend950",
      "kernel_mode": "regbase"
    },
    "comment": "Prefer regbase for first-pass stability."
  }
}
```

这样不同 HITL 场景的差异只体现在 `decision` 内容里，而不是多个零散接口。

---

## 6. API 契约

本阶段坚持 **API-only**，不做页面。

### 6.1 `POST /jobs`

职责：

- 创建 job
- 启动 generation graph
- 如果命中 interrupt，则返回 paused 状态摘要

### 6.2 `GET /jobs/{job_id}`

返回 3 层信息：

- `runtime`
  - paused / checkpoint / graph type
- `state_summary`
  - 当前业务状态、compile/precision、failure code
- `interrupt`
  - 当前待人工处理 payload；若无则为空

### 6.3 `POST /jobs/{job_id}/resume`

职责：

- 接收结构化 `decision`
- 用 `Command(resume=...)` 恢复 graph
- 更新 metadata runtime summary

### 6.4 `GET /jobs/{job_id}/history`

Phase 3 只提供 history 摘要，不暴露完整 checkpoint 内容。

最小摘要字段：

- checkpoint id
- timestamp
- job status
- paused / resumed event
- interrupt type
- failure code summary

### 6.5 `POST /jobs/{job_id}/cancel`

职责：

- 标记取消请求
- 后续 graph 节点尊重取消并结束

---

## 7. 5 类人工介入点设计

Phase 3 不把人工介入逻辑散落在普通节点里，而是固定成 5 个 approval nodes。

```mermaid
flowchart LR
    A[Intake] --> B[Ambiguity Review]
    B --> C[Platform Selection]
    C --> D[Spec / Design / Codegen]
    D --> E[Compile / Precision]

    E --> F{Repair budget exceeded?}
    F -->|yes| G[Budget Escalation]
    F -->|no| H[RepairGraph]

    H --> I{Large patch?}
    I -->|yes| J[Large Change Review]
    I -->|no| K[Continue Repair]

    K --> L[Success]
    L --> M{Need candidate choice?}
    M -->|yes| N[Performance Candidate Selection]
    M -->|no| O[Finalize]
```

### 7.1 `ambiguity_review`

触发条件：

- 请求缺关键字段
- 数学定义不完整
- 平台要求矛盾

恢复后：

- 信息补齐 -> 回 `build_spec`
- 明确拒绝 -> `END`

### 7.2 `platform_selection_review`

触发条件：

- `ascend950 regbase / dag / 910b membase` 存在多个高可能候选

恢复后：

- 更新 `target_soc + kernel_mode`
- 进入后续 design/codegen

### 7.3 `large_change_review`

触发条件：

- repair 计划判定要做高侵入改动
- 涉及多个核心文件或重建骨架

恢复后：

- 继续 -> rerender / rerun
- 拒绝 -> `FAILED`
- 转人工 -> `ESCALATED` 或平台终止态

### 7.4 `repair_budget_review`

触发条件：

- `attempt_count` 达到阈值
- 多轮 compile / precision repair 仍未通过

恢复后：

- 增预算 -> 回 repair
- 切平台 -> 回 platform selection
- 转人工/终止 -> 结束

### 7.5 `performance_candidate_review`

Phase 3 不引入完整 `TuningGraph`，但必须把这个人工介入点本身落地。

规则：

- 单候选时不触发
- 多候选时允许选 `safe / balanced / aggressive`
- 候选列表可以先来自预置 payload 或已有 state 字段，不要求本阶段具备完整性能调优生产链

### 7.6 节点实现原则

每个 approval node 都必须满足：

- `interrupt()` 是节点里的第一个关键动作
- 中断前不落副作用
- payload 必须 JSON serializable
- 恢复后返回 `Command(update=..., goto=...)`
- 节点职责只负责“人机决策桥接”

---

## 8. 图内落位建议

### 8.1 `GenerationGraph`

新增或重构接入：

- `ambiguity_review`
- `platform_selection_review`

### 8.2 `RepairGraph`

新增或重构接入：

- `large_change_review`
- `repair_budget_review`

### 8.3 预留

- `performance_candidate_review`

这样职责边界最清晰：

- 生成图负责输入澄清和平台选择
- 修复图负责预算和侵入性修复确认
- 调优图未来承接候选选择

---

## 9. 目录改动建议

### 9.1 新增

- `platforms/ascendc_operator_platform/app/runtime/checkpointing.py`
- `platforms/ascendc_operator_platform/app/models/job_runtime.py`
- `platforms/ascendc_operator_platform/app/models/hitl.py`
- `platforms/ascendc_operator_platform/app/services/interrupts.py`
- `tests/ascendc_operator_platform/test_persistence.py`
- `tests/ascendc_operator_platform/test_api_hitl.py`
- `tests/ascendc_operator_platform/test_generation_hitl.py`
- `tests/ascendc_operator_platform/test_repair_hitl.py`
- `tests/ascendc_operator_platform/test_history.py`

### 9.2 修改

- `platforms/ascendc_operator_platform/app/settings.py`
- `platforms/ascendc_operator_platform/app/orchestrator.py`
- `platforms/ascendc_operator_platform/app/store/metadata.py`
- `platforms/ascendc_operator_platform/app/api.py`
- `platforms/ascendc_operator_platform/app/main.py`
- `platforms/ascendc_operator_platform/app/models/job_state.py`
- `platforms/ascendc_operator_platform/app/workflows/generation.py`
- `platforms/ascendc_operator_platform/app/workflows/repair.py`
- `platforms/ascendc_operator_platform/README.md`
- `tests/ascendc_operator_platform/test_package_layout.py`

---

## 10. 实现顺序

### 批次 1：持久化底座

目标：

- graph 挂 checkpointer
- 本地默认 SQLite
- `thread_id=job_id`

主要变更：

- settings
- runtime/checkpointing
- orchestrator
- persistence tests

### 批次 2：运行时索引与 API

目标：

- 让 paused/resume/history 可查、可恢复

主要变更：

- `JobRuntimeRecord`
- `MetadataStore`
- `resume/history/cancel` API

### 批次 3：5 类人工介入点接图

目标：

- 将完整 HITL 语义接入 generation/repair graph

主要变更：

- interrupt payload builder
- approval nodes
- generation/repair HITL tests

### 批次 4：收尾与未来兼容

目标：

- README
- main/runtime 初始化
- PostgreSQL provider 扩展点

---

## 11. 完成标准

Phase 3 完成时，至少满足：

1. 同一个 `job_id` 可以暂停后恢复
2. 5 类人工介入点都能通过 API 触发并恢复
3. `GET /jobs/{job_id}` 返回 paused 状态和 interrupt 摘要
4. `GET /jobs/{job_id}/history` 返回 checkpoint/history 摘要
5. 本地默认用 SQLite，可切换到 PostgreSQL provider 而不改 graph 逻辑

---

## 12. 风险与约束

### 12.1 风险

- 当前 orchestrator 与 metadata 语义会明显重构
- 如果中断前节点仍做副作用，resume 时会重复执行
- 如果 API 直接泄露 checkpoint 原始格式，后续兼容性会很差

### 12.2 约束

- 所有 HITL payload 必须 JSON serializable
- 所有 graph 调用必须带 `thread_id`
- 本阶段只做本地开发可用的 durable execution，不做生产部署

---

## 13. 结论

Phase 3 应该优先完成 **原生 LangGraph durable execution + API-only HITL**，而不是先做 IDE/CI 或性能调优。

这是因为：

- 持久化和暂停/恢复是平台内核
- IDE/CI 接入依赖稳定的 job 生命周期
- `TuningGraph` 依赖正确性主链和人工接管能力先稳住

因此，Phase 3 的正确切口是：

**先把平台执行语义从同步工作流升级为可持久化、可暂停、可恢复的图运行时。**

# AscendC 算子生成平台 Phase 2 设计规格

**日期**: 2026-04-19
**状态**: Draft（待评审）
**目标**: 在已完成的 Phase 1 `LangGraph` 平台骨架上，实现真实的生成、编译、精度与定向修复闭环。
**范围假设**: 只实现“真实生成闭环”，不包含 `TuningGraph`、IDE 插件、Review UI、多租户与部署系统。

---

## 1. TL;DR

Phase 2 采用**混合式接入方案**：

- **新平台继续负责编排**：`GenerationGraph`、`RepairGraph`、`OperatorJobState`、`FailureCode`、metadata/artifact store 全部保留在 `platforms/ascendc_operator_platform/`
- **新平台自己负责渲染项目**：将 `CodegenPlan` 渲染成真实 AscendC 工程目录和文件
- **复用现有成熟脚本做执行 adapter**：
  - 编译复用 [scripts/fusion_ops/gate/compile_test.py](/mnt/workspace/code/opensource_skill/scripts/fusion_ops/gate/compile_test.py:1)
  - 精度复用 [scripts/fusion_ops/precision_test.py](/mnt/workspace/code/opensource_skill/scripts/fusion_ops/precision_test.py:1)
- **修复图只吃结构化失败**：旧脚本原始输出先映射成平台内部 `FailureCode + evidence`，再进入修复图

Phase 2 的交付标准不是“骨架更完整”，而是：

1. `POST /jobs` 后能产出真实工程目录
2. 平台会跑真实 compile
3. 编译通过后会跑真实 precision
4. 失败时会得到结构化 `FailureCode`
5. `RepairGraph` 会基于失败类型重新渲染并重试，而不是假成功流

---

## 2. 现状与问题

Phase 1 已实现以下能力：

- `RequestSpec / OperatorSpec / DesignIR / CodegenPlan / OperatorJobState`
- `GenerationGraph`
- `RepairGraph`
- metadata/artifact store
- 最小 `FastAPI` API

但 Phase 1 仍是**头less 平台骨架**，不是真实闭环：

- [codegen.py](/mnt/workspace/code/opensource_skill/platforms/ascendc_operator_platform/app/services/codegen.py:5) 只产出 `CodegenPlan`，没有落真实项目文件
- [compile_runner.py](/mnt/workspace/code/opensource_skill/platforms/ascendc_operator_platform/app/runners/compile_runner.py:4) 仍是 `FakeCompileRunner`
- [precision_runner.py](/mnt/workspace/code/opensource_skill/platforms/ascendc_operator_platform/app/runners/precision_runner.py:4) 仍是 `FakePrecisionRunner`
- [repair.py](/mnt/workspace/code/opensource_skill/platforms/ascendc_operator_platform/app/workflows/repair.py:15) 仍是线性成功流，不按失败类型分支

因此，Phase 2 的本质是把 Phase 1 从“可测试骨架”提升为“真实运行闭环”。

---

## 3. 方案比较与结论

### 3.1 方案 A：平台内全部重写

在新平台里重写代码渲染、编译执行、精度执行和修复逻辑，不复用旧脚本。

- 优点：
  - 长期平台边界最干净
  - 运行时抽象最统一
- 缺点：
  - 风险最高
  - 容易丢失已有 AscendC 领域细节
  - 需要短期内重写大量成熟逻辑

### 3.2 方案 B：旧流水线整体塞入新平台

把新平台降为 API 壳，内部直接调用旧 pipeline。

- 优点：
  - 见效最快
- 缺点：
  - `LangGraph` 编排会退化成套壳
  - 状态模型、失败分类、修复图很难真正收敛到新平台

### 3.3 方案 C：混合式接入

保留新平台的状态机与图编排，新平台自己负责项目渲染；编译和精度阶段复用已有成熟脚本，并通过 adapter 转成平台统一结果。

- 优点：
  - 保住现有 AscendC 细节
  - 保住新平台的 `LangGraph` 架构价值
  - 实现风险和长期演进成本更平衡
- 缺点：
  - 短期内存在“双栈”
  - 需要做一层结果映射和边界约束

### 3.4 拍板

Phase 2 采用**方案 C：混合式接入**。

---

## 4. Phase 2 范围与非目标

### 4.1 本阶段范围

本阶段只做以下 4 件事：

1. **真实项目渲染**
2. **真实编译 adapter**
3. **真实精度 adapter**
4. **按 `FailureCode` 分支的修复图**

### 4.2 非目标

以下内容明确不在 Phase 2 范围内：

- `TuningGraph`
- Benchmark / NPU 调度
- IDE/Codex 插件
- Trace dashboard / Review UI
- 多租户认证与权限
- 生产部署清单

这些仍属于后续阶段，不在本次 spec 中展开。

---

## 5. 总体架构

```mermaid
flowchart TB
    API[FastAPI Jobs API] --> ORCH[JobOrchestrator]
    ORCH --> G[GenerationGraph]
    ORCH --> R[RepairGraph]

    G --> SB[Spec Builder]
    G --> DB[Design Builder]
    G --> CG[Codegen Plan Builder]
    G --> PR[Project Renderer]
    G --> CR[Compile Runner Adapter]
    G --> FR[Failure Classifier]
    G --> PT[Precision Runner Adapter]

    R --> FR
    R --> PR
    R --> CR
    R --> PT

    CR --> CTS[compile_test.py]
    PT --> PTS[precision_test.py]

    ORCH --> META[Metadata Store]
    ORCH --> ART[Artifact Store]
```

### 5.1 分层职责

- **Graph 层**：控制状态推进、失败分支、重试预算
- **Renderer 层**：把 `CodegenPlan` 变成真实工程目录
- **Runner Adapter 层**：调用旧脚本并统一回传结果
- **Classifier 层**：把脚本结果映射为平台内部失败分类
- **Store 层**：沉淀工作目录、渲染产物、执行证据、结构化状态

### 5.2 关键原则

- 新平台不直接内嵌旧 pipeline
- 旧脚本只作为执行后端，不拥有平台状态
- 平台内部的唯一状态真相仍是 `OperatorJobState`
- 原始日志只能作为证据，不能直接驱动修复图分支

---

## 6. 组件设计

### 6.1 `renderer/project_renderer.py`

新增文件：

- `platforms/ascendc_operator_platform/app/renderer/project_renderer.py`

职责：

- 为每个 job 创建独立 `workspace_dir`
- 根据 `CodegenPlan` 落真实文件
- 产出 `rendered_files`
- 把渲染出的文件同步写入 artifact store

输出：

- `workspace_dir`
- `rendered_files`
- 可选 `render_summary`

### 6.2 `runners/compile_runner.py`

修改现有文件：

- `platforms/ascendc_operator_platform/app/runners/compile_runner.py`

职责：

- 调用现有 [compile_test.py](/mnt/workspace/code/opensource_skill/scripts/fusion_ops/gate/compile_test.py:1)
- 传入 job 对应工作目录、SoC、算子名
- 捕获 stdout/stderr/json
- 返回统一 `RunnerResult`

约束：

- adapter 只做进程调用、结果归一化、日志回传
- 不在 adapter 中做图编排或修复决策

### 6.3 `runners/precision_runner.py`

修改现有文件：

- `platforms/ascendc_operator_platform/app/runners/precision_runner.py`

职责：

- 调用现有 [precision_test.py](/mnt/workspace/code/opensource_skill/scripts/fusion_ops/precision_test.py:1)
- 捕获精度通过/失败、关键指标和结构化报告
- 返回统一 `RunnerResult`

### 6.4 `services/failure_classifier.py`

新增文件：

- `platforms/ascendc_operator_platform/app/services/failure_classifier.py`

职责：

- 将 compile / precision 的结构化结果映射到平台失败分类
- 提供修复图统一入口字段：
  - `last_failure_code`
  - `failure_summary`
  - `failure_scope`

最小映射规则：

- build/link 失败 -> `BUILD_LINK_ERROR`
- 非法 API -> `API_ILLEGAL`
- tiling 问题 -> `TILING_INVALID`
- 精度累计误差 -> `PRECISION_ACCUMULATION_ERROR`
- cast / dtype 问题 -> `PRECISION_CAST_ERROR`

若无法精确归类，允许先映射到最接近的现有 `FailureCode`，但必须保留原始 evidence。

### 6.5 `GenerationGraph`

修改现有文件：

- `platforms/ascendc_operator_platform/app/workflows/generation.py`

新增节点：

- `render_project`
- `run_compile`
- `run_precision`
- `classify_failure`

Phase 2 后，生成图不再停在 `READY_FOR_COMPILE`，而是直接推进到真实 compile / precision gate。

### 6.6 `RepairGraph`

修改现有文件：

- `platforms/ascendc_operator_platform/app/workflows/repair.py`

职责变化：

- 不再假设 compile 和 precision 一定成功
- 根据 `last_failure_code` 分支：
  - 修 `spec/design`
  - 修 `render/code`
  - 修 `precision`
- 每次修复后重新走：
  - `render_project`
  - `run_compile`
  - 必要时 `run_precision`

---

## 7. 状态模型扩展

Phase 2 不推翻 `OperatorJobState`，只做增量扩展。

建议新增字段：

- `workspace_dir: str | None`
- `rendered_files: list[str]`
- `last_failure_code: str | None`
- `attempt_count: int`
- `compile_report: dict[str, object] | None`
- `precision_report: dict[str, object] | None`

现有字段继续保留：

- `request`
- `operator_spec`
- `design_ir`
- `codegen_plan`
- `quality`
- `evidence`

### 7.1 更新规则

- 任何修复尝试都必须增加 `attempt_count`
- 每次 compile / precision 执行结束都必须刷新 `evidence`
- 每次 failure classification 后都必须覆盖 `last_failure_code`
- 每次渲染都必须刷新 `workspace_dir` 和 `rendered_files`

---

## 8. 主数据流

Phase 2 的主链路如下：

1. 用户提交 `POST /jobs`
2. 构建 `RequestSpec`
3. 构建 `OperatorSpec`
4. 构建 `DesignIR`
5. 构建 `CodegenPlan`
6. `ProjectRenderer` 落真实工程目录
7. `CompileRunner` 调用真实编译脚本
8. `FailureClassifier` 判断是否失败
9. 若编译通过，`PrecisionRunner` 调用真实精度脚本
10. 再次分类
11. 若失败，进入 `RepairGraph`
12. 修复后重新渲染并重试

```mermaid
flowchart LR
    A[Create Job] --> B[Build Spec]
    B --> C[Build Design]
    C --> D[Build CodegenPlan]
    D --> E[Render Project]
    E --> F[Run Compile]
    F --> G{Compile Pass?}
    G -->|No| H[Classify Failure]
    H --> I[RepairGraph]
    I --> E
    G -->|Yes| J[Run Precision]
    J --> K{Precision Pass?}
    K -->|No| H
    K -->|Yes| L[Succeeded]
```

---

## 9. API 影响

Phase 2 不重做 API，只补最小可运营能力。

保留：

- `POST /jobs`
- `POST /jobs/{job_id}/repair`

建议新增：

- `GET /jobs/{job_id}`
- `GET /jobs/{job_id}/artifacts`（可选）

目标不是做完整平台 API，而是让 IDE/CI 至少具备：

- 发起任务
- 查询当前状态
- 查看修复后结果

---

## 10. 实现顺序

Phase 2 分 4 个批次实现：

### 批次 1：真实渲染

- 新增 `ProjectRenderer`
- 让 `CodegenPlan` 落真实目录与文件

### 批次 2：真实 compile / precision adapter

- 编译 adapter 接 [compile_test.py](/mnt/workspace/code/opensource_skill/scripts/fusion_ops/gate/compile_test.py:1)
- 精度 adapter 接 [precision_test.py](/mnt/workspace/code/opensource_skill/scripts/fusion_ops/precision_test.py:1)

### 批次 3：失败分类与修复图分支

- 新增 `failure_classifier`
- 改造 `RepairGraph`

### 批次 4：API 补齐

- 增加 job 查询和 artifact 查询能力

这个顺序不能乱，因为：

- 没有真实渲染，就没有 compile/precision 的输入
- 没有真实 runner，就没有真实 failure evidence
- 没有 failure classification，就没有真正的 repair graph

---

## 11. 完成标准

Phase 2 完成后，必须同时满足：

1. 提交 job 后能生成真实工程目录
2. 平台会跑真实 compile
3. compile 通过后会跑真实 precision
4. 失败时会得到结构化 `FailureCode`
5. `RepairGraph` 能基于失败类型重新渲染并重试
6. API 能查询 job 当前状态

若只满足前几项但修复图仍是假成功流，则 Phase 2 不算完成。

---

## 12. 风险与对策

### 12.1 旧脚本输出不稳定

风险：

- 不同脚本可能输出格式不一致
- 很多错误信息仍是文本日志

对策：

- adapter 层统一归一化
- classifier 只依赖统一结果，不直接解析原始 stdout

### 12.2 新旧系统边界模糊

风险：

- 容易把旧 pipeline 逻辑继续塞回新平台

对策：

- 明确限制：旧脚本只做执行，不做状态管理
- `OperatorJobState` 是唯一状态真相

### 12.3 修复图过早复杂化

风险：

- 一开始就试图覆盖所有失败类型，导致实现发散

对策：

- Phase 2 先只覆盖最常见的 compile / precision 失败
- 保持 `FailureCode` 映射最小闭环，后续再扩展

---

## 13. 结论

Phase 2 的正确方向不是重写一切，也不是把旧流水线塞进新平台，而是：

- **用新平台掌控状态机、修复图和数据模型**
- **用旧脚本承接已有 AscendC 真实执行能力**
- **通过 adapter + classifier 把两者接起来**

这样 Phase 2 才能在不丢失领域能力的前提下，把 `LangGraph` 工程真正推进到“可运行的真实闭环”。

# 交互式流程（新建算子）

> **调度模板**：每个 Step 的 Task() 调度模板在 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` 中。
> 执行到对应 Step 时，**必须先 Read(`teams/ascendc-fusion-ops-team/references/dispatch-templates.md`) 获取完整模板**，填入变量后调度。
> **禁止凭记忆直接写 Task() prompt。**

### 快速通道：完整需求直接进入设计

如果用户的需求描述已包含以下 6 项关键信息，**跳过 Step 1.1-1.3**，直接调度 requirements_analyst（Mode B）生成 spec.json 后进入 Step 2.1：

1. **平台 + kernel_mode**（ascend950/regbase、ascend950/dag、ascend910b/membase）
2. **完整输入输出接口**（每个 tensor 的 name、dtype、shape）
3. **计算公式或算法描述**（归一化范围、归约轴等）
4. **量化参数**（如有：格式、block_size、scale 来源）
5. **属性**（如有：epsilon、alpha 等及默认值）
6. **UB 全载/非全载**

判定标准：上述第 1-3 项齐全即可走快速通道，第 4-6 项缺失时用合理默认值。

示例输入格式：
```
帮我实现 rms_norm_dynamic_mx_quant 融合算子，regbase 写法
- 平台：ascend950，regbase
- 输入：x[bf16] shape [M, K]，gamma[bf16] shape [K]
- 输出：y[uint8/mxfp8_e4m3] shape [M, K]，scale[fp32] shape [M, ceil(K/32)]
- 属性：epsilon Float 默认 1e-6
- 归一化：沿最后一维逐行，y = x / sqrt(mean(x²) + eps) * gamma
- 量化：mxfp8 E4M3，block_size=32，动态 scale
- UB 非全载：不需要
```

---

### Step 1.1：需求收集 — MasterAgent

> 仅在用户需求信息不完整时执行此步骤。完整需求走快速通道。

向用户分两批收集 6 项信息（AskUserQuestion 每次最多 4 个）：

**第一批（核心参数，4 个问题）**：
1. **目标运行平台**（必须确认），AskUserQuestion 必须提供以下选项（不可遗漏）：
   - **ascend950（推荐）**：regbase 范式，arch35 指令集，MicroAPI 编程模型
   - **ascend910b**：membase 范式，membase API 风格
   - **两者都支持**：同时生成 ascend950 和 ascend910b 代码
2. **DAG 框架选择**（仅 ascend950 时显示此问题，ascend910b 跳过）：
   - **不使用 DAG（推荐）**：纯 regbase 手写 kernel + 手写 tiling，灵活度高，适合大多数算子
   - **使用 DAG 框架**：使用 ElewiseBaseTiling + OpDag 声明式框架，适合简单 elementwise（1-3 个 Vec 操作）
3. **输入输出 dtype**：bf16, fp16, fp32 等（可留空由 Agent 推荐）
4. **其他约束**：融合操作、精度要求、性能目标等

**第二批（环境配置 + 补充，3 个问题）**：
5. **UB 非全载模板**：是否需要开发支持 UB 非全载的模板？即当单行数据超过 UB 容量时，需要对行内数据进行切分处理。（可留空，默认不需要）
6. **CANN 环境目录**：默认 `/home/developer/Ascend/cann-9.0.0/`
7. **推理后端**：Claude（推荐）还是 GLM

平台必须确认，其他可选。如果用户未指定平台，**主动询问**。
第一批回答收到后立即提问第二批，不要等用户主动说。
如果用户指定了 CANN 环境目录，将其作为 `ASCEND_HOME_PATH` 传递给后续所有 Agent 和 skill 调用。
收集后创建 `output/<op_name>/`。

**`kernel_mode` 路由规则**（收集完成后确定）：

| 平台 | DAG 选择 | `kernel_mode` | 说明 |
|------|---------|--------------|------|
| ascend950 | 不使用 DAG | `"regbase"` | 纯 regbase，手写 tiling，无 DAG 依赖 |
| ascend950 | 使用 DAG | `"dag"` | DAG 框架，ElewiseBaseTiling + OpDag |
| ascend910b | — | `"membase"` | membase 范式（不显示 DAG 问题） |

`kernel_mode` 写入 spec.json，后续所有 Agent 据此路由加载不同的知识文件和模板。

**环境预检**（信息收集完成后立即执行）：
```bash
python scripts/fusion_ops/env_check.py --cann-path {ASCEND_HOME_PATH} --repo {workspace_root}/{repo}
```
有 FAIL → 停止流程，提示用户修复环境。全部 PASS → 进入 Step 1.2。

### Step 1.2：歧义检测 — requirements_analyst (Sonnet)

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 1.2 模板，调度 `requirements_analyst`（Mode A）。
- 产出：`output/<op_name>/questions.json`

### Step 1.3：用户确认 — MasterAgent

MasterAgent 读取 `questions.json`（~50 行），处理三种情况：

1. **0 个问题**：跳过提问，直接进入 Step 1.4
2. **有问题**：展示 `analysis_summary` 摘要，用 AskUserQuestion 展示 `critical` + `high` 问题
   - `low` 严重性问题直接使用默认值
3. **用户回复"使用默认"**：用 `default_if_skipped` 填充
   - `critical` 问题无默认值时**必须追问**（上限 2 次）

**展示格式**：
```
**初步分析**：{analysis_summary.description}
- 匹配：{catalog_match}（{catalog_matches 列表}）
- 模式：{detected_pattern}，复杂度 Level {detected_complexity}

需要确认 {N} 个问题：
→ AskUserQuestion（critical + high 问题，按严重性排序）
```

### Step 1.4：规格生成 — requirements_analyst (Sonnet)

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 1.4 模板，调度 `requirements_analyst`（Mode B）。
- 产出：`output/<op_name>/spec.json`
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name}`
  - 通过 → 读取 spec.json（~70行），展示给用户确认
  - 失败 → 根据输出的 SUGGESTED ACTION 修复后重新检查

### Step 2.1：算子设计 — designer (Opus)

**参考算子选择**（MasterAgent 在调度前确定）：
- 从 spec.json 的 `reference_operators` 中选取 2 个参考算子
- **membase（ascend910b）时**：优先选择 `op_kernel/` 根目录下有 `.h` 文件的算子（有 membase 实现）。如果参考算子只有 `arch35/` 下的 regbase 实现，对 membase 设计参考价值有限（buffer 管理模式完全不同），应降低优先级或补充其他有 membase 实现的同类算子
- 快速检查方法：`ls {repo}/{category}/{ref_op}/op_kernel/*.h 2>/dev/null`，有结果说明有 membase 实现

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 2.1 模板，调度 `designer`。
- 产出：`output/<op_name>/design.md`
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}`
  - 通过 → 进入设计审查
  - 失败 → 重新调度 designer 修复后重新检查

**设计审查（摘要模式）**（门禁通过后执行）：
1. 读取 design.md **前 80 行** + 用 Grep 搜索文件清单章节（~30 行）
2. 向用户展示摘要，告知完整文档路径
3. 用户确认后进入下一步；有修改意见则重新调度 designer

### Step 2.1.5：设计交叉审查 — cross_reviewer (Sonnet)

gate_check post_design 通过后，在 plan_writer 前执行设计交叉审查。
读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § cross_reviewer(design_review) 模板，调度 `cross_reviewer`。
- 产出：`output/<op_name>/cross_review_design.json`
- **检查点**：MasterAgent 读取 cross_review_design.json，按 verdict 分流：
  - **PASS** → 进入 Step 2.2
  - **ISSUES_FOUND（含 error 或 warning）** → 调度 designer 修复 → 重新 gate_check + cross_reviewer（最多 3 轮）

### Step 2.2：骨架生成 — MasterAgent（脚本）

```bash
python scripts/fusion_ops/generate/skeleton.py \
    output/{op_name}/spec.json \
    --output-dir {workspace_root}/{repo}/{category}/{op_name}
```

自动生成：CMakeLists.txt、_def.cpp、_infershape.cpp、binary.json、simplified_key.ini、CI YAML。
已有文件不覆盖。向用户展示结果。

### Step 2.3：测试先行 — MasterAgent（脚本）

```bash
python scripts/fusion_ops/generate/golden.py --spec output/{op_name}/spec.json --output output/{op_name}/golden_{op_name}.py
python scripts/fusion_ops/generate/smoke_cases.py --spec output/{op_name}/spec.json --output output/{op_name}/smoke_testcases.csv
python scripts/fusion_ops/generate/unit_tests.py --spec output/{op_name}/spec.json --output-dir {workspace_root}/{repo}/{category}/{op_name}/
```

产出：golden 自测脚本、TTK 冒烟 CSV、InferShape UT、Tiling UT。

### Step 2.5：实施计划编写 — plan_writer (Opus)

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 2.5 模板，调度 `plan_writer`。
- 产出：`output/<op_name>/implementation_plan.md` + `output/<op_name>/plan_progress.json`
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_plan --op {op_name}`
  - 通过 → 展示计划摘要给用户确认，进入 Step 3.1a
  - 失败 → 根据输出的 SUGGESTED ACTION 修复后重新检查

**计划审查（摘要模式）**（门禁通过后执行）：
1. 读取 implementation_plan.md 的 Phase 1 部分（约前 50 行）+ Task 数量统计
2. 向用户展示摘要：
   ```
   **实施计划已生成**：
   - Phase 1: {N} 个 Task（{task 名称列表}）
   - Phase 2: {M} 个 Task（{task 名称列表}）
   - 完整计划: output/{op_name}/implementation_plan.md

   确认后开始逐步实现。
   ```
3. 用户确认后进入 Step 3.1a

### Step 3.1a：Phase 1 实现（Host + Skeleton）— per-Task 调度循环

MasterAgent 读取 `output/<op_name>/implementation_plan.md`，提取 Phase 1 的所有 Task。
**对每个 Task 执行以下循环**（借鉴 superpowers:subagent-driven-development 模式）：

```
for each Task in Phase 1:
    1. 读取 teams/ascendc-fusion-ops-team/references/dispatch-templates.md § Step 3a-task 模板
       填入当前 Task 的完整文本 + phase=1 上下文，调度 implementer
       （每个 Task 一次独立调度，sub-agent 只写该 Task 的代码后返回）
    2. sub-agent 返回后，MasterAgent 自己执行编译验证：
       bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16
    3. 编译失败 → 先判定失败类型：
       ★ **结构性缺失判定**：如果编译错误是"未定义的函数/类/变量"，
         且该符号属于后续 Task 的实现范围 → 这不是代码 bug，而是任务拆分问题。
         处理方式：**合并当前 Task 与下一个 Task**：
         - 将下一个 Task 也标记为 in_progress
         - 读取 teams/ascendc-fusion-ops-team/references/dispatch-templates.md 对应模板，将两个 Task 的文本合并后
           dispatch implementer（一次调度完成合并后的工作）
         - MasterAgent 再编译
         - 成功 → 两个 Task 都标记 completed
       ★ **代码 bug**（非结构性缺失）→ 两级修复（MasterAgent 禁止自己改代码）：
         a. 第 1 次：读取 teams/ascendc-fusion-ops-team/references/dispatch-templates.md § Step 3-fix 模板，
            dispatch implementer（传入 error log + 当前 Task 文本）修复
            → MasterAgent 再编译
         b. 第 2 次（仍失败）：dispatch compile_debugger（传入 error log + pitfalls + fix_state.md）
            → MasterAgent 再编译
         c. 第 10 次仍失败 → 标记 Task failed，STOP
       ★ **快速升级规则**（覆盖上述 10 轮机制）：
         - **API 不存在**：stderr 含 "undefined reference" 且 Grep api_whitelist.md 确认该 API 在当前平台不存在
           → 跳过剩余重试，写入 op_issues.json (severity=blocking, type=api_not_exist)
           → 回退 designer 修改设计中的 API 选择
         - **重复修复检测**：compile_debugger 读取 fix_state.md 后发现即将做的修改与上一轮 diff 摘要实质相同
           → 不执行修复，写入 op_issues.json (severity=blocking, type=repeated_fix)
           → MasterAgent 决策：合并 Task / 回退设计 / 标记跳过
    4. 编译成功（exit 0）→ 进入下一步
    5. **Observation Masking**：MasterAgent 只在上下文中保留编译结果摘要：轮次号 + 结果（pass/fail）+ stderr 关键行（前 5 行）
    6. **op_issues.json blocking 检查**：读取 op_issues.json，如有新的 severity=blocking 条目 → 暂停，按 suggested_action 处理
    7. **进度重播**：输出 "**进度 [{N}/{Total}]** Task "{task_name}" 完成。下一步：Task {N+1} "{description}""
    8. 进入下一个 Task
```

**fix_state.md 管理**：每次进入编译修复循环前，MasterAgent 创建/更新 `output/{op_name}/fix_state.md`（含当前目标、修复历史表、剩余任务、累计修改文件）。compile_debugger 的 Task prompt 中包含 fix_state.md 路径。修复完成后 compile_debugger 也必须更新此文件。

Phase 1 全部 Task 完成后：
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_compile --op {op_name} --repo-path {workspace_root}/{repo} --soc {target_soc}`
  - 通过 → 进入 Step 3.1a-review
  - 失败 → 调度 `compile_debugger` 修复后重新检查（上限 10 次）

**设计要点**：
- 编译验证由 MasterAgent 执行（不是 sub-agent），编译器的 exit code 不可被 sub-agent 伪造
- **MasterAgent 禁止直接修改代码**，编译修复必须通过 dispatch sub-agent 完成

### Step 3.1a-review：Phase 1 骨架审查 — spec_reviewer lite (Sonnet)

Phase 1 编译通过后，在 Phase 2 开始前做轻量审查，确保骨架与 design.md 一致。
读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 3a-review 模板，调度 `spec_reviewer`（review_mode=phase1_lite）。
只执行 3 项检查：TilingKey 一致性、API 合规性、架构一致性（buffer/内存布局）。
- 产出：`output/<op_name>/spec_review_phase1.json`
- **检查点**：
  - **PASS** → 进入 Phase 2
  - **DEVIATION** → 调度 implementer（phase=1）修复骨架 → 重新编译 → 重新审查
  - 修复上限 2 次（骨架问题不应反复出现），超过则 STOP

### Step 3.1b：Phase 2 实现（Kernel Implementation）— per-Task 调度循环

**前置检查**：MasterAgent 确认 Phase 1 所有 Task 已完成且最后一次编译通过。
如果 Phase 1 有未完成的 Task，不调度 Phase 2，改为处理遗留问题。

MasterAgent 读取 implementation_plan.md，提取 Phase 2 的所有 Task。
**对每个 Task 执行以下循环**（与 Phase 1 相同模式）：

```
for each Task in Phase 2:
    1. 读取 teams/ascendc-fusion-ops-team/references/dispatch-templates.md § Step 3b-task 模板
       填入当前 Task 的完整文本 + phase=2 上下文，调度 implementer
       （每个 Task 一次独立调度，sub-agent 只写该 Task 的代码后返回）
    2. sub-agent 返回后，MasterAgent 自己执行编译验证：
       bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16
    3. 编译失败 → 与 Phase 1 相同逻辑（结构性缺失合并 / 代码 bug 两级修复 / 快速升级规则 / 重复修复检测）
    4. 编译成功 → Observation Masking + blocking 检查 + 进度重播（与 Phase 1 步骤 4-8 相同）
    5. 进入下一个 Task
```

Phase 2 全部 Task 完成后：
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_implement --op {op_name} --repo {repo} --category {category}`
  - 通过 → 进入 Step 3.2
  - 失败 → 根据输出的 SUGGESTED ACTION 修复后重新检查（上限 10 次）

### Step 3.1c：代码交叉审查 — cross_reviewer (Sonnet)

Phase 2 代码编译通过后，在 spec_reviewer 前执行代码交叉审查。
读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § cross_reviewer(code_review) 模板，调度 `cross_reviewer`。
- 产出：`output/<op_name>/cross_review_code.json`
- **检查点**：MasterAgent 读取 cross_review_code.json，按 verdict 分流：
  - **PASS** → 进入 Step 3.2
  - **ISSUES_FOUND（含 error 或 warning）** → 调度 implementer 修复 → 重新 cross_reviewer（最多 3 轮）

### Step 3.2：Spec 合规 + 设计一致性审查 — spec_reviewer (Sonnet)

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 3.5 模板，调度 `spec_reviewer`。
执行 8 项审查：算法正确性、dtype 覆盖、TilingKey 一致性、文件清单、多做/少做、性能规格、**API 合规性**、**设计架构一致性**。
- 产出：`output/<op_name>/spec_review.json`
- **检查点**：MasterAgent 读取 spec_review.json，按 verdict 分流：
  - **PASS** → 进入 Step 4.1
  - **DEVIATION（含 critical）** → 按以下流程修复：
    1. MasterAgent 从 spec_review.json 提取 `deviations` 数组
    2. 按 severity 降序排列（critical 在前）
    3. 序列化为 JSON 字符串 `{deviations_json}`
    4. 读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 3.5-fix 模板，填入 `{deviations_json}` 后调度 `implementer`
    5. implementer 产出 `spec_fix_report.json` + 修改代码
    6. 重新调度 `spec_reviewer` 审查（聚焦上次 deviation 的 check_id）
  - **DEVIATION（仅 warning）** → 展示给用户决定是否修复
  - **API 合规 critical**（跨平台 API 混用）→ 必须修复，不可跳过
- **修复上限**：10 次仍存在 → STOP，升级为架构讨论

### Step 4.1：静态检查 — validator (Sonnet)

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 4.1 模板，调度 `validator`。
- 执行结构验证（validate_op.py）+ 跨文件一致性检查，发现问题直接修改代码
- **检查点**：读取 validation_report.md，展示给用户

### Step 4.2：编译 — MasterAgent，失败→compile_debugger (Opus)

`bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16`
编译失败 → 调度 `compile_debugger` 修复后重新编译。
- **门禁检查**（编译 exit 0 后必须执行）：`python scripts/fusion_ops/gate/check.py --gate post_compile --op {op_name} --repo-path {workspace_root}/{repo} --soc {target_soc}`
  - 通过 → 进入 UT 测试
  - 失败 → 调度 `compile_debugger`（build.sh exit 0 不代表 kernel .o 已生成）

### Step 4.3：UT 测试 — MasterAgent

编译通过后运行 InferShape UT 和 Tiling UT 二进制。
失败 → 调度 `compile_debugger` 修复 → 重新编译 + UT。

### Step 4.4：冒烟测试 — MasterAgent

- **门禁检查**（测试前必须执行）：`python scripts/fusion_ops/gate/check.py --gate pre_test --op {op_name} --soc {target_soc} --cann {cann_path} --vendor {vendor}`
  - 通过 → 执行测试
  - 失败 → 根据输出的 SUGGESTED ACTION 修复环境后重新检查

```bash
/ttk --csv output/{op_name}/smoke_testcases.csv --soc <target_soc> --mode onboard
```
- 通过 → Step 4.5
- 失败 → 进入精度调试循环（见下方 Step 4.6）
- CSV 不存在 → 跳过，直接 Step 4.5

### Step 4.5：精度测试 — tester (Sonnet)

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § Step 6 模板，调度 `tester`。
- 产出：`output/<op_name>/precision_report.json`（含 preflight/postverify/provenance 字段）
- **检查点**：读取 precision_report.json，展示通过率、各 dtype 精度、失败详情
- **失败处理**：
  - `failure_type == "compile_error"` → 调度 `compile_debugger`
  - `failure_type == "env_error"` → 根据 preflight 检查结果修复环境
  - `failure_type == "precision_mismatch"` → 进入精度调试循环（Step 4.6）

**备选测试路径**：`/optest`、`/cannsim` + `/precision-verify`、`/ttk`

### Step 4.6：精度调试循环 — MasterAgent 调度

精度测试失败（`failure_type == "precision_mismatch"`）时进入此循环。

读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § 精度调试模板。

**循环协议**（最多 10 轮）：

```
round = 0, max_rounds = 10

while round < max_rounds:
  # 1. 调度 precision_debugger（Opus，隔离上下文）
  读取 dispatch_templates.md § precision_debugger 模板，填入 round={round}
  产出 → output/{op_name}/precision_fix_summary.json + precision_debug_report.md

  # 2. MasterAgent 只读轻量摘要（~20 行 JSON）
  Read("output/{op_name}/precision_fix_summary.json")

  # 3. 检查是否需要升级
  if summary.escalate == true:
    向用户报告：escalate_reason + 所有 history → STOP
  if summary.failure_origin in [design_error, spec_error]:
    向用户报告：需要上游修改 → STOP

  # 4. MasterAgent 执行编译
  bash build.sh --pkg --soc={target_soc} --ops={op_name} -j16
  编译失败 → 调度 compile_debugger → 重新编译

  # 5. 调度 tester 回归测试（Sonnet，隔离上下文）
  读取 dispatch_templates.md § tester 回归测试模板
  产出 → output/{op_name}/precision_report.json

  # 6. MasterAgent 读 precision_report.json
  if report.success == true:
    向用户报告：精度修复成功 → 进入 Step 5
  if report.failure_type == "env_error":
    根据 preflight 结果修复环境 → 不计入 round，重试测试

  round++

# 10 轮未解决
向用户报告：10 轮修复未解决，展示 summary.history，建议架构讨论
```

**关键约束**：
- MasterAgent 不读 precision_debug_report.md（完整报告），只读 precision_fix_summary.json（摘要）
- 每轮 precision_debugger 是独立上下文，通过 summary.history 了解历史
- env_error 不计入修复轮次（不是精度问题，是环境问题）

### Step 5：最终汇总 — MasterAgent

向用户汇报：生成文件列表、validate_op.py 结果、精度测试结果、编译命令、下一步建议。

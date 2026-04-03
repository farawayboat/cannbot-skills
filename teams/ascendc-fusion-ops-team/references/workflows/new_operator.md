# 交互式流程（新建算子）

### Step 1：需求分析 — MasterAgent 直接执行

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md")，按其规则执行。

#### 快速通道：完整需求直接生成 spec

如果用户的需求描述已包含以下 6 项关键信息，**跳过信息收集**，直接生成 spec.json 后进入 Step 2.1：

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

#### Step 1.1：需求收集 — MasterAgent

> 仅在用户需求信息不完整时执行此步骤。完整需求走快速通道。

向用户分两批收集信息（AskUserQuestion 每次最多 4 个）：

**第一批（核心参数，5 个问题）**：
1. **目标运行平台**（必须确认），AskUserQuestion 必须提供以下选项（不可遗漏）：
   - **ascend950（推荐）**：regbase 范式，arch35 指令集，MicroAPI 编程模型
   - **ascend910b**：membase 范式，membase API 风格
   - **两者都支持**：同时生成 ascend950 和 ascend910b 代码
2. **DAG 框架选择**（仅 ascend950 时显示此问题，ascend910b 跳过）：
   - **不使用 DAG（推荐）**：纯 regbase 手写 kernel + 手写 tiling，灵活度高，适合大多数算子
   - **使用 DAG 框架**：使用 ElewiseBaseTiling + OpDag 声明式框架，适合简单 elementwise（1-3 个 Vec 操作）
3. **开发模式选择**（确认平台和 kernel_mode 后追问）：
   - **完整算子模式（默认）**：生成 op_host + op_kernel + op_api 多文件结构，输出算子包
   - **Kernel 直调模式**：生成单 .asc 文件，<<<>>> 直接编译运行，无需 aclnn 接口
   - 选择 "Kernel 直调" → 设置 `invoke_mode = "direct"`，MasterAgent 转到 Read `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`，**后续 Step 不再执行本文件**
4. **输入输出 dtype**：bf16, fp16, fp32 等（可留空由 Agent 推荐）
5. **其他约束**：融合操作、精度要求、性能目标等

**第二批（环境配置 + 补充，3 个问题）**：
6. **UB 非全载模板**：是否需要开发支持 UB 非全载的模板？即当单行数据超过 UB 容量时，需要对行内数据进行切分处理。（可留空，默认不需要）
7. **CANN 环境目录**：默认 `/home/developer/Ascend/cann-9.0.0/`
8. **推理后端**：Claude（推荐）还是 GLM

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

#### 标准流程

如果用户需求信息不完整：
1. 向用户分批收集关键信息（平台、接口、公式、量化参数、属性、UB 全载/非全载）
2. 主 agent 直接生成 spec.json → output/{op_name}/spec.json
3. 门禁检查：python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name}
   - 通过 → 展示 spec 概要给用户确认
   - 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

### Step 2.1：算子设计 — MasterAgent 直接执行

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md")，按其规则执行。

#### 2.1a 资料搜集

**主 agent 直接 Read（卡片已是精炼摘要）：**
- N 张算法卡片: docs/knowledge/operator_cards/algorithms/{name}.md（reference_algorithm_cards 有多少读多少）
- 1 张模板卡片: docs/knowledge/operator_cards/templates/{reference_template_card}.md
- 无算法卡片时：主 agent 去 ops-* 读源码按 TEMPLATE.md 生成卡片

**并行 dispatch M+5 个子 agent（一条消息全部 dispatch）：**

**子 agent 1..M — 参考算子源码阅读**（每个 reference_operators 一个）：
**调度**：ascendc-fusion-ops-gatherer (sonnet)
**传入**：
- ref_op: {ref_op}
- source_path: {workspace_root}/{repo}/{category}/{ref_op}/
**Task prompt**：
```
阅读参考算子 {ref_op} 的源码，提取关键设计摘要。
源码路径: {workspace_root}/{repo}/{category}/{ref_op}/
要求返回（总计不超过 300 行）:
1. 文件结构（列出所有文件及其职责）
2. TilingData 关键字段
3. Tiling 策略（UB 预算、核间分配、full-load/loop 判断）
4. Kernel 计算流程（关键 API 调用序列）
5. 特殊处理（数值稳定性、对齐、padding）
6. **实际调用的 AscendC API 清单**（新增，重要）：
   - 每个 API 的函数名 + 调用签名（模板参数、关键实参）
   - 调用场景（用于什么计算步骤）
   - 所在文件和行号
   重点提取：dtype cast、reduce、数学运算、数据搬运的具体 API 用法
只读代码，不做修改。
```

**子 agent P1 — 平台硬件与 API 约束**：
**调度**：ascendc-fusion-ops-gatherer (sonnet)
**传入**：
- platform: {platform}
- platform_dir: {PLATFORM_DIR}
- op_name: {op_name}
**Task prompt**：
```
阅读 {platform} 平台的硬件规格和 API 约束文档，提取与 {op_name} 算子设计相关的要点。
文档路径: docs/knowledge/{platform_dir}/hardware_spec.md, api_whitelist.md, api_reference_host.md, api_reference_sync.md
要求返回: 硬件关键参数、可用 API 列表、API 限制
```

**子 agent P2 — Pitfalls 经验文档**：
**调度**：ascendc-fusion-ops-gatherer (sonnet)
**传入**：
- platform_dir: {PLATFORM_DIR}
- op_name: {op_name}
- op_description: {op_description}
**Task prompt**：
```
阅读 Pitfalls 经验文档，筛选与 {op_name}（{op_description}）相关的条目。
文档路径: docs/knowledge/{platform_dir}/pitfalls_api.md, pitfalls_dtype.md, pitfalls_structure.md, pitfalls_tiling.md, pitfalls_runtime.md
要求返回: 仅列出相关条目（编号+标题+要点），按相关度排序。
```

**子 agent P3 — 算子结构规范**：
**调度**：ascendc-fusion-ops-gatherer (sonnet)
**传入**：
- platform_dir: {PLATFORM_DIR}
- kernel_mode: {kernel_mode}
**Task prompt**：
```
阅读算子结构规范文档，提取 {kernel_mode} 模式下的文件组织和编码规范要点。
文档路径: docs/knowledge/{platform_dir}/op_structure_guide_{kernel_mode}.md, coding_conventions.md, repo_cmake_conventions.md
要求返回: 标准目录结构、关键编码规范、CMakeLists.txt 要点
```

**子 agent P4 — Tiling 策略**：
**调度**：ascendc-fusion-ops-gatherer (sonnet)
**传入**：
- platform_dir: {PLATFORM_DIR}
- op_pattern: {op_pattern}
- op_description: {op_description}
- matched_pattern: {matched_pattern}
**Task prompt**：
```
阅读 Tiling 策略文档，提取与 {op_pattern}（{op_description}）相关的设计要点。
文档路径: docs/knowledge/{platform_dir}/tiling_strategies.md, tiling_pattern_{matched_pattern}.md, tiling_checklist.md
要求返回: 推荐 tiling 策略、UB 内存预算方法、核间分配策略、相关检查项
```

**子 agent K1 — 知识检索（设计前风险排查）**：
**调度**：ascendc-fusion-ops-knowledge (sonnet)
**传入**：
- query: "根据以下 spec，查找相关的 pitfalls、tiling 约束、编程模式限制：{op_name}，{op_description}，dtype={dtypes}，kernel_mode={kernel_mode}"
- platform_dir: {PLATFORM_DIR}
- context: output/{op_name}/spec.json
**完成判定**：检查返回 JSON 的 answers 和 not_found 列表，将 answers 摘要传入后续设计步骤

#### 2.1b 设计

全部子 agent 返回后：

**Step A：主 agent 写 design 草稿**
汇总卡片内容 + 全部子 agent 摘要 → 写 design.md 草稿（计算流程确定，API 待确认）

**Step B：并行执行**
- **API 查询 agent**（后台 dispatch）：根据 design 草稿的计算流程，从 API 白名单中查找确认可用的硬件指令
  **调度**：ascendc-fusion-ops-gatherer (sonnet)
  **Task prompt**：
  ```
  根据以下计算需求，从 API 白名单中查找可用的硬件指令。
  
  计算需求（从 design 草稿提取）：
  {列出 design 草稿中的每个计算步骤，如：bf16→fp32 cast、向量乘法、行内 reduce sum、rsqrt、fp32→fp8_e4m3 量化}
  
  查找范围：
  - {PLATFORM_DIR}/api_whitelist.md
  - {PLATFORM_DIR}/api_reference_sync.md
  - {PLATFORM_DIR}/api_reference_host.md
  
  返回每个需求对应的：
  - API 名称 + 完整函数签名（模板参数、关键实参）
  - 支持的 dtype
  - 注意事项（如有）
  - 如果没找到对应 API，明确标注"无硬件指令，需软件实现"
  ```
- **知识检索 agent（设计后 API 确认）**（与 API 查询 agent 并行 dispatch）：
  **调度**：ascendc-fusion-ops-knowledge (sonnet)
  **传入**：
  - query: "确认以下 API 在 {platform} {kernel_mode} 上可用（从 design 草稿提取的计算步骤）：{列出 design 中使用的 API}"
  - platform_dir: {PLATFORM_DIR}
  - context: output/{op_name}/design.md
  **完成判定**：检查 answers 中每个 API 的 confidence。not_found 的 API 需要在 design 中标注"软件实现"
- **主 agent 写 implementation_plan.md**（并行，不需要等 API 查询结果）

**Step C：API 查询返回后**
主 agent 把确认的 API 写入 design.md 定稿的计算流程中，格式如：
```
3. ReduceSum → 使用 WholeReduceSum（api_whitelist §X.X，签名：...）
7. rsqrt → 使用 Rsqrt 指令（api_reference_sync.md，签名：...）
```

产出：output/{op_name}/design.md（定稿）
产出：output/{op_name}/design.md
门禁检查：python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}
展示设计摘要给用户确认。

### Step 2.1.5：设计交叉审查 — cross_reviewer (Sonnet)

gate_check post_design 通过后，在实施计划编写前执行设计交叉审查。

**调度**：ascendc-fusion-ops-cross-reviewer
**传入**：
- review_mode: design_review
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- op_issues: output/{op_name}/op_issues.json
- PLATFORM_DIR: {PLATFORM_DIR}
- knowledge_match: `python scripts/fusion_ops/knowledge_match.py --spec output/{op_name}/spec.json --design output/{op_name}/design.md --platform-dir ${PLATFORM_DIR} --agent cross_reviewer --top 5`
**完成判定**：检查 output/{op_name}/cross_review_design.json 的 verdict 字段

- 产出：`output/<op_name>/cross_review_design.json`
- **检查点**：MasterAgent 读取 cross_review_design.json，按 verdict 分流：
  - **PASS** → 进入 Step 2.2
  - **ISSUES_FOUND（含 error 或 warning）** → 主 agent 修复设计 → 重新 gate_check + cross_reviewer（最多 3 轮）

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

### Step 2.5：实施计划 — MasterAgent 直接执行

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md")，按其规则执行。
直接写 implementation_plan.md → output/{op_name}/implementation_plan.md
门禁检查：python scripts/fusion_ops/gate/check.py --gate post_plan --op {op_name}
展示计划摘要给用户确认。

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

**前置：知识匹配**（MasterAgent 执行）：
```bash
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent implementer --top 5 --format read_instructions
```
将输出追加到下方 Task prompt 的 `{knowledge_match_output}` 占位符处。

MasterAgent 读取 `output/<op_name>/implementation_plan.md`，提取 Phase 1 的所有 Task。
**对每个 Task 执行以下循环**（借鉴 superpowers:subagent-driven-development 模式）：

```
for each Task in Phase 1:
    1. 调度 implementer（每个 Task 一次独立调度，sub-agent 只写该 Task 的代码后返回）

       **调度**：ascendc-fusion-ops-implementer
       **传入**：
       - phase: 1
       - task_text: {task_text}（从 implementation_plan.md 提取当前 Task 完整文本）
       - spec: output/{op_name}/spec.json
       - design: output/{op_name}/design.md（只看 Phase 1 章节）
       - op_issues: output/{op_name}/op_issues.json
       - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
       - ref_op_1: {workspace_root}/{repo}/{category}/{ref_op_1}/
       - perf_ref_path: {perf_ref_path}
       - algorithm_cards_section: {algorithm_cards_section}
       - target_soc: {target_soc}
       - category: {category}
       - PLATFORM_DIR: {PLATFORM_DIR}
       - knowledge_match_output: {knowledge_match_output}
       **知识资源（sub-agent 自行 Read）**：
       - ${PLATFORM_DIR}/coding_conventions.md
       - ${PLATFORM_DIR}/api_reference_host.md
       - ${PLATFORM_DIR}/regbase/api_reference.md（ascend950）或 ${PLATFORM_DIR}/api_reference.md（ascend910b）
       - ${PLATFORM_DIR}/regbase/pitfalls_structure.md + pitfalls_tiling.md
       - agents/ascendc-fusion-ops/implementer/950-regbase.md（regbase）或 950-dag.md（dag）
       **完成判定**：sub-agent 报告写入/修改的文件列表

    2. sub-agent 返回后，MasterAgent 自己执行编译验证：
       bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16
    3. 编译失败 → 先判定失败类型：
       ★ **结构性缺失判定**：如果编译错误是"未定义的函数/类/变量"，
         且该符号属于后续 Task 的实现范围 → 这不是代码 bug，而是任务拆分问题。
         处理方式：**合并当前 Task 与下一个 Task**：
         - 将下一个 Task 也标记为 in_progress
         - 将两个 Task 的文本合并后 dispatch ascendc-fusion-ops-implementer（一次调度完成合并后的工作）
         - MasterAgent 再编译
         - 成功 → 两个 Task 都标记 completed
       ★ **代码 bug**（非结构性缺失）→ 两级修复（MasterAgent 禁止自己改代码）：
         a. 第 1 次：dispatch ascendc-fusion-ops-implementer（compile_fix 模式）修复

            **调度**：ascendc-fusion-ops-implementer
            **传入**：
            - task_type: compile_fix
            - phase: 1
            - task_text: {task_text}
            - error_log: {error_log}
            - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
            - design: output/{op_name}/design.md
            - op_issues: output/{op_name}/op_issues.json
            - PLATFORM_DIR: {PLATFORM_DIR}
            **知识资源（sub-agent 自行 Read）**：
            - ${PLATFORM_DIR}/coding_conventions.md
            - ${PLATFORM_DIR}/regbase/pitfalls_structure.md + pitfalls_tiling.md
            - ${PLATFORM_DIR}/regbase/api_reference.md（ascend950）或 ${PLATFORM_DIR}/api_reference.md（ascend910b）
            - agents/ascendc-fusion-ops/implementer/950-regbase.md（regbase）或 950-dag.md（dag）

            → MasterAgent 再编译
         b. 第 2 次（仍失败）：dispatch ascendc-fusion-ops-compile-debugger

            **调度**：ascendc-fusion-ops-compile-debugger
            **传入**：
            - phase: 1（只修 host/骨架代码，禁止写 kernel 计算逻辑）
            - error_log: {error_log}
            - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
            - design: output/{op_name}/design.md
            - op_issues: output/{op_name}/op_issues.json
            - fix_state: output/{op_name}/fix_state.md
            - PLATFORM_DIR: {PLATFORM_DIR}
            **知识资源（sub-agent 自行 Read）**：
            - ${PLATFORM_DIR}/regbase/pitfalls_structure.md + pitfalls_tiling.md

            → MasterAgent 再编译
         c. 第 10 次仍失败 → 标记 Task failed，STOP
       ★ **快速升级规则**（覆盖上述 10 轮机制）：
         - **API 不存在**：stderr 含 "undefined reference" 且 Grep api_whitelist.md 确认该 API 在当前平台不存在
           → 跳过剩余重试，写入 op_issues.json (severity=blocking, type=api_not_exist)
           → 主 agent 回退修改设计中的 API 选择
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
  - 失败 → 调度 `ascendc-fusion-ops-compile-debugger` 修复后重新检查（上限 10 次）

**设计要点**：
- 编译验证由 MasterAgent 执行（不是 sub-agent），编译器的 exit code 不可被 sub-agent 伪造
- **MasterAgent 禁止直接修改代码**，编译修复必须通过 dispatch sub-agent 完成

### Step 3.1a-review：Phase 1 骨架审查 — spec_reviewer lite (Sonnet)

Phase 1 编译通过后，在 Phase 2 开始前做轻量审查，确保骨架与 design.md 一致。
只执行 3 项检查：TilingKey 一致性、API 合规性、架构一致性（buffer/内存布局）。

**调度**：ascendc-fusion-ops-spec-reviewer (sonnet)
**传入**：
- review_mode: phase1_lite
- design: output/{op_name}/design.md
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- PLATFORM_DIR: {PLATFORM_DIR}
**知识资源（sub-agent 自行 Read）**：
- ${PLATFORM_DIR}/regbase/api_whitelist.md（ascend950）或 ${PLATFORM_DIR}/api_whitelist.md（ascend910b）
**完成判定**：检查 output/{op_name}/spec_review_phase1.json 的 verdict 字段

- 产出：`output/<op_name>/spec_review_phase1.json`
- **检查点**：
  - **PASS** → 进入 Phase 2
  - **DEVIATION** → 调度 ascendc-fusion-ops-implementer（phase=1）修复骨架 → 重新编译 → 重新审查
  - 修复上限 2 次（骨架问题不应反复出现），超过则 STOP

### Step 3.1b：Phase 2 实现（Kernel Implementation）— per-Task 调度循环

**前置检查**：MasterAgent 确认 Phase 1 所有 Task 已完成且最后一次编译通过。
如果 Phase 1 有未完成的 Task，不调度 Phase 2，改为处理遗留问题。

**前置：知识匹配**（MasterAgent 执行）：
```bash
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent implementer --top 5 --format read_instructions
```

MasterAgent 读取 implementation_plan.md，提取 Phase 2 的所有 Task。
**对每个 Task 执行以下循环**（与 Phase 1 相同模式）：

```
for each Task in Phase 2:
    1. 调度 implementer（每个 Task 一次独立调度，sub-agent 只写该 Task 的代码后返回）

       **调度**：ascendc-fusion-ops-implementer
       **传入**：
       - phase: 2
       - task_text: {task_text}（从 implementation_plan.md 提取当前 Task 完整文本）
       - spec: output/{op_name}/spec.json
       - design: output/{op_name}/design.md（只看 Phase 2 章节）
       - op_issues: output/{op_name}/op_issues.json
       - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
       - ref_op_1: {workspace_root}/{repo}/{category}/{ref_op_1}/
       - perf_ref_path: {perf_ref_path}
       - algorithm_cards_section: {algorithm_cards_section}
       - target_soc: {target_soc}
       - category: {category}
       - PLATFORM_DIR: {PLATFORM_DIR}
       - knowledge_match_output: {knowledge_match_output}
       **知识资源（sub-agent 自行 Read）**：
       - ${PLATFORM_DIR}/coding_conventions.md
       - ${PLATFORM_DIR}/regbase/api_reference.md（ascend950）或 ${PLATFORM_DIR}/api_reference.md（ascend910b）
       - ${PLATFORM_DIR}/regbase/pitfalls_api.md + pitfalls_dtype.md + pitfalls_runtime.md
       - agents/ascendc-fusion-ops/implementer/950-regbase.md（regbase）或 950-dag.md（dag）
       **额外约束**：禁止修改 tiling 文件和 _struct.h
       **完成判定**：sub-agent 报告写入/修改的文件列表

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

### Step 3.1c + 3.2：代码审查 — 并行 dispatch

代码编译通过后，并行 dispatch 三个审查子 agent（一条消息）：

**调度 1**：ascendc-fusion-ops-cross-reviewer
**传入**：
- review_mode: code_review
- design: output/{op_name}/design.md
- spec: output/{op_name}/spec.json
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- op_issues: output/{op_name}/op_issues.json
- PLATFORM_DIR: {PLATFORM_DIR}
- knowledge_match: `python scripts/fusion_ops/knowledge_match.py --spec output/{op_name}/spec.json --design output/{op_name}/design.md --platform-dir ${PLATFORM_DIR} --agent cross_reviewer --top 5`
**完成判定**：检查 output/{op_name}/cross_review_code.json

**调度 2**：ascendc-fusion-ops-spec-reviewer (sonnet)
**传入**：
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- op_issues: output/{op_name}/op_issues.json
- PLATFORM_DIR: {PLATFORM_DIR}
**知识资源（sub-agent 自行 Read）**：
- ${PLATFORM_DIR}/op_structure_guide_{kernel_mode}.md
- ${PLATFORM_DIR}/pitfalls_*.md
- ${PLATFORM_DIR}/regbase/api_whitelist.md（ascend950）或 ${PLATFORM_DIR}/api_whitelist.md（ascend910b）
**完成判定**：检查 output/{op_name}/spec_review.json

**调度 3**：ascendc-fusion-ops-validator (sonnet)
**传入**：
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- target_soc: {target_soc}
- PLATFORM_DIR: {PLATFORM_DIR}
**知识资源（sub-agent 自行 Read）**：
- ${PLATFORM_DIR}/pitfalls_*.md
**完成判定**：检查 output/{op_name}/validation_report.md

全部返回后，主 agent 汇总：
  优先级：spec_reviewer critical > cross_reviewer error > validator warning
  有问题 → dispatch ascendc-fusion-ops-implementer 修复 → 重新并行审查（最多 3 轮）

**Spec 审查偏差修复**（如 spec_review.json verdict == "DEVIATION"）：

**调度**：ascendc-fusion-ops-implementer
**传入**：
- task_type: spec_review_fix
- deviations_json: {deviations_json}（从 spec_review.json 的 deviations 数组提取）
- design: output/{op_name}/design.md
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- op_issues: output/{op_name}/op_issues.json
- PLATFORM_DIR: {PLATFORM_DIR}
- knowledge_match_output: {knowledge_match_output}
**知识资源（sub-agent 自行 Read）**：
- ${PLATFORM_DIR}/regbase/api_whitelist.md（ascend950）或 ${PLATFORM_DIR}/api_whitelist.md（ascend910b）
- ${PLATFORM_DIR}/pitfalls_*.md（按 deviation 涉及的主题选读）
- ${PLATFORM_DIR}/regbase/api_reference.md（ascend950）或 ${PLATFORM_DIR}/api_reference.md（ascend910b）
**完成判定**：检查 output/{op_name}/spec_fix_report.json

### Step 4.1：静态检查 — validator (Sonnet)

**调度**：ascendc-fusion-ops-validator (sonnet)
**传入**：
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- target_soc: {target_soc}
- PLATFORM_DIR: {PLATFORM_DIR}
**知识资源（sub-agent 自行 Read）**：
- ${PLATFORM_DIR}/pitfalls_*.md
**完成判定**：检查 output/{op_name}/validation_report.md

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

**调度**：ascendc-fusion-ops-tester (sonnet)
**传入**：
- spec: output/{op_name}/spec.json
- op_name: {op_name}
- target_soc: {target_soc}
- ttk_mode: {ttk_mode}
- PLATFORM_DIR: {PLATFORM_DIR}
**知识资源（sub-agent 自行 Read）**：
- skills/ascendc-ttk/references/ttk_guide.md
- ${PLATFORM_DIR}/hardware_spec.md
- ${PLATFORM_DIR}/pitfalls_*.md
- docs/knowledge/common/operator_classification.md
**参考 TTK 预置用例**：{workspace_root}/opstest/tbetoolkits/examples/case_store/op/
**完成判定**：检查 output/{op_name}/precision_report.json 的 success 字段

- 产出：`output/<op_name>/precision_report.json`（含 preflight/postverify/provenance 字段）
- **检查点**：读取 precision_report.json，展示通过率、各 dtype 精度、失败详情
- **失败处理**：
  - `failure_type == "compile_error"` → 调度 `ascendc-fusion-ops-compile-debugger`
  - `failure_type == "env_error"` → 根据 preflight 检查结果修复环境
  - `failure_type == "precision_mismatch"` → 进入精度调试循环（Step 4.6）

**备选测试路径**：`/optest`、`/cannsim` + `/precision-verify`、`/ttk`

### Step 4.6：精度调试循环 — MasterAgent 调度

精度测试失败（`failure_type == "precision_mismatch"`）时进入此循环。

**循环协议**（最多 10 轮）：

```
round = 0, max_rounds = 10

while round < max_rounds:
  # 1. 调度 precision_debugger（Opus，隔离上下文）

  **调度**：ascendc-fusion-ops-precision-debugger
  **传入**：
  - round: {round}
  - precision_report: output/{op_name}/precision_report.json
  - precision_fix_summary: output/{op_name}/precision_fix_summary.json（round > 0 时）
  - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
  - design: output/{op_name}/design.md
  - spec: output/{op_name}/spec.json
  - op_issues: output/{op_name}/op_issues.json
  - PLATFORM_DIR: {PLATFORM_DIR}
  **完成判定**：检查 output/{op_name}/precision_fix_summary.json 的 escalate 和 failure_origin 字段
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
  编译失败 → 调度 ascendc-fusion-ops-compile-debugger → 重新编译

  # 5. 调度 tester 回归测试（Sonnet，隔离上下文）

  **调度**：ascendc-fusion-ops-tester (sonnet)
  **传入**：
  - task_type: precision_regression
  - spec: output/{op_name}/spec.json
  - existing_csv: output/{op_name}/generated_testcases.csv
  - op_name: {op_name}
  - target_soc: {target_soc}
  - cann_path: {cann_path}
  - vendor: {vendor}
  - repo_path: {workspace_root}/{repo}
  - test_method_preference: {test_method_preference}
  - PLATFORM_DIR: {PLATFORM_DIR}
  **知识资源（sub-agent 自行 Read）**：
  - skills/ascendc-ttk/references/ttk_guide.md
  - ${PLATFORM_DIR}/hardware_spec.md
  - ${PLATFORM_DIR}/pitfalls_*.md
  **完成判定**：检查 output/{op_name}/precision_report.json（必须含 preflight/postverify/provenance 字段）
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

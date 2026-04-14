## 执行检查清单

**每完成一步必须输出完成标记，不得跳过任何 ⛔ 步骤：**

- `[ ] D1` — spec.json 生成 + post_spec gate PASSED
- `[ ] D2` — design.md 生成 + post_design gate PASSED
- `[ ] D2-QC` — 质量自检（逐项输出 ✓/✗）
- `[ ] D2.5` — ⛔ cross review PASSED（不可跳过）
- `[ ] D2-CONFIRM` — ⛔ 展示摘要 + 用户确认（不可跳过）
- `[ ] D3` — implementation_plan.md 生成
- `[ ] D4` — 骨架代码生成
- `[ ] D5` — implementer 填充代码 + 编译通过
- `[ ] D6` — 测试脚本生成
- `[ ] D7` — 精度测试通过
- `[ ] D8` — 汇总报告

**每完成一步，必须输出 `[x] D{N} — {结果摘要}`，然后再进入下一步。**

---

# Kernel 直调模式工作流

## 适用条件

模式 1 新建算子 → 用户选择 "Kernel 直调模式" → MasterAgent Read 本文件并按 D1-D8 顺序执行。

本文件是 **独立的完整流程**，MasterAgent 不需要同时 Read `new_operator.md`。

---

## 不执行的 Step（显式禁止）

以下 `new_operator.md` 中的 Step 在直调模式中 **不执行**：

| 禁止 Step | 原用途 | 禁止原因 |
|-----------|--------|---------|
| Step 2.2（skeleton.py） | 生成 op_host/op_kernel 多文件骨架 | 直调模式使用自己的模板系统生成单 .asc 骨架 |
| Step 2.3（golden.py / smoke_cases.py / unit_tests.py） | 生成 TTK 测试用例和 UT | 直调模式使用 gen_data.py + verify_result.py 替代 |

以下 Gate 在直调模式中 **不执行**：

| 禁止 Gate | 不兼容原因 | 直调模式替代 |
|-----------|-----------|------------|
| `post_plan` | 硬检查 `## Phase 1` / `## Phase 2` 标题 + `Task N.M` 编号，直调模式单 Task 无此结构 | 跳过 |
| `post_implement` | 构造 `op_dir = WORKSPACE/repo/category/op_name` 并检查 `op_kernel/` 目录，直调模式无此结构 | 跳过 |
| `post_compile` | 检查 `_binary.json`、kernel `.o`、`.run` 算子包，直调模式无此产物 | D5.1 直接检查二进制文件 |
| `pre_test` | 检查 TTK / cannsim 环境，直调模式不使用 TTK | D7 直接运行 verify_result.py |

**保留执行的 Gate**：`post_spec`、`post_design`。

---

## 前置变量

进入本流程前，MasterAgent 必须已确定以下变量：

| 变量 | 来源 | 说明 |
|------|------|------|
| `op_name` | 用户需求 | snake_case 算子名 |
| `OpName` | 由 op_name 转换 | PascalCase 类名 |
| `kernel_mode` | 用户选择 | `"regbase"` / `"dag"` / `"membase"` |
| `PLATFORM` | 由 kernel_mode 决定 | regbase → `950-regbase`，dag → `950-regbase`，membase → `910b-membase` |
| `invoke_mode` | 固定 | `"direct"` |
| `output_dir` | 三级优先级 | 1. 用户消息中指定的路径 → 2. `config.yaml` 的 `direct_invoke.output_dir` → 3. AskUserQuestion 询问 |

**产物根目录约定**：
- `artifact_root = output/{op_name}`
- `project_root = {output_dir}/{op_name}`

**状态文件约定**：
- `state_file = output/{op_name}/workflow_state.json`
- 对已接入状态机/门禁命令的关键步骤，进入前先执行 `gate.state start`
- 对应 gate 检查成功后，由 gate 脚本负责写入该步骤的 pass state；不要手工写“已通过”状态
- 用户确认和分支判定必须通过 `gate.state confirm` 或 `gate.state derive-fragment-mode` 写入显式 flag，而不是只停留在自然语言说明里
- 上下文压缩、delegated 返回、修复回路重新进入前，先读取 `state_file` 恢复当前步骤与 flag，再决定下一步

---

## D1：Spec 生成

**输出路径**：`artifact_root = output/{op_name}`（项目根目录下，**不是** teams/ 目录下）。

**⛔ 旧文件检查**：如果 `artifact_root` 已存在且非空，必须 AskUserQuestion 询问用户："检测到 output/{op_name}/ 已有历史产物，是否清空重新开始？(Y/N)"。用户确认后再继续。

先 `mkdir -p output/{op_name}/knowledge`，然后 Read(`teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md`)。

### 快速通道

如果用户的需求描述已包含以下 6 项关键信息，**跳过信息收集**，直接生成 spec.json 后进入 D2：

1. **平台 + kernel_mode**（ascend950/regbase、ascend950/dag、ascend910b/membase）
2. **完整输入输出接口**（每个 tensor 的 name、dtype、shape）
3. **计算公式或算法描述**（归一化范围、归约轴等）
4. **量化参数**（如有：格式、block_size、scale 来源）
5. **属性**（如有：epsilon、alpha 等及默认值）
6. **UB 全载/非全载**

判定标准：上述第 1-3 项齐全即可走快速通道，第 4-6 项缺失时用合理默认值。

### 标准流程（信息不完整时）

向用户分两批收集 6 项信息（AskUserQuestion 每次最多 4 个）：

**第一批（核心参数，4 个问题）**：
1. **目标运行平台**（必须确认）：
   - **ascend950（推荐）**：regbase 范式，arch35 指令集，MicroAPI 编程模型
   - **ascend910b**：membase 范式，membase API 风格
   - **两者都支持**：同时生成 ascend950 和 ascend910b 代码
2. **DAG 框架选择**（仅 ascend950 时显示此问题，ascend910b 跳过）：
   - **不使用 DAG（推荐）**：纯 regbase 手写 kernel + 手写 tiling，灵活度高
   - **使用 DAG 框架**：使用 ElewiseBaseTiling + OpDag 声明式框架，适合简单 elementwise
3. **输入输出 dtype**：bf16, fp16, fp32 等（可留空由 Agent 推荐）
4. **其他约束**：融合操作、精度要求、性能目标等

**第二批（环境配置 + 补充，3 个问题）**：
5. **UB 非全载模板**：是否需要开发支持 UB 非全载的模板？（可留空，默认不需要）
6. **CANN 环境目录**：默认 `/home/developer/Ascend/cann-9.0.0/`
7. **推理后端**：Claude（推荐）还是 GLM

**`kernel_mode` 路由规则**：

| 平台 | DAG 选择 | `kernel_mode` |
|------|---------|--------------|
| ascend950 | 不使用 DAG | `"regbase"` |
| ascend950 | 使用 DAG | `"dag"` |
| ascend910b | — | `"membase"` |

**环境预检**（信息收集完成后立即执行）：
```bash
python scripts/fusion_ops/env_check.py --cann-path {ASCEND_HOME_PATH} --repo {workspace_root}/{repo}
```
**⛔ 环境检测（必须执行，禁止跳过或编造结果）**：

依次执行以下命令并展示**原始终端输出**：

```bash
python scripts/fusion_ops/env_check.py --cann-path {ASCEND_HOME_PATH} --repo {workspace_root}/{repo}
npu-smi info
```

然后将检测结果 + 补充信息一并展示给用户：
- env_check.py 的原始输出（CANN 路径、编译器、仓库检查结果）
- NPU 检测结果（`npu-smi info` 输出，或"无 NPU 设备，仅编译模式"）
- 算子输出目录：`output/{op_name}/`
- 模型上下文：> 200k 或 ≤ 200k

**展示后等待用户确认，用户确认后才能进入下一步。**

### 上下文策略判定

读取 config.yaml 的 `context.length`（缺省 1000000）。

- context_length > 200k → MasterAgent 直接撰写 design（D2 正常流程）
- context_length <= 200k → 委托子 agent 撰写 design（D2-delegated 模式）

> 向用户展示时显示为"模型上下文：> 200k"或"模型上下文：≤ 200k"，不要展示 design_mode、inline/delegated 等内部变量。

### Spec 生成与门禁

1. 主 agent 直接生成 `output/{op_name}/spec.json`
2. 执行状态记录与门禁检查：

```bash
python -m scripts.fusion_ops.gate.state start \
  --state-file output/{op_name}/workflow_state.json \
  --step D1 \
  --actor master

python scripts/fusion_ops/gate/check.py \
  --gate post_spec \
  --op {op_name} \
  --state-file output/{op_name}/workflow_state.json
```

   - 通过 → `post_spec` gate 负责把 D1 的 pass state 写入 `workflow_state.json`，然后展示 spec 概要给用户确认
   - 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

**Gate: post_spec — 执行**

产出：`output/{op_name}/spec.json`

**⛔ 用户确认 spec**：门禁通过后，必须向用户展示 spec 摘要（算子名、平台、输入/输出 dtype、公式、参考算子），等待用户确认后才能进入 D2。

用户确认后，立即写入 `spec_user_confirmed`：

```bash
python -m scripts.fusion_ops.gate.state confirm \
  --state-file output/{op_name}/workflow_state.json \
  --flag spec_user_confirmed \
  --value true \
  --actor master-confirm
```

---

## D1.5：设计偏好收集（按需触发）

仅在用户主动提供 design template 时执行。**默认跳过，直接进入 D2。**

触发条件：用户在需求中说"按模板生成 design"、"用这个设计模板"或附上了 design-template.md 的内容。

- 触发时 → 解析模板内容，记录到 `output/{op_name}/user_design_prefs.md`，作为 D2 的设计约束
- 未触发 → 直接进入 D2，AI 全量生成

---

## D2：设计

> **前置检查**：确认 `output/{op_name}/spec.json` 存在、post_spec gate PASSED、`spec_user_confirmed=true`。不满足则返回 D1。

主 agent Read(`teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`)，按其规则执行。

### D2 Step A：资料搜集

**MasterAgent 知识检索（知识注入）：**

```bash
# 硬件约束 + 已知陷阱 + API 索引（设计阶段，budget 4000）
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "hardware constraints pitfalls api {op_name} {op_pattern}" \
    --platform "{PLATFORM}" --budget 4000 \
    > output/{op_name}/knowledge/master_design.md

# 知识卡片（按算子计算模式，budget 3000）
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "{op_pattern} {op_description} tiling knowledge card" \
    --platform "{PLATFORM}" --budget 3000 \
    >> output/{op_name}/knowledge/master_design.md
```
MasterAgent Read `output/{op_name}/knowledge/master_design.md` 后用于设计阶段。

- 编译知识卡片路径：`docs/knowledge/notes/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md`（由 `search_knowledge.py` 按需命中并注入，不要求子 agent 自行全量读取）
- 算子卡片（参考算子）: `docs/knowledge/notes/operator_cards/{ref_op}.md`（如存在，按需单读，不通过 search_knowledge）

> 变量说明：`PLATFORM = 950-regbase | 910b-membase`（由 D1 确定的 kernel_mode 决定）

**并行 dispatch M+2 个子 agent（一条消息全部 dispatch）：**

**子 agent 1..M — 参考算子源码阅读**（每个 reference_operators 一个）：
**调度**：ascendc-fusion-ops-gatherer (`model = "sonnet"`)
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
6. **实际调用的 AscendC API 清单**：
   - 每个 API 的函数名 + 调用签名（模板参数、关键实参）
   - 调用场景（用于什么计算步骤）
   - 所在文件和行号
   重点提取：dtype cast、reduce、数学运算、数据搬运的具体 API 用法
只读代码，不做修改。
```

**子 agent P3 — 算子结构规范**：
**调度**：ascendc-fusion-ops-gatherer (`model = "sonnet"`)
**传入**：
- kernel_mode: {kernel_mode}
**Task prompt**：
```
阅读算子结构规范文档，提取 {kernel_mode} 模式下的文件组织和编码规范要点。
文档路径（regbase/dag）: docs/knowledge/notes/conventions/950/op_structure_guide_{kernel_mode}.md, docs/knowledge/notes/conventions/950/coding_conventions.md, docs/knowledge/notes/conventions/common/repo_cmake_conventions.md
文档路径（membase）: docs/knowledge/notes/conventions/910b/op_structure_guide.md, docs/knowledge/notes/conventions/910b/coding_conventions.md, docs/knowledge/notes/conventions/common/repo_cmake_conventions.md
要求返回: 标准目录结构、关键编码规范、CMakeLists.txt 要点
```

**子 agent P4 — Tiling 策略**：
**调度**：ascendc-fusion-ops-gatherer (`model = "sonnet"`)
**传入**：
- op_pattern: {op_pattern}
- op_description: {op_description}
- matched_pattern: {matched_pattern}
- PLATFORM: {PLATFORM}
**Task prompt**：
```
检索 Tiling 策略知识，提取与 {op_pattern}（{op_description}）相关的设计要点。

检索方式：
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "tiling {matched_pattern} {op_pattern} {op_description}" \
    --platform "{PLATFORM}" --budget 3000

要求返回: 推荐 tiling 策略、UB 内存预算方法、核间分配策略、相关检查项
```

### D2 Step B：设计综合

全部子 agent 返回后：

**Step A：主 agent 写 design 草稿**
汇总卡片内容 + 全部子 agent 摘要 → 写 design.md 草稿（计算流程确定，API 待确认）

**Step B：并行执行**
- **API 查询 agent**（后台 dispatch）：根据 design 草稿的计算流程，从 API 白名单中查找确认可用的硬件指令
  **调度**：ascendc-fusion-ops-gatherer (`model = "sonnet"`)
  **Task prompt**：
  ```
  根据以下计算需求，从 API 白名单中查找可用的硬件指令。

  计算需求（从 design 草稿提取）：
  {列出 design 草稿中的每个计算步骤}

  查找范围（按优先级）：
  - search_knowledge.py 检索 API 白名单（主查找源）：
    python scripts/fusion_ops/knowledge/search_knowledge.py \
        --query "api whitelist {计算步骤关键词}" \
        --platform "{PLATFORM}" --budget 3000
  - docs/knowledge/notes/api_reference/950/api_reference_sync.md（ascend950）或 docs/knowledge/notes/api_reference/910b/api_reference_sync.md（ascend910b）（补充签名细节）
  - docs/knowledge/notes/api_reference/950/api_reference_host.md（ascend950）或 docs/knowledge/notes/api_reference/910b/api_reference_host.md（ascend910b）（补充签名细节）

  返回每个需求对应的：
  - API 名称 + 完整函数签名（模板参数、关键实参）
  - 支持的 dtype
  - 注意事项（如有）
  - 如果没找到对应 API，明确标注"无硬件指令，需软件实现"
  ```

**Step C：API 查询返回后**
主 agent 把确认的 API 写入 design.md 定稿的计算流程中，格式如：
```
3. ReduceSum → 使用 WholeReduceSum（api_whitelist §X.X，签名：...）
7. rsqrt → 使用 Rsqrt 指令（api_reference_sync.md，签名：...）
```

### 门禁

```bash
python -m scripts.fusion_ops.gate.state start \
  --state-file output/{op_name}/workflow_state.json \
  --step D2 \
  --actor master

python scripts/fusion_ops/gate/check.py \
  --gate post_design \
  --op {op_name} \
  --mode direct \
  --state-file output/{op_name}/workflow_state.json
```

- 成功 → `post_design` gate 负责写入 D2 的 pass state
- 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

**Gate: post_design — 执行**

产出：`output/{op_name}/design.md`
<<<<<<< ours

**⛔ 硬性检查点 1：设计质量自检（必须输出检查结果）**
门禁通过后，MasterAgent 必须对照 `design-guidelines.md` 的"必须包含的章节列表"逐项检查 design.md，并**向用户输出检查结果表格**：

```
设计质量自检：
✓ §1 基本信息 — 完整
✓ §3 计算流程 — 有 ASCII 数据流图 + API 名称
✓ §6 Tiling 策略 — 有框架选择理由 + TilingKey 表
✓ §13 Smoke Test — 3 个用例（guidelines 要求至少 3 个）
✗ §7 内存估算 — 缺少总 UB 占用 vs 容量对比 → 补充中...
...
```

**自检必须严格对照 guidelines 的量化要求**（如 Smoke Test 至少 3 个用例、计算流程必须有 ASCII 图等），不得降低标准。所有章节 ✓ 后才能继续。有 ✗ 的项必须先补充到 design.md 中。

**⚠ 分段开发模式判定（必须执行，且直调模式默认优先启用）**：
自检通过后，MasterAgent 必须根据 `references/guidelines/kernel-decomposition-guidelines.md` 的触发条件评估是否启用分段开发模式：
1. 计算单元 >= 2（如多个 VF、多个计算函数）→ 启用
2. 单个计算单元较复杂，值得独立验证（如包含多步链式计算）→ 启用
3. 用户明确要求 → 启用

**默认偏置**：
- Kernel 直调模式默认优先 `fragment-first` 开发。
- 只要满足任一触发条件，或 MasterAgent 对“是否值得分段”存在不确定性，就应启用分段模式。
- 只有确认算子实现足够简单、没有必要独立验证 fragment 时，才允许不添加 `## Kernel Decomposition` 并走单体 D5。

**如果启用**：在 design.md 中追加 `## Kernel Decomposition` 章节（格式见 `references/guidelines/kernel-decomposition-guidelines.md`）。
**如果不启用**：跳过，不添加该章节。
=======
通过后进入 D2-QC：设计质量自检。
>>>>>>> theirs

---

## D2-delegated：委托设计模式

> 仅在 `design_mode == "delegated"` 时执行，替代 D2 全部步骤。

**前置条件**：D1（spec.json）已完成、gate 已通过、`spec_user_confirmed=true`。

### Step A：并行知识搜集（MasterAgent 执行）

与 inline 模式的 D2 Step A 相同的知识检索和 gatherer dispatch。搜集结果写入 `output/{op_name}/knowledge/`。

MasterAgent **不 Read 知识文件内容**（节省主上下文），只确认文件已生成。

### Step B：dispatch designer

**调度**：ascendc-fusion-ops-designer
**传入**：
```
Agent(subagent_type="ascendc-fusion-ops-designer", prompt="""
op_name: {op_name}
spec_path: output/{op_name}/spec.json
knowledge_paths:
  - output/{op_name}/knowledge/master_design.md
  - output/{op_name}/knowledge/gatherer_ref_{ref_op}.md
  - output/{op_name}/knowledge/gatherer_structure.md
  - output/{op_name}/knowledge/gatherer_tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: direct
design_guidelines_path: teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
user_design_prefs_path: output/{op_name}/user_design_prefs.md
""")
```

### Step C：接收结果

MasterAgent 读取 designer 返回的摘要：
- `verdict == PASS` → MasterAgent 先对 `output/{op_name}/design.md` 执行 `post_design` gate，成功后回到 D2-QC 重新执行设计质量自检
- D2-QC 自检通过后，再进入 D2.5 做 cross review，然后按标准主流程继续
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试

**⛔ 用户确认仍然不可跳过**：即使设计由 designer Agent 完成，MasterAgent 仍必须展示设计摘要并等待用户确认。

**委托模式回流命令示例**：

```bash
python -m scripts.fusion_ops.gate.state start \
  --state-file output/{op_name}/workflow_state.json \
  --step D2 \
  --actor master

python scripts/fusion_ops/gate/check.py \
  --gate post_design \
  --op {op_name} \
  --mode direct \
  --state-file output/{op_name}/workflow_state.json
```

`post_design` 成功后，流程必须回到 D2-QC，再进入 D2.5，而不是跳过 cross review 与用户确认。

---

## D2-QC：设计质量自检

> **前置检查**：确认 `output/{op_name}/design.md` 存在且 post_design 门禁已通过。

**⛔ 硬性检查点 1：设计质量自检（必须输出检查结果）**
门禁通过后，MasterAgent 必须对照 `design-guidelines.md` 的"必须包含的章节列表"逐项检查 design.md，并**向用户输出检查结果表格**：

```
设计质量自检：
✓ §1 基本信息 — 完整
✓ §3 计算流程 — 有 ASCII 数据流图 + API 名称
✓ §6 Tiling 策略 — 有框架选择理由 + TilingKey 表
✓ §13 Smoke Test — 3 个用例（guidelines 要求至少 3 个）
✗ §7 内存估算 — 缺少总 UB 占用 vs 容量对比 → 补充中...
...
```

**自检必须严格对照 guidelines 的量化要求**（如 Smoke Test 至少 3 个用例、计算流程必须有 ASCII 图等），不得降低标准。所有章节 ✓ 后才能继续。有 ✗ 的项必须先补充到 design.md 中。

**⚠ 分段开发模式判定（必须执行）**：
自检通过后，MasterAgent 必须根据 `references/guidelines/kernel-decomposition-guidelines.md` 的触发条件评估是否启用分段开发模式：
1. 计算单元 >= 2（如多个 VF、多个计算函数）→ 启用
2. 单个计算单元较复杂，值得独立验证（如包含多步链式计算）→ 启用
3. 用户明确要求 → 启用

**如果启用**：在 design.md 中追加 `## Kernel Decomposition` 章节（格式见 `references/guidelines/kernel-decomposition-guidelines.md`）。
**如果不启用**：跳过，不添加该章节。

---

## D2.5：Design Cross Review

> **前置检查**：确认 `output/{op_name}/design.md` 存在且 post_design 门禁已通过，设计质量自检已输出。

**⛔ 不可跳过**：所有算子（包括直调模式、delegated 模式、简单算子）都必须执行交叉审查。不得以任何理由跳过。

gate_check 和质量自检通过后，执行设计交叉审查。

**调度**：ascendc-fusion-ops-cross-reviewer
**传入**：
- review_mode: design_review
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- op_issues: output/{op_name}/op_issues.json
- PLATFORM: {PLATFORM}
- knowledge_injection: {knowledge_injection}（MasterAgent 通过 search_knowledge.py 检索并注入的陷阱 + API 约束相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
**完成判定**：检查 output/{op_name}/cross_review_design.json 的 verdict 字段

产出：`output/{op_name}/cross_review_design.json`

**检查点**：MasterAgent 读取 cross_review_design.json，按 verdict 分流：
- **PASS** → 先写入 `cross_review_passed`，再进入 D2-CONFIRM 用户确认：

```bash
python -m scripts.fusion_ops.gate.state confirm-cross-review \
  --state-file output/{op_name}/workflow_state.json \
  --review output/{op_name}/cross_review_design.json \
  --actor gate
```

- **ISSUES_FOUND（含 error 或 warning）** → 修复流程：
  1. MasterAgent 修复 design.md 中的问题
  2. **必须**重新运行 `gate/check.py --gate post_design --mode direct --state-file output/{op_name}/workflow_state.json`
  3. **必须**重新 dispatch cross_reviewer 验证修复
  4. 重复直到 PASS（最多 3 轮，3 轮后仍 ISSUES_FOUND 则带问题展示给用户决策）

---

## D2-CONFIRM：用户确认设计

> **前置检查**：确认 `output/{op_name}/cross_review_design.json` 存在且 verdict 为 PASS。

**⛔ 不可跳过**：Cross Review 通过后，**必须**按以下固定模板向用户展示设计摘要，然后 **等待用户明确确认后才能继续**。

**设计摘要模板（必须完整输出，不可省略任何字段）**：

```
═══════════════ 设计摘要 — {op_name} ═══════════════

■ 基本信息
  算子名：{op_name} ({class_name})
  平台：{target_soc} / {kernel_mode}
  模式：{invoke_mode}
  参考算子：{reference_operators}

■ 计算流程
  {逐步列出所有步骤，如：}
  1. DataCopy: GM → UB (fp16)
  2. Cast: fp16 → fp32
  3. Mul: x * x → x²
  ...（完整列出）

■ 关键 API
  {列出所有使用的 AscendC API，每个注明来源}
  - Cast [来源: api_whitelist]
  - Mul [来源: api_whitelist]
  ...

■ Tiling 策略
  框架：{manual / ElewiseBaseTiling / custom}
  TilingKey：{列出每个 key 的含义}
  BlockDim：{公式}
  Full-Load：{是/否，附 UB 预算}

■ Buffer 分配
  {列出每个 buffer 的类型和大小}
  - inQue_ (TQue<VECIN, 2>): {size}
  - outQue_ (TQue<VECOUT, 2>): {size}
  - tmpBuf (TBuf<VECCALC>): {size}
  总 UB 占用：{total} / {UB容量} ({百分比})

■ 同步设计
  {简述同步方式}

■ 数值稳定性
  {类型提升策略、特殊处理}

■ Smoke Test
  {测试用例数} 个用例，覆盖 {dtype列表}，shape {列举}

■ Cross Review 结果
  {verdict}: {摘要，如 PASS 或具体 issues}

■ 分段开发
  {是/否}（原因：{如"4个独立计算阶段"或"单一简单pipeline"}）
  {如果是：Fragment 列表: {fragment_name} × N}

═══════════════════════════════════════════════════
完整设计文档：output/{op_name}/design.md
```

- 用户确认后，写入 `design_user_confirmed`，然后进入 D3：

```bash
python -m scripts.fusion_ops.gate.state confirm \
  --state-file output/{op_name}/workflow_state.json \
  --flag design_user_confirmed \
  --value true \
  --actor master-confirm
```

- 用户要求修改 → 修改 design.md → 重新 gate_check + cross_review → 重新展示

---

## D3：实施计划（简化版）

> **前置检查**：`output/{op_name}/design.md` + `cross_review_design.json`(PASS) + `design_user_confirmed=true`。

主 agent Read(`teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md`)，按其规则执行，但做以下简化：

**简化要求**：
- **不分 Phase 1 / Phase 2**：生成单 Task 实施计划
- 单 Task 描述内容：填充 `.asc` 文件中所有 TODO 区域（Section 2 TilingData、Section 3 Kernel Class、Section 4 Kernel Entry、Section 6 main）+ 填充 `scripts/gen_data.py` 和 `scripts/verify_result.py`
- 不需要 `Task N.M` 编号格式

**Gate: post_plan — 跳过**（单 Task 无 Phase 结构，与 gate 的格式检查不兼容）

产出：`output/{op_name}/implementation_plan.md`

---

## D4：骨架生成

> **前置检查**：`output/{op_name}/design.md` 存在、`output/{op_name}/implementation_plan.md` 存在、D2-CONFIRM 用户确认完成。

MasterAgent 自行执行（不委托给 sub-agent）。

### 步骤

1. **创建目录结构**：
   ```bash
   mkdir -p {output_dir}/{op_name}/scripts
   mkdir -p {output_dir}/{op_name}/input
   mkdir -p {output_dir}/{op_name}/output
   ```

2. **选择 .asc 模板**（按 kernel_mode）：

   | kernel_mode | 模板文件 |
   |-------------|---------|
   | `regbase` | `references/templates/direct_invoke/kernel_skeleton/950_regbase.asc.tpl` |
   | `dag` | `references/templates/direct_invoke/kernel_skeleton/950_dag.asc.tpl` |
   | `membase` | `references/templates/direct_invoke/kernel_skeleton/910b_membase.asc.tpl` |

3. **Read 模板，替换占位符，Write 到目标**：
   - `{{op_name}}` → 实际算子名（snake_case）
   - `{{OpName}}` → PascalCase 名
   - `{{npu_arch}}` → 平台对应的 arch 值

   **npu_arch 映射**：

   | kernel_mode | npu_arch |
   |-------------|----------|
   | regbase | `dav-3510` |
   | dag | `dav-3510` |
   | membase | `dav-2201` |

4. **生成文件列表**（按顺序）：

   | 模板 | 输出路径 | 替换 | 备注 |
   |------|---------|------|------|
   | `kernel_skeleton/{mode}.asc.tpl` | `{output_dir}/{op_name}/{op_name}.asc` | `{{op_name}}`, `{{OpName}}`, `{{npu_arch}}` | |
   | `CMakeLists.txt.tpl` | `{output_dir}/{op_name}/CMakeLists.txt` | `{{op_name}}`, `{{npu_arch}}` | |
   | `build.sh.tpl` | `{output_dir}/{op_name}/build.sh` | `{{op_name}}` | 写入后 `chmod +x` |
   | `scripts/gen_data.py.tpl` | `{output_dir}/{op_name}/scripts/gen_data.py` | `{{op_name}}`, `{{OpName}}` | |
   | `scripts/verify_result.py.tpl` | `{output_dir}/{op_name}/scripts/verify_result.py` | `{{op_name}}`, `{{OpName}}` | |
   | `data_utils.h` | `{output_dir}/{op_name}/data_utils.h` | 无（直接复制） | |

模板目录：`teams/ascendc-fusion-ops-team/references/templates/direct_invoke/`

---

## D4.5：分段开发模式判定

**判定**：MasterAgent 检查 `output/{op_name}/design.md` 是否包含 `## Kernel Decomposition` 章节，且该章节内有可解析的 `Fragment Table`。

- **包含合法 Fragment Table** → 先由 `gate.state` 从 `design.md` 派生 `fragment_mode=true`，再进入分段模式（D4.5a-skeleton → D4.5b-fragment → D4.5c-assembly → D6）
- **未包含 `Kernel Decomposition`，或章节内没有合法 Fragment Table** → `fragment_mode=false`；如果章节存在但 `Fragment Table` 缺失/非法，必须先修 design.md 再继续

```bash
# 从 design.md 派生 fragment_mode
python -m scripts.fusion_ops.gate.state derive-fragment-mode \
  --state-file output/{op_name}/workflow_state.json \
  --design output/{op_name}/design.md \
  --actor gate
```

**强制规则**：
- 一旦判定进入分段模式，后续实现必须严格按 `D4.5a → D4.5b → D4.5c` 执行，禁止回退到单文件端到端原型。
- 一旦判定进入分段模式，`{output_dir}/{op_name}/{op_name}.asc` 在 D4.5c 前只允许是 skeleton/stub，不允许填入完整算法实现。
- MasterAgent 不得以“先打通环境”“先验证端到端链路”“先做最小原型”等理由绕过 D4.5b。
- 只有 design.md **未**包含 `## Kernel Decomposition` 时，才允许进入 D5。

---

### D4.5a：Skeleton 填充（分段模式）

**职责边界**：D4 负责从模板创建空项目结构（文件创建 + 占位符替换），D4.5a 负责将空项目填充为第一个可编译的骨架（TilingData 完整 + 方法签名 + stub）。D4 的产物是"模板实例化的空壳"，D4.5a 的产物是"编译通过的骨架"。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "skeleton"
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- target: {output_dir}/{op_name}/{op_name}.asc
- invoke_mode: "direct"
- knowledge_injection: {knowledge_injection}

**Task prompt**：
```
请将 D4 创建的空 .asc 项目填充为可编译骨架（分段开发模式）。

phase: "skeleton"
目标文件: {output_dir}/{op_name}/{op_name}.asc（D4 已从模板创建，所有 Section 含 TODO 标记）
Design: output/{op_name}/design.md（请读取 Kernel Decomposition 章节）

{knowledge_injection}

要求：
1. 填充 Section 2（TilingData struct 完整字段 — 包含所有 fragment 需要的字段，由 design.md 定义）
2. 填充 Section 3（Kernel class）：Init() 完整实现，Process() 含完整调用序列
3. 每个 fragment 对应的方法体写 stub：// FRAGMENT_STUB: {fragment_name}
4. 填充 Section 4-6（kernel entry、KernelCall 参数、main shape 常量）
5. 编译必须通过（bash build.sh）
6. 除 stub、必要的数据结构和调用顺序外，禁止提前填入完整算法逻辑；完整实现必须留到 D4.5c 组装
```

**编译验证**：`cd {output_dir}/{op_name} && bash build.sh`

---

### D4.5b：并行 Fragment 开发与验证

Fragment 开发与 assembly 在本文件内定义，不引用 `new_operator.md` 的 fragment 流程。MasterAgent 并行 dispatch N 个 implementer（phase="fragment"），每个在 `output/{op_name}/fragments/{fragment_name}/` 下创建独立直调项目并验证。

完成全部 fragment 后，MasterAgent 必须执行本地批量门禁；`post_fragment_batch` 成功时由 gate 脚本写入 D4.5b 的 pass state，并写入 `all_fragments_passed=true`。没有这个 flag，D4.5c 不允许开始：

```bash
python -m scripts.fusion_ops.gate.state start \
  --state-file output/{op_name}/workflow_state.json \
  --step D4.5b \
  --actor master

python scripts/fusion_ops/gate/check.py \
  --gate post_fragment_batch \
  --op {op_name} \
  --mode direct \
  --project-dir output/{op_name}/fragments \
  --state-file output/{op_name}/workflow_state.json
```

**通过条件**：
- 每个 fragment 必须具备独立直调项目、独立源码、`build.sh`、`scripts/gen_data.py`、`scripts/verify_result.py`
- 每个 fragment 必须具备三项真实 PASS 记录：独立编译（`bash build.sh`）、独立 cannsim/运行（`bash build.sh --run` 或等价 `run_cannsim.sh`）、独立校验（`python scripts/verify_result.py`）
- 每个 fragment 必须在 `output/{op_name}/fragments/{fragment_name}/validation_report.md` 记录上述三项命令、退出码和 PASS/FAIL 结论；缺任一记录按 `MISSING_OUTPUT` 处理

所有 fragment 返回后：
- **全部 PASS** → 进入 D4.5c
- **有 FAIL / TIMEOUT / MISSING_OUTPUT / NO_VERIFY_RECORD** → 禁止进入 D4.5c，MasterAgent 必须继续按 fragment 粒度修复（可并行，可串行），直到全部 PASS 或明确向用户报告阻塞

**Assembly 前硬门禁**：
- MasterAgent 在进入 D4.5c 前，必须逐个检查每个 fragment 目录下的 `validation_report.md`
- 只有当所有 fragment 都同时具备 `build PASS + run PASS + verify PASS` 三项记录时，才允许进入 D4.5c
- 任何 fragment 仅“编译通过”但缺少运行/校验记录，都不构成可组装状态

**禁止事项**：
- 禁止因单个 fragment 失败而回退到 D5 或手写单文件完整实现
- 禁止把“先做一个可运行主 .asc”作为替代 D4.5b 的方案

---

## 远程执行健康检查与快速降级（适用于 D4.5b / D5.1 / D7）

如果检测到 `remote-exec.json`，或用户明确要求走远程编译/运行，MasterAgent 必须先执行：

```bash
python -m scripts.fusion_ops.exec_backend health
```

**结果解释**：
- `OK: RemoteBackend` → 远程后端可用，允许继续远程 compile/run/verify
- `OK: LocalBackend` → 远端不可用且 backend 已自动降级到本地，后续直接走本地 `bash build.sh` / `bash build.sh --run` / `python scripts/verify_result.py`
- `FAIL:*` 或 health 命令超时 → 记为 `remote_unavailable`，立即切换本地模式，不再人工反复尝试 curl / ssh / tunnel 探测

**执行规则**：
- 远端不可用不是 workflow 失败，不阻塞当前 Step；只需在阶段汇报中明确写出 `remote unavailable, fallback local`
- 有 backend 封装时优先复用 `scripts.fusion_ops.exec_backend`，不要在主流程里手写多轮 curl/ssh 试错
- 降级到本地后，本轮 workflow 内保持本地模式，直到用户明确要求重新尝试远程

---

### D4.5c：Fragment 组装

> **前置检查**：确认 D4.5b 已通过，且 `all_fragments_passed=true`。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "assembly"
- fragments_dir: output/{op_name}/fragments/
- skeleton_path: {output_dir}/{op_name}/{op_name}.asc
- design: output/{op_name}/design.md
- invoke_mode: "direct"

组装完成后 MasterAgent 编译验证：`cd {output_dir}/{op_name} && bash build.sh`

**编译通过 → 跳过 D5（已完成），直接进入 D6（Tester 调度）。**

---

## D5：Implementer 调度

> **前置检查**：确认 `output/{op_name}/` 下存在 `.asc` 骨架文件和 `implementation_plan.md`。

> **注意**：如果 D4.5 判定为分段模式，D5 被跳过（.asc 已由 D4.5a-skeleton + D4.5c-assembly 完成）。D5 仅用于 design 明确判定为非分段模式的单体直调实现。

**前置：知识注入准备**（MasterAgent 执行）：
知识已由 MasterAgent 在 D2 Step A 通过 search_knowledge.py 检索，无需运行 knowledge_match.py。
MasterAgent 从检索结果中提取与当前实现相关的条目，直接写入 implementer 的 Task prompt。

**知识注入（MasterAgent 在 dispatch implementer 前准备）：**
MasterAgent 从 search_knowledge.py 检索结果中提取以下内容，直接写入 implementer 的 Task prompt：

```
## 已知硬件约束
{knowledge injected by MasterAgent — 硬件约束相关条目}

## 可用 API（已确认）
{从 API 查询 agent 返回结果中提取当前 Task 用到的 API}
{每个 API：签名 + 参数表}

## 必读陷阱
{knowledge injected by MasterAgent — 与当前 Task 相关的陷阱条目}
{筛选依据：Task 中涉及的 dtype、计算类型、API 名称}

## 知识卡片参考
{knowledge injected by MasterAgent — 代码模板和已知陷阱}
```

注入量目标：~150-250 行。MasterAgent 做筛选，不全量注入。

**调度**：ascendc-fusion-ops-implementer（Opus，默认模型 — 不指定 `model` 参数）
**传入**：
- spec: `output/{op_name}/spec.json`
- design: `output/{op_name}/design.md`
- target: `{output_dir}/{op_name}/{op_name}.asc`
- op_issues: `output/{op_name}/op_issues.json`（如存在）
- knowledge_injection: `{knowledge_injection}`

**Task prompt**：
```
请填充 Kernel 直调项目的 .asc 文件。

Spec: output/{op_name}/spec.json
Design: output/{op_name}/design.md
目标文件: {output_dir}/{op_name}/{op_name}.asc
op_issues: output/{op_name}/op_issues.json

{knowledge_injection}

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

填充内容：
- Section 2（TilingData struct）：根据 design.md 的 tiling 策略定义字段
- Section 3（Kernel Class）：Init 和 Process 的核心计算逻辑
- Section 4（Kernel Entry）：tiling copy 和参数传递
- Section 5（KernelCall）：调整 kernel 调用的参数列表（已由模板生成框架，只需适配参数）
- Section 6（main）：shape 常量、tiling 计算、ArgInfo 定义

编写完成后必须自行运行 bash build.sh 验证编译通过。
```

**知识资源**：知识已由 MasterAgent 通过 knowledge_injection 注入，无需自行检索知识文件。
sub-agent 可自行 Read 以下补充资料：
- `docs/knowledge/notes/conventions/950/coding_conventions.md`（ascend950）或 `docs/knowledge/notes/conventions/910b/coding_conventions.md`（ascend910b）
- `docs/knowledge/notes/api_reference/950/api_reference_host.md`（ascend950）或 `docs/knowledge/notes/api_reference/910b/api_reference_host.md`（ascend910b）
- `docs/knowledge/notes/api_reference/950/api_reference_regbase.md`（ascend950 regbase）或 `docs/knowledge/notes/api_reference/910b/api_reference.md`（ascend910b）
- `agents/ascendc-fusion-ops/implementer/950-regbase.md`（regbase）或 `950-dag.md`（dag）

**自验证**：Implementer 完成后自行运行 `bash build.sh` 验证编译。

**完成判定**：sub-agent 报告修改的文件和编译结果

产出：已填充的 `{output_dir}/{op_name}/{op_name}.asc`

---

## D5.1：编译验证

MasterAgent 自行执行编译验证（不委托给 sub-agent）：

```bash
cd {output_dir}/{op_name} && bash build.sh
```

**验证条件**（两项都必须满足）：
1. 退出码 == 0
2. `build/{op_name}` 二进制文件存在且非空

然后执行直调编译门禁；`post_compile_direct` 成功时由 gate 脚本写入 D5.1 的 pass state：

```bash
python -m scripts.fusion_ops.gate.state start \
  --state-file output/{op_name}/workflow_state.json \
  --step D5.1 \
  --actor master

python scripts/fusion_ops/gate/check.py \
  --gate post_compile_direct \
  --op {op_name} \
  --mode direct \
  --project-dir {output_dir}/{op_name} \
  --state-file output/{op_name}/workflow_state.json
```

### 编译失败处理

编译失败 → 两级修复（MasterAgent 禁止自己改代码）：

**第 1-2 次**：dispatch ascendc-fusion-ops-implementer（compile_fix 模式，最多 2 轮）

**调度**：ascendc-fusion-ops-implementer（Opus，默认模型）
**传入**：
- task_type: compile_fix
- error_log: {error_log}
- target: `{output_dir}/{op_name}/{op_name}.asc`
- design: `output/{op_name}/design.md`
- op_issues: `output/{op_name}/op_issues.json`
- invoke_mode: "direct"
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的相关陷阱 + API 约束）

→ MasterAgent 再编译（每次修复后重新编译验证）

**第 3 次（仍失败）**：升级到 ascendc-fusion-ops-compile-debugger

**调度**：ascendc-fusion-ops-compile-debugger（Opus，默认模型）
**传入**：
- error_log: {error_log}
- code_path: `{output_dir}/{op_name}/{op_name}.asc`
- design: `output/{op_name}/design.md`
- op_issues: `output/{op_name}/op_issues.json`
- fix_state: `output/{op_name}/fix_state.md`
- invoke_mode: "direct"
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的相关陷阱 + API 约束）

**直调模式命令映射**（包含在 dispatch prompt 中）：
```
【直调模式命令映射】
- 编译：cd {output_dir}/{op_name} && bash build.sh
- 运行：cd {output_dir}/{op_name} && bash build.sh --run
- 精度验证：cd {output_dir}/{op_name} && python scripts/verify_result.py
- 修改目标：{output_dir}/{op_name}/{op_name}.asc（单文件）
- 禁止创建 op_host/op_kernel 等目录结构
```

→ MasterAgent 再编译。第 10 次仍失败 → 标记失败，STOP。

**快速升级规则**：
- **API 不存在**：stderr 含 "undefined reference" 且通过 `search_knowledge.py --query "api whitelist {API_name}" --platform "{PLATFORM}"` 确认该 API 在当前平台不存在 → 跳过剩余重试，写入 op_issues.json (severity=blocking, type=api_not_exist) → 主 agent 回退修改设计中的 API 选择
- **重复修复检测**：compile_debugger 读取 fix_state.md 后发现即将做的修改与上一轮实质相同 → 不执行修复，写入 op_issues.json (severity=blocking, type=repeated_fix) → MasterAgent 决策

---

## D6：Tester 调度

> **前置检查**：确认 `output/{op_name}/{op_name}.asc` 存在且编译通过。

**调度**：ascendc-fusion-ops-tester (`model = "sonnet"`)
**传入**：
- spec: `output/{op_name}/spec.json`
- asc_file: `{output_dir}/{op_name}/{op_name}.asc`（读取 tiling struct 和测试 shape）
- target_gen_data: `{output_dir}/{op_name}/scripts/gen_data.py`
- target_verify: `{output_dir}/{op_name}/scripts/verify_result.py`

**Task prompt**：
```
请填充 Kernel 直调项目的测试脚本。

invoke_mode = "direct"
Spec: output/{op_name}/spec.json
.asc 文件: {output_dir}/{op_name}/{op_name}.asc
目标文件:
  - {output_dir}/{op_name}/scripts/gen_data.py
  - {output_dir}/{op_name}/scripts/verify_result.py

要求：
1. Read spec.json 了解算子数学定义、输入输出 dtype
2. Read 已填充的 .asc 文件了解 tiling struct 字段和测试 shape
3. gen_data.py：生成随机输入 + 按算子数学公式计算 golden
   （需匹配 kernel 的计算路径，包括 Cast 精度损失）
4. verify_result.py：填充 CHECKS 列表，per-output 指定 dtype 和精度阈值
5. verify_result.py 必须保留 D7 约定的标准化输出格式，不得改成自定义摘要；至少输出：
   - `[output_name] Verification PASSED/FAILED`
   - `Elements: N, Max diff: x.xxxxxx, Mean diff: x.xxxxxx`
   - `strict (atol=x, rtol=x): pass_count/total (xx.x%)`
   - `Overall: PASSED/FAILED`
6. verify_result.py 必须先检查每个 `output/output_*.bin` 是否存在且比对应 `output/golden_*.bin` 更新；缺失或过期时必须直接失败，禁止读取旧产物造成假 PASS

精度阈值标准：
  - fp16: atol=0.001, rtol=0.001
  - fp32: atol=0.0001, rtol=0.0001
  - bf16: atol=0.004, rtol=0.004
  - int/uint: atol=0, rtol=0

编写完成后必须自行运行 python scripts/gen_data.py 验证脚本能正常生成数据。
```

**知识资源**：知识已由 MasterAgent 在 D2 Step A 读取。MasterAgent 在 dispatch tester 时注入相关硬件约束和陷阱条目。

**自验证**：Tester 完成后自行运行 `python scripts/gen_data.py` 验证脚本能正常生成数据。

**完成判定**：sub-agent 报告写入的文件和 gen_data.py 运行结果

产出：已填充的 `scripts/gen_data.py` + `scripts/verify_result.py`

---

## D7：精度测试

> **前置检查**：确认 `.asc` 编译通过 + `scripts/gen_data.py` 和 `scripts/verify_result.py` 已生成。

MasterAgent 自行执行（不委托给 sub-agent）：

```bash
cd {output_dir}/{op_name}
python scripts/gen_data.py              # 生成 input/ + output/golden_*.bin
bash build.sh --run                     # 编译（如需）+ 运行二进制
python scripts/verify_result.py         # 精度对比
```

**结果解析**：解析 `verify_result.py` 的标准化输出：
```
[output_name] Verification PASSED/FAILED
  Elements: N, Max diff: x.xxxxxx, Mean diff: x.xxxxxx
  strict (atol=x, rtol=x): pass_count/total (xx.x%)
Overall: PASSED/FAILED
```

- `Overall: PASSED` → 进入 D8
- `Overall: FAILED` → 进入 D7.1 精度调试循环

---

## D7.1：精度调试循环

精度测试失败时进入此循环。最多 10 轮。

### 循环协议

```
round = 0, max_rounds = 10

while round < max_rounds:
  # 1. 调度 precision_debugger（Opus，隔离上下文）

  **调度**：ascendc-fusion-ops-precision-debugger（Opus，默认模型）
  **传入**：
  - round: {round}
  - precision_report: verify_result.py 的输出（失败详情）
  - precision_fix_summary: output/{op_name}/precision_fix_summary.json（round > 0 时）
  - code_path: {output_dir}/{op_name}/{op_name}.asc
  - design: output/{op_name}/design.md
  - spec: output/{op_name}/spec.json
  - op_issues: output/{op_name}/op_issues.json
  - invoke_mode: "direct"
  - knowledge_injection: {knowledge_injection}（MasterAgent 注入的硬件约束 + 陷阱 + 知识卡片相关条目）

  **knowledge_injection 包含**：
  knowledge injected by MasterAgent（通过 search_knowledge.py 检索的硬件约束、陷阱、知识卡片相关条目）

  **直调模式命令映射**（包含在 dispatch prompt 中）：
  ```
  【直调模式命令映射】
  - 编译：cd {output_dir}/{op_name} && bash build.sh
  - 运行：cd {output_dir}/{op_name} && bash build.sh --run
  - 精度验证：cd {output_dir}/{op_name} && python scripts/verify_result.py
  - 修改目标：{output_dir}/{op_name}/{op_name}.asc（单文件）
  - 禁止创建 op_host/op_kernel 等目录结构
  ```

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
  cd {output_dir}/{op_name} && bash build.sh
  编译失败 → 调度 ascendc-fusion-ops-compile-debugger（传入 invoke_mode = "direct" + 命令映射）→ 重新编译

  # 5. MasterAgent 执行测试
  cd {output_dir}/{op_name}
  python scripts/gen_data.py
  bash build.sh --run
  python scripts/verify_result.py

  # 6. 检查结果
  if "Overall: PASSED":
    向用户报告：精度修复成功 → 进入 D8

  round++

# 10 轮未解决
向用户报告：10 轮修复未解决，展示 summary.history，建议架构讨论
```

**可选：知识辅助**
精度调试循环中，MasterAgent 可通过 `search_knowledge.py --query "pitfalls {相关关键词}" --platform "{PLATFORM}"` 检索陷阱知识辅助定位问题，并将相关条目注入 precision_debugger 的 Task prompt。

**关键约束**：
- MasterAgent 不读 precision_debug_report.md（完整报告），只读 precision_fix_summary.json（摘要）
- 每轮 precision_debugger 是独立上下文，通过 summary.history 了解历史

---

## D8：汇总

向用户汇报以下信息：

1. **生成文件列表**：列出 `{output_dir}/{op_name}/` 下所有生成的文件
2. **流程回顾**：spec → design → implementation → test 各步骤状态
3. **精度测试结果**：verify_result.py 的最终输出
4. **使用命令**：
   ```bash
   # 编译
   cd {output_dir}/{op_name} && bash build.sh

   # 运行
   cd {output_dir}/{op_name} && bash build.sh --run

   # 精度验证（需先 gen_data.py 生成数据）
   cd {output_dir}/{op_name}
   python scripts/gen_data.py
   bash build.sh --run
   python scripts/verify_result.py
   ```
5. **下一步建议**：性能优化、扩展 dtype 支持、移植到完整算子模式等

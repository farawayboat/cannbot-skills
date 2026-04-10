## 执行检查清单

### 知识来源映射（Skills 模式）

| 知识类别 | Skill 路径 |
|---------|-----------|
| API 用法 | `skills/ascendc-api-best-practices/references/` |
| 硬件约束 | `skills/ascendc-npu-arch/references/` |
| 已知陷阱 | `skills/ascendc-precision-debug/references/` |
| Tiling 策略 | `skills/ascendc-tiling-design/references/` |
| 开发规范 | `skills/ascendc-kernel-develop-workflow/references/` |
| 算子模板 | `skills/ascendc-custom-op-template/references/` |
| **API 白名单（首选）** | `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_whitelist.md` (其中 `{platform}` = `950_regbase` 或 `910b_membase`) |
| **API 参考（签名/参数）** | `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_reference.md` 或 `{platform}_api_reference.md` (首选) |
| **API 同步/通信** | `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_sync.md` (SyncAll / Pipe 屏障 / 跨 block 通信) |
| API 签名（兜底） | `$ASCEND_HOME_PATH/include/` (Grep SDK 头文件，仅当知识卡片未覆盖时) |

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

用户发起新算子 Kernel 直调开发请求时，MasterAgent Read 本文件并按 D1-D8 顺序执行。

本文件是 **独立的完整流程**，是 Kernel 直调模式的唯一工作流。

---

## 不执行的 Step（显式禁止）

历史上完整算子流程曾包含下列步骤，在直调模式中 **不执行**：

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
| `kernel_mode` | 用户选择 | `"regbase"` / `"membase"` |
| `PLATFORM` | 由 kernel_mode 决定 | regbase → `950-regbase`，membase → `910b-membase` |
| `invoke_mode` | 固定 | `"direct"` |
| `output_dir` | 三级优先级 | 1. 用户消息中指定的路径 → 2. `config.yaml` 的 `direct_invoke.output_dir` → 3. AskUserQuestion 询问 |

---

## D1：Spec 生成

**输出路径**：`output/{op_name}/`（项目根目录下，**不是** teams/ 目录下）。

**⛔ 旧文件检查**：如果 `output/{op_name}/` 已存在且非空，必须 AskUserQuestion 询问用户："检测到 output/{op_name}/ 已有历史产物，是否清空重新开始？(Y/N)"。用户确认后再继续。

先 `mkdir -p output/{op_name}/knowledge`。Spec 应包含以下字段：`op_name`、`OpName`、`kernel_mode`（regbase/membase）、`target_platform`（ascend910b/ascend950）、输入/输出 tensor 列表（含 name、dtype、shape、format）、数学定义、测试 shape 列表、数值约束（精度容忍度）和可选的参考算子路径。

### 快速通道

如果用户的需求描述已包含以下 6 项关键信息，**跳过信息收集**，直接生成 spec.json 后进入 D2：

1. **平台 + kernel_mode**（ascend950/regbase、ascend910b/membase）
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
2. **输入输出 dtype**：bf16, fp16, fp32 等（可留空由 Agent 推荐）
3. **其他约束**：融合操作、精度要求、性能目标等

**第二批（环境配置 + 补充，3 个问题）**：
4. **UB 非全载模板**：是否需要开发支持 UB 非全载的模板？（可留空，默认不需要）
5. **CANN 环境目录**：默认 `/home/developer/Ascend/cann-9.0.0/`
6. **推理后端**：Claude（推荐）或 GLM

**`kernel_mode` 路由规则**：

| 平台 | `kernel_mode` |
|------|---------------|
| ascend950 | `"regbase"` |
| ascend910b | `"membase"` |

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
2. 门禁检查：`python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name}`
   - 通过 → 展示 spec 概要给用户确认
   - 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

**Gate: post_spec — 执行**

产出：`output/{op_name}/spec.json`

**⛔ 用户确认 spec**：门禁通过后，必须向用户展示 spec 摘要（算子名、平台、输入/输出 dtype、公式、参考算子），等待用户确认后才能进入 D2。

---

## D1.5：设计偏好收集（按需触发）

仅在用户主动提供 design template 时执行。**默认跳过，直接进入 D2。**

触发条件：用户在需求中说"按模板生成 design"、"用这个设计模板"或附上了自定义设计模板。

- 触发时 → 解析模板内容，记录到 `output/{op_name}/user_design_prefs.md`，作为 D2 的设计约束
- 未触发 → 直接进入 D2，AI 全量生成

---

## D2：设计

> **前置检查**：确认 `output/{op_name}/spec.json` 存在且 post_spec gate PASSED。不满足则返回 D1。

主 agent 参考本文件末尾 [附录 A：Design 章节规范](#附录-a-design-章节规范) 中的设计规则执行。

### D2 Step A：资料搜集

**MasterAgent 知识检索（知识注入）：**

**Skills 模式**（`knowledge.mode == "skills"`，默认）：子 Agent 自行 Read 相关 skill references（见知识来源映射表）。

**Repo 模式**（`knowledge.mode == "repo"`）：
```bash
# 硬件约束 + 已知陷阱 + API 索引（设计阶段，budget 4000）
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "hardware constraints pitfalls api {op_name} {op_pattern}" \
    --platform "{PLATFORM}" --budget 4000 \
    --index-path {repo_path}/knowledge_index.json \
    --notes-base {repo_path} \
    > output/{op_name}/knowledge/master_design.md

# 知识卡片（按算子计算模式，budget 3000）
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "{op_pattern} {op_description} tiling knowledge card" \
    --platform "{PLATFORM}" --budget 3000 \
    --index-path {repo_path}/knowledge_index.json \
    --notes-base {repo_path} \
    >> output/{op_name}/knowledge/master_design.md
```
MasterAgent Read `output/{op_name}/knowledge/master_design.md` 后用于设计阶段。


> 变量说明：`PLATFORM = 950-regbase | 910b-membase`（由 D1 确定的 kernel_mode 决定）

**MasterAgent 直接执行以下准备工作（无需 dispatch 子 agent）：**

**工作 1：参考算子源码阅读**（每个 reference_operators 一个）：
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
**执行者**：designer 在内部自行完成（无独立 gatherer agent）
**传入**：
- kernel_mode: {kernel_mode}
**Task prompt**：
```
阅读算子结构规范文档，提取 {kernel_mode} 模式下的文件组织和编码规范要点。
文档路径: skills/ascendc-kernel-dev/references/ 下按平台选择
要求返回: 标准目录结构、关键编码规范、CMakeLists.txt 要点
```

**子 agent P4 — Tiling 策略**：
**执行者**：designer 在内部自行完成（无独立 gatherer agent）
**传入**：
- op_pattern: {op_pattern}
- op_description: {op_description}
- matched_pattern: {matched_pattern}
- PLATFORM: {PLATFORM}
**Task prompt**：
```
检索 Tiling 策略知识，提取与 {op_pattern}（{op_description}）相关的设计要点。

**Skills 模式**：Read 相关 skill references（见知识来源映射表）。

**Repo 模式**：
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "tiling {matched_pattern} {op_pattern} {op_description}" \
    --platform "{PLATFORM}" --budget 3000 \
    --index-path {repo_path}/knowledge_index.json \
    --notes-base {repo_path}

要求返回: 推荐 tiling 策略、UB 内存预算方法、核间分配策略、相关检查项
```

### D2 Step B：设计综合

全部子 agent 返回后：

**Step A：主 agent 写 design 草稿**
汇总卡片内容 + 全部子 agent 摘要 → 写 design.md 草稿（计算流程确定，API 待确认）

**Step B：并行执行**
- **API 查询 agent**（后台 dispatch）：根据 design 草稿的计算流程，从 API 白名单中查找确认可用的硬件指令
  **执行者**：designer 在内部自行完成（无独立 gatherer agent）
  **Task prompt**：
  ```
  根据以下计算需求，从 API 白名单中查找可用的硬件指令。

  计算需求（从 design 草稿提取）：
  {列出 design 草稿中的每个计算步骤}

  查找范围（按优先级）：

  **Skills 模式**：Read 相关 skill references（见知识来源映射表）。

  **Repo 模式**：
  - search_knowledge.py 检索 API 白名单（主查找源）：
    python scripts/fusion_ops/knowledge/search_knowledge.py \
        --query "api whitelist {计算步骤关键词}" \
        --platform "{PLATFORM}" --budget 3000 \
        --index-path {repo_path}/knowledge_index.json \
        --notes-base {repo_path}

  **API 查询优先顺序（重要）**：
  1. 首先查阅 `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_whitelist.md`（`{platform}` = `950_regbase` 或 `910b_membase`）确认 API 是否合法及支持的 dtype
  2. 接着查阅 `{platform}_api_reference.md` 获取完整签名/参数/返回值
  3. 同步/屏障/跨 block 通信类 API 则查 `{platform}_api_sync.md`
  4. 仅当知识卡片未覆盖时，才 Grep / Read 实际 CANN SDK 头文件 `$ASCEND_HOME_PATH/include/`（例如 MatMul/Vec MicroAPI 位于 `basic_api/kernel_*`，同步/内存管理位于对应头文件）作为权威回退源。

  返回每个需求对应的：
  - API 名称 + 完整函数签名（模板参数、关键实参）
  - 支持的 dtype
  - 注意事项（如有）
  - 如果没找到对应 API，明确标注"无硬件指令，需软件实现"
  ```

**Step C：API 查询返回后**
主 agent 把确认的 API 写入 design.md 定稿的计算流程中，格式如：
```
3. ReduceSum → 使用 WholeReduceSum（签名优先查阅 `knowledge_cards/{platform}_api_reference.md`，确认不到再 grep `$ASCEND_HOME_PATH/include/`）
7. rsqrt → 使用 Rsqrt 指令（签名优先查阅 `knowledge_cards/{platform}_api_reference.md`，兜底查阅 `$ASCEND_HOME_PATH/include/` 头文件）
```

### 门禁

`python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}`
- 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

**Gate: post_design — 执行**

产出：`output/{op_name}/design.md`

**⛔ 硬性检查点 1：设计质量自检（必须输出检查结果）**
门禁通过后，MasterAgent 必须对照本文件末尾 [附录 A：Design 规范](#附录-adesign-规范) 的"必须包含的章节列表"逐项检查 design.md，并**向用户输出检查结果表格**：

```
设计质量自检：
✓ §1 基本信息 — 完整
✓ §3 计算流程 — 有 ASCII 数据流图 + API 名称
✓ §6 Tiling 策略 — 有框架选择理由 + TilingKey 表
✓ §13 Smoke Test — 3 个用例（附录 A 要求至少 3 个）
✗ §7 内存估算 — 缺少总 UB 占用 vs 容量对比 → 补充中...
...
```

**自检必须严格对照附录 A 的量化要求**（如 Smoke Test 至少 3 个用例、计算流程必须有 ASCII 图等），不得降低标准。所有章节 ✓ 后才能继续。有 ✗ 的项必须先补充到 design.md 中。

**⚠ 分段开发模式判定（必须执行）**：
自检通过后，MasterAgent 评估是否启用分段开发模式：
1. 计算单元 >= 2（如多个 VF、多个计算函数）→ 启用
2. 单个计算单元较复杂，值得独立验证（如包含多步链式计算）→ 启用
3. 用户明确要求 → 启用

**如果启用**：在 design.md 中追加 `## Kernel Decomposition` 章节（格式见 （见本文件 D4.5 章节））。
**如果不启用**：跳过，不添加该章节。

---

## D2-delegated：委托设计模式

> 仅在 `design_mode == "delegated"` 时执行，替代 D2 全部步骤。

**前置条件**：D1（spec.json）已完成、gate 已通过。

### Step A：并行知识搜集（MasterAgent 执行）

与 inline 模式的 D2 Step A 相同：MasterAgent 直接执行 Read/Grep/search_knowledge 做资料搜集，结果写入 `output/{op_name}/knowledge/`（ref_{ref_op}.md、structure.md、tiling.md 等）。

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
  - output/{op_name}/knowledge/ref_{ref_op}.md
  - output/{op_name}/knowledge/structure.md
  - output/{op_name}/knowledge/tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: direct
design_guidelines_ref: kernel_direct_invoke.md 附录 A（Design 规范）
user_design_prefs_path: output/{op_name}/user_design_prefs.md
""")
```

### Step C：接收结果

MasterAgent 读取 designer 返回的摘要：
- `verdict == PASS` → 向用户展示设计摘要（使用 designer 返回的 design_summary 字段，格式与 D2.6 一致）→ 用户确认后进入 D3
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试

**⛔ 用户确认仍然不可跳过**：即使设计由 designer Agent 完成，MasterAgent 仍必须展示设计摘要并等待用户确认。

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
- knowledge_injection: {knowledge_injection}（**Repo 模式**：MasterAgent 通过 search_knowledge.py 检索并注入��陷阱 + API 约束相关��目；**Skills 模式**：��� Agent 自行 Read skill references）
**知识资源**：**Skills 模式**下子 Agent 自行 Read 相关 skill references（见知识来源映射表）；**Repo 模式**下知识已由 MasterAgent 注入。
**完成判定**：检查 output/{op_name}/cross_review_design.json 的 verdict 字段

产出：`output/{op_name}/cross_review_design.json`

**检查点**：MasterAgent 读取 cross_review_design.json，按 verdict 分流：
- **PASS** → 进入 D2.6 用户确认
- **ISSUES_FOUND（含 error 或 warning）** → 修复流程：
  1. MasterAgent 修复 design.md 中的问题
  2. **必须**重新运行 `gate/check.py --gate post_design`
  3. **必须**重新 dispatch cross_reviewer 验证修复
  4. 重复直到 PASS（最多 3 轮，3 轮后仍 ISSUES_FOUND 则带问题展示给用户决策）

---

## D2.6：用户确认设计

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
  - Cast [来源: SDK头文件]
  - Mul [来源: SDK头文件]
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

- 用户确认 → 进入 D3
- 用户要求修改 → 修改 design.md → 重新 gate_check + cross_review → 重新展示

---

## D3：实施计划（简化版）

> **前置检查**：`output/{op_name}/design.md` + `cross_review_design.json`(PASS) + 用户已确认设计。

主 agent 直接生成 `output/{op_name}/implementation_plan.md`（简化版，仅覆盖直调流程）：

**简化要求**：
- **不分 Phase 1 / Phase 2**：生成单 Task 实施计划
- 单 Task 描述内容：填充 `.asc` 文件中所有 TODO 区域（Section 2 TilingData、Section 3 Kernel Class、Section 4 Kernel Entry、Section 6 main）+ 填充 `scripts/gen_data.py` 和 `scripts/verify_result.py`
- 不需要 `Task N.M` 编号格式

**Gate: post_plan — 跳过**（单 Task 无 Phase 结构，与 gate 的格式检查不兼容）

产出：`output/{op_name}/implementation_plan.md`

---

## D4：骨架生成

> **前置检查**：`output/{op_name}/design.md` 存在、`output/{op_name}/implementation_plan.md` 存在、D2.6 用户确认完成。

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
   | `membase` | `references/templates/direct_invoke/kernel_skeleton/910b_membase.asc.tpl` |

3. **Read 模板，替换占位符，Write 到目标**：
   - `{{op_name}}` → 实际算子名（snake_case）
   - `{{OpName}}` → PascalCase 名
   - `{{npu_arch}}` → 平台对应的 arch 值

   **npu_arch 映射**：

   | kernel_mode | npu_arch |
   |-------------|----------|
   | regbase | `dav-3510` |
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

**判定**：MasterAgent 检查 `output/{op_name}/design.md` 是否包含 `## Kernel Decomposition` 章节。

- **包含** → 进入分段模式（D4.5a-skeleton → D4.5b-fragment → D4.5c-assembly → D6）
- **不包含** → 走原流程 D5（一次性填充 .asc）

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
```

**编译验证**：`cd {output_dir}/{op_name} && bash build.sh`

---

### D4.5b：并行 Fragment 开发与验证

流程：每个 fragment 独立 dispatch 到 implementer，产出独立可编译的 kernel 片段，最后组装到主 .asc 文件。
MasterAgent 并行 dispatch N 个 implementer（phase="fragment"），每个在 `output/{op_name}/fragments/{fragment_name}/` 下创建独立直调项目并验证。

所有 fragment 返回后：全部 PASS → D4.5c；有 FAIL → 报告用户。

---

### D4.5c：Fragment 组装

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

> **注意**：如果 D4.5 判定为分段模式，D5 被跳过（.asc 已由 D4.5a-skeleton + D4.5c-assembly 完成）。

**前置：知识���入准备**（MasterAgent 执行）：

**Skills 模式**（`knowledge.mode == "skills"`，默认）：子 Agent 自行 Read 相关 skill references（见知识来源映射表）。

**Repo 模式**（`knowledge.mode == "repo"`）：知识已由 MasterAgent 在 D2 Step A 通过 search_knowledge.py 检索。
MasterAgent 从检索结果中提取与当前实现相关的条目，直接写入 implementer 的 Task prompt。

**知识注入（MasterAgent 在 dispatch implementer 前准备，仅 Repo 模式��：**
MasterAgent 从 search_knowledge.py 检索���果中提取以下内容，直接写入 implementer 的 Task prompt：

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

**知识参考**：sub-agent 应优先查阅 `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_whitelist.md` / `_api_reference.md` / `_api_sync.md`（`{platform}` 为 `950_regbase` 或 `910b_membase`）确认 API 合法性与签名。仅当知识卡片未覆盖时，才通过 Grep `$ASCEND_HOME_PATH/include/` 下的 CANN SDK 头文件（例如 `kernel_operator_*.h`、`basic_api/kernel_*.h`）作为兜底确认。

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

**Gate: post_compile — 跳过**，改用上述直接二进制检查。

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
- **API 不存在**：stderr 提示 "undefined reference" + 该 API 未在 `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_whitelist.md` 中列出（并兜底 Grep `$ASCEND_HOME_PATH/include/` 确认）（**Repo 模式**下也可用 `search_knowledge.py --query "api whitelist {API_name}" --platform "{PLATFORM}"` 辅助确认）→ 跳过剩余尝试，写入 op_issues.json (severity=blocking, type=api_not_exist) → 主 agent 回退修改设计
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
  **Skills 模式**：子 Agent 自行 Read skill references（见知识来源映射表）。
  **Repo 模式**：knowledge injected by MasterAgent（通过 search_knowledge.py 检索的硬件约束、陷阱、知识卡片相关条目）。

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
**Repo 模式**：精度调试循环中，MasterAgent 可通过 `search_knowledge.py --query "pitfalls {相关关键词}" --platform "{PLATFORM}" --index-path {repo_path}/knowledge_index.json --notes-base {repo_path}` 检索陷阱知识辅助定位问题，并将相关条目注入 precision_debugger 的 Task prompt。
**Skills 模式**：子 Agent 自行 Read 相关 skill references（见知识来源映射表）。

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
5. **下一步建议**：性能优化、扩展 dtype 支持、移植到完整算子模式

---

## 附录 A：Design 规范

> design.md 由 MasterAgent（inline 模式）或 designer agent（delegated 模式）生成。无论哪种模式，都必须满足以下规范。本附录取代原 `references/guidelines/design-guidelines.md`。

### A.1 design.md 必填章节

每份 design.md 必须包含以下 13 个章节，缺一不可：

1. **基本信息**：算子名 / 算子类型 / 目标平台 / kernel_mode / invoke_mode / 依赖 SoC
2. **编程范式**：regbase / membase / dag + 选择理由 + 对应硬件约束
3. **计算流程**：ASCII 数据流图（GM → UB → compute → UB → GM）；每步标注 API/指令与来源；dtype/shape 变化；类型提升/cast 点；多 dtype 路径分别绘制
4. **数值格式**：输入 / 中间 / 输出 dtype；精度敏感算子必须说明量化格式（FP8/INT8 scale 方案）
5. **性能策略**：Full-Load vs 分块判断；UB 占用估算；Reduce 策略（禁止 for+scalar reduce）；向量化 width 选择
6. **Tiling 策略**：框架选择 + 理由；TilingKey 列表（每个 key 对应的 dtype/shape 条件）；TilingData 字段
7. **TilingKey 编码规则**：key 命名规则；bit 分配（如 dtype_in << 8 | dtype_out << 4 | mode）；每个 key 值的含义
8. **Buffer 策略**：每个 TBuf/TQue 的名字、大小公式、复用策略；总 UB 占用 ≤ UB 上限
9. **计算流程（含 API）**：
     - ASCII 数据流图（每一步标 API 名、输入/输出 shape/dtype）
     - 每个 API 的来源（$ASCEND_HOME/include/ 头文件路径，grep 结果）
     - 同步点（MTE2/V/MTE3）说明
10. **Dtype 分发与精度提升**：
      - 每种 dtype 的处理路径
      - fp16/bf16 → fp32 提升点
      - 精度容差建议
11. **尾块处理**：不足 vector length 的尾部如何处理（mask / 单独 kernel / 标量补齐）
12. **边界条件**：零维 / 空输入 / shape 为 1 的退化情况
13. **Smoke Test 用例**：至少 3 个，覆盖 fp16/bf16/fp32 主路径 + 尾块 + 边界
14. **风险项**：已知 pitfall 清单（从 pitfalls_* 知识中挑出与本算子相关的条目）

### A.3 质量量化要求

- §9 计算流程必须有 ASCII 数据流图，不得只有文字描述
- §13 Smoke Test ≥ 3 个用例
- 每个 API 必须有来源标注（不得凭记忆写）
- TilingKey 数量 = dtype 组合数 × 特殊路径数（不能遗漏）
- 内存估算必须给出数字（UB 总量 vs 占用），不得只写"足够"

### 附录 B：参考资源

- `skills/ascendc-kernel-dev/` — AscendC kernel 开发通用技能
- `teams/ascendc-fusion-ops-team/references/templates/` — .asc 模板
- `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_whitelist.md` — API 白名单（首选）
- `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_reference.md` — API 签名/参数说明（首选）
- `teams/ascendc-fusion-ops-team/references/knowledge_cards/{platform}_api_sync.md` — 同步/通信 API（首选）
- `$ASCEND_HOME_PATH/include/` — CANN 头文件（兜底：当上述知识卡片无法回答时，Grep 查询 API 声明/签名/模板参数）
- `docs/` (knowledge) — hardware_*, pitfalls_*, patterns_* 等等

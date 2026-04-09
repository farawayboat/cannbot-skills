# 交互式流程（新建算子）

## 执行 Checklist

每完成一步必须输出完成标记，不得跳过 ⛔ 标记的步骤：

- `[ ] Step 1` — spec.json 生成 + post_spec gate 通过
- `[ ] Step 2.0` — 设计模板（用户选择跳过则标注）
- `[ ] Step 2.1` — design.md 生成 + post_design gate 通过
- `[ ] Step 2.1-QC` — 设计质量自检（输出 ✓/✗ 清单）⛔
- `[ ] Step 2.1.5` — cross review 通过 ⛔
- `[ ] Step 2.1.6` — 展示设计摘要 + 用户确认 ⛔
- `[ ] Step 2.2` — 骨架生成
- `[ ] Step 2.3` — 测试先行
- `[ ] Step 3` — dispatch implementer
- `[ ] Step 4` — 编译验证 + 精度测试
- `[ ] Step 5` — 汇总报告

**每完成一个 Step，必须输出 `[x] StepN — 结果` 标记。**

---

<function_calls>
<invoke name="Bash">
<parameter name="command">cd /mnt/workspace/code/opensource_skill && head -3 teams/ascendc-fusion-ops-team/references/workflows/new_operator.md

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

**第一批（核心参数，6 个问题）**：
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
4. **目标代码仓库**（确认开发模式为"完整算子"后追问）：
   - **A) 官方仓库（默认）**：自动根据算子类别选择 ops-math/nn/cv/transformer
   - **B) 自定义仓库**：从 config.yaml 的 `custom_repos` 中选择已配置的仓库
   - **C) 克隆新仓库**：输入 git URL + 分支名，现场 clone 到 workspace_root 并自动追加到 config.yaml 的 `custom_repos`
   - 选择 A → 沿用现有 category→repo 映射逻辑
   - 选择 B → 列出 `custom_repos` 中所有仓库供用户选择，将选中的仓库路径作为 `repo`
   - 选择 C → AskUserQuestion 收集 git URL 和分支名 → 执行 `git clone -b <branch> <url>` 到 `{workspace_root}/` 下 → 将新仓库追加到 config.yaml 的 `custom_repos` → 将新仓库路径作为 `repo`
   - 选择 B/C 时，spec.json 的 `repo` 字段填写 custom_repos 的 key 值（如 `"my_ops"`）
5. **输入输出 dtype**：bf16, fp16, fp32 等（可留空由 Agent 推荐）
6. **其他约束**：融合操作、精度要求、性能目标等

**第二批（环境配置 + 补充，3 个问题）**：
7. **UB 非全载模板**：是否需要开发支持 UB 非全载的模板？即当单行数据超过 UB 容量时，需要对行内数据进行切分处理。（可留空，默认不需要）
8. **CANN 环境目录**：默认 `/home/developer/Ascend/cann-9.0.0/`
9. **推理后端**：Claude（推荐）还是 GLM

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
**⛔ 必须运行 env_check 脚本并向用户展示实际输出**：

1. 运行 `python scripts/fusion_ops/env_check.py --cann-path {ASCEND_HOME_PATH} --repo {workspace_root}/{repo}`
2. 将脚本输出（PASS/FAIL）原样展示给用户，补充以下信息：
   - NPU 设备：运行 `npu-smi info 2>/dev/null || echo "无 NPU 设备（仅支持编译）"`
   - 算子输出目录：`output/{op_name}/`
   - 模型上下文：`{context_length} tokens`
3. **禁止自行编造检测结果**，必须执行命令并展示真实输出
4. 用 AskUserQuestion 等待用户确认后进入 Step 1.2

# 交互式流程（新建算子）

## 执行 Checklist

每完成一步必须输出完成标记，不得跳过 ⛔ 标记的步骤：

- `[ ] Step 1` — spec.json 生成 + post_spec gate 通过
- `[ ] Step 2.0` — 设计模板（用户选择跳过则标注）
- `[ ] Step 2.1` — design.md 生成 + post_design gate 通过
- `[ ] Step 2.1-QC` — 设计质量自检（输出 ✓/✗ 清单）⛔
- `[ ] Step 2.1.5` — cross review 通过 ⛔
- `[ ] Step 2.1.6` — 展示设计摘要 + 用户确认 ⛔
- `[ ] Step 2.2` — 骨架生成
- `[ ] Step 2.3` — 测试先行
- `[ ] Step 3` — dispatch implementer
- `[ ] Step 4` — 编译验证 + 精度测试
- `[ ] Step 5` — 汇总报告

**每完成一个 Step，必须输出 `[x] StepN — 结果` 标记。**

---

<function_calls>
<invoke name="Bash">
<parameter name="command">cd /mnt/workspace/code/opensource_skill && head -3 teams/ascendc-fusion-ops-team/references/workflows/new_operator.md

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

**第一批（核心参数，6 个问题）**：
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
4. **目标代码仓库**（确认开发模式为"完整算子"后追问）：
   - **A) 官方仓库（默认）**：自动根据算子类别选择 ops-math/nn/cv/transformer
   - **B) 自定义仓库**：从 config.yaml 的 `custom_repos` 中选择已配置的仓库
   - **C) 克隆新仓库**：输入 git URL + 分支名，现场 clone 到 workspace_root 并自动追加到 config.yaml 的 `custom_repos`
   - 选择 A → 沿用现有 category→repo 映射逻辑
   - 选择 B → 列出 `custom_repos` 中所有仓库供用户选择，将选中的仓库路径作为 `repo`
   - 选择 C → AskUserQuestion 收集 git URL 和分支名 → 执行 `git clone -b <branch> <url>` 到 `{workspace_root}/` 下 → 将新仓库追加到 config.yaml 的 `custom_repos` → 将新仓库路径作为 `repo`
   - 选择 B/C 时，spec.json 的 `repo` 字段填写 custom_repos 的 key 值（如 `"my_ops"`）
5. **输入输出 dtype**：bf16, fp16, fp32 等（可留空由 Agent 推荐）
6. **其他约束**：融合操作、精度要求、性能目标等

**第二批（环境配置 + 补充，3 个问题）**：
7. **UB 非全载模板**：是否需要开发支持 UB 非全载的模板？即当单行数据超过 UB 容量时，需要对行内数据进行切分处理。（可留空，默认不需要）
8. **CANN 环境目录**：默认 `/home/developer/Ascend/cann-9.0.0/`
9. **推理后端**：Claude（推荐）还是 GLM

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
**⛔ 必须向用户展示环境检测结果并等待确认**：

展示格式：
```
环境检测结果：
✓/✗ CANN 路径：{cann_home}
✓/✗ 参考算子仓库：{workspace_root}/{repo}
✓/✗ 编译器 ccec：{已安装/未安装}
✓/✗ NPU 设备：{npu-smi 检测结果，无则显示"仅支持编译，不支持运行"}
  算子输出目录：output/{op_name}/
  模型上下文窗口：{context_length} tokens

以上环境是否正确？确认后继续。
```

- 有 FAIL → 展示失败项，询问用户是否需要帮助修复，不得自行跳过
- 全部 PASS → 等待用户确认后进入 Step 1.2

### 上下文策略判定

读取 config.yaml 的 `context.length`（缺失默认 1000000）。会话中用户声明的值覆盖 config.yaml。

- `context_length > 200000` → `design_mode = "inline"`，按现有 Step 2.1 流程执行
- `context_length <= 200000` → `design_mode = "delegated"`，Step 2.1 替换为 Step 2.1-delegated

#### 标准流程

如果用户需求信息不完整：
1. 向用户分批收集关键信息（平台、接口、公式、量化参数、属性、UB 全载/非全载）
2. 主 agent 直接生成 spec.json → output/{op_name}/spec.json
3. 门禁检查：python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name}
   - 通过 → 展示 spec 概要给用户确认
   - 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

### Step 2.0：设计偏好收集（按需触发）— MasterAgent

仅在用户主动提供 design template 时执行。**默认跳过，直接进入 Step 2.1。**

触发条件：用户在需求中说"按模板生成 design"、"用这个设计模板"或附上了 design-template.md 的内容。

- 触发时 → 解析用户附上的模板内容，记录到 `output/{op_name}/user_design_prefs.md`，作为 Step 2.1 的设计约束
- 未触发 → 直接进入 Step 2.1，AI 全量生成

用户模板中填写的内容为硬约束，AI 不得覆盖。详见 design-guidelines.md「用户设计模板集成规则」。

### Step 2.1：算子设计 — MasterAgent 直接执行

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md")，按其规则执行。

#### 2.1a 资料搜集

**MasterAgent 知识检索（知识注入）：**

<!-- 使用 search_knowledge.py 按需检索 -->
```bash
# 硬件约束 + 已知陷阱 + API 索引（设计阶段，budget 4000）
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "hardware constraints pitfalls api {op_name} {op_pattern}" \
    --platform "{PLATFORM}" --budget 4000 \
    > output/{op_name}/knowledge/master_step2_1.md

# 知识卡片（按算子计算模式，budget 3000）
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "{op_pattern} {op_description} tiling knowledge card" \
    --platform "{PLATFORM}" --budget 3000 \
    >> output/{op_name}/knowledge/master_step2_1.md
```
MasterAgent Read `output/{op_name}/knowledge/master_step2_1.md` 后用于设计阶段。

- 算子卡片（参考算子）: `docs/knowledge/notes/operator_cards/{ref_op}.md`（如存在，按需单读，不通过 search_knowledge）

> 变量说明：`PLATFORM = 950-regbase | 910b-membase`（由 Step 1 确定的 kernel_mode 决定，用于 search_knowledge.py --platform 参数）

**并行 dispatch M+2 个子 agent（一条消息全部 dispatch）：**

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

**子 agent P3 — 算子结构规范**：
**调度**：ascendc-fusion-ops-gatherer (sonnet)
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
**调度**：ascendc-fusion-ops-gatherer (sonnet)
**传入**：
- op_pattern: {op_pattern}
- op_description: {op_description}
- matched_pattern: {matched_pattern}
**Task prompt**：
```
阅读 Tiling 策略文档，提取与 {op_pattern}（{op_description}）相关的设计要点。

<!-- NEW: 优先使用 search_knowledge.py 检索 Tiling 知识卡片 -->
<!-- python scripts/fusion_ops/knowledge/search_knowledge.py --query "tiling {op_pattern} {op_description}" --platform "{PLATFORM}" --budget 3000 -->
知识已由 MasterAgent 通过 search_knowledge.py 检索并注入，无需自行读取知识文件。
要求返回: 推荐 tiling 策略、UB 内存预算方法、核间分配策略、相关检查项
```

#### 2.1b 设计

全部子 agent 返回后：

**Step A：主 agent 写 design 草稿**
汇总卡片内容 + 全部子 agent 摘要 → 写 design.md 草稿（计算流程确定，API 待确认）
如果 `output/{op_name}/user_design_prefs.md` 存在，将用户偏好作为设计硬约束注入。用户填写的字段直接采纳，AI 补充的内容标注 `<!-- AI 推荐 -->`。详见 design-guidelines.md「用户设计模板集成规则」。

**Step B：并行执行**
- **API 查询 agent**（后台 dispatch）：根据 design 草稿的计算流程，从 API 白名单中查找确认可用的硬件指令
  **调度**：ascendc-fusion-ops-gatherer (sonnet)
  **Task prompt**：
  ```
  根据以下计算需求，从 API 白名单中查找可用的硬件指令。
  
  计算需求（从 design 草稿提取）：
  {列出 design 草稿中的每个计算步骤，如：bf16→fp32 cast、向量乘法、行内 reduce sum、rsqrt、fp32→fp8_e4m3 量化}
  
  查找范围（按优先级）：
  <!-- NEW: 优先通过 search_knowledge.py 检索 API 信息 -->
  <!-- python scripts/fusion_ops/knowledge/search_knowledge.py --query "{api_query}" --platform "{PLATFORM}" --budget 4000 -->
  知识已由 MasterAgent 通过 search_knowledge.py 检索并注入，无需自行读取知识文件。补充签名细节：
  - docs/knowledge/notes/api_reference/950/api_reference_sync.md 或 docs/knowledge/notes/api_reference/910b/api_reference_sync.md（补充签名细节，按平台选择）
  - docs/knowledge/notes/api_reference/950/api_reference_host.md 或 docs/knowledge/notes/api_reference/910b/api_reference_host.md（补充签名细节，按平台选择）
  
  返回每个需求对应的：
  - API 名称 + 完整函数签名（模板参数、关键实参）
  - 支持的 dtype
  - 注意事项（如有）
  - 如果没找到对应 API，明确标注"无硬件指令，需软件实现"
  ```
- **主 agent 写 implementation_plan.md**（并行，不需要等 API 查询结果）

**Step C：API 查询返回后**
主 agent 把确认的 API 写入 design.md 定稿的计算流程中，格式如：
```
3. ReduceSum → 使用 WholeReduceSum（api_whitelist §X.X，签名：...）
7. rsqrt → 使用 Rsqrt 指令（api_reference_sync.md，签名：...）
```

产出：output/{op_name}/design.md（定稿）

门禁检查：python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}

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

**分段开发模式判定（必须执行）**：
自检通过后，MasterAgent 必须根据 `references/guidelines/kernel-decomposition-guidelines.md` 评估是否启用分段开发模式：
1. 计算单元 >= 2（如 950 多个 VF、910b 多个计算函数）
2. 单个计算单元较复杂，值得独立验证（如包含多步链式计算）
3. 用户显式要求

**如果满足任一条件**：在 design.md 中追加 Kernel Decomposition 章节（格式见 `references/guidelines/kernel-decomposition-guidelines.md`）。
**如果不满足**：不添加该章节，走原有 Phase 2 流程。
自检项必须包含：`分段模式: 是/否（原因：xxx）`

### Step 2.1-delegated：委托设计模式

> 仅在 `design_mode == "delegated"` 时执行，替代 Step 2.1a + 2.1b 全部步骤。

**前置条件**：Step 1（spec.json）已完成、gate 已通过。

#### Step A：并行知识搜集（MasterAgent 执行）

与 inline 模式的 Step 2.1a 相同的知识检索和 gatherer dispatch。搜集结果写入 `output/{op_name}/knowledge/`。

MasterAgent **不 Read 知识文件内容**（节省主上下文），只确认文件已生成。

#### Step B：dispatch designer

**调度**：ascendc-fusion-ops-designer
**传入**：
```
Agent(subagent_type="ascendc-fusion-ops-designer", prompt="""
op_name: {op_name}
spec_path: output/{op_name}/spec.json
knowledge_paths:
  - output/{op_name}/knowledge/master_step2_1.md
  - output/{op_name}/knowledge/gatherer_ref_{ref_op}.md
  - output/{op_name}/knowledge/gatherer_structure.md
  - output/{op_name}/knowledge/gatherer_tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: full
design_guidelines_path: teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
user_design_prefs_path: output/{op_name}/user_design_prefs.md
""")
```

#### Step C：接收结果

MasterAgent 读取 designer 返回的摘要：
- `verdict == PASS` → 进入 Step 2.1.6 用户确认（使用 designer 返回的 design_summary 字段）
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试

**注意**：delegated 模式下 designer 内部已完成 cross-review（Step 2.1.5 等效），MasterAgent 不需要再次 dispatch cross-reviewer。直接进入 Step 2.1.6 用户确认。

---

### Step 2.1.5：设计交叉审查 — cross_reviewer (Sonnet)

> **delegated 模式跳过**：`design_mode == "delegated"` 时，cross-review 已由 designer Agent 内部完成，此步骤跳过。

**⛔ 不可跳过**：所有算子（包括直调模式、简单算子）都必须执行交叉审查。不得自行判断"简单"而跳过。

gate_check 和质量自检通过后，执行设计交叉审查。

**调度**：ascendc-fusion-ops-cross-reviewer
**传入**：
- review_mode: design_review
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- op_issues: output/{op_name}/op_issues.json
- PLATFORM: {PLATFORM}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的陷阱 + API 约束相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
**完成判定**：检查 output/{op_name}/cross_review_design.json 的 verdict 字段

- 产出：`output/<op_name>/cross_review_design.json`
- **检查点**：MasterAgent 读取 cross_review_design.json，按 verdict 分流：
  - **PASS** → 进入 Step 2.1.6 用户确认
  - **ISSUES_FOUND（含 error 或 warning）** → 修复流程：
    1. MasterAgent 修复 design.md 中的问题
    2. 重新运行 gate_check
    3. 重新运行 cross_reviewer
    4. 最多 3 轮，3 轮后仍有问题则展示给用户决策

### Step 2.1.6：用户确认设计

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
  {verdict}: {摘要}

■ 分段开发模式
  {是/否}（原因：{如"4个独立计算阶段" 或 "单VF简单pipeline"}）
  {如果是：Fragment 列表: {fragment_name} × N}

═══════════════════════════════════════════════════
完整设计文档：output/{op_name}/design.md
请查阅完整文档后确认设计方案。确认后进入实施阶段。
```

- 用户确认 → 进入 Step 2.2
- 用户要求修改 → 修改 design.md → 重新 gate_check + cross_review → 重新展示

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

**前置：知识注入准备**（MasterAgent 执行）：
知识已由 MasterAgent 在 Step 2.1a 通过 search_knowledge.py 检索，结果存于 `output/{op_name}/knowledge/master_step2_1.md`，无需再次检索。
MasterAgent 从该检索结果中筛选与当前 Task 相关的条目，直接写入 implementer 的 Task prompt。

**知识注入（MasterAgent 在 dispatch implementer 前准备）：**

<!-- NEW: 从 search_knowledge.py 检索结果中筛选相关条目注入 implementer -->
<!-- MasterAgent Read output/{op_name}/knowledge/master_step2_1.md，按 Task 内容筛选后注入 -->
<!-- 如需补充检索（如 Task 涉及新 API），可追加运行：-->
<!-- python scripts/fusion_ops/knowledge/search_knowledge.py --query "{task_specific_query}" --platform "{PLATFORM}" --budget 2000 -->

MasterAgent 按以下模板注入 implementer 的 Task prompt：

```
## 已知硬件约束
{从 search_knowledge.py 结果提取的关键条目}
{从 search_knowledge.py 结果提取的通用约束}

## 可用 API（已确认）
{从 API 查询 agent 返回结果中提取当前 Task 用到的 API}
{每个 API：签名 + 参数表}

## 必读陷阱
{从 search_knowledge.py 结果中筛选与当前 Task 相关的条目}
{筛选依据：Task 中涉及的 dtype、计算类型、API 名称}

## 知识卡片参考
{从 search_knowledge.py 结果提取的代码模板和已知陷阱}
{从 search_knowledge.py 结果提取的通用技巧（如存在）}
```

注入量目标：~150-250 行。MasterAgent 做筛选，不全量注入。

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
       - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
       - knowledge_injection: {knowledge_injection}（MasterAgent 注入的硬件约束 + API + 陷阱，见上方知识注入模板）
       **知识资源**：知识已由 MasterAgent 注入 Task prompt，无需自行检索。Sub-agent 仅需 Read：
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
         a. 第 1-2 次：dispatch ascendc-fusion-ops-implementer（compile_fix 模式）修复

            **调度**：ascendc-fusion-ops-implementer
            **传入**：
            - task_type: compile_fix
            - phase: 1
            - task_text: {task_text}
            - error_log: {error_log}
            - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
            - design: output/{op_name}/design.md
            - op_issues: output/{op_name}/op_issues.json
            - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
            - knowledge_injection: {knowledge_injection}（MasterAgent 注入的相关陷阱 + API 约束）
            **知识资源**：知识已由 MasterAgent 注入，无需自行检索。Sub-agent 仅需 Read：
            - agents/ascendc-fusion-ops/implementer/950-regbase.md（regbase）或 950-dag.md（dag）

            → MasterAgent 再编译（每次 implementer 修复后都重新编译验证，最多 2 轮）
         b. 第 3 次（仍失败）：升级到 ascendc-fusion-ops-compile-debugger

            **调度**：ascendc-fusion-ops-compile-debugger
            **传入**：
            - phase: 1（只修 host/骨架代码，禁止写 kernel 计算逻辑）
            - error_log: {error_log}
            - code_dir: {workspace_root}/{repo}/{category}/{op_name}/
            - design: output/{op_name}/design.md
            - op_issues: output/{op_name}/op_issues.json
            - fix_state: output/{op_name}/fix_state.md
            - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
            - knowledge_injection: {knowledge_injection}（MasterAgent 注入的相关陷阱 + 硬件约束）
            **知识资源**：知识已由 MasterAgent 注入，无需自行检索。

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
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的 API 白名单相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
**完成判定**：检查 output/{op_name}/spec_review_phase1.json 的 verdict 字段

- 产出：`output/<op_name>/spec_review_phase1.json`
- **检查点**：
  - **PASS** → 进入 Phase 2
  - **DEVIATION** → 调度 ascendc-fusion-ops-implementer（phase=1）修复骨架 → 重新编译 → 重新审查
  - 修复上限 2 次（骨架问题不应反复出现），超过则 STOP

### Step 3.1a-fragment：分段开发模式判定

**前置条件**：Phase 1 编译通过 + Phase 1 骨架审查通过。

**判定**：MasterAgent 检查 `output/{op_name}/design.md` 是否包含 `## Kernel Decomposition` 章节。

- **包含** → 进入分段开发模式（Step 3.1b-skeleton → Step 3.1b-fragment → Step 3.1b-assembly）
- **不包含** → 走原流程 Step 3.1b（Phase 2 直接实现）

---

### Step 3.1b-skeleton：Kernel 骨架生成（分段模式）

**前置条件**：Phase 1 编译通过 + design.md 包含 Kernel Decomposition 章节。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "skeleton"
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- op_issues: output/{op_name}/op_issues.json
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/（invoke_mode="full"）
          或 {output_dir}/{op_name}/{op_name}.asc（invoke_mode="direct"）
- knowledge_injection: {knowledge_injection}

**Task prompt**：
```
请生成 Kernel 骨架（分段开发模式）。

phase: "skeleton"
Spec: output/{op_name}/spec.json
Design: output/{op_name}/design.md（请读取 Kernel Decomposition 章节获取 fragment 列表）
目标: {code_dir 或 .asc 路径}

{knowledge_injection}

要求：
1. 生成完整的 kernel 文件结构（类声明、成员变量、方法签名）
2. 每个 fragment 对应的方法体写 stub，用 // FRAGMENT_STUB: {fragment_name} 标记
3. Process() 方法包含完整的调用序列（CopyIn → Compute_VfXxx → CopyOut 等）
4. Init() 方法包含完整的 buffer 分配和 GlobalTensor 设置
5. 编译必须通过（stub 为空实现即可）
```

**编译验证**（MasterAgent 自行执行）：
- invoke_mode="full": `bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16`
- invoke_mode="direct": `cd {output_dir}/{op_name} && bash build.sh`

编译失败 → implementer 修复（最多 2 轮）→ 升级到 compile-debugger。

---

### Step 3.1b-fragment：并行 Fragment 开发与验证

**前置条件**：骨架编译通过。

**知识注入准备**（MasterAgent 执行）：
MasterAgent 从 design.md 的 Kernel Decomposition 章节提取 fragment 表，为每个 fragment 准备知识注入：
- 从已读的 knowledge 中筛选与该 fragment 的 core APIs 相关的 pitfalls 和硬件约束
- 从 API 查询结果中提取该 fragment 用到的 API 签名

**调度策略**（依赖感知）：

MasterAgent 读取 Kernel Decomposition 的"依赖关系"章节：
- **无依赖**（默认）→ 一条消息内并行 dispatch 所有 fragment
- **有依赖** → 按拓扑层次分批 dispatch：同一层内并行，层间串行。例如 fragment A 依赖 B，则先 dispatch B，B 通过后再 dispatch A

```
# 无依赖时：一条消息并行 dispatch 全部
for each fragment in design.md Kernel Decomposition Fragment Table:
    并行调度 ascendc-fusion-ops-implementer（每个 fragment 一个独立 Agent() 调用）

# 有依赖时：按拓扑层次分批
for each layer in topological_sort(fragments, dependencies):
    并行调度该 layer 内的所有 fragment
    等待全部返回
    有 FAIL → 停止，不 dispatch 下一层

    **调度**：ascendc-fusion-ops-implementer
    **传入**：
    - phase: "fragment"
    - fragment_name: {fragment_name}
    - fragment_type: {type}（data_move / compute）
    - fragment_inputs: {input tensors}
    - fragment_outputs: {output tensors}
    - fragment_apis: {core APIs}
    - fragment_math: {math definition}
    - kernel_mode: {kernel_mode}
    - template_dir: teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/
    - output_dir: output/{op_name}/fragments/{fragment_name}/
    - design: output/{op_name}/design.md
    - spec: output/{op_name}/spec.json
    - op_issues: output/{op_name}/op_issues.json
    - knowledge_injection: {per-fragment knowledge injection}（MasterAgent 已从 search_knowledge.py 结果中筛选）

    **Task prompt**：
    ```
    请开发并验证 fragment: {fragment_name}（分段开发模式）。

    phase: "fragment"
    Fragment: {fragment_name}
    Type: {fragment_type}
    Input: {fragment_inputs}
    Output: {fragment_outputs}
    APIs: {fragment_apis}
    Math: {fragment_math}
    kernel_mode: {kernel_mode}

    模板目录: teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/
    输出目录: output/{op_name}/fragments/{fragment_name}/
    Design: output/{op_name}/design.md
    Spec: output/{op_name}/spec.json

    {knowledge_injection}

    【重要 — Fragment 直调验证】
    1. 在输出目录下创建独立直调项目（.asc + CMakeLists.txt + build.sh + gen_data.py + verify_result.py）
    2. .asc 文件只实现该 fragment 的计算逻辑，自包含 CopyIn/CopyOut
    3. gen_data.py 按 fragment 的 input tensors 生成测试数据
    4. verify_result.py 按 fragment 的 math definition 生成 golden 并对比
    5. 编译并验证：
       python scripts/gen_data.py && bash build.sh && bash build.sh --run && python scripts/verify_result.py
    6. 验证通过后返回成功报告，失败后自行修复（最多 2 轮）
    ```
```

**所有 fragment 返回后**：
- MasterAgent 检查每个 fragment 的结果
- 全部 PASS → 进入 Step 3.1b-assembly
- 有 FAIL → 向用户报告失败的 fragment 及原因，询问是否重试或调整设计

---

### Step 3.1b-assembly：Fragment 组装

**前置条件**：所有 fragment 验证通过。

**调度**：ascendc-fusion-ops-implementer
**传入**：
- phase: "assembly"
- fragments_dir: output/{op_name}/fragments/
- skeleton_path: {骨架代码路径}
- design: output/{op_name}/design.md
- spec: output/{op_name}/spec.json
- invoke_mode: {invoke_mode}
- knowledge_injection: {knowledge_injection}

**Task prompt**：
```
请将已验证的 fragment 组装进 kernel 骨架（分段开发模式）。

phase: "assembly"
Fragments 目录: output/{op_name}/fragments/
骨架路径: {skeleton_path}
Design: output/{op_name}/design.md（Kernel Decomposition 章节有 fragment 列表）
invoke_mode: {invoke_mode}

{knowledge_injection}

【重要 — 组装规则（遵循组装契约）】
1. Read 骨架代码，定位所有 // FRAGMENT_STUB: {fragment_name} 标记
2. 对每个 fragment：Read 其 .asc 文件，提取对应方法体
   - compute 类型：提取 Compute_{FragmentName}() 方法体
   - data_move 类型：提取 CopyIn() 或 CopyOut() 方法体
3. 填入骨架对应 stub 位置（只替换 stub 标记的方法体，不改其他代码）
4. 变量名适配：将 frag_ 前缀变量替换为骨架成员变量名
5. 验证 TilingData 完整性（只检查，不修改 TilingData struct）
6. 不修改 fragment 的核心计算逻辑，不修改 Init/Process/成员变量声明
```

**编译验证**（MasterAgent 自行执行，assembly agent 返回后）：
- invoke_mode="full": `bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16`
- invoke_mode="direct": `cd {output_dir}/{op_name} && bash build.sh`

编译失败 → implementer 修复（最多 2 轮）→ 升级到 compile-debugger。

**编译通过 → 进入 Step 3.1c + 3.2（代码审查），后续流程不变。**

### Step 3.1b：Phase 2 实现（Kernel Implementation，非分段模式）— per-Task 调度循环

> **前置条件**：Step 3.1a-fragment 判定为非分段模式（design.md 无 Kernel Decomposition 章节）。如果是分段模式，此 Step 被跳过，改走 Step 3.1b-skeleton → 3.1b-fragment → 3.1b-assembly。

**前置检查**：MasterAgent 确认 Phase 1 所有 Task 已完成且最后一次编译通过。
如果 Phase 1 有未完成的 Task，不调度 Phase 2，改为处理遗留问题。

**前置：知识注入准备**（MasterAgent 执行）：
知识已由 MasterAgent 在 Step 2.1a 直接 Read，无需运行 knowledge_match.py。
MasterAgent 复用 Step 3.1a 的知识注入模板，按 Phase 2 Task 内容筛选相关条目。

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
       - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
       - knowledge_injection: {knowledge_injection}（MasterAgent 注入的硬件约束 + API + 陷阱，见 Step 3.1a 知识注入模板）
       **知识资源**：知识已由 MasterAgent 注入 Task prompt，无需自行检索。Sub-agent 仅需 Read：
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
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的陷阱 + API 约束相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
**完成判定**：检查 output/{op_name}/cross_review_code.json

**调度 2**：ascendc-fusion-ops-spec-reviewer (sonnet)
**传入**：
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- op_issues: output/{op_name}/op_issues.json
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的结构规范 + 陷阱 + API 白名单条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
**完成判定**：检查 output/{op_name}/spec_review.json

**调度 3**：ascendc-fusion-ops-validator (sonnet)
**传入**：
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- target_soc: {target_soc}
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的陷阱相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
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
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的 API 白名单 + 陷阱 + API 签名，按 deviation 涉及的主题筛选）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
**完成判定**：检查 output/{op_name}/spec_fix_report.json

### Step 4.1：静态检查 — validator (Sonnet)

**调度**：ascendc-fusion-ops-validator (sonnet)
**传入**：
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- target_soc: {target_soc}
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的陷阱相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。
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
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的硬件约束 + 陷阱相关条目）
**知识资源**：知识已由 MasterAgent 注入，无需自行检索。Sub-agent 仅需 Read：
- skills/ascendc-ttk/references/ttk_guide.md
- docs/knowledge/notes/knowledge_cards/operator_classification_common.md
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

**知识注入（MasterAgent 在 dispatch debugger 前准备）：**

<!-- NEW: 使用 search_knowledge.py 检索 pitfalls + hardware（调试阶段全量注入）-->
```bash
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "precision pitfalls hardware constraints {op_name} {op_pattern}" \
    --platform "{PLATFORM_SUFFIX}" \
    --budget 8000 \
    --index-path docs/knowledge/knowledge_index.json \
    --notes-base docs/knowledge \
    --sources-json output/{op_name}/knowledge/sources.json \
    --agent precision_debugger --stage step4_6 \
    > output/{op_name}/knowledge/precision_debugger_step4_6.md
```
MasterAgent Read `output/{op_name}/knowledge/precision_debugger_step4_6.md`，全量注入 precision_debugger 的 Task prompt。

MasterAgent 按以下模板注入 precision_debugger 的 Task prompt：

```
## 已知陷阱（全文）
{从 search_knowledge.py 结果提取的 pitfalls 全文}

## 硬件约束
{从 search_knowledge.py 结果提取的 hardware 全文}

## 当前算子使用的 API
{从 design.md 提取的 API 列表及签名}

## 知识卡片（相关模式）
{从 search_knowledge.py 结果提取的知识卡片全文}
```

调试阶段 pitfalls 全量注入（~300 行），不做筛选。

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
  - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
  - knowledge_injection: {knowledge_injection}（MasterAgent 全量注入的陷阱 + 硬件约束 + API，见上方模板）
  **知识资源**：知识已由 MasterAgent 注入，无需自行检索。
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
  - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
  - knowledge_injection: {knowledge_injection}（MasterAgent 注入的硬件约束 + 陷阱条目）
  **知识资源**：知识已由 MasterAgent 注入，无需自行检索。Sub-agent 仅需 Read：
  - skills/ascendc-ttk/references/ttk_guide.md
  **完成判定**：检查 output/{op_name}/precision_report.json（必须含 preflight/postverify/provenance 字段）
  产出 → output/{op_name}/precision_report.json

  # 6. MasterAgent 读 precision_report.json
  if report.success == true:
    向用户报告：精度修复成功

    # 知识回流（调试修复成功后自动执行）
    如果 `output/{op_name}/op_issues.json` 存在：
    ```bash
    python scripts/fusion_ops/knowledge/reflux.py \
      --op-issues output/{op_name}/op_issues.json \
      --platform {PLATFORM_SUFFIX} \
      --op-name {op_name} \
      --notes-dir docs/knowledge/notes \
      --index-path docs/knowledge/knowledge_index.json
    ```
    回流结果汇报给用户后继续流程 → 进入 Step 5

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

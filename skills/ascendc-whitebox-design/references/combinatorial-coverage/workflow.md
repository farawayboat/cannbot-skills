# Combinatorial Coverage Pytest Test Generation Workflow

## 流程全景

```
Step 0  用户输入算子名称、描述文档路径（可选，默认算子仓自动查找）、目标平台（可选，默认 ascend950）、
        输出目录（可选）、用例数上限（可选，默认 2000）
            │
Step 1  参数定义 (s1_参数定义.yaml)
            │
Step 2  约束定义 (s2_约束定义.yaml)
         ├─ Step 2.1  脚本生成隐式约束 → s2（基础版）
         ├─ Step 2.2  子 agent 提取显式约束 + dimensions 传递约束 + is_valid() 规则
         ├─ Step 2.3  主 agent 合并 + 审核完整性 → s2（完整版）
         └─ Step 2.4  校验脚本 validate_constraints.py（结构 + 语义完整性）
            │
Step 3  参数关系拓扑图构建 (s3_参数关系拓扑图.yaml)
            │
Step 4  子 agent 编写用例生成脚本 (gen_{operator}_cases.py) → 输出 cases.json
            │
Step 5  子 agent 编写独立 pytest 脚本 (test_{operator}.py)，读取 cases.json
            │
Step 6  多类别覆盖率校验（子 agent 执行）→ 综合覆盖率报告（A 参数组合 / B 值域 / C Shape 规模）
                ├─ ALL PASS（A ≥ 95%, B ≥ 80%, C ≥ 80%）→ 合格
                └─ 任一 FAIL → 列出各类别缺失项 → 修补 s3 → 回到 Step 4
```

---

## Step 0：输入收集

从用户消息中提取以下信息。所有未在用户消息中显式提供的项，无论有无默认值，都要**一次性问完**；可选项展示默认值供确认：

- **算子名称**（必选）
- **描述文档路径**（可选，默认算子仓自动查找）
  - 未提供时，根据算子名称在 ops-nn/ops-math/ops-transformer/ops-cv 等算子仓中自动搜索
  - 搜索失败则提示用户手动指定路径
  - 文档格式不固定（.md/.txt/.pdf 等），但必须包含输入/输出/属性间约束信息
- **目标平台**（可选，默认 ascend950）
  - ascend910b：48 核, 192KB UB
  - ascend950：64 核, 240KB UB
- **输出目录**（可选，运行时由用户指定，所有产出物写入该目录，默认为该skill目录下 result/combinatorial-coverage/operator_name/，即 .opencode/skills/ascendc-whitebox-design/result/combinatorial-coverage/{operator_name}/）
- **用例数上限**（可选，默认 2000）
  - 控制笛卡尔积规模，超限时通过减少 Level 0 因子候选值来降低组合数
  - 典型值：简单算子 500~2000，复杂算子（可选参数多）800~2000
- **其他算子描述文件**（可选）
  - 用户自定义的额外描述文件，用于补充或替代已知信息源（def.cpp / aclnn md / IR proto.h）
  - 可提取的信息范围：参数命名、dtype/format、约束条件等
  - 需要用户提供路径信息，未提供时跳过

### 文档查找策略

1. 用户显式提供路径 → 直接使用
2. 用户未提供 → 根据 operator_name 在算子仓中自动搜索
3. 自动搜索失败 → 提示用户手动指定路径
4. **严格匹配算子名**：搜索时必须严格匹配算子名称对应的目录路径。
   - 允许大小写差异（如 `addrmsnorm` 匹配 `AddRmsNorm`），但**禁止匹配添加了额外字母/词缀的变体算子名**
   - 示例：搜索 `addrmsnorm` 时，允许匹配 `add_rms_norm/`，但必须排除 `inplace_add_rms_norm/`、`add_rms_norm_quant/`、`add_rms_norm_cast/`、`add_rms_norm_dynamic_quant/` 等
   - 匹配策略：将算子名转为 snake_case 后，要求目录名 **精确等于** 该 snake_case 形式，不得包含额外前缀或后缀

### 文档校验

读取文档后检查是否包含以下必要信息，缺失时提示用户补充：

| 必要信息 | 说明 |
|---------|------|
| 输入参数 | 算子支持的输入 Tensor/Scalar 及其类型 |
| 输出参数 | 算子的输出 Tensor 及其类型 |
| 参数间约束 | 输入/输出/属性之间的依赖关系（如类型推导、形状约束等） |

### 参数确认

所有信息收集并确认后，展示完整参数：

> "即将为 {算子名称} 生成组合覆盖测试用例：
> - 算子名称：{算子名称}
> - 描述文档：{文档路径}
> - 目标平台：{platform}
> - 输出目录：{输出目录}
> - 用例数上限：{max_cases}
>
> 目标平台 {platform}，将使用 {核数} 核、{UB}KB UB。结果输出到 {输出目录}。如需修改核数、UB 大小，或有额外特殊条件需添加，请告知。确认后开始解析文档。"

```
收集缺失项（一次性问完）
  → 等用户回复
  → 展示完整参数声明
  → 等用户确认后进入 Step 1
```

---

## Step 1：参数定义

**详细指南**：参考 [S1_param_definition_prompt.md](prompt/S1_param_definition_prompt.md)

**产出物**：`s1_参数定义.yaml`

**规范**：参考 [parameter-definition.md](parameter-definition.md)

**校验脚本**：`scripts/combinatorial-coverage/validate_param_def.py`

**主 agent 自检清单**：参考 [step-checklist.md](step-checklist.md#step-1参数定义)

---

## Step 2：约束定义

**产出物**：`s2_约束定义.yaml`、`is_valid() 规则文档`（供 Step 4 使用）

**规范**：参考 [constraint-extraction.md](constraint-extraction.md)

**子 agent prompt 模板**：参考 [S2_explicit_constraints_prompt.md](prompt/S2_explicit_constraints_prompt.md)

**脚本**：
- `scripts/combinatorial-coverage/generate_implicit_constraints.py` — 生成隐式约束（Step 2.1）
- `scripts/combinatorial-coverage/validate_constraints.py` — 校验 s2（Step 2.4）

**子 agent 调用要点**：
- 主 agent 将 [S2_explicit_constraints_prompt.md](prompt/S2_explicit_constraints_prompt.md) 中的占位符替换为实际路径后，通过 Task 工具（`subagent_type: "general"`）派发
- 子 agent 返回**显式约束 YAML 片段**（含 C-TYPE/C-SHAPE/C-DIM/C-COND 等）和 **is_valid() 规则文档**
- is_valid() 规则文档记录无法通过 DAG 推导链表达的跨因子互斥规则，需保存供 Step 4 gen 脚本使用

**主 agent 自检清单**：参考 [step-checklist.md](step-checklist.md#step-2约束定义)

---

## Step 3：参数关系拓扑图构建

```
Step 3.1  脚本解析 s1 + s2 → 构建有向无环图（DAG）
            - 节点 = factors 中的因子
            - 有向边 = 显式约束（implicit: true 的约束不创建边）
            - conditional（所有动作类型）、convertible 不创建边
Step 3.2  拓扑排序 → 分层
            - Level 0: 入度为 0（可独立采样的锚点因子）
            - Level N: 依赖 Level 0~N-1 的因子（需推导）
Step 3.3  从 s1 提取 candidates，生成 s3_参数关系拓扑图.yaml
Step 3.4  运行校验脚本 validate_topology.py
            - 仅校验 s3 新增字段（level, sampling, candidates, shape_spec）
            - 校验 DAG 层级一致性（source level < target level）
            - 校验采样配置（sampling_config）
            - 不重复 Step 2.4 已校验的内容（YAML 结构、因子/约束基础字段、环检测等）
```

**产出物**：`s3_参数关系拓扑图.yaml`

**脚本**：
- `scripts/combinatorial-coverage/build_topology.py` — s1+s2 → s3（Step 3.1-3.3）
- `scripts/combinatorial-coverage/validate_topology.py` — 校验 s3（Step 3.4）

**核心价值**：
- s3 是整个管线的**单一事实来源**
- 为 Step 4 用例生成提供**采样顺序**（按 Level 逐层赋值）
- 标识**独立采样因子**（Level 0）与**推导因子**（Level N+）及其推导链路

**主 agent 自检清单**：参考 [step-checklist.md](step-checklist.md#step-3拓扑图构建)

---

## Step 4：用例生成脚本编写

**子 agent prompt 模板**：参考 [S4_gen_script_prompt.md](prompt/S4_gen_script_prompt.md)

**产出物**：`gen_{operator}_cases.py` → 执行后生成 `cases.json`

**数据源**：仅 `s3_参数关系拓扑图.yaml`（不读 s1、aclnn md、doc/ 报告）

**主 agent 流程**：
- 读取 S4 prompt 模板原文（`references/combinatorial-coverage/prompt/S4_gen_script_prompt.md`）
- 仅替换模板中明确定义的占位符（`{s3_path}`, `{value_ranges_path}`, `{operator}`），**不得对模板内容进行转述、摘要或精简**
- 将**完整的、替换后的模板原文**作为 Task 工具的 prompt 派发给子 agent（`subagent_type: "general"`）
- **禁止**：主 agent 自行编写 prompt、选择性传递规则、省略模板中的示例/禁止项/检查清单
- 审核子 agent 返回的脚本完整性
- 执行脚本 → cases.json

**主 agent 自检清单**：参考 [step-checklist.md](step-checklist.md#step-4用例生成脚本编写)

---

## Step 5：编写独立 pytest 脚本

**子 agent prompt 模板**：参考 [S5_test_script_prompt.md](prompt/S5_test_script_prompt.md)

**产出物**：`test_{operator}.py`

**数据源**：`cases.json` + 算子 aclnn md（用于 golden reference 公式）

**主 agent 流程**：
- 读取 S5 prompt 模板原文（`references/combinatorial-coverage/prompt/S5_test_script_prompt.md`）
- 仅替换模板中明确定义的占位符（`{cases_json_path}`, `{aclnn_md_path}`, `{s2_path}`, `{operator}`），**不得对模板内容进行转述、摘要或精简**
- 将**完整的、替换后的模板原文**作为 Task 工具的 prompt 派发给子 agent（`subagent_type: "general"`）
- **禁止**：主 agent 自行编写 prompt、选择性传递规则、省略模板中的示例/禁止项/检查清单
- 审核脚本后执行验证（syntax → test_basic → test_precision → test_precision_npu）

**主 agent 自检清单**：参考 [step-checklist.md](step-checklist.md#step-5pytest脚本编写)

---

---

## Step 6：多类别覆盖率校验

**子 agent prompt 模板**：参考 [S6_coverage_prompt.md](prompt/S6_coverage_prompt.md)

**三类别覆盖率**：

| 类别 | 测量什么 | 公式 | 阈值 |
|------|---------|------|------|
| A. 参数组合 | 枚举因子的有效取值组合是否被完整遍历 | M_A / N_A × 100% | ≥ 95% |
| B. 值域覆盖 | s3 定义的 value_range 边界类别是否被采样 | M_B / N_B × 100% | ≥ 80% |
| C. Shape 规模 | 小/中/大张量规模在每个 context 是否都有覆盖 | M_C / N_C × 100% | ≥ 80% |

- A 类参与排列的因子：dtype、dimensions、exist、format、enum attribute（有限离散值）
- B 类按值域类别分类：positive/negative/cross_zero/zero/point/inf/neg_inf/nan
- C 类按 shape 总元素数分三级：S(<1000) / M(1000~100000) / L(>100000)

**报告开头必须包含 Context 声明段**：列出 L0 输入参数枚举、context 锚点参数及其排序、自由因子、被锁因子。

**主 agent 流程**：
```
Step 6.1  主 agent 准备子 agent prompt：
            - 替换 {s3_path}、{cases_path}、{operator}、{operator_dir}、{report_path} 占位符
            - subagent_type = "general"
Step 6.2  子 agent 生成/验证 cases_tool.py → 读取 s3 → 分析因子结构
            - 识别枚举因子、L0/derive 分离
            - 识别 context 锚点参数（支持多 L0 输入，按 s3 定义顺序排列）
            - 输出 Context 声明段
            - 对每个 context 推导因子锁定状态和自由因子
            - 计算 N_A（s3 约束直推）、N_B（value_range 类别统计）、N_C（context×3）
Step 6.3  子 agent 获取实际覆盖数：
            - A 类：cases_tool.py filter → 自由因子快照去重 → M_A
            - B 类：一次性脚本读取 cases.json value_range 分类 → M_B
            - C 类：一次性脚本读取 cases.json shape 规模分类 → M_C
Step 6.4  生成综合报告（写入 {operator_dir}/s6_覆盖率报告.md），主 agent 判定结果：
            ├─ A ≥ 95% 且 B ≥ 80% 且 C ≥ 80% → ALL PASS → 合格
             └─ 任一类别不达标 → FAIL → 列出各类别缺失项：
                ├─ 缺失根因在 s3（如 value_range 候选不全、context 定义错误）→ 修补 s3 → 回到 Step 4
                └─ 缺失根因在 s2（如约束遗漏导致非法组合未被过滤、C-DIM 缺失导致维度推导错误）→ 回退 Step 2 修正约束 → 重跑 Step 3 → Step 4 → Step 6
```

**产出物**：`s6_覆盖率报告.md`（综合覆盖率报告，写入算子结果目录）

---

## 文件依赖图

```
validate_param_def.py (已有)
          │
          ▼
generate_implicit_constraints.py (已有) ──→ s2_约束定义.yaml（基础版）
                                                   │
                                         Step 2.2  │ 子 agent 提取显式约束
                                                   │   （含 C-DIM dimensions 传递约束）
                                                     │   （参考 S2_explicit_constraints_prompt.md）
                                         Step 2.3  │ 主 agent 合并 + 审核
                                                   ▼
validate_constraints.py ◄── s2_约束定义.yaml（完整版）
  (含结构校验 + 因子类型值合法性 + 约束类型字段完整性
   + DAG 环检测 + 隐式约束完整性 + dimensions 传递性检查)
          │
          ▼
build_topology.py (已有) ──→ s3_参数关系拓扑图.yaml
         │
         ▼
validate_topology.py ◄─── 校验 s3 拓扑特性
  (仅校验 s3 新增字段: level/sampling/candidates/shape_spec
   + DAG 层级一致性 + 覆盖完整性 + sampling_config)
         │
         ▼
┌───────────────────────────────────────────────┐
│  gen_{op}_cases.py (子 agent 生成) ──→ cases.json │
│    ↑ is_valid() 规则来自 Step 2.3 子 agent       │
│                                                    │
│  test_{op}.py (子 agent 生成) ◄── 读取 cases.json  │
│       │                                             │
│       ▼                                             │
│  pytest test_{op}.py                               │
└───────────────────────────────────────────────┘
          │
          ▼
Step 6: 子 agent 生成 cases_tool.py + 读取 s3 + cases.json
         → 计算多类别覆盖率（A 参数组合 + B 值域 + C Shape 规模）
         ├─ ALL PASS（A ≥ 95%, B ≥ 80%, C ≥ 80%）→ 合格
         └─ 任一 FAIL → 列出各类别缺失项 → 修补 s3 → 回到 Step 4
```

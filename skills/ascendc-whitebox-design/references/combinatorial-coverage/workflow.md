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
Step 4  主 agent 编写用例生成脚本 (gen_{operator}_cases.py) → 输出 cases.json
            │
Step 5  子 agent 编写独立 pytest 脚本 (test_{operator}.py)，读取 cases.json
            │
Step 6  多类别覆盖率校验（子 agent 执行）→ 综合覆盖率报告（A 参数组合 / B 值域 / C Shape 规模）
                ├─ ALL PASS（A ≥ 95%, B ≥ 80%, C ≥ 80%）→ 合格
                └─ 任一 FAIL → 列出各类别缺失项 → 修补 s3 → 回到 Step 4
```

---

## 全局规则

所有 Step 强制生效。完整规则见 [global-rules.md](global-rules.md)。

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
   - 搜索路径模式：`{仓名}/*/算子名/`，仓名限定为 `ops-nn`、`ops-cv`、`ops-math`、`ops-transformer`
   - 即依次搜索以下路径（`算子名` 为 snake_case 形式，例如 `add_rms_norm`）：
     - `ops-nn/*/add_rms_norm/`
     - `ops-cv/*/add_rms_norm/`
     - `ops-math/*/add_rms_norm/`
     - `ops-transformer/*/add_rms_norm/`
   - 找到任一匹配即停止，未找到则提示用户手动指定路径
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

所有信息收集并确认后，**必须使用 `question` 工具**向用户展示完整参数并等待确认，禁止跳过问询直接进入后续步骤。

`question` 工具调用要求：
- **header**：`"确认参数信息"`
- **question**：展示完整参数声明（算子名称、描述文档路径、目标平台及核数/UB大小、输出目录、用例数上限）
- **options**：
  - `"确认，开始执行"` — 参数无误，按以上配置开始生成
  - `"需要修改"` — 部分参数需要调整

> 即将为 {算子名称} 生成组合覆盖测试用例：
> - 算子名称：{算子名称}
> - 描述文档：{文档路径}
> - 目标平台：{platform}（{核数} 核, {UB}KB UB）
> - 输出目录：{输出目录}
> - 用例数上限：{max_cases}
>
> 如需修改核数、UB 大小，或有额外特殊条件需添加，请告知。确认后开始解析文档。

**"需要修改"分支处理**：

当用户选择"需要修改"时，**必须**使用 `question` 工具（`multiple: true`）列出所有可修改参数供用户多选，每个 option 需包含参数名及当前值。示例：

- **header**：`"选择需要修改的参数"`
- **multiple**：`true`
- **options**：
  - `"目标平台（当前：{platform}）"` — description 列出可选平台及其核数/UB
  - `"输出目录（当前：{输出目录}）"` — description 提示可指定自定义路径
  - `"用例数上限（当前：{max_cases}）"` — description 提示典型值范围
  - `"其他特殊条件"` — description 提示可添加额外约束或测试需求

用户多选后，针对所选参数**逐一收集新值**（可合并为一次 `question` 调用），收集完成后重新展示完整参数声明并再次等待用户确认。循环直到用户选择"确认，开始执行"。

```
收集缺失项（一次性问完，使用 question 工具）
  → 等用户回复
  → 展示完整参数声明（使用 question 工具）
  ├─ 用户选择"确认，开始执行" → 进入 Step 1（禁止在用户确认前执行任何文件操作）
  └─ 用户选择"需要修改" → 多选列出可修改参数 → 收集新值 → 重新展示完整参数声明 → 再次确认
```

---

## Step 1：参数定义

**详细指南**：参考 [S1_param_definition_prompt.md](prompt/S1_param_definition_prompt.md)

**产出物**：`s1_参数定义.yaml`

**规范**：参考 [parameter-definition.md](parameter-definition.md)

**校验脚本**：`scripts/combinatorial-coverage/validate_param_def.py`

**主 agent 自检清单**：参考 [S1_param_definition_prompt.md](prompt/S1_param_definition_prompt.md#自检清单)

---

## Step 2：约束定义

**子 agent prompt 模板**：参考 [S2_constraint_definition_prompt.md](prompt/S2_constraint_definition_prompt.md)

**参考资料**：
- [dependency-yaml-spec.md](dependency-yaml-spec.md) — 约束类型字段定义和示例

**产出物**：`s2_约束定义.yaml`、`is_valid() 规则文档`（供 Step 4 使用）

**主 agent 流程**：
- 读取 S2 prompt 模板原文（`references/combinatorial-coverage/prompt/S2_constraint_definition_prompt.md`）
- 仅替换模板中明确定义的占位符（`{s1_path}`, `{aclnn_md_path}`, ...），**不得对模板内容进行转述、摘要或精简**
- 将**完整的、替换后的模板原文**作为 Task 工具的 prompt 派发给子 agent（`subagent_type: "general"`）
- **禁止**：主 agent 自行编写 prompt、选择性传递规则、省略模板中的示例/禁止项/检查清单
- 审核子 agent 返回的 s2 产出物

**主 agent 派发前检查**：
- prompt 为 S2 模板**原文**替换占位符后的完整内容，未经过转述/摘要
- 替换后的 prompt 中 `{xxx}` 占位符已全部替换，无残留

**主 agent 自检清单**：参考 [S2_constraint_definition_prompt.md](prompt/S2_constraint_definition_prompt.md#自检清单)

---

## Step 3：参数关系拓扑图构建

**脚本**：
- `build_topology.py` — 读取 s1 + s2，构建 DAG + 拓扑排序 + 提取 candidates，输出 s3

```
python build_topology.py <s1.yaml> <s2.yaml> <s3_output.yaml> --max-cases {max_cases} --seed {seed}
```

- `--max-cases`：Step 0 的用例数上限（默认 2000）
- `--seed`：随机种子（默认 42）

**校验**：
- `validate_topology.py` — 5 项检查（s3 因子字段 + 层级一致性 + 覆盖完整性 + 采样配置 + 笛卡尔积规模预警）

**产出物**：`s3_参数关系拓扑图.yaml`

**主 agent 自检清单**：参考 [step-checklist.md](step-checklist.md#step-3拓扑图构建)

---

## Step 4：用例生成脚本编写

**参考规范**：[S4_gen_script_prompt.md](prompt/S4_gen_script_prompt.md)

**产出物**：`gen_{operator}_cases.py` → 执行后生成 `cases.json`

**上下文**：主 agent 已持有 s1、s3、is_valid_rules、global-rules（Steps 0-3 产物），无需重新读取。

**主 agent 流程**：
- 参考 S4 规范中的文件结构要求和输出格式
- 根据 s3 因子/约束 + s1 参数类型 + is_valid_rules 兜底规则，编写 gen 脚本
- 执行 `python gen_{operator}_cases.py` 生成 cases.json
- 如遇语法/运行错误，修复后重新执行
- 最精校验（见 step-checklist）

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
                                     Step 2 子 agent:
                                       2.2 提取显式约束（含 C-DIM）
                                       2.3 合并约束
                                               │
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
│  gen_{op}_cases.py (主 agent 生成) ──→ cases.json │
│    ↑ is_valid() 规则来自 Step 2                    │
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

# Step 2 约束定义 — Prompt 指南

> 主 agent 通过 Task 工具派发子 agent 执行。子 agent 完成 Step 2.1~2.4 全部流程。

{global_rules}

## 任务目标

从 s1 参数定义和算子描述文档中提取参数间依赖关系，生成完整的 s2 约束定义 YAML。

## 输入文件

### 1. s1_参数定义.yaml
路径: {s1_path}

### 2. 算子描述文档
路径: {aclnn_md_path}

### 3. 其他补充信息源（可选）
- def.cpp: {def_cpp_path}
- IR proto.h: {proto_h_path}
- 其他描述文件: {extra_doc_paths}

### 4. 约束规范
路径: {dependency_yaml_spec_path}

所有约束类型的字段定义和示例，必须严格遵守此规范。

## 执行流程

```
Step 2.1  调用 generate_implicit_constraints.py → s2（基础版，仅含 factors + implicit constraints）
Step 2.2  从描述文档提取显式约束 + dimensions 传递约束 + is_valid() 规则
Step 2.3  合并显式约束到 s2 → s2（完整版）+ 保存 is_valid() 规则文档
Step 2.4  调用 validate_constraints.py 校验 s2（失败则修正后重新校验）
```

---

## Step 2.1：脚本生成隐式约束

调用 Bash 运行脚本：

```bash
python {generate_script_path} {output_dir}/s1_参数定义.yaml {output_dir}/s2_约束定义.yaml
```

**通用规则**（脚本自动执行）：

| 规则 | 触发条件 | 生成约束 |
|------|---------|---------|
| shape 依赖 dimensions | `type: Tensor` + `io_type: input` + 有 `dimensions` | `{param}.shape` ← `calculate` from `{param}.dimensions` |
| value_range 依赖 dtype | `type: Tensor` + `io_type: input` + `dtype_with_ranges` | `{param}.value_range` ← `calculate` from `{param}.dtype` |
| value 依赖 value_range | `type: Scalar` 或 `type: Attribute` + `is_enum: false` + 有 `value_range` | `{param}.value` ← `calculate` from `{param}.value_range` |

脚本不读描述文档，仅从 s1 结构中推导。脚本内置 `self_check()` 函数，非零退出码需排查。

产出：`{output_dir}/s2_约束定义.yaml`（基础版）。

---

## Step 2.2：提取显式约束

读取 s2 基础版和算子描述文档，提取所有参数间的显式约束。

从描述文档中提取以下类型的显式约束：

### B1. 类型约束（C-TYPE-*）
提取类型推导关系，如：
- 输出 dtype 由哪个输入决定
- 多个输入之间 dtype 必须一致
- Attribute 值到 dtype 的映射

### B2. 形状约束（C-SHAPE-*）
提取形状推导关系，如：
- 输出 shape = 输入 shape
- 输出 shape = 输入 shape[:-1]
- 辅助参数 shape 最后一维 = 主参数 shape 最后一维（用 match 类型）

### B2 附：dimensions 传递约束（C-DIM-*）【必须提取】

**关键规则**：对于每条形状约束（C-SHAPE-*），必须同时提取对应的 dimensions 约束：

| shape 约束 expression | 蕴含的 dimensions 约束 | expression |
|----------------------|----------------------|------------|
| `sources[0]`（形状完全相等） | target.dimensions = source.dimensions | `sources[0]` |
| `sources[0][:-1]`（去尾切片） | target.dimensions = source.dimensions - 1 | `sources[0] - 1` |
| `match` 类型（特定维度相等） | 通常无直接 dimensions 约束 | 跳过 |

**示例**：
```yaml
# 如果有 C-SHAPE: x1.shape → x2.shape, expression="sources[0]"
# 则必须同时生成：
- id: C-DIM-001
  type: calculate
  sources: [x1.dimensions]
  target: x2.dimensions
  expression: sources[0]
  description: x2.dimensions与x1.dimensions保持一致
```

对于 `sources[0][:-1]` 去尾切片，expression 为 `sources[0] - 1`（如 scale1.dimensions = x1.dimensions - 1）。

### B3. 条件/存在性约束（C-COND-*）
提取可选参数之间的依赖关系，如：
- A 不存在时 B 不能单独存在（conditional + set_na）
- A 存在时 C 的 shape 必须满足某条件（conditional + require）

### B2.5 条件推导约束（conditional_derive）

当目标因子在不同条件下有不同推导规则时使用。与 conditional（set_na/require/ignore）不同，conditional_derive 的 then/else 分支各包含一条完整的推导规则（sources + expression），gen 脚本运行时根据条件选择分支执行。

字段定义和完整示例见约束规范（输入文件 4）"条件推导约束 (conditional_derive)" 段。

**关键规则**：顶层 `sources` 必须是 then.sources ∪ else.sources 的并集（用于 DAG 建边和因子引用校验）。gen 脚本执行推导时读取 then/else 子结构中的 sources 和 expression，不使用顶层 sources。

### B4. 广播约束（C-BCAST-*）
提取广播兼容性约束（如有）。

### B5. 其他约束
如类型可转换约束（convertible）等。

### 约束 ID 命名规范

| 前缀 | 类型 | 示例 |
|------|------|------|
| C-TYPE | 类型约束 | C-TYPE-001 |
| C-SHAPE | 形状约束 | C-SHAPE-001 |
| C-DIM | 维度约束 | C-DIM-001 |
| C-COND | 条件/存在性约束 | C-COND-001 |
| C-BCAST | 广播约束 | C-BCAST-001 |

### 输出格式

显式约束以纯文本 YAML 片段输出，以 `# ===` 分隔各类型组。

每个约束必须包含 `id`、`type`、`sources`、`target`、`description`。其余字段按 `type` 从约束规范（输入文件 4）中选取。

### is_valid() 规则文档

识别参数说明中**文档未明示但可从参数关系推断的隐含约束**，写入 is_valid() 规则文档，由 gen 脚本在 `is_valid()` 函数中编码。

规则来源：
- 参数说明中隐含的边界条件（如 `y2.shape 取自 y1 的一部分` → `y2.dimensions ≤ y1.dimensions`）
- 参数说明中隐含的跨因子互斥/依赖（文档未用约束语言明示，但可从描述推断）

不从"约束说明"章节、"返回值"错误码表提取规则（见上方全局规则"aclnn 文档有效范围"）。

输出格式：
```
规则 1: 当 {条件} 时，用例非法
  原因: {解释}
```

### 重要注意事项

1. **DAG 约束仅提取文档中显式说明的约束**，不要推断或假设；隐含约束写入 is_valid() 规则文档
2. **约束的 sources 和 target 必须引用 s2 中已定义的 factors key**，不要创建新因子
3. **自环约束（source == target）必须标记 `implicit: true` 或不加约束**，避免 DAG 环
4. **固定 dtype 的输出参数**（如 scale1.dtype 固定为 float32），仍需添加 calculate 约束（expression 为常量字符串如 `'float32'`），以满足覆盖率校验的覆盖完整性检查
5. **conditional 的 then_action/else_action 语义**：
   - `set_na`: 目标因子值设为不可用（DAG 不创建推导边）
   - `require`: 纯验证规则，目标必须满足要求（DAG 不创建推导边）
   - `ignore`: 目标不受约束影响（DAG 不创建推导边）
   - `condition` 使用 dict 格式（与 `conditional_derive` 一致）：`{ factor: "...", op: "==", value: ... }`
6. **Attribute 参数约束**：Attribute 的 `value` 因子可以作为 calculate 约束的 source（如 `dst_type.value → y1.dtype`），不要遗漏
7. **平台差异**：如文档提及不同平台支持不同 dtype（如 ascend910b vs ascend950），需在描述中注明
8. **dimensions 传递约束是强制性的**：每条 C-SHAPE-* calculate 约束都必须有对应的 C-DIM-* 约束，不要遗漏

---

## Step 2.3：合并约束

将 Step 2.2 提取的显式约束合并追加到 s2 的 constraints 列表中。

### 合并规则

1. **追加位置**：显式约束追加在所有 implicit 约束之后
2. **ID 冲突检查**：确保显式约束的 ID 与已有 implicit 约束不冲突
3. **因子引用检查**：确保 sources/target 中引用的因子在 factors 中已定义
4. **dimensions 传递完整性**：逐条检查 C-SHAPE-* 约束，确认对应的 C-DIM-* 约束是否已包含
5. **固定 dtype 输出参数**：如 scale1.dtype 固定为 float32，需添加 `calculate` 约束（expression 为常量字符串），以满足覆盖率校验的覆盖完整性检查
6. **is_valid() 规则文档**：保存到 `{output_dir}/is_valid_rules.md`（Markdown 格式），供 Step 4 gen 脚本使用

### 输出 YAML 结构

完整 YAML 结构定义见约束规范（输入文件 4）"完整结构"段。

---

## Step 2.4：校验约束定义

调用 Bash 运行校验脚本：

```bash
python {validate_script_path} {output_dir}/s2_约束定义.yaml
```

校验内容：
- **结构校验**：YAML 语法、必填节点（metadata/factors/constraints）、因子/约束格式、ID 唯一性
- **语义校验**：DAG 无环、隐式约束完整性、输出因子覆盖、dimensions 传递性

校验失败 → 报告具体错误，修正后重新校验，直至通过。

---

## s2 关键设计决策

- `implicit: true` 标记自动生成的隐式约束（dimensions→shape、dtype→value_range、value_range→value 等）
- `existential` 类型已废弃，统一使用 `conditional` + `set_na`
- `conditional`（所有动作 set_na/require/ignore）和 `convertible` 是验证/兼容性规则，不创建 DAG 推导边
- **`implicit: true` 的双重用途**：(a) 不在 s3 中创建 DAG 边，(b) 覆盖率校验时不计为"显式约束"
- **自环约束处理**：当 `source == target`（如 `y1.dtype → y1.dtype`）时，DAG 会检测到环。解决方案：标记为 `implicit: true` 或将该因子作为纯 Level 0 独立因子，不加约束
- **固定 dtype 输出参数**：如 scale1.dtype 固定为 float32，仍需添加 calculate 约束（expression 为常量如 `'float32'`），sources 使用任意已存在的因子（仅用于 DAG 边连接），以满足 validate_constraints.py 的覆盖完整性检查

---

## 参考资料

| 文件 | 用途 |
|------|------|
| `dependency-yaml-spec.md`（输入文件 4） | 约束类型字段定义和示例（9 种约束类型） |

---

## 自检清单

完成 Step 2 后，逐项确认以下检查项，全部通过后才可返回结果。发现问题就修，修完再确认。

| # | 检查项 | 验证方式 |
|---|--------|---------|
| 1 | Step 2.1 脚本 self_check 通过，无 warnings | 脚本输出 |
| 2 | 每条 C-SHAPE-* calculate 有对应 C-DIM-* 约束 | 统计 C-SHAPE calculate 数 vs C-DIM 数 |
| 3 | is_valid() 规则文档已保存到输出目录 | 文件存在性检查 |
| 4 | validate_constraints.py 通过（退出码 0） | 执行脚本检查输出 |
| 5 | s2_约束定义.yaml 已写入输出目录 | 文件存在性检查 |
| 6 | is_valid() 规则仅从"参数说明"中推导，未引用"返回值/错误码表"、"约束说明"章节内容 | 内容审查 |

---

## 占位符说明

| 占位符 | 替换为 | 来源 |
|--------|--------|------|
| `{s1_path}` | s1 参数定义文件绝对路径 | Step 1 产出 |
| `{aclnn_md_path}` | aclnn md 文档绝对路径 | Step 0 收集 |
| `{def_cpp_path}` | def.cpp 绝对路径 | Step 1 读取 |
| `{proto_h_path}` | IR proto.h 绝对路径 | Step 1 读取 |
| `{extra_doc_paths}` | 用户提供的额外文档路径（逗号分隔） | Step 0 收集 |
| `{dependency_yaml_spec_path}` | dependency-yaml-spec.md 绝对路径 | 固定路径 |
| `{generate_script_path}` | generate_implicit_constraints.py 绝对路径 | 固定路径 |
| `{validate_script_path}` | validate_constraints.py 绝对路径 | 固定路径 |
| `{output_dir}` | 输出目录绝对路径 | Step 0 确认 |
| `{global_rules}` | global-rules.md 完整内容 | 固定路径 |

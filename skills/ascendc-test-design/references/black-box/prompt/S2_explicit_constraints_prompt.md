# Step 2.2 显式约束提取 — 子 Agent Prompt 模板

> 本文档是主 agent 调用子 agent 提取显式约束时的 prompt 模板。
> 主 agent 应将 `{占位符}` 替换为实际内容后，通过 Task 工具派发给 `general` 子 agent。

---

## 使用方法

主 agent 在 Step 2.2 中，将以下 prompt 中的占位符替换为实际内容，通过 Task 工具派发给 `general` 类型子 agent。

---

## Prompt 模板

```
你是一个算子约束提取专家。请从算子的描述文档中提取**显式约束**，追加到已有的 s2 约束定义 YAML 中。

## 输入文件

### 1. s2_约束定义.yaml（基础版，含隐式约束）
路径: {s2_base_path}

请先读取此文件，理解已有的 factors 和 implicit constraints。

### 2. 算子描述文档
路径: {aclnn_md_path}

这是 aclnn 接口的 markdown 文档，包含参数间约束信息。

### 3. 其他补充信息源（可选）
- def.cpp: {def_cpp_path}
- IR proto.h: {proto_h_path}
- 其他描述文件: {extra_doc_paths}

### 4. 约束规范
路径: {dependency_yaml_spec_path}

所有约束类型的字段定义和示例，必须严格遵守此规范。

### 5. s1_参数定义.yaml（参数定义参考）
路径: {s1_path}

## 任务

从描述文档中提取所有参数间的**显式约束**，按以下分类组织：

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

# 如果有 C-SHAPE: x1.shape → scale1.shape, expression="sources[0][:-1]"
# 则必须同时生成：
- id: C-DIM-005
  type: calculate
  sources: [x1.dimensions]
  target: scale1.dimensions
  expression: sources[0] - 1
  description: scale1.shape=x1.shape[:-1]，所以scale1.dimensions=x1.dimensions-1
```

### B3. 条件/存在性约束（C-COND-*）
提取可选参数之间的依赖关系，如：
- A 不存在时 B 不能单独存在（conditional + set_na）
- A 存在时 C 的 shape 必须满足某条件（conditional + require）

### B2.5 条件推导约束（conditional_derive）

当目标因子在不同条件下有不同推导规则时使用。与 conditional（set_na/require/ignore）不同，conditional_derive 的 then/else 分支各包含一条完整的推导规则（sources + expression），gen 脚本运行时根据条件选择分支执行。

**示例**：
```yaml
- id: C-SHAPE-005
  type: conditional_derive
  sources: [x1.shape, gamma.dimensions]
  target: gamma.shape
  condition:
    factor: rstd.exist
    op: "=="
    value: true
  then:
    sources: [x1.shape, gamma.dimensions]
    expression: 'sources[0][-sources[1]:]'
  else:
    sources: [x1.shape]
    expression: '[1, sources[0][-1]]'
  description: gamma.shape：rstd存在时取x1后gamma.dimensions维，否则为[1, x1最后一维]
```

**重要**：顶层 `sources` 必须是 then.sources ∪ else.sources 的并集（用于 DAG 建边和因子引用校验）。

### B4. 广播约束（C-BCAST-*）
提取广播兼容性约束（如有）。

### B5. 其他约束
如类型可转换约束（convertible）等。

## 约束 ID 命名规范

| 前缀 | 类型 | 示例 |
|------|------|------|
| C-TYPE | 类型约束 | C-TYPE-001 |
| C-SHAPE | 形状约束 | C-SHAPE-001 |
| C-DIM | 维度约束 | C-DIM-001 |
| C-COND | 条件/存在性约束 | C-COND-001 |
| C-BCAST | 广播约束 | C-BCAST-001 |

## 输出格式

请以纯文本输出，格式如下：

### 显式约束

直接输出可追加到 s2 的 YAML 片段，以 `# ===` 分隔各类型组。

每个约束必须包含以下字段：
- id: 遵循命名规范
- type: 从 dependency-yaml-spec.md 中选择合适的类型
- sources: 源因子列表（引用 s2 中已有的 factors key）
- target: 目标因子（引用 s2 中已有的 factors key）
- description: 中文描述

对于 calculate 类型，还需要 `expression` 字段。
对于 match 类型，还需要 `source_index` 和 `target_index` 字段。
对于 conditional 类型，还需要 `condition`（dict 格式：`{ factor, op, value }`）、`then_action`、`else_action` 字段。
对于 broadcast_shape 类型，还需要 `mode` 字段。

### is_valid() 规则文档

识别无法通过 DAG 推导链表达的**跨因子互斥规则**，这些规则必须在 gen 脚本的 `is_valid()` 函数中编码。

输出格式：
```
规则 1: 当 {条件1} AND {条件2} 时，用例非法
  原因: {解释}
```

## 重要注意事项

1. **仅提取文档中显式说明的约束**，不要推断或假设
2. **约束的 sources 和 target 必须引用 s2 中已定义的 factors key**，不要创建新因子
3. **自环约束（source == target）必须标记 `implicit: true` 或不加约束**，避免 DAG 环
4. **固定 dtype 的输出参数**（如 scale1.dtype 固定为 float32），仍需添加 calculate 约束（expression 为常量字符串如 `'float32'`），以满足覆盖率校验的覆盖完整性检查
5. **conditional 的 then_action/else_action 语义**：
   - `set_na`: 目标因子值设为不可用（DAG 不创建推导边）
   - `require`: 纯验证规则，目标必须满足要求（DAG 不创建推导边）
   - `ignore`: 目标不受约束影响
   - `condition` 使用 dict 格式（与 `conditional_derive` 一致）：`{ factor: "...", op: "==", value: ... }`
6. **Attribute 参数约束**：Attribute 的 `value` 因子可以作为 calculate 约束的 source（如 `dst_type.value → y1.dtype`），不要遗漏
7. **平台差异**：如文档提及不同平台支持不同 dtype（如 ascend910b vs ascend950），需在描述中注明
8. **dimensions 传递约束是强制性的**：每条 C-SHAPE-* calculate 约束都必须有对应的 C-DIM-* 约束，不要遗漏
```

---

## 主 agent 使用流程

```
Step 2.1  脚本生成隐式约束 → s2_约束定义.yaml（基础版）
           脚本内置 self_check 自动校验隐式约束完整性
Step 2.2  主 agent 调用 Task 工具派发子 agent：
            - 替换上述 prompt 中的占位符
            - subagent_type = "general"
            - 子 agent 返回显式约束 YAML 片段（含 C-TYPE/C-SHAPE/C-DIM/C-COND）+ is_valid() 规则
Step 2.3  主 agent 将子 agent 返回的显式约束合并追加到 s2
            - 逐条检查 C-SHAPE-* 是否有对应 C-DIM-*（dimensions 传递完整性）
            - 如子 agent 遗漏 C-DIM-*，主 agent 补充
            - 主 agent 审核合并结果的合理性
Step 2.4  主 agent 运行 validate_constraints.py 校验
            - 结构校验 + 语义完整性校验（含 dimensions 传递性自动检查）
            - 如有错误，修正后重新校验
```

---

## 占位符说明

| 占位符 | 替换为 | 来源 |
|--------|--------|------|
| `{s2_base_path}` | s2 基础版文件绝对路径 | Step 2.1 产出 |
| `{aclnn_md_path}` | aclnn md 文档绝对路径 | Step 0 收集 |
| `{def_cpp_path}` | def.cpp 绝对路径 | Step 1 读取 |
| `{proto_h_path}` | IR proto.h 绝对路径 | Step 1 读取 |
| `{extra_doc_paths}` | 用户提供的额外文档路径（逗号分隔） | Step 0 收集 |
| `{dependency_yaml_spec_path}` | dependency-yaml-spec.md 绝对路径 | 固定路径 |
| `{s1_path}` | s1 参数定义文件绝对路径 | Step 1 产出 |

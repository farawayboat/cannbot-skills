# 黑盒约束表达模型规范

> 本文档定义黑盒模式下的约束表达模型，用于描述算子参数间的依赖关系，支持 DAG 构建和拓扑排序。

## 设计原则

1. **统一结构**：所有约束类型必须包含 `sources` 和 `target` 字段，确保 DAG 构建器可统一解析
2. **可解析性**：约束结构清晰，易于 YAML 解析和图结构构建
3. **可推导性**：支持正向推导（从输入计算输出）和反向验证（检查输出是否满足约束）
4. **可组合性**：约束可以组合、嵌套，支持复杂依赖场景

---

## 约束设计原则

> **核心原则：仅描述资料中显式说明的参数间依赖关系**

### 何时需要添加约束

约束用于描述**参数之间的动态依赖关系**，而非静态取值范围。以下情况需要添加约束：

| 场景 | 是否需要约束 | 说明 |
|------|-------------|------|
| dtype 等值约束（y.dtype = x1.dtype） | 需要 | 参数间的类型传递关系 |
| 类型推导（x2.dtype 与 x1.dtype 一致） | 需要 | 参数间的类型依赖 |
| 形状计算（y.shape 由 input.shape 计算） | 需要 | 参数间的形状依赖 |
| 广播约束（bias.shape 可广播到 out.shape） | 需要 | 参数间的形状兼容性 |
| 维度匹配（gamma.shape 后几维与 x1.shape 一致） | 需要 | 参数间的维度依赖 |
| 类型可转换（scalar.dtype 可转换为 tensor.dtype） | 需要 | 参数间的类型兼容性 |
| 可选参数联动（rstdOut 不存在时，rstdOut.dtype = NA） | 需要 | 参数间的存在性依赖 |

### 何时无需添加约束

以下情况**不需要**添加约束，因为取值范围已在 `s1_参数定义.yaml` 中定义：

| 场景 | 示例 | 说明 |
|------|------|------|
| 固定数据格式 | `format: "ND"` | 在参数定义中已定义 |
| 固定维度数 | `dimensions: [1, 2, 3, 4, 5, 6, 7, 8]` | 在参数定义中已定义 |
| 固定数据类型列表 | `dtype: ["float16", "float32", "bfloat16"]` | 在参数定义中已定义 |
| 必选参数的存在性 | `x1.exist: true`, `x2.exist: true` | 必选参数无需约束 |
| value_range 默认值 | dtype 对应的默认取值范围 | 在参数定义中已定义 |

### 约束命名规范

约束 ID 采用 `{类型前缀}-{序号}` 格式：

| 前缀 | 类型 | 示例 |
|------|------|------|
| `C-TYPE` | 类型约束 | `C-TYPE-001` |
| `C-SHAPE` | 形状约束 | `C-SHAPE-001` |
| `C-DIM` | 维度约束 | `C-DIM-001` |
| `C-EXIST` | 存在性约束 | `C-EXIST-001` |
| `C-BCAST` | 广播约束 | `C-BCAST-001` |

---

## 因子节点 (Factor Node)

因子节点是约束系统的基本单元，代表一个可测试的属性。

```yaml
# 因子节点标识规范
{parameter}.{attribute}
```

### 属性类型

| 属性 | 说明 | 示例 |
|------|------|------|
| `dtype` | 数据类型 | `x1.dtype` |
| `shape` | 张量形状 | `x1.shape` |
| `value` | 标量值 | `epsilon.value` |
| `format` | 数据格式 | `x1.format` |
| `exist` | 存在性 | `rstd.exist` |
| `dimensions` | 维度值 | `x1.dimensions` |
| `value_range` | 取值范围 | `x1.value_range` |

### io_type 类型

| io_type | 说明 | 示例 |
|---------|------|------|
| `input` | 输入参数 | `x1.dtype: {type: dtype, param: x1, io_type: input}` |
| `output` | 输出参数 | `y.dtype: {type: dtype, param: y, io_type: output}` |
| `intermediate` | 中间因子（派生值，用于两步约束） | `_broadcast_target.shape: {type: shape, param: _broadcast_target, io_type: intermediate}` |

---

## YAML 结构定义

### 完整结构

```yaml
metadata:
  operator: "addrmsnorm"
  version: "1.0"
  description: "addrmsnorm 约束关系定义"

factors:
  # Tensor 输入
  x1.dtype: {type: dtype, param: x1, io_type: input}
  x1.shape: {type: shape, param: x1, io_type: input}
  x1.format: {type: format, param: x1, io_type: input}
  x1.exist: {type: exist, param: x1, io_type: input}
  x1.dimensions: {type: dimensions, param: x1, io_type: input}
  x1.value_range: {type: value_range, param: x1, io_type: input}

  # Tensor 输出
  y.dtype: {type: dtype, param: y, io_type: output}
  y.shape: {type: shape, param: y, io_type: output}
  y.format: {type: format, param: y, io_type: output}
  y.exist: {type: exist, param: y, io_type: output}

  # Scalar 输入
  epsilon.dtype: {type: dtype, param: epsilon, io_type: input}
  epsilon.exist: {type: exist, param: epsilon, io_type: input}
  epsilon.value_range: {type: value_range, param: epsilon, io_type: input}
  epsilon.value: {type: value, param: epsilon, io_type: input}

  # Attribute 输入（枚举）
  dst_type.dtype: {type: dtype, param: dst_type, io_type: input}
  dst_type.exist: {type: exist, param: dst_type, io_type: input}
  dst_type.value: {type: value, param: dst_type, io_type: input}

  # Attribute 输入（非枚举）
  epsilon2.dtype: {type: dtype, param: epsilon2, io_type: input}
  epsilon2.exist: {type: exist, param: epsilon2, io_type: input}
  epsilon2.value_range: {type: value_range, param: epsilon2, io_type: input}
  epsilon2.value: {type: value, param: epsilon2, io_type: input}

constraints:
  - id: "C-TYPE-001"
    type: calculate
    sources: ["x1.dtype"]
    target: "y.dtype"
    expression: "sources[0]"
    description: "y.dtype = x1.dtype"
```

---

## 约束类型定义

### expression 语义规范

`expression` 字段出现在 `calculate`、`conditional_derive`（then/else 子结构）中，用于描述 gen 脚本如何计算目标因子的值。

**核心性质**：`expression` 是**描述性伪代码**，不是可执行代码。gen 脚本读取 expression 后自行解析和实现计算逻辑。

**引用语法**：

| 语法 | 语义 | 示例 |
|------|------|------|
| `sources[N]` | 引用第 N 个源因子的值 | `sources[0]`（第一个源因子的值） |
| `sources[N][i]` | 引用第 N 个源因子值的第 i 个元素 | `sources[0][-1]`（第一个源因子值的最后一个元素） |
| `sources[N][i:j]` | 引用第 N 个源因子值的切片 | `sources[0][:-1]`（去掉最后一个元素） |
| `sources[N][-M:]` | 引用第 N 个源因子值的后 M 个元素 | `sources[0][-sources[1]:]`（动态切片） |
| 常量字符串 | 固定值 | `'float32'`（rstd.dtype 固定为 float32） |

**常用 expression 模式**：

| 模式 | expression | 含义 |
|------|------------|------|
| 等值传递 | `sources[0]` | target = sources[0] |
| 去尾切片 | `sources[0][:-1]` | target = sources[0] 去掉最后一个元素 |
| 动态后缀 | `sources[0][-sources[1]:]` | target = sources[0] 的后 sources[1] 个元素 |
| 固定形状 | `[1, sources[0][-1]]` | target = [1, sources[0] 的最后一个元素] |
| 补 1 | `[*sources[0][:-1], 1]` | target = sources[0] 去尾后补 1 |
| 复合补 1 | `[*sources[0][:-sources[1]], *([1]*sources[1])]` | target = sources[0] 前部分 + sources[1] 个 1 |
| 常量 | `'float32'` | target = "float32" |

---

### 1. 计算约束 (calculate)

**语义**：目标因子的值通过数学/逻辑计算得出。

**特化场景**：
- **等值计算**：`expression: "sources[0]"`
- **公式计算**：`expression: "sources[0][1] * sources[1][2]"`

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `calculate` |
| `sources` | list | 是 | 源因子列表 |
| `target` | string | 是 | 目标因子 |
| `expression` | string | 是 | 可执行的推导表达式 |
| `description` | string | 否 | 约束描述 |

```yaml
# 等值计算
- id: "C-TYPE-001"
  type: calculate
  sources: ["x1.dtype"]
  target: "y.dtype"
  expression: "sources[0]"
  description: "y.dtype = x1.dtype"

# 形状计算
- id: "C-SHAPE-003"
  type: calculate
  sources: ["x1.shape"]
  target: "rstd.shape"
  expression: "[*sources[0][:-1], 1]"
  description: "rstd.shape = [x1.shape[:-1], 1]"
```

---

### 2. 匹配约束 (match)

**语义**：源因子和目标因子的特定维度必须相等。

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `match` |
| `sources` | list | 是 | 源因子列表 |
| `source_index` | int | 是 | 源形状的维度索引 |
| `target` | string | 是 | 目标因子 |
| `target_index` | int | 是 | 目标形状的维度索引 |
| `description` | string | 否 | 约束描述 |

```yaml
# 通用示例：bias 最后一维与 weight 最后一维相等
- id: "C-SHAPE-010"
  type: match
  sources: ["weight.shape"]
  source_index: -1
  target: "bias.shape"
  target_index: -1
  description: "bias.shape 最后一维与 weight.shape 最后一维相等"
```

---

### 3. 指定维度广播约束 (broadcast_dim)

**语义**：两个张量的特定维度需满足广播关系。

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `broadcast_dim` |
| `sources` | list | 是 | 源因子列表 |
| `source_index` | int | 是 | 源形状的维度索引 |
| `target` | string | 是 | 目标因子 |
| `target_index` | int | 是 | 目标形状的维度索引 |
| `description` | string | 否 | 约束描述 |

**广播规则**（单维度）：
- 两维度相等 → 兼容
- 源维度为 1 → 可广播到任意目标维度
- 目标维度为 1 → 可接受任意源维度

```yaml
- id: "C-BCAST-001"
  type: broadcast_dim
  sources: ["x1.shape"]
  source_index: 0
  target: "x2.shape"
  target_index: 0
  description: "x1.shape[0] 与 x2.shape[0] 需满足广播关系"
```

---

### 4. 张量广播约束 (broadcast_shape)

**语义**：两个张量的整个 shape 需满足广播关系。

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `broadcast_shape` |
| `sources` | list | 是 | 源因子列表 |
| `target` | string | 是 | 目标因子 |
| `mode` | string | 是 | 广播模式：`unidirectional` 或 `bidirectional` |
| `description` | string | 否 | 约束描述 |

**广播模式**：

| 模式 | 说明 | 典型场景 |
|------|------|----------|
| `unidirectional` | 单向广播：sources 可广播到 target | `bias.shape` 可广播到 `out.shape` |
| `bidirectional` | 双向广播：sources ↔ target | `x.shape` 和 `y.shape` 可相互广播 |

**重要限制**：
- `broadcast_shape` **不支持** `source_shape_expr` 字段
- 如需表达"广播到派生形状"的约束，应使用**两步约束**模式

```yaml
# 单向广播
- id: "C-BCAST-002"
  type: broadcast_shape
  sources: ["bias.shape"]
  target: "out.shape"
  mode: unidirectional
  description: "bias.shape 可广播到 out.shape"

# 两步约束模式：广播到派生形状
# 步骤1：计算派生形状
- id: "C-BCAST-003-CALC"
  type: calculate
  sources: ["x1.shape", "x2.shape"]
  target: "_broadcast_target.shape"
  expression: "[sources[0][1], sources[1][2]]"
  description: "计算广播目标形状 [M, N]"

# 步骤2：检查广播兼容性
- id: "C-BCAST-003-BCAST"
  type: broadcast_shape
  sources: ["_broadcast_target.shape"]
  target: "gamma.shape"
  mode: unidirectional
  description: "gamma.shape 可广播到 [M, N]"
```

---

### 5. 可转换约束 (convertible)

**语义**：目标因子的类型必须能够转换到源因子的类型。用于约束标量参数与 Tensor 参数之间的类型兼容性。

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `convertible` |
| `sources` | list | 是 | 目标类型因子（转换终点） |
| `target` | string | 是 | 源类型因子（需要可转换到目标） |
| `target_domain` | list | 否 | 限制目标候选域 |
| `description` | string | 否 | 约束描述 |

**转换规则**：
- 整数类型间可以转换，也支持往浮点类型转换
- 浮点类型间可以转换
- BOOL 支持往整数、浮点类型转换

```yaml
- id: "C-CAST-001"
  type: convertible
  sources: ["x1.dtype"]
  target: "epsilon.dtype"
  target_domain: ["float32", "float16", "bfloat16"]
  description: "epsilon 类型需要可转换为 x1 类型"
```

---

### 6. 可推导约束 (inferable)

**语义**：多个因子的类型必须能够相互推导，即推导结果不能为空（不兼容）。支持两种推导模式：

| 模式 | 说明 |
|------|------|
| `tensor_tensor` | Tensor-Tensor 推导，遵循 Type Promotion 规则，取较大类型 |
| `tensor_scalar` | Tensor-Scalar 推导，Tensor 类型优先，Scalar 转换到 Tensor 类型 |

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `inferable` |
| `mode` | string | 否 | `tensor_tensor`（默认）或 `tensor_scalar` |
| `sources` | list | 是 | 源因子列表 |
| `target` | string | 是 | 推导结果赋值的目标因子 |
| `description` | string | 否 | 约束描述 |

```yaml
# Tensor-Tensor 推导
- id: "C-TYPE-002"
  type: inferable
  mode: tensor_tensor
  sources: ["x1.dtype", "x2.dtype"]
  target: "y.dtype"
  description: "x1 和 x2 类型需要可相互推导，结果赋给 y"

# Tensor-Scalar 推导
- id: "C-TYPE-003"
  type: inferable
  mode: tensor_scalar
  sources: ["x1.dtype", "epsilon.dtype"]
  target: "y.dtype"
  description: "Tensor 和 Scalar 类型推导"
```

---

### 7. 可推导筛选约束 (inferable_filter)

**语义**：用于**链式依赖场景**，从 target_domain 中筛选出与 sources 兼容的类型。适用于多 Tensor 类型互推导的链式求解。

**核心特性**：
1. **链式依赖**：选择一个锚点独立采样，其他因子逐层推导
2. **兼容性筛选**：从候选域中筛选出与 sources 互推导的类型
3. **单目标约束**：每个约束只描述一个 target 因子的推导关系

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `inferable_filter` |
| `sources` | list | 是 | 源因子列表（1 个或多个） |
| `target` | string | 是 | 目标因子（需推导的因子） |
| `target_domain` | list | 是 | 目标因子的候选类型列表 |
| `description` | string | 否 | 约束描述 |

**链式依赖设计模式**：

```yaml
# Level 0: 锚点独立采样
# x1.dtype 作为锚点

# Level 1 推导
- id: "C-TYPE-001"
  type: inferable_filter
  sources: ["x1.dtype"]
  target: "x2.dtype"
  target_domain: ["float32", "float16", "bfloat16"]
  description: "x2.dtype 需与 x1.dtype 兼容"

# Level 2 推导
- id: "C-TYPE-002"
  type: inferable_filter
  sources: ["x1.dtype", "x2.dtype"]
  target: "y.dtype"
  target_domain: ["float32", "float16", "bfloat16"]
  description: "y.dtype 需与 (x1, x2) 的推导结果兼容"
```

---

### 8. 存在性约束 (existential) [已废弃]

> **注意**：`existential` 类型已废弃，请使用 `conditional`（type=9）替代。保留速查表中的定义仅为向后兼容参考，完整字段说明已移除。

---

### 9. 条件约束 (conditional)

**语义**：当条件满足时，应用特定的状态/验证动作。不产生推导值（值推导使用 `conditional_derive`）。

**动作语义说明**：

| 动作 | 语义 | DAG 影响 | 典型场景 |
|------|------|---------|---------|
| `set_na` | 条件满足时，目标因子值设为 NA（不可用） | **不创建** DAG 推导边 | 可选参数不存在时，其 dtype/shape 设为 NA |
| `require` | 条件满足时，目标因子必须满足要求（纯验证规则） | **不创建** DAG 推导边 | rstd 存在时，x 必须存在 |
| `ignore` | 条件不满足时，目标因子不受此约束影响 | 无 | rstd 不存在时，x 可存在也可不存在 |

> **重要**：`require` 和 `ignore` 是验证规则，不参与 DAG 拓扑排序的层级计算。只有 `set_na` 会影响实际用例生成（生成 NA 值）。

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `conditional` |
| `sources` | list | 是 | 条件因子（`sources[0]` 为条件判断因子） |
| `target` | string | 是 | 受影响的目标 |
| `condition` | dict | 是 | 条件结构（格式同 `conditional_derive`） |
| `then_action` | string | 是 | 条件满足时的动作：`set_na`、`require`、`ignore` |
| `else_action` | string | 是 | 条件不满足时的动作 |
| `description` | string | 否 | 约束描述 |

**condition 子结构**（与 `conditional_derive` 统一格式）：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `factor` | string | 是 | 条件判断的因子 key |
| `op` | string | 是 | 比较运算符（如 `"=="`、`">="`） |
| `value` | any | 是 | 比较值（bool / int / string 等） |

```yaml
- id: "C-COND-001"
  type: conditional
  sources: ["rstd.exist"]
  target: "rstd.dtype"
  condition:
    factor: "rstd.exist"
    op: "=="
    value: false
  then_action: set_na
  else_action: ignore
  description: "rstd 不存在时，rstd.dtype 设为 NA"
```

---

### 10. 条件推导约束 (conditional_derive)

**语义**：根据条件因子的值，选择不同的推导规则计算目标因子。gen 脚本在运行时评估条件，选择对应分支执行推导。

**DAG 边**：从 `sources` 到 `target` 创建有向边（sources 为 then/else sources 的并集）。

**dimensions 传递性**：跳过 C-DIM 配对检查（同 match 类型）。

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 约束唯一标识 |
| `type` | string | 是 | 固定值 `conditional_derive` |
| `sources` | list | 是 | DAG 源因子列表（then/else sources 的并集） |
| `target` | string | 是 | 目标因子 |
| `condition` | dict | 是 | 条件结构 |
| `then` | dict | 是 | 条件为真时的推导规则 |
| `else` | dict | 是 | 条件为假时的推导规则 |
| `description` | string | 否 | 约束描述 |

**condition 子结构**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `factor` | string | 是 | 条件判断的因子 key |
| `op` | string | 是 | 比较运算符（如 `"=="`、`">="`） |
| `value` | any | 是 | 比较值（bool / int / string 等） |

**then / else 子结构**（格式与 calculate 的推导规则一致）：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `sources` | list[string] | 是 | 该分支的源因子列表 |
| `expression` | string | 是 | 该分支的推导表达式 |

**sources 语义说明**：

顶层的 `sources` 是 `then.sources` ∪ `else.sources` 的并集，**仅用于**：
1. `validate_constraints.py` 的因子引用合法性检查
2. `build_topology.py` 的 DAG 建边（确保 level 正确）

gen 脚本执行推导时，读取 `then` / `else` 子结构中的 `sources` 和 `expression`，不使用顶层的 `sources`。

```yaml
- id: "C-SHAPE-005"
  type: "conditional_derive"
  sources: ["x1.shape", "gamma.dimensions"]
  target: "gamma.shape"
  condition:
    factor: "rstd.exist"
    op: "=="
    value: true
  then:
    sources: ["x1.shape", "gamma.dimensions"]
    expression: "sources[0][-sources[1]:]"
  else:
    sources: ["x1.shape"]
    expression: "[1, sources[0][-1]]"
  description: "rstd存在时gamma为x1后缀，否则为[1, x1最后一维]"
```

---

## 约束类型功能分类

| 分类 | 类型 | 功能 |
|------|------|------|
| 值推导 | `calculate`, `conditional_derive` | 从源因子计算目标因子的值 |
| 维度断言 | `match` | 约束特定维度的等值关系 |
| 广播兼容 | `broadcast_dim`, `broadcast_shape` | 检查形状广播兼容性 |
| 类型兼容 | `convertible`, `inferable`, `inferable_filter` | 检查/推导类型兼容性 |
| 条件验证 | `conditional` (require/ignore) | 纯验证规则，不产生值 |
| 条件状态 | `conditional` (set_na) | 条件性设为不可用 |
| 已废弃 | `existential` | 用 `conditional` 替代 |

## 约束类型速查表

| # | type | 核心语义 | 特有字段 | DAG 边 | 状态 |
|---|------|---------|---------|--------|------|
| 1 | `calculate` | 源因子计算得到目标因子 | `expression` | sources → target | 有效 |
| 2 | `match` | 源/目标特定维度相等 | `source_index`, `target_index` | sources → target | 有效 |
| 3 | `broadcast_dim` | 单维度广播兼容 | `source_index`, `target_index` | sources → target | 有效 |
| 4 | `broadcast_shape` | 整体形状广播兼容 | `mode` (`unidirectional`/`bidirectional`) | sources → target | 有效 |
| 5 | `convertible` | 类型可转换 | `target_domain` (可选) | sources → target | 有效 |
| 6 | `inferable` | 类型互推导 | `mode` (`tensor_tensor`/`tensor_scalar`) | sources → target | 有效 |
| 7 | `inferable_filter` | 链式类型筛选 | `target_domain` (必填) | sources → target | 有效 |
| 8 | `existential` | 可选参数存在性联动 | `trigger_value`, `action` | — | **已废弃**，用 conditional 替代 |
| 9 | `conditional` | 条件分支 | `condition`, `then_action`, `else_action` | 视动作类型而定 | 有效 |
| 10 | `conditional_derive` | 条件分支推导 | `condition`, `then`, `else` | sources → target | 有效 |

> **DAG 边说明**：`build_dag()` 统一创建 `sources → target` 的有向边。速查表中标注的语义方向（如 convertible 的"target 需可转换为 sources"）由 gen 脚本在执行约束时自行处理，不影响 DAG 的物理边方向。

### 公共字段（所有约束共有）

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 唯一标识 |
| `type` | string | 是 | 约束类型 |
| `sources` | list[string] | 是 | 源因子列表（至少 1 个） |
| `target` | string | 是 | 目标因子 |
| `description` | string | 否 | 约束描述 |
| `implicit` | bool | 否 | 标记为隐式推导约束，DAG 构建器应跳过此约束的边（见下文） |

### implicit 字段说明

`implicit: true` 用于标记由参数定义自动生成的隐式推导约束，如：

- `dimensions → shape`：根据维度数生成形状（如 `IMPLICIT-SHAPE-x1`）
- `dtype → value_range`：根据数据类型选择取值范围（如 `IMPLICIT-RANGE-x1`）
- `value_range → value`：根据取值范围采样标量值（如 `IMPLICIT-VALUE-epsilon`）

**DAG 构建规则**：当 `implicit: true` 时，`build_topology.py` 和 `validate_topology.py` 应跳过此约束，不为其创建 DAG 有向边，不参与拓扑层级计算。隐式约束的层级由 `build_topology.py` 通过分析因子来源独立确定。

```yaml
- id: "IMPLICIT-SHAPE-x1"
  type: calculate
  sources: ["x1.dimensions"]
  target: "x1.shape"
  expression: "derive_shape_from_dimensions(sources[0])"
  description: "根据dimensions生成x1.shape"
  implicit: true
```

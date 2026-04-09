# 约束定义规范

> 本文档定义组合覆盖模式 Step 2 的详细规则：从参数定义和描述文档中提取参数间依赖关系，生成约束定义 YAML。

## 职责划分

| 步骤 | 执行者 | 输入 | 输出 | 提取内容 |
|------|--------|------|------|---------|
| Step 2.1 | 脚本 | s1_参数定义.yaml | s2_约束定义.yaml（基础版） | 通用结构化隐式规则 |
| Step 2.2 | 子 agent | s2 基础版 + 描述文档 + s1 | 显式约束 YAML 片段 + is_valid() 规则 | 算子特定语义约束 |
| Step 2.3 | 主 agent | s2 基础版 + 子 agent 输出 | s2_约束定义.yaml（完整版） | 合并所有约束 |
| Step 2.4 | 脚本 | s2_约束定义.yaml（完整版） | 校验结果 | 合法性 + 语义完整性校验 |

## Step 2.1：脚本提取通用隐式约束

**执行方式**：主 agent 调用 Bash 运行脚本。

```bash
python skills/ascendc-whitebox-design/scripts/combinatorial-coverage/generate_implicit_constraints.py \
    {output_dir}/s1_参数定义.yaml \
    {output_dir}/s2_约束定义.yaml
```

**通用规则**：

| 规则 | 触发条件 | 生成约束 |
|------|---------|---------|
| shape 依赖 dimensions | `type: Tensor` + `io_type: input` + 有 `dimensions` | `{param}.shape` ← `calculate` from `{param}.dimensions` |
| value_range 依赖 dtype | `type: Tensor` + `io_type: input` + `dtype_with_ranges` | `{param}.value_range` ← `calculate` from `{param}.dtype` |
| value 依赖 value_range | `type: Scalar` 或 `type: Attribute` + `is_enum: false` + 有 `value_range` | `{param}.value` ← `calculate` from `{param}.value_range` |

**脚本不读描述文档**，仅从 `s1_参数定义.yaml` 的结构中推导。

脚本内置 `self_check()` 函数，自动校验所有应生成的隐式约束是否均已生成。如发现问题会以 WARNING 形式输出并返回非零退出码。

产出：`s2_约束定义.yaml`（基础版），仅包含 factors + implicit constraints。

---

## Step 2.2：子 agent 提取显式约束

**执行方式**：主 agent 通过 Task 工具派发 `general` 子 agent。

**Prompt 模板**：参考 [S2_explicit_constraints_prompt.md](./prompt/S2_explicit_constraints_prompt.md)。

主 agent 需要将模板中的占位符替换为实际文件路径后派发。

### 子 agent 职责

子 agent 从描述文档中提取以下类型的显式约束：

#### B1. 类型约束（C-TYPE-*）
提取类型推导关系，如：
- 输出 dtype 由哪个输入决定
- 多个输入之间 dtype 必须一致
- Attribute 值到 dtype 的映射

#### B2. 形状约束（C-SHAPE-*）
提取形状推导关系，如：
- 输出 shape = 输入 shape
- 输出 shape = 输入 shape[:-1]
- 辅助参数 shape 最后一维 = 主参数 shape 最后一维（用 match 类型）

#### B2 附：dimensions 传递约束（C-DIM-*）

**关键规则**：对于每条形状约束（C-SHAPE-*），必须同时检查并补充对应的 dimensions 约束：

| shape 约束 expression | 蕴含的 dimensions 约束 | 说明 |
|----------------------|----------------------|------|
| `sources[0]`（形状完全相等） | `target.dimensions = source.dimensions` | expression: `sources[0]` |
| `sources[0][:-1]`（去尾切片） | `target.dimensions = source.dimensions - 1` | expression: `sources[0] - 1` |
| `match` 类型（特定维度相等） | 通常无直接 dimensions 约束 | 跳过 |
| `conditional_derive` 类型（条件分支推导） | 条件性推导，无固定 dimensions 关系 | 跳过 |

**示例**：
```
C-SHAPE-001: x1.shape → x2.shape, expression="sources[0]"
  → 必须补充 C-DIM-001: x1.dimensions → x2.dimensions, expression="sources[0]"

C-SHAPE-008: x1.shape → scale1.shape, expression="sources[0][:-1]"
  → 必须补充 C-DIM-005: x1.dimensions → scale1.dimensions, expression="sources[0] - 1"
```

#### B3. 条件/存在性约束（C-COND-*）
提取可选参数之间的依赖关系，如：
- A 不存在时 B 不能单独存在（conditional + set_na）
- A 存在时 C 的 shape 必须满足某条件（conditional + require）

#### B4. 广播约束（C-BCAST-*）
提取广播兼容性约束（如有）。

#### B5. 其他约束
如类型可转换约束（convertible）等。

### 子 agent 输出

子 agent 返回两部分内容：

1. **显式约束 YAML 片段**：包含 C-TYPE-*、C-SHAPE-*、C-DIM-*、C-COND-* 等约束，可直接追加到 s2 的 constraints 列表中
2. **is_valid() 规则文档**：跨因子互斥规则，用于 gen 脚本（无法通过 DAG 推导链表达）

### 约束 ID 命名规范

| 前缀 | 类型 |
|------|------|
| `C-TYPE` | 类型约束 |
| `C-SHAPE` | 形状约束 |
| `C-DIM` | 维度约束 |
| `C-COND` | 条件/存在性约束 |
| `C-BCAST` | 广播约束 |

所有约束类型的详细字段定义和示例，参考 [dependency-yaml-spec.md](./dependency-yaml-spec.md)。

---

## Step 2.3：主 agent 合并约束

主 agent 将子 agent 返回的显式约束合并追加到 s2 的 constraints 列表中。

### 合并规则

1. **追加位置**：显式约束追加在所有 implicit 约束之后
2. **ID 冲突检查**：确保显式约束的 ID 与已有 implicit 约束不冲突
3. **因子引用检查**：确保 sources/target 中引用的因子在 factors 中已定义
4. **dimensions 传递完整性**：逐条检查 C-SHAPE-* 约束，确认对应的 C-DIM-* 约束是否已包含（参考 Step 2.2 B2 附规则）
5. **固定 dtype 输出参数**：如 scale1.dtype 固定为 float32，需添加 `calculate` 约束（expression 为常量字符串），以满足覆盖率校验的覆盖完整性检查
6. **is_valid() 规则**：子 agent 返回的 is_valid() 规则文档需保存，供 Step 4 gen 脚本使用

### 输出 YAML 结构

```yaml
metadata:
  operator: "{operator_name}"
  version: "1.0"
  description: "{描述}"

factors:
  {param}.{attribute}: {type, param, io_type}
  ...

constraints:
  # 隐式约束（Step 2.1 脚本生成）
  - id: "IMPLICIT-SHAPE-x1"
    type: calculate
    ...
    implicit: true

  # 显式约束（Step 2.2 子 agent 提取，Step 2.3 主 agent 合并）
  - id: "C-TYPE-001"
    type: calculate
    ...
  - id: "C-DIM-001"
    type: calculate
    ...
```

---

## Step 2.4：校验约束定义

**执行方式**：主 agent 调用 Bash 运行校验脚本。

```bash
python skills/ascendc-whitebox-design/scripts/combinatorial-coverage/validate_constraints.py \
    {output_dir}/s2_约束定义.yaml
```

**校验内容**：

### 结构校验

| 校验项 | 说明 |
|--------|------|
| YAML 语法 | 文件可正确解析 |
| 必填节点 | metadata、factors、constraints |
| metadata 字段 | operator、version |
| factors 格式 | 每个条目有 type、param、io_type |
| factors key 格式 | 每个因子 key 符合 `{param}.{attribute}` 格式 |
| factors type/io_type 值 | type 为合法值（dtype/shape/format/exist/dimensions/value_range/value），io_type 为合法值（input/output/intermediate） |
| constraints 格式 | 每个 constraint 有 id、type、sources（不为空）、target |
| 因子引用合法性 | sources/target 中引用的因子在 factors 中已定义 |
| 约束 ID 唯一性 | 所有 constraint id 不重复 |
| 约束类型字段完整性 | 9 种约束类型（calculate/match/broadcast_dim/broadcast_shape/convertible/inferable/inferable_filter/conditional/conditional_derive）的特定字段存在且类型正确 |

### 语义完整性校验

| 校验项 | 说明 |
|--------|------|
| DAG 无环 | 所有约束不构成循环依赖 |
| 隐式约束完整性 | 所有应生成的 IMPLICIT-SHAPE-*、IMPLICIT-RANGE-*、IMPLICIT-VALUE-* 均已存在 |
| 输出因子覆盖 | 输出因子中非静态类型（format/dimensions/exist 除外）至少被一条约束覆盖 |
| dimensions 传递性 | 每条 C-SHAPE-* calculate 约束（expression 含 `sources[0]`）都有对应的 C-DIM-* 约束 |

**输出**：校验通过 → `s2_约束定义.yaml` 就绪；校验失败 → 报告具体错误，主 agent 修正后重新校验。

---

## s2 关键设计决策

- `implicit: true` 标记自动生成的隐式约束（dimensions→shape、dtype→value_range、value_range→value 等）
- `existential` 类型已废弃，统一使用 `conditional` + `set_na`
- `conditional`（所有动作 set_na/require/ignore）和 `convertible` 是验证/兼容性规则，不创建 DAG 推导边
- **`implicit: true` 的双重用途**：(a) 不在 s3 中创建 DAG 边，(b) 覆盖率校验时不计为"显式约束"
- **自环约束处理**：当 `source == target`（如 `y1.dtype → y1.dtype`）时，DAG 会检测到环。解决方案：标记为 `implicit: true` 或将该因子作为纯 Level 0 独立因子，不加约束
- **固定 dtype 输出参数**：如 scale1.dtype 固定为 float32，仍需添加 calculate 约束（expression 为常量如 `'float32'`），sources 使用任意已存在的因子（仅用于 DAG 边连接），以满足 validate_constraints.py 的覆盖完整性检查

# Step 1 参数定义 — Prompt 指南

> 本文档是主 agent 执行 Step 1 时需遵循的指南。
> Step 1 由主 agent 自行执行，不涉及子 agent 调用。

---

## 任务目标

从算子仓的多个信息源中提取完整的参数信息，结构化为标准 YAML 格式（`s1_参数定义.yaml`），作为后续 Step 2~6 的基础输入。

---

## 执行流程

```
Step 1.1  主 agent 按以下源优先级分工读取信息：

  【源1】def.cpp（op_host/*_def.cpp）→ 参数命名 + dtype/format 支持（最高优先级）
    · 参数名直接使用 def.cpp 中的注册名称（如 x1, gamma, smooth_scale1, beta, output_mask, dst_type）
    · dtype 按列向量对齐提取：同一位置的各参数 dtype 构成一组合法组合
    · 提取所有 INPUT / OUTPUT / ATTR，不遗漏（包括 aclnn 未暴露的参数）
    · 如有冲突，以 def.cpp 为准

  【源2】aclnn md 文档 → 提取输入/输出/属性之间的约束条件（供 Step 2 使用）
    · 形状约束（如 gamma.shape 需与 x1 后几维保持一致）
    · 类型推导约束（如 y.dtype == x1.dtype）
    · 存在性依赖（如 rstd 为空指针时 x_out 必须为空指针）
    · 产品型号差异（如 Atlas 推理系列不支持 BFLOAT16）
    · 注意：aclnn 未暴露的参数（如 kernelType、output_mask）在 aclnn md 中无记录，必须从 def.cpp 获取

  【源3】IR proto.h（op_graph/*.proto.h）→ 印证约束条件（最低优先级）
    · 验证 def.cpp 和 aclnn md 中的信息一致性
    · 确认所有参数的完整集合（INPUT/OUTPUT/ATTR）

  【源4】其他算子描述文件（用户可选提供，Step 0 中收集路径）
    · 补充或替代源1~源3 中缺失的信息
    · 用户未提供时跳过

Step 1.2  按规范结构化为 YAML（含 def.cpp 中所有参数，包括 aclnn 未暴露的）
Step 1.3  运行校验脚本 validate_param_def.py
            └─→ s1_参数定义.yaml
```

---

## 信息源优先级规则

| 优先级 | 信息源 | 决策依据 | 冲突时处理 |
|--------|--------|---------|-----------|
| 1（最高） | def.cpp | 运行时实际生效的注册信息 | 以此为准 |
| 2 | aclnn md | 用户可见的 API 约束 | 仅补充约束信息，不改参数定义 |
| 3（最低） | proto.h | IR 层面验证 | 如与 def.cpp 冲突，忽略 |
| 4（可选） | 用户提供的额外文件 | 补充缺失信息 | 仅在源1~3 均缺失时使用 |

---

## 平台配置降级规则

def.cpp 中可能存在多级 aicoreConfig：

```cpp
this->AICore().AddConfig("ascend910b");             // 无配置参数 → 回退通用配置
this->AICore().AddConfig("ascend950", config_950);  // 有专属配置 → 使用 config_950
this->AICore().AddConfig("ascend310p", config310P); // 有专属配置 → 使用 config310P
```

**规则**：当目标平台（Step 0 指定）在 def.cpp 中有专属 `AddConfig("platform", config_xxx)` 时，使用该平台专属配置；否则使用无参数的 `AddConfig("platform")` 声明上方的通用配置。

典型场景：`ascend910b` 通常无专属配置，回退到通用配置的 dtype 数组。

---

## Attribute 子类型拆分

s1 中的 Attribute 参数根据 `is_enum` 字段分为两个子类型：

| 子类型 | is_enum | dtype_with_values.value | 取值方式 | 示例 |
|--------|---------|------------------------|---------|------|
| 枚举属性 | true | 可选值列表（list） | 枚举遍历 | kernelType: [0, 1, 2, 3] |
| 范围属性 | false | 值域范围 [min, max] | 随机采样 | epsilon: [0, 1.8e+308] |

范围属性可附加 `sampling: random` 字段，表示 gen 脚本在值域内随机生成每条用例的值（如 epsilon），而非遍历固定候选值。详见 [parameter-definition.md](../parameter-definition.md)。

---

## def.cpp dtype 提取规则

dtype 数组按**列向量对齐**提取：同一位置各参数 dtype 构成一组合法组合。

```
def.cpp 中的三列配置：
  x1:   [FLOAT16,  FLOAT,   BFLOAT16]  ┐
  x2:   [FLOAT16,  FLOAT,   BFLOAT16]  │ 列1: (float16, float16, float16) — 合法组合
  y:    [FLOAT16,  FLOAT,   BFLOAT16]  │ 列2: (float32, float32, float32) — 合法组合
  rstd: [FLOAT,    FLOAT,   FLOAT   ]  ┘ 列3: (bfloat16, bfloat16, bfloat16) — 合法组合
```

去重后写入 s1 的 `dtype_with_values` 字段。固定 dtype 的参数（如 rstd 固定 float32）在 s1 中只有单一 dtype。

---

## 范围属性使用场景分析

范围属性（`is_enum: false`）的 value_range 采用三层确定法（详见 [parameter-definition.md](../parameter-definition.md)），其中第 3 层"使用场景分析"由 agent 自行判断是否需要。

### 判断标准

| 判断条件 | 处理 |
|---------|------|
| 文档明确给出推荐值/建议值 | 以推荐值为上界，下限覆盖极小边界场景（如 epsilon 推荐值 1e-6 → `[1e-12, 1e-6]`） |
| 属性是公式中的常数（如 momentum、threshold） | 分析其在公式中的角色，推导合理范围 |
| 属性值对计算结果无显著场景区分 | 跳过第 3 层，使用第 1-2 层结果 |

### 推导方法

1. 从 aclnn md 或算子描述文档中查找"建议值""推荐值""默认值"等关键词
2. 以推荐值作为**上界**（正常使用场景的上限）
3. 下限取推荐值以下若干数量级（覆盖"接近无作用"的边界）
4. 在 s1 YAML 的 value_range 注释中记录推导过程

### 示例

```yaml
# epsilon 范围推导：
#   第1层 float64 上下限 [-1.79e+308, 1.79e+308]
#   第2层 算子硬约束 epsilon >= 0 → [0, 1.79e+308]
#   第3层 场景分析：文档推荐值 1e-6（上界），下限 1e-12 → [1e-12, 1e-6]
- name: epsilon
  type: Attribute
  required: false
  default_value: 0.000001
  attr_type: Float
  is_enum: false
  dtype_with_values:
    - dtype: float64
      value_range: [[1e-12, 1e-6]]
      sampling: random
```

---

## def.cpp default_value 提取规则

对于 `required=false` 的 Attribute 参数，def.cpp 中注册格式为 `.Attr("name").AttrType(OPTIONAL).Xxx(default_value)`，需从中提取默认值。

**提取方法**：检查 `.AttrType(OPTIONAL)` 之后是否紧跟类型方法调用及参数：

| def.cpp 注册写法 | 提取的 default_value | 说明 |
|-----------------|---------------------|------|
| `.AttrType(OPTIONAL).Float(1e-6)` | `1e-6` | Float 类型，参数即默认值 |
| `.AttrType(OPTIONAL).Float()` | 不提取 | 无参数，无默认值 |
| `.AttrType(OPTIONAL).Int(2)` | `2` | Int 类型 |
| `.AttrType(OPTIONAL).Bool(true)` | `true` | Bool 类型 |

**注意**：若 def.cpp 中无 `AttrType(OPTIONAL)` 标记（即 `required=true`），则不提取 default_value。

**YAML 写法**：default_value 直接写在参数块中，与 `required`、`attr_type` 同级：

```yaml
- name: epsilon
  type: Attribute
  required: false
  default_value: 1e-6
  attr_type: Float
  is_enum: false
```

---

## 执行检查清单

完成 Step 1 后，逐项确认：

| # | 检查项 | 说明 |
|---|--------|------|
| 1 | 参数完整性 | s1 包含 def.cpp 中所有 INPUT / OUTPUT / ATTR，包括 aclnn 未暴露的参数 |
| 2 | dtype 正确性 | 每个参数的 dtype 列表与目标平台的 aicoreConfig 匹配（含降级回退） |
| 3 | 列向量对齐 | 同一位置的各参数 dtype 构成合法组合 |
| 4 | Attribute 子类型 | 枚举属性 `is_enum: true` + 候选列表；范围属性 `is_enum: false` + value_range |
| 5 | default_value 完整性 | required=false 的 Attribute 参数，若 def.cpp 中注册了默认值（如 `.Float(1e-6)`），则 s1 中必须包含 `default_value` 字段 |
| 6 | validate_param_def.py | 校验脚本通过无错误 |
| 7 | 约束信息收集 | 源2（aclnn md）中的约束信息已提取并记录，供 Step 2 使用 |

---

## 参考资料

- [parameter-definition.md](../parameter-definition.md) — s1 YAML 结构规范
- `scripts/combinatorial-coverage/validate_param_def.py` — s1 校验脚本

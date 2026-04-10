# 组合覆盖参数定义规范

> 定义 `s1_参数定义.yaml` 的结构规范。Agent 在 Step 1.2 参照此规范输出。

## 参数类型定义

### Tensor 类型

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | 是 | 参数名称 |
| type | string | 是 | 固定 `Tensor` |
| required | bool | 是 | 是否必须 |
| io_type | string | 是 | `input`（需定义 value_range）或 `output`（无需） |
| format | string | 是 | 数据格式 |
| dimensions | list[int] | 是 | 维度信息 |
| dtype_with_ranges | list[object] | 是 | 见下文 |

**dtype_with_ranges 配置：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| dtype | string | 是 | 数据类型 |
| value_range | list[list] | 否 | 取值范围。省略时 gen 脚本查 `value-ranges.yaml` 默认值 |

### Scalar 类型

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | 是 | 参数名称 |
| type | string | 是 | 固定 `Scalar` |
| required | bool | 是 | io_type 固定 `input` |
| io_type | string | 是 | 固定 `input` |
| is_enum | bool | 是 | `true`=枚举 / `false`=范围 |
| dtype_with_values | list[object] | 是 | 见下文 |

**dtype_with_values 配置：**

| 字段 | 类型 | 必填 | is_enum=true 时 | is_enum=false 时 |
|------|------|------|----------------|----------------|
| dtype | string | 是 | — | — |
| value | list | 条件 | **必填**，枚举值列表 | 不使用 |
| value_range | list[list] | 条件 | 不使用 | 取值范围 |

## Attribute 类型

通过 `is_enum` 区分子类型。公共字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | 是 | 参数名称 |
| type | string | 是 | 固定 `Attribute` |
| required | bool | 是 | 是否必须 |
| io_type | string | 是 | 固定 `input` |
| attr_type | string | 是 | 属性类型（见映射表） |
| is_enum | bool | 是 | `true`=枚举 / `false`=范围 |
| dtype_with_values | list[object] | 是 | 含 dtype + value（枚举）或 dtype + value_range（范围） |
| default_value | dtype_value | 否 | required=false 时从 def.cpp 提取。**YAML 中科学计数法（如 `1e-6`）会被解析为字符串，必须写成 `0.000001` 或 `!!float 1e-6`** |

**子类型差异：**

| 子类型 | is_enum | dtype_with_values 内容 | 附加字段 | gen 脚本行为 |
|--------|---------|----------------------|---------|------------|
| 枚举 | true | `dtype` + `value`（候选列表） | — | 遍历所有值 |
| 范围 | false | `dtype` + `value_range`（算子合法范围） | `sampling`（可选） | `random`=每条用例随机生成；省略=取区间中点 |

**attr_type 映射表：**

| attr_type | YAML dtype | value 格式 | 示例 |
|-----------|-----------|-----------|------|
| Float | float64 | value_range | epsilon |
| Int | int32 | value 或 value_range | dst_type (枚举), roundingMode (枚举) |
| Bool | bool | value | [true, false] |
| String | string | value | ["NCHW", "NHWC"] |
| ListBool | list[bool] | value（list 的 list） | [[True, True], [True, False]] |
| ListInt | list[int] | value（list 的 list） | [[1, 2], [3, 4]] |
| ListFloat | list[float] | value（list 的 list） | [[0.1, 0.9]] |

## value_range 规范

### 特殊值表示

- `["inf", "inf"]` — 正无穷
- `["-inf", "-inf"]` — 负无穷
- `["nan", "nan"]` — NaN
- `[0, 0]` — 全零

### 默认 value_range

Tensor 输入的默认 value_range 见 `value-ranges.yaml`（13 种 dtype），gen 脚本按 dtype 查表采样。如算子有特殊数值范围要求（如归一化要求 [0,1]），结合算子功能调整。

### Attribute 范围属性 value_range 三层确定法

1. **dtype 自然上下限**（如 float64: `[-1.79e+308, 1.79e+308]`）
2. **算子硬约束修正**（如 epsilon >= 0 → 下限改为 0）
3. **使用场景分析**（可选，由 agent 自行判断）：
   - 文档有推荐值 → 以推荐值为上界，下限覆盖极小边界（如 epsilon 推荐 1e-6 → `[1e-12, 1e-6]`）
   - 公式常数 → 分析角色推导合理范围
   - 无明显限制 → 跳过，保留第 2 层结果

在 s1 YAML 的 value_range 注释中记录推导过程。

## 统一参数模板

```yaml
parameters:
  # ── Tensor 输入（需定义 value_range）──
  - name: "x1"
    type: Tensor
    required: true
    io_type: input
    format: "ND"
    dimensions: [1, 2, 3, 4]
    dtype_with_ranges:
      - dtype: "float16"
        value_range: [[0, 0.001], [1, 1], [0, 0]]  # 按需覆盖默认值，省略时查 value-ranges.yaml

  # ── Tensor 输出（无 value_range）──
  - name: "y"
    type: Tensor
    required: true
    io_type: output
    format: "ND"
    dimensions: [1, 2, 3, 4]
    dtype_with_ranges:
      - dtype: "float16"
      - dtype: "float32"

  # ── Scalar 枚举 ──
  - name: "roundingMode"
    type: Scalar
    required: true
    io_type: input
    is_enum: true
    dtype_with_values:
      - dtype: "int32"
        value: [0, 1]

  # ── Scalar 范围 ──
  - name: "beta"
    type: Scalar
    required: true
    io_type: input
    is_enum: false
    dtype_with_values:
      - dtype: "float32"
        value_range: [[0, 0.001], [1, 1], [0, 0]]

  # ── Attribute 枚举（Int）──
  - name: "dst_type"
    type: Attribute
    required: false
    io_type: input
    attr_type: Int
    is_enum: true
    dtype_with_values:
      - dtype: "int32"
        value: [2, 3, 34, 35, 36]

  # ── Attribute 范围（Float, random 采样, 带默认值）──
  # value_range 推导: float64 上限 → epsilon>=0 → 推荐 1e-6 → [1e-12, 1e-6]
  # default_value 来源: def.cpp .Attr("epsilon").AttrType(OPTIONAL).Float(1e-6)
  - name: "epsilon"
    type: Attribute
    required: false
    default_value: 0.000001
    io_type: input
    attr_type: Float
    is_enum: false
    dtype_with_values:
      - dtype: "float64"
        value_range: [[1e-12, 1e-6]]
        sampling: random

  # ── Attribute 枚举（ListBool）──
  - name: "output_mask"
    type: Attribute
    required: false
    io_type: input
    attr_type: ListBool
    is_enum: true
    dtype_with_values:
      - dtype: "list[bool]"
        value: [[True, True, True, True, True], [True, True, True, True, False], [True, True, True, False, False]]
```

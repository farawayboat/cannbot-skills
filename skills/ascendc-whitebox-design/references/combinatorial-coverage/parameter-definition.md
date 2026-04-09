# 组合覆盖参数定义规范

> 本文档定义组合覆盖模式下从描述文档提取参数并结构化为 YAML 的规范。

## 参数类型定义

### Tensor 类型

| 字段名 | 类型 | 说明 | 示例 |
| ------ | ---- | ---- | ---- |
| name | string | 参数名称 | "x1" |
| type | string | 固定值 `Tensor` | "Tensor" |
| required | bool | 是否必须 | true |
| io_type | string | 输入输出类型：input/output | "input" |
| format | string | 数据格式 | "ND" |
| dimensions | list[int] | 维度信息 | [1, 2] |
| dtype_with_ranges | list[object] | 数据类型与值配置 | 见下文 |

**dtype_with_ranges 配置规范：**

| 字段名 | 类型 | 必填 | 说明 | 示例 |
| ------ | ---- | ---- | ---- | ---- |
| dtype | string | 是 | 数据类型（bfloat16/float32/float16等） | "float32" |
| value_range | list[list] | 否 | 输入tensor的取值范围（含特殊值），未指定时使用默认值 | [[-1,1],[0,0],["inf","inf"]] |

### Scalar 类型

| 字段名 | 类型 | 说明 | 示例 |
| ------ | ---- | ---- | ---- |
| name | string | 参数名称 | "epsilon" |
| type | string | 固定值 `Scalar` | "Scalar" |
| required | bool | 是否必须 | false |
| io_type | string | 固定值 `input` | "input" |
| is_enum | bool | 是否枚举 | false |
| dtype_with_values | list[object] | 数据类型与值配置 | 见下文 |

**dtype_with_values 配置规范：**

| 字段名 | 类型 | 必填 | 说明 | 示例 |
| ------ | ---- | ---- | ---- | ---- |
| dtype | string | 是 | 数据类型（float32/float64等） | "float32" |
| value_range | list[list] | 否 | 输入scalar的取值范围（含特殊值），is_enum为true时无该字段 | [[-1,1],[0,0],["inf","inf"]] |
| value | list[dtype_value] | 条件必填 | 枚举值列表，is_enum为false时无该字段 | [0, 1, 2, 3] |

## io_type 字段说明

| 取值 | 说明 | 测试处理方式 |
| ---- | ---- | ------------ |
| input | 输入参数，参与算子计算 | 需生成测试数据，定义取值范围和特殊值 |
| output | 输出参数，存储计算结果 | 无需生成数据，无需定义取值范围和特殊值 |

## value_range 使用指南

### 默认值使用

每个 dtype 对应的默认 value_range；如果算子有特殊的数值范围要求（如归一化操作要求 [0, 1]），结合算子功能调整和补充。

**默认 value_range 定义**（完整数据源见 `references/combinatorial-coverage/value-ranges.yaml`，gen 脚本按 dtype 查表采样）：

| dtype | 默认 value_range | 说明 |
| ------- | ----------------- | ---- |
| float16 | [[0, 0.001], [0.001, 0.01], [0.01, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-0.01, 0.01], [-100, 100], [0, 0], [-65504.0, 65504.0], [-0.0078125, 0.0078125], [65504.0, 65504.0], [-65504.0, -65504.0], [-6.103515625e-05, -6.103515625e-05], [6.103515625e-05, 6.103515625e-05], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]] | FP16 取值范围 |
| float32 | [[0, 0.001], [0.001, 0.01], [0.01, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-0.01, 0.01], [-100, 100], [-3.4028235e+38, 3.4028235e+38], [0, 0], [-0.000030517578125, 0.000030517578125], [3.4028235e+38, 3.4028235e+38], [-3.4028235e+38, -3.4028235e+38], [-1.1754943508e-38, -1.1754943508e-38], [1.1754943508e-38, 1.1754943508e-38], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]] | FP32 取值范围 |
| float64 | [[0, 0.001], [0.001, 0.01], [0.01, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-0.01, 0.01], [-100, 100], [-3.4028235e+38, 3.4028235e+38], [0, 0], [3.4028235e+38, 3.4028235e+38], [-3.4028235e+38, -3.4028235e+38], [-0.000030517578125, 0.000030517578125], [-1.1754943508e-38, -1.1754943508e-38], [1.1754943508e-38, 1.1754943508e-38], [1.7976931348623157e+308, 1.7976931348623157e+308], [-1.7976931348623157e+308, -1.7976931348623157e+308], [-2.2250738585072014e-308, -2.2250738585072014e-308], [2.2250738585072014e-308, 2.2250738585072014e-308], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]] | FP64 取值范围 |
| bfloat16 | [[0, 0.001], [0.001, 0.01], [0.01, 1], [-1, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-0.01, 0.01], [-100, 100], [-3.38e+38, 3.38e+38], [0, 0], [-0.000030517578125, 0.000030517578125], [3.3895313892515355e+38, 3.3895313892515355e+38], [-3.3895313892515355e+38, -3.3895313892515355e+38], [-1.1754943508e-38, -1.1754943508e-38], [1.1754943508e-38, 1.1754943508e-38], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]] | BF16 取值范围 |
| int8 | [[0, 1], [1, 2], [2, 10], [-1, 0], [-2, -1], [-10, -2], [-1, 1], [-100, 100], [-10, 10], [0, 0], [-128, 127], [-128, -128], [127, 127]] | INT8 范围 |
| uint8 | [[0, 1], [1, 2], [2, 10], [0, 100], [0, 10], [0, 255], [0, 0], [255, 255]] | UINT8 范围 |
| int16 | [[0, 1], [1, 2], [2, 10], [10, 1000], [-1, 0], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-100, 100], [0, 0], [-32768, 32767], [-32768, -32768], [32767, 32767]] | INT16 范围 |
| uint16 | [[0, 1], [1, 2], [2, 10], [10, 1000], [0, 100], [0, 65535], [0, 0], [65535, 65535]] | UINT16 范围 |
| int32 | [[0, 1], [1, 2], [2, 10], [10, 1000], [-1, 0], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-100, 100], [0, 0], [-2147483648, 2147483647], [-2147483648, -2147483648], [2147483647, 2147483647]] | INT32 范围 |
| uint32 | [[0, 1], [1, 2], [2, 10], [10, 1000], [0, 100], [0, 4294967295], [0, 0], [4294967295, 4294967295]] | UINT32 范围 |
| int64 | [[0, 1], [1, 2], [2, 10], [10, 1000], [-1, 0], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-100, 100], [0, 0], [-9223372036854775808, 9223372036854775807], [-9223372036854775808, -9223372036854775808], [9223372036854775807, 9223372036854775807]] | INT64 范围 |
| uint64 | [[0, 1], [1, 2], [2, 10], [10, 1000], [0, 100], [0, 18446744073709551615], [0, 0], [18446744073709551615, 18446744073709551615]] | UINT64 范围 |
| bool | [[0, 1], [0, 0], [1, 1]] | BOOL 范围 |

### 特殊值表示

特殊值（如 inf, -inf, nan）使用范围表示：
- `["inf", "inf"]` 表示覆盖特殊值 无穷大
- `["-inf", "-inf"]` 表示覆盖特殊值 负无穷大
- `["nan", "nan"]` 表示覆盖特殊值 NaN
- `[0, 0]` 表示覆盖特殊值 0

### Attribute 类型

Attribute 分为**枚举属性**和**范围属性**两种子类型，通过 `is_enum` 字段区分。

#### 枚举属性（is_enum: true）

属性值从有限的可选项列表中选择。

| 字段名 | 类型 | 必填 | 说明 | 示例 |
| ------ | ---- | ---- | ---- | ---- |
| name | string | 是 | 参数名称 | "dst_type" |
| type | string | 是 | 固定值 `Attribute` | "Attribute" |
| required | bool | 是 | 是否必须 | false |
| default_value | dtype_value | 否 | required=false 时的默认值，从 def.cpp 的 `.Float(1e-6)` / `.Int(2)` / `.Bool(true)` 提取。**注意**：YAML 中科学计数法（如 `1e-6`）会被解析为字符串，必须写成十进制形式（如 `0.000001`）或使用 `!!float` 标签 | 0.000001 |
| io_type | string | 是 | 固定值 `input` | "input" |
| attr_type | string | 是 | 属性类型 | "Int" |
| is_enum | bool | 是 | 固定值 `true` | true |
| dtype_with_values | list[object] | 是 | 数据类型与可选项配置 | 见下文 |

**dtype_with_values 配置规范（枚举属性）**：

| 字段名 | 类型 | 必填 | 说明 | 示例 |
| ------ | ---- | ---- | ---- | ---- |
| dtype | string | 是 | 属性数据类型 | "int32" |
| value | list | 是 | **可选项列表**，gen 脚本遍历所有值 | [2, 3] 或 [[True, True], [True, False]] |

#### 范围属性（is_enum: false）

属性值从算子合法的取值范围中生成。

| 字段名 | 类型 | 必填 | 说明 | 示例 |
| ------ | ---- | ---- | ---- | ---- |
| name | string | 是 | 参数名称 | "epsilon" |
| type | string | 是 | 固定值 `Attribute` | "Attribute" |
| required | bool | 是 | 是否必须 | false |
| default_value | dtype_value | 否 | required=false 时的默认值，从 def.cpp 的 `.Float(1e-6)` / `.Int(2)` / `.Bool(true)` 提取。**注意**：YAML 中科学计数法（如 `1e-6`）会被解析为字符串，必须写成十进制形式（如 `0.000001`）或使用 `!!float` 标签 | 0.000001 |
| io_type | string | 是 | 固定值 `input` | "input" |
| attr_type | string | 是 | 属性类型 | "Float" |
| is_enum | bool | 是 | 固定值 `false` | false |
| dtype_with_values | list[object] | 是 | 数据类型与取值范围配置 | 见下文 |

**dtype_with_values 配置规范（范围属性）**：

| 字段名 | 类型 | 必填 | 说明 | 示例 |
| ------ | ---- | ---- | ---- | ---- |
| dtype | string | 是 | 属性数据类型 | "float64" |
| value_range | list[list] | 是 | **算子合法取值范围**，确定方式：类型上下限 → 算子约束修正。gen 脚本从中生成测试值 | [[0, 1.7976931348623157e+308]] |
| sampling | string | 否 | 取值方式：`random` 表示每个用例随机生成一个合法值；不指定时 gen 脚本取区间中点 | "random" |

**value_range 范围确定规则**（三层逐步收窄）：

1. **dtype 自然上下限**：取该 dtype 的类型上下限（如 float64 为 `[-1.7976931348623157e+308, 1.7976931348623157e+308]`）
2. **算子硬约束修正**：根据算子合法性约束修正上下限（如 epsilon 要求 >= 0，则下限改为 0）
3. **使用场景分析**（可选，由 agent 自行判断是否需要）：
   - **优先**：文档明确给出推荐值/建议值时，以推荐值为上界、下限覆盖极小边界场景（如 epsilon 推荐值 1e-6 → `[1e-12, 1e-6]`）
   - **次选**：分析属性在算子公式中的角色，推导合理范围
   - **跳过**：属性无明显场景限制时，保留第 2 层结果即可

**attr_type 说明**：

| attr_type | YAML 中的 dtype | 枚举/范围 | value 格式 | 示例 |
|-----------|----------------|----------|------------|------|
| Float | float64 | 范围 | value_range | epsilon |
| Int | int32 | 枚举或范围 | value 或 value_range | dst_type (枚举), roundingMode (枚举) |
| Bool | bool | 枚举 | value | [true, false] |
| String | string | 枚举 | value | ["NCHW", "NHWC"] |
| ListBool | list[bool] | 枚举 | value（list 的 list） | [[True, True], [True, False], [False, False]] |
| ListInt | list[int] | 枚举 | value（list 的 list） | [[1, 2], [3, 4]] |
| ListFloat | list[float] | 枚举 | value（list 的 list） | [[0.1, 0.9]] |

## 参数定义模板

```yaml
parameters:
  # Tensor 类型参数（输入）
  - name: <参数名>
    type: Tensor
    required: <true|false>
    io_type: input
    format: "<格式>"
    dimensions: [<维度1>, <维度2>, ...]
    dtype_with_ranges:
      - dtype: <数据类型1>
        value_range: [[<min>, <max>], [<min>, <max>], ...]
      - dtype: <数据类型2>
        value_range: [[<min>, <max>], ...]

  # Tensor 类型参数（输出）
  - name: <参数名>
    type: Tensor
    required: <true|false>
    io_type: output
    format: "<格式>"
    dimensions: [<维度1>, <维度2>, ...]
    dtype_with_ranges:
      - dtype: <数据类型1>
      - dtype: <数据类型2>

  # Scalar 枚举类型参数
  - name: <参数名>
    type: Scalar
    required: <true|false>
    io_type: input
    is_enum: true
    dtype_with_values:
      - dtype: <数据类型>
        value: [枚举值1, 枚举值2, ...]  # 必填

  # Scalar 非枚举类型参数
  - name: <参数名>
    type: Scalar
    required: <true|false>
    io_type: input
    is_enum: false
    dtype_with_values:
      - dtype: <数据类型1>
        value_range: [[<min>, <max>], ...]
      - dtype: <数据类型2>
        value_range: [[<min>, <max>], ...]

  # Attribute 枚举属性参数
  - name: <参数名>
    type: Attribute
    required: <true|false>
    io_type: input
    attr_type: Int
    is_enum: true
    dtype_with_values:
      - dtype: <数据类型>
        value: [可选项1, 可选项2, ...]

  # Attribute 范围属性参数（随机采样）
  - name: <参数名>
    type: Attribute
    required: <true|false>
    io_type: input
    attr_type: Float
    is_enum: false
    dtype_with_values:
      - dtype: <数据类型>
        value_range: [[<算子合法下限>, <算子合法上限>]]
        sampling: random

  # Attribute 范围属性参数（离散区间中点）
  - name: <参数名>
    type: Attribute
    required: <true|false>
    io_type: input
    attr_type: Float
    is_enum: false
    dtype_with_values:
      - dtype: <数据类型>
        value_range: [[<min>, <max>], [<min>, <max>], ...]

  # Attribute ListBool 枚举属性参数
  - name: <参数名>
    type: Attribute
    required: <true|false>
    io_type: input
    attr_type: ListBool
    is_enum: true
    dtype_with_values:
      - dtype: list[bool]
        value: [[True, True], [True, False], [False, False], ...]
```

## 参数定义示例

```yaml
parameters:
  # Tensor 输入示例
  - name: "x1"
    type: Tensor
    required: true
    io_type: input
    format: "ND"
    dimensions: [1, 2, 3, 4]
    dtype_with_ranges:
      - dtype: "float16"
        value_range: [[0, 0.001], [0.001, 0.01], [0.01, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-0.01, 0.01], [-100, 100], [0, 0], [-65504.0, 65504.0], [-0.0078125, 0.0078125], [65504.0, 65504.0], [-65504.0, -65504.0], [-6.103515625e-05, -6.103515625e-05], [6.103515625e-05, 6.103515625e-05], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]]

  # Tensor 输出示例
  - name: "y"
    type: Tensor
    required: true
    io_type: output
    format: "ND"
    dimensions: [1, 2, 3, 4]
    dtype_with_ranges:
      - dtype: "float16"
      - dtype: "float32"

  # Scalar 非枚举类型示例（多数据类型）
  # 注意：dtype_with_values 中的数据类型必须与原始资料完全一致，不允许遗漏
  - name: "beta"
    type: Scalar
    required: true
    io_type: input
    is_enum: false
    dtype_with_values:
      - dtype: "float32"
        value_range: [[0, 0.001], [0.001, 0.01], [0.01, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-0.01, 0.01], [-100, 100], [0, 0], [-3.4028235e+38, 3.4028235e+38], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]]
      - dtype: "float16"
        value_range: [[0, 0.001], [0.001, 0.01], [0.01, 1], [1, 2], [2, 10], [10, 1000], [-0.001, 0], [-0.01, -0.001], [-1, -0.01], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-0.01, 0.01], [-100, 100], [0, 0], [-65504.0, 65504.0], ["inf", "inf"], ["-inf", "-inf"], ["nan", "nan"]]
      - dtype: "int32"
        value_range: [[0, 1], [1, 2], [2, 10], [10, 1000], [-1, 0], [-2, -1], [-10, -2], [-1000, -10], [-1, 1], [-100, 100], [0, 0]]

  # Scalar 枚举类型示例
  - name: "roundingMode"
    type: Scalar
    required: true
    io_type: input
    is_enum: true
    dtype_with_values:
      - dtype: "int32"
        value: [0, 1]

  # Attribute 枚举属性示例（Int 枚举）
  - name: "dst_type"
    type: Attribute
    required: false
    io_type: input
    attr_type: Int
    is_enum: true
    dtype_with_values:
      - dtype: "int32"
        value: [2, 3, 34, 35, 36]

  # Attribute 范围属性示例（Float，随机采样，带默认值）
  # 范围确定：float64 类型上下限 [-1.79e+308, 1.79e+308]
  #             → 算子硬约束 epsilon >= 0 → [0, 1.79e+308]
  #             → 场景分析：文档推荐值 1e-6（上界），下限覆盖极小边界 → [1e-12, 1e-6]
  # default_value 来源：def.cpp 中 .Attr("epsilon").AttrType(OPTIONAL).Float(1e-6)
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

  # Attribute ListBool 枚举属性示例
  - name: "output_mask"
    type: Attribute
    required: false
    io_type: input
    attr_type: ListBool
    is_enum: true
    dtype_with_values:
      - dtype: "list[bool]"
        value: [[True, True, True, True, True], [True, True, True, True, False], [True, True, True, False, False], [True, True, False, False, False], [True, False, False, False, False]]
```

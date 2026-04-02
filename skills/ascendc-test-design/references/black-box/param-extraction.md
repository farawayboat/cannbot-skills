# 参数提取规范

> 本文档定义黑盒模式 Step 1 的详细规则：从算子仓文档中提取参数信息，结构化为标准 YAML。

## 数据源分工

黑盒模式不局限于 aclnn 接口，而是面向算子仓全量参数。Step 1.1 按以下三个数据源分工提取信息：

### 源1：def.cpp（op_host/*_def.cpp）— 参数命名 + dtype/format 支持

**职责**：确定参数完整列表、参数命名、各参数的 dtype/format 支持。

1. 读取 def.cpp，提取所有 `this->Input("...")`、`this->Output("...")`、`this->Attr("...")` 注册项
2. **参数名直接使用 def.cpp 注册名称**（如 `x1`, `gamma`, `smooth_scale1`, `beta`, `output_mask`, `dst_type`）
3. 从 `.DataType({...})` 提取 dtype 支持
4. 从 `.Format({...})` 提取 format 支持
5. 从 `.ParamType(REQUIRED/OPTIONAL)` 确定 required

**dtype 列向量对齐**：

def.cpp 中不同参数的 dtype 数组按位置对齐，同一位置的各参数 dtype 构成一组合法组合。

示例（ascend910b 的 aicoreConfig）：
```cpp
static const std::vector<ge::DataType> xDataType91095 = {
    ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT16, ge::DT_BF16,
    ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT16, ge::DT_BF16
};
static const std::vector<ge::DataType> yDataType91095 = {
    ge::DT_INT8, ge::DT_INT8, ge::DT_FLOAT8_E4M3FN, ge::DT_FLOAT8_E4M3FN,
    ge::DT_FLOAT8_E5M2, ge::DT_FLOAT8_E5M2, ge::DT_HIFLOAT8, ge::DT_HIFLOAT8
};
```

对齐后：
```
位置[0]: x=FLOAT16,  y=INT8
位置[1]: x=BF16,     y=INT8
位置[2]: x=FLOAT16,  y=FLOAT8_E4M3FN
位置[3]: x=BF16,     y=FLOAT8_E4M3FN
...
```

**平台区分**：

def.cpp 中通常包含多个平台配置：
- 通用配置：`this->Input("x1").DataType({...})` 等
- 平台特定配置：`aicoreConfig.Input("x1").DataType({...})` 等，通过 `this->AICore().AddConfig("ascend910b")` 关联

提取时需根据目标平台选择对应配置，同时保留通用配置中未被平台配置覆盖的参数（如 Attr）。

### 源2：aclnn md 文档 — 提取约束条件

**职责**：提取输入/输出/属性之间的约束关系（不用于确定参数列表或 dtype）。

提取以下约束类型：

| 约束类型 | 示例 | 提取位置 |
|---------|------|---------|
| 形状约束 | gamma.shape == x1.shape[-1] | 参数说明/使用说明列 |
| 类型推导 | x.dtype == x1.dtype, scale1.dtype == float32 | 各产品型号支持数据类型表 |
| 存在性依赖 | smooth_scale2 仅在 smooth_scale1 存在时有意义 | 参数说明/约束说明 |
| 产品型号差异 | ascend910b 仅支持 INT8 输出 | 各产品型号支持数据类型表 |

暂存提取的约束信息，供 Step 2 约束定义使用。

### 源3：IR proto.h（op_graph/*.proto.h）— 印证约束条件

**职责**：验证 def.cpp 和 aclnn md 中信息的一致性。

1. 确认 def.cpp 中的参数集合与 IR proto.h 的 INPUT/OUTPUT/ATTR 完全一致
2. 验证 dtype/format 支持范围一致
3. 如有冲突，以 def.cpp 为准（def.cpp 是运行时实际生效的注册信息）

### 源4：其他算子描述文件（用户可选提供）— 补充或替代信息

**职责**：当已知信息源（源1~源3）缺失或信息不完整时，作为补充或替代来源。

1. 用户在 Step 0 中提供路径，未提供时跳过
2. 可提取的信息范围包括：参数命名、dtype/format 支持、约束条件等
3. 提取时参照源1~源3 的分工逻辑归类信息

## 参数信息提取

综合多源信息，提取每个参数的以下字段：

| 提取项 | Tensor | Scalar | Attribute |
|--------|--------|--------|-----------|
| name | 源1 注册名 | 源1 注册名 | 源1 注册名 |
| type | `Tensor` | `Scalar` | `Attribute` |
| required | REQUIRED/OPTIONAL | REQUIRED/OPTIONAL | REQUIRED/OPTIONAL |
| io_type | input / output | input（固定） | input（固定） |
| format | def.cpp Format | - | - |
| dimensions | aclnn md 维度信息 | - | - |
| dtype_with_ranges | def.cpp dtype（去重）+ 默认 value_range | - | - |
| dtype_with_values | - | def.cpp dtype + value/value_range | def.cpp dtype + value/value_range |
| attr_type | - | - | Float / Int / ListBool / Bool / String 等 |

## 结构化输出规则

将提取结果按规范格式化为 YAML，关键规则：

- `dtype_with_ranges` 中 `value_range` 使用默认值模板，再根据算子功能调整
- `io_type: output` 的参数不定义 `value_range`
- `is_enum: true` 的参数定义 `value` 而非 `value_range`
- **不遗漏** def.cpp 中注册的任何参数（包括 aclnn 未暴露的）
- 列向量对齐的 dtype 组合信息暂存，供 Step 2 约束定义使用

**参考规范**：[parameter-definition.md](./parameter-definition.md)

## 校验脚本

**执行方式**：主 agent 调用 Bash 运行校验脚本。

```bash
python skills/ascendc-test-design/scripts/black-box/validate_param_def.py \
    {output_dir}/s1_参数定义.yaml
```

**校验内容**：

| 校验项 | 说明 |
|--------|------|
| YAML 语法 | 文件可正确解析 |
| 必填字段 | 每个 parameters 条目都有 name / type / required / io_type |
| Tensor 参数 | 有 format、dimensions、dtype_with_ranges |
| Scalar 参数 | 有 is_enum、dtype_with_values |
| Attribute 参数 | 有 attr_type、dtype_with_values |
| dtype_with_ranges | 每个 dtype 条目都有 dtype 字段 |
| value_range 格式 | 每项为 [min, max] 或 ["特殊值", "特殊值"] |
| output 参数 | dtype_with_ranges 中无 value_range |
| enum 参数 | is_enum=true 时 dtype_with_values 中有 value 字段 |

**输出**：校验通过 → `s1_参数定义.yaml` 就绪；校验失败 → 报告具体错误，主 agent 修正后重新校验。

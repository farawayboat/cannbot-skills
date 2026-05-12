# YAML 输出模板规范

## 基础模板结构

```yaml
precision_standard:
  operator_name: "{aclnn接口名称}"
  level: "{L0/L1/L2}"
  operator_type: "{算子类别}"
  precision_standard_type: "{commercial_standard/experimental_standard/custom}"
  
  thresholds:
    {dtype}:
      avg_re_rtol: {平均相对误差阈值}
      max_re_rtol: {最大相对误差阈值}
      rmse_rtol: {均方根误差阈值}
      small_value: {小值域阈值}
      small_value_atol: {小值域绝对误差}
      atol: {绝对误差}
      p: {p值}
      standard: "{standard类型}"
    
  metadata:
    generated_time: "{生成时间}"
    source_document: "{源文档路径}"
    notes: "{备注说明}"
```

**说明**：
- 商业标准：`precision_standard_type` 为 `commercial_standard`
- 社区标准 float 类型：`precision_standard_type` 为 `experimental_standard`
- 自定义标准：`precision_standard_type` 为 `custom`

## 各类别模板示例

### 计算类 - 商业标准

```yaml
precision_standard:
  operator_name: aclnnAdd
  level: L1
  operator_type: 计算类
  precision_standard_type: commercial_standard
  
  thresholds:
    bfloat16:
      avg_re_rtol: 1.5
      max_re_rtol: 5.0
      rmse_rtol: 1.5
      small_value: 0.00390625
      small_value_atol: 0.0000152587890625
      standard: commercial_standard
    float16:
      avg_re_rtol: 1.5
      max_re_rtol: 5.0
      rmse_rtol: 1.5
      small_value: 0.00048828125
      small_value_atol: 0.0000152587890625
      standard: commercial_standard
    float32:
      avg_re_rtol: 1.5
      max_re_rtol: 5.0
      rmse_rtol: 1.5
      small_value: 0.00006103515625
      small_value_atol: 0.0000000009313225746154785
      standard: commercial_standard
    int64:
      standard: BinaryCompareStandard
  
  metadata:
    generated_time: "2024-01-15T10:30:00"
    source_document: "ops/add/docs/REQUIREMENTS.md"
    notes: "LLM常用算子，采用L1商业标准"
```

### 计算类 - 社区标准

```yaml
precision_standard:
  operator_name: aclnnSubs
  level: L0
  operator_type: 计算类
  precision_standard_type: experimental_standard
  
  thresholds:
    float16:
      avg_re_rtol: 0.000976563
      max_re_rtol: 0.009765625
      standard: experimental_standard
    bfloat16:
      avg_re_rtol: 0.0078125
      max_re_rtol: 0.078125
      standard: experimental_standard
    float32:
      avg_re_rtol: 0.00012207
      max_re_rtol: 0.001220703
      standard: experimental_standard
    int64:
      standard: BinaryCompareStandard
  
  metadata:
    generated_time: "2024-01-15T10:30:00"
    source_document: "docs/aclnnSubs.md"
    notes: "L0接口，社区标准交付"
```

**说明**：社区标准 float 类型使用 `experimental_standard`

### 非计算类

```yaml
precision_standard:
  operator_name: aclnnTranspose
  level: L0
  operator_type: 非计算类
  precision_standard_type: commercial_standard
  
  thresholds:
    all_dtype:
      standard: BinaryCompareStandard
  
  metadata:
    generated_time: "2024-01-15T10:30:00"
    source_document: "ops/transpose/docs/REQUIREMENTS.md"
    notes: "数据搬运类算子，二进制一致验收"
```

### 量化类 - int 输出

```yaml
precision_standard:
  operator_name: aclnnQuantize
  level: L1
  operator_type: 量化类
  precision_standard_type: commercial_standard
  
  thresholds:
    int8:
      atol: 1
      standard: commercial_standard
    int16:
      atol: 1
      standard: commercial_standard
  
  metadata:
    generated_time: "2024-01-15T10:30:00"
    source_document: "ops/quantize/docs/REQUIREMENTS.md"
    notes: "量化输出int，绝对误差≤1"
```

### 随机类

```yaml
precision_standard:
  operator_name: aclnnRand
  level: L0
  operator_type: 随机类
  precision_standard_type: experimental_standard
  
  thresholds:
    all_dtype:
      p: 0.01
      standard: experimental_standard
  
  metadata:
    generated_time: "2024-01-15T10:30:00"
    source_document: "ops/rand/docs/REQUIREMENTS.md"
    distribution: "uniform"
    notes: "均匀分布随机数生成，KS检验p>0.01"
```

### 自定义标准

```yaml
precision_standard:
  operator_name: aclnnCustomOp
  level: L1
  operator_type: 计算类
  precision_standard_type: custom
  
  thresholds:
    float16:
      avg_re_rtol: 2.0
      max_re_rtol: 8.0
      rmse_rtol: 2.0
      small_value: 0.001
      small_value_atol: 0.0001
      standard: custom
  
  custom_thresholds_source: "ops/customop/docs/REQUIREMENTS.md"
  
  metadata:
    generated_time: "2024-01-15T10:30:00"
    source_document: "ops/customop/docs/REQUIREMENTS.md"
    notes: "文档明确指定阈值，采用自定义标准"
```

## 字段取值规范

### 顶层字段

| 字段 | 取值范围 | 说明 |
|------|---------|------|
| operator_name | aclnn接口名称 | 如 aclnnAdd |
| level | L0/L1/L2 | Level等级 |
| operator_type | 非计算类/计算类/量化类/随机类 | 算子类别 |
| precision_standard_type | commercial_standard/experimental_standard/custom | 精度标准类型 |

### thresholds 字段

**dtype 键名**：
- 浮点类型：float16, bfloat16, float32, hifloat32, float8_e4m3, float8_e5m2
- 整数类型：int8, int16, int32, int64, uint8, uint16, uint32, uint64
- 布尔类型：bool（使用 BinaryCompareStandard）
- Complex类型：complex64（与float32一致）、complex32（与float16一致）、complex128（与float32一致）
- 全类型：all_dtype（非计算类、随机类使用）

**阈值字段**：
| 字段 | 数据类型 | 适用场景 |
|------|---------|---------|
| avg_re_rtol | float | 商业标准浮点计算 |
| max_re_rtol | float | 商业标准/社区标准浮点计算 |
| rmse_rtol | float | 商业标准浮点计算 |
| small_value | float | 商业标准浮点计算 |
| small_value_atol | float | 商业标准浮点计算 |
| atol | int | 量化类 int 输出 |
| p | float | 随机类 |
| standard | string | 必填，所有配置 |

### standard 字段取值

| standard 值 | 说明 |
|-------------|------|
| commercial_standard | 商业标准 |
| experimental_standard | 实验标准（社区标准 float 类型） |
| BinaryCompareStandard | 二进制比对（int类、bool、非计算类） |
| custom | 自定义标准 |

### 配置规则

1. **NA 不配置**：表格中标注 NA 的字段，YAML 中不填写
2. **按 dtype 分组**：每个 dtype 单独配置，dtype 全集从 MD 文档提取
3. **standard 字段必填**：每个 dtype 配置中必须包含 standard 字段
4. **int 类和 bool 使用 BinaryCompareStandard**：整数类型和布尔类型仅需 standard 字段
5. **bool 不区分 Level 和算子类型**：bool 统一使用 BinaryCompareStandard
6. **complex64 与 float32 一致**：complex64 使用 float32 的阈值
7. **complex32 与 float16 一致**：complex32 使用 float16 的阈值
8. **complex128 与 float32 一致**：complex128 使用 float32 的阈值
9. **社区标准 float 类型使用 experimental_standard**

## 文件命名与存放

**命名规范**：`precision_standard.yml`

**存放路径**：
- 算子目录：`ops/{operator_name}/tests/st/design/precision_standard.yml`
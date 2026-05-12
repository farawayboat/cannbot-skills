# 算子精度标准阈值表格

## 完整标准表格

**说明**：NA 表示不配置该字段

| Level | 算子类型 | 标准 | 输出dtype | avg_re_rtol | max_re_rtol | rmse_rtol | small_value | small_value_atol | atol | p |
|-------|---------|------|-----------|-------------|-------------|-----------|-------------|------------------|------|---|
| L0 | 计算类/quant类 | 商业标准 | FLOAT16 | 2 | 10 | 2 | 0.000488281 | 1.52588E-05 | NA | NA |
| L0 | 计算类/quant类 | 商业标准 | BFLOAT16 | 2 | 10 | 2 | 0.00390625 | 1.52588E-05 | NA | NA |
| L0 | 计算类/quant类 | 商业标准 | FLOAT32 | 2 | 10 | 2 | 6.10352E-05 | 9.31323E-10 | NA | NA |
| L0 | 计算类/quant类 | 商业标准 | HiFLOAT32 | 2 | 10 | 2 | 0.000244141 | 3.72529E-09 | NA | NA |
| L0 | 计算类/quant类 | 商业标准 | FLOAT8 E4M3 | 2 | 10 | 2 | 0.0625 | 0.015625 | NA | NA |
| L0 | 计算类/quant类 | 商业标准 | FLOAT8 E5M2 | 2 | 10 | 2 | 0.125 | 0.03125 | NA | NA |
| L0 | 计算类 | 商业标准 | int类/bool | NA | NA | NA | NA | NA | NA | NA |
| L1 | 计算类 | 商业标准 | int类/bool | NA | NA | NA | NA | NA | NA | NA |
| L2 | 计算类 | 商业标准 | int类/bool | NA | NA | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类/quant类 | 社区标准 | FLOAT16 | 0.000976563 | 0.009765625 | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类/quant类 | 社区标准 | BFLOAT16 | 0.0078125 | 0.078125 | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类/quant类 | 社区标准 | FLOAT32 | 0.00012207 | 0.001220703 | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类/quant类 | 社区标准 | HiFLOAT32 | 0.000488281 | 0.004882813 | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类/quant类 | 社区标准 | FLOAT8 E4M3 | 0.125 | 1.25 | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类/quant类 | 社区标准 | FLOAT8 E5M2 | 0.25 | 2.5 | NA | NA | NA | NA | NA |
| L0/L1/L2 | 计算类 | 社区标准 | int类/bool | NA | NA | NA | NA | NA | NA | NA |
| L0/L1/L2 | 非计算类 | 商业标准 | 所有dtype | NA | NA | NA | NA | NA | NA | NA |
| L0/L1/L2 | 非计算类 | 社区标准 | 所有dtype | NA | NA | NA | NA | NA | NA | NA |
| L0/L1/L2 | quant类 | 商业标准 | int类 | NA | NA | NA | NA | NA | 1 | NA |
| L0/L1/L2 | quant类 | 社区标准 | int类 | NA | NA | NA | NA | NA | 1 | NA |
| L0/L1/L2 | 所有类型 | 所有标准 | bool | NA | NA | NA | NA | NA | NA | NA |
| L0/L1/L2 | 随机类 | 社区标准 | 所有dtype | NA | NA | NA | NA | NA | NA | 0.01 |
| L1 | 计算类/quant类 | 商业标准 | FLOAT16 | 1.5 | 10 | 1.5 | 0.000488281 | 1.52588E-05 | NA | NA |
| L1 | 计算类/quant类 | 商业标准 | BFLOAT16 | 1.5 | 10 | 1.5 | 0.00390625 | 1.52588E-05 | NA | NA |
| L1 | 计算类/quant类 | 商业标准 | FLOAT32 | 1.5 | 10 | 1.5 | 6.10352E-05 | 9.31323E-10 | NA | NA |
| L1 | 计算类/quant类 | 商业标准 | HiFLOAT32 | 1.5 | 10 | 1.5 | 0.000244141 | 3.72529E-09 | NA | NA |
| L1 | 计算类/quant类 | 商业标准 | FLOAT8 E4M3 | 1.5 | 10 | 1.5 | 0.0625 | 0.015625 | NA | NA |
| L1 | 计算类/quant类 | 商业标准 | FLOAT8 E5M2 | 1.5 | 10 | 1.5 | 0.125 | 0.03125 | NA | NA |
| L2 | 计算类/quant类 | 商业标准 | FLOAT16 | 1.2 | 10 | 1.2 | 0.000488281 | 1.52588E-05 | NA | NA |
| L2 | 计算类/quant类 | 商业标准 | BFLOAT16 | 1.2 | 10 | 1.2 | 0.00390625 | 1.52588E-05 | NA | NA |
| L2 | 计算类/quant类 | 商业标准 | FLOAT32 | 1.2 | 10 | 1.2 | 6.10352E-05 | 9.31323E-10 | NA | NA |
| L2 | 计算类/quant类 | 商业标准 | HiFLOAT32 | 1.2 | 10 | 1.2 | 0.000244141 | 3.72529E-09 | NA | NA |
| L2 | 计算类/quant类 | 商业标准 | FLOAT8 E4M3 | 1.2 | 10 | 1.2 | 0.0625 | 0.015625 | NA | NA |
| L2 | 计算类/quant类 | 商业标准 | FLOAT8 E5M2 | 1.2 | 10 | 1.2 | 0.125 | 0.03125 | NA | NA |

## Complex 类型映射规则

**complex64 与 float32 一致，complex32 与 float16 一致**

| Complex 类型 | 对应 Float 类型 | 阈值来源 |
|-------------|----------------|---------|
| complex64 | float32 | 使用 float32 的阈值 |
| complex32 | float16 | 使用 float16 的阈值 |

**示例**：
- 商业标准 L1 complex64：avg_re_rtol=1.5, max_re_rtol=5, rmse_rtol=1.5（与 float32 一致）
- 社区标准 complex32：avg_re_rtol=0.000976563, max_re_rtol=0.009765625（与 float16 一致）

## YAML 配置示例

### 示例：aclnnAdd（商业标准 L1）

算子类型：计算类，支持输出 dtype：float16、bfloat16、float32、int64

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
```

### 示例：aclnnTranspose（非计算类）

```yaml
precision_standard:
  operator_name: aclnnTranspose
  level: L0
  operator_type: 非计算类
  precision_standard_type: commercial_standard
  
  thresholds:
    all_dtype:
      standard: BinaryCompareStandard
```

### 示例：aclnnQuantize（量化类 int 输出）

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
```

### 示例：aclnnRand（随机类）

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
```

### 示例：aclnnSubs（社区标准）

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
    int8:
      standard: BinaryCompareStandard
    int16:
      standard: BinaryCompareStandard
    int32:
      standard: BinaryCompareStandard
    int64:
      standard: BinaryCompareStandard
    uint8:
      standard: BinaryCompareStandard
    bool:
      standard: BinaryCompareStandard
```

**说明**：
- 社区标准 float 类型使用 `experimental_standard`
- int 类和 bool 使用 `BinaryCompareStandard`

## 阈值字段说明

| 字段 | 含义 | 适用场景 |
|------|------|---------|
| avg_re_rtol | 平均相对误差阈值（MERE Ratio） | 商业标准计算类/量化类浮点输出 |
| max_re_rtol | 最大相对误差阈值（MARE Ratio） | 商业标准计算类/量化类浮点输出 |
| rmse_rtol | 均方根误差阈值（RMSE Ratio） | 商业标准计算类/量化类浮点输出 |
| small_value | 小值域判定阈值 | 商业标准浮点计算 |
| small_value_atol | 小值域绝对误差阈值 | 商业标准浮点计算 |
| atol | 绝对误差阈值 | 量化类 int 输出 |
| p | KS检验 p 值阈值 | 随机类算子 |
| standard | 精度标准类型标识 | 所有配置 |

## standard 字段取值

| standard 值 | 说明 | 适用场景 |
|-------------|------|---------|
| commercial_standard | 商业标准 | 商业交付算子 |
| experimental_standard | 实验标准（社区标准） | 社区贡献算子 float 类型 |
| BinaryCompareStandard | 二进制比对 | 非计算类、整数计算类 |

## 配置原则

1. **NA 不配置**：表格中标注 NA 的字段，在 YAML 中不填写
2. **按 dtype 分组**：每个 dtype 单独配置阈值，dtype 全集从 MD 文档提取
3. **standard 字段必填**：每个 dtype 配置中必须包含 standard 字段
4. **int 类和 bool 使用 BinaryCompareStandard**：整数计算类和 bool 无需配置具体阈值，仅需 standard 字段
5. **bool 不区分 Level 和算子类型**：bool 统一使用 BinaryCompareStandard
6. **社区标准 float 类型使用 experimental_standard**：`precision_standard_type` 和各 dtype 的 `standard` 均为 `experimental_standard`
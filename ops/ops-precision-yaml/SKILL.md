---
name: ops-precision-yaml
description: 算子精度标准 YAML 生成技能。根据开发设计文档、SE设计文档、aclnn接口文档分析算子Level等级、精度标准、算子类别，自动生成精度标准 YAML 文件。当需要以下任务时使用：(1) 为算子生成精度验收标准 YAML；(2) 判断算子Level等级；(3) 确定算子精度标准和阈值；(4) 分类算子类别。
---

# 算子精度标准 YAML 生成

本技能根据算子设计文档和接口文档，分析并生成算子精度标准 YAML 文件。

## 核心工作流程

### 1. 判断 Level 等级

根据开发设计文档或 SE 设计文档判断算子 Level 等级：

| Level | 适用场景 | 用例规模 |
|-------|---------|---------|
| **L0** | 常规算子，非敏感业务 | ≥5,000 |
| **L1** | 重要算子，LLM/多模态/推荐系统 | ≥10,000 |
| **L2** | 关键算子，核心业务 | ≥30,000 |

**判断依据**：参考 [level-classification.md](references/level-classification.md)

**默认策略**：
- 当开发设计文档**未明确交付标准**时，默认使用**社区标准 + L0等级**
- 这是保守策略，确保最低用例规模≥5,000，精度要求相对宽松
- 适用于新算子、测试算子、或文档缺失的情况

### 2. 判断算子类别

根据 aclnn 接口 MD 文档的实现逻辑判断算子类别：

```
算子类别判断流程（从 MD 文档功能描述分析）
├─ 随机数生成？ → 随机类（如 rand、randn、uniform）
├─ 数据搬运/Cast/Shape操作？ → 非计算类（如 copy、transpose、reshape）
├─ 量化/反量化操作？ → 量化类
│   ├─ 输出dtype为int型 → 整数型量化
│   └─ 输出dtype为float型 → 浮点型量化
└─ 数值计算操作 → 计算类
    ├─ 输出dtype为int型 → 整数计算类（BinaryCompareStandard）
    └─ 输出dtype为float型 → 浮点计算类
```

**详细判断规则**：参考 [operator-category.md](references/operator-category.md)

### 3. 从 MD 文档提取输出 dtype 【必须执行】

> ⚠️ **重要警告**：此步骤是生成精度标准 YAML 的核心环节，**必须执行**，不可跳过！
> 
> - **禁止猜测或使用默认 dtype**：不同算子支持的 dtype 各不相同，必须从 MD 文档中准确提取
> - **禁止使用示例中的 dtype**：示例仅用于演示格式，实际 dtype 必须从目标算子的 MD 文档提取
> - **只有用户明确指定 `--output-dtypes` 参数时才可跳过此步骤**

#### 3.1 所有算子类型都必须从 MD 文档提取

> ⚠️ **强制要求**：无论算子类型如何，都必须从 MD 文档中提取输出 dtype！

| 算子类别 | 是否需要提取 | thresholds 配置方式 |
|---------|------------|-------------------|
| 非计算类 | ✅ **必须提取** | 提取后全部使用 BinaryCompareStandard |
| 随机类 | ✅ **必须提取** | 提取后全部使用 experimental_standard + p 字段 |
| 计算类 | ✅ **必须提取** | 浮点类型使用对应阈值，int类使用 BinaryCompareStandard |
| 量化类 | ✅ **必须提取** | int 输出使用 atol，float 输出使用对应阈值 |

**为什么非计算类和随机类也需要提取？**
- 非计算类（如 transpose、reshape）虽然精度要求相同，但不同算子支持的 dtype 不同
- 随机类（如 rand）不同算子可能支持不同的 dtype 范围
- 提取 dtype 确保 thresholds 配置与实际算子能力一致

#### 3.2 MD 文档提取方法（计算类/量化类）

**第一步：定位 MD 文档**
- 使用 Glob 工具搜索：`glob pattern="**/aclnn*.md"` 或具体算子 MD 文件
- 确认文档存在后，使用 Read 工具读取完整内容

**第二步：查找输出参数定义**

MD 文档中输出参数的典型位置：

```
位置1：参数说明表格
┌─────────────────────────────────────────────────────────┐
│ 参数名 | 数据类型 | 输入/输出 | 说明                    │
├─────────────────────────────────────────────────────────┤
│ y      | float16, bfloat16, float32, int64 | OUTPUT | 输出张量 │  ← 重点关注
└─────────────────────────────────────────────────────────┘

位置2：函数原型定义
aclnnAdd(ctx, x, y, ...)
其中 y 为输出参数

位置3：参数详细说明章节
- y（输出）：输出张量，支持数据类型：float16、bfloat16、float32、int64
```

**第三步：提取 dtype 全集**

从以下关键词提取：
- `数据类型`、`dtype`、`支持类型`、`可选类型`
- `float16`、`float32`、`bfloat16`、`bf16`、`int8`、`int16`、`int32`、`int64`、`bool`
- 注意区分大小写：`FLOAT16` 和 `float16` 都需要识别

**完整 dtype 类型列表**：
```
浮点类型：float16、float32、bfloat16、hifloat32、float8_e4m3、float8_e5m2
整数类型：int8、int16、int32、int64、uint8、uint16、uint32、uint64
布尔类型：bool
复数类型：complex64、complex32、complex128
```

#### 3.3 实际提取示例

**示例：aclnnAdd.md 提取过程**

```markdown
# aclnnAdd 接口文档（部分内容）

## 参数说明
| 参数名 | 数据类型 | 输入/输出 | 说明 |
|-------|---------|----------|------|
| x | float16, bfloat16, float32, int64 | INPUT | 输入张量 |
| y | float16, bfloat16, float32, int64 | OUTPUT | 输出张量，结果存储位置 |

## 支持的数据类型
本算子支持：float16、bfloat16、float32、int64
```

**提取结果**：
```
输出 dtype 全集：float16、bfloat16、float32、int64

对应 thresholds 配置：
- float16 → 浮点计算类阈值
- bfloat16 → 浮点计算类阈值
- float32 → 浮点计算类阈值
- int64 → BinaryCompareStandard
```

**示例：aclnnAbs.md 提取过程**

```markdown
# aclnnAbs 接口文档（部分内容）

## 输出参数
| 参数 | 类型 | 说明 |
|-----|------|------|
| output | float16, float32, bfloat16, int8, int16, int32, int64, uint8, uint16, uint32, uint64, bool | 输出绝对值 |
```

**提取结果**：
```
输出 dtype 全集：float16, float32, bfloat16, int8, int16, int32, int64, uint8, uint16, uint32, uint64, bool
共 12 种 dtype
```

#### 3.4 验证提取结果

生成 YAML 后，必须验证：
1. thresholds 中的 dtype 数量与 MD 文档定义一致
2. 每个 dtype 都有对应的阈值配置
3. int 类和 bool 使用 BinaryCompareStandard
4. 浮点类型使用对应标准阈值

#### 3.5 特殊情况处理

| 情况 | 处理方法 |
|-----|---------|
| MD 文档不存在 | 提示用户提供 MD 文档路径 |
| MD 文档中未找到输出参数 | 使用 Grep 搜索 `OUTPUT`、`output`、`输出` 关键词 |
| dtype 定义模糊（如"支持所有类型"） | 询问用户确认具体 dtype |
| 存在多个输出参数 | 合并所有输出参数的 dtype，取全集 |

### 4. 判断精度标准类型

从设计文档中提取精度标准信息：

```
文档明确标注精度标准？
├─ 商业标准 → 使用商业标准阈值表格（需指定Level等级）
├─ 社区标准 → 使用社区标准阈值表格（无Level区分）
└─ 未明确 → 默认使用社区标准 + L0等级
              这是保守策略，适用于：
              ├─ 新算子开发阶段
              ├─ 文档缺失或未完善
              ├─ 测试验证阶段
              └─ 对精度要求不敏感的场景
```

**默认策略（社区标准 + L0）**：
- **触发条件**：开发设计文档未明确交付标准
- **Level等级**：L0（用例规模≥5,000）
- **精度标准**：社区标准（experimental_standard）
- **适用场景**：
  - 新算子首次交付
  - 文档缺失或不完整
  - 快速验证测试
  - 对精度要求宽松的场景

**精度标准对比**：

| 标准类型 | Level要求 | 精度要求 | 适用场景 |
|---------|----------|---------|---------|
| **商业标准** | 需指定L0/L1/L2 | 严格（分级） | 生产交付、正式发布 |
| **社区标准** | 无需指定 | 相对宽松 | 开发测试、快速验证 |
| **自定义** | 不适用 | 用户定义 | 特殊需求、特殊场景 |

**精度标准表格**：参考 [precision-standard-table.md](references/precision-standard-table.md)

### 5. 生成精度标准 YAML

> ⚠️ **必须使用 `--aclnn-md` 参数**：从 MD 文档自动提取输出 dtype，禁止省略此参数！
> 
> 只有当用户明确告知输出 dtype 时，才可使用 `--output-dtypes` 替代。

**精度标准输出文件结构**：

```
agent-testing/configs/
├── {operator_name}/                        # 原始精度标准（按算子名称分目录）
│   └── standard/
│       └── {operator_name}_precision_standard.yml
│
└── TuringAclnn_standard/                   # TuringAclnn仓精度标准（汇总）
    ├── op_precision_standard_vector.yml    # 商业标准 + 二进制一致标准
    └── op_precision_community_standard.yml # 社区标准
```

**文件说明**：

| 文件类型 | 位置 | 内容 | 用途 |
|---------|------|------|------|
| 原始精度标准 | `configs/{op_name}/standard/` | 单个算子完整信息（含元数据） | 存档、追溯 |
| TuringAclnn汇总标准 | `configs/TuringAclnn_standard/` | 多算子汇总（简化格式） | 测试框架使用 |

使用脚本自动生成 YAML 文件：

**示例1：社区标准（默认策略）**

```bash
# 使用默认值：社区标准 + L0等级
# 输出到: op_precision_community_standard.yml
python skills/ops-precision-yaml/scripts/generate_precision_yaml.py \
    --operator-name aclnnSilu \
    --aclnn-md inputs/aclnnSilu/docs/aclnnSilu.md

# 输出位置：agent-testing/configs/TuringAclnn_standard/op_precision_community_standard.yml
# 字段：avg_re_rtol, max_re_rtol
```

**示例2：商业标准**

```bash
# 明确指定商业标准
# 输出到: op_precision_standard_vector.yml
python skills/ops-precision-yaml/scripts/generate_precision_yaml.py \
    --operator-name aclnnAdd \
    --level L1 \
    --operator-type 计算类 \
    --precision-standard 商业标准 \
    --aclnn-md inputs/aclnnAdd/docs/aclnnAdd.md

# 输出位置：agent-testing/configs/TuringAclnn_standard/op_precision_standard_vector.yml
# 字段：avg_re_rtol, max_re_rtol, rmse_rtol, small_value, small_value_atol
```

**示例3：二进制一致标准（非计算类算子）**

```bash
# 非计算类算子自动使用BinaryCompareStandard
# 输出到: op_precision_standard_vector.yml
python skills/ops-precision-yaml/scripts/generate_precision_yaml.py \
    --operator-name aclnnAbs \
    --operator-type 非计算类 \
    --output-dtypes float16 int32

# 输出位置：agent-testing/configs/TuringAclnn_standard/op_precision_standard_vector.yml
# 字段：standard: BinaryCompareStandard
```

**参数说明**：
- `--operator-name`: aclnn接口名称（必填）
- `--level`: Level等级（可选，默认L0）
- `--operator-type`: 算子类别（可选，默认计算类）
- `--precision-standard`: 精度标准（可选，默认社区标准）
- `--aclnn-md`: aclnn接口MD文档路径（强烈建议使用）
- `--output-dtypes`: 手动指定输出数据类型列表（仅当用户明确告知时使用）
- `--custom-thresholds`: 自定义阈值（JSON格式，可选）
- `--output`: 自定义输出文件路径（可选，默认输出到agent-testing/configs/TuringAclnn_standard/op_precision_standard_vector.yml）
- `--output-dir`: 输出基准目录（默认agent-testing/configs）

## YAML 输出格式

生成的 YAML 文件结构（按 dtype 分组配置阈值，NA 不配置）：

**标准目录结构**：

```
agent-testing/configs/
├── aclnnGelu/
│   └── standard/
│       └── aclnnGelu_precision_standard.yml
├── aclnnAdd/
│   └── standard/
│       └── aclnnAdd_precision_standard.yml
└── aclnnSub/
    └── standard/
        └── aclnnSub_precision_standard.yml
```

**批量生成**：

```bash
# 批量生成多个算子的精度标准
python skills/ops-precision-yaml/scripts/generate_precision_yaml.py \
    --batch-config batch_config.yaml \
    --batch-output-dir agent-testing/configs

# 每个算子自动生成到对应目录：
# configs/aclnnAdd/standard/aclnnAdd_precision_standard.yml
# configs/aclnnSub/standard/aclnnSub_precision_standard.yml
```

**批量配置文件示例**：

```yaml
operators:
  - operator_name: aclnnAdd
    level: L1
    operator_type: 计算类
    precision_standard: 商业标准
    aclnn_md: inputs/aclnnAdd/docs/aclnnAdd.md
    
  - operator_name: aclnnSub
    level: L0
    operator_type: 计算类
    precision_standard: 社区标准  # 默认值
    aclnn_md: inputs/aclnnSub/docs/aclnnSub.md
```

**商业标准示例**：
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

**社区标准示例**：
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
```

**说明**：
- 社区标准 float 类型：`precision_standard_type` 和 `standard` 字段均为 `experimental_standard`
- 社区标准无 `rmse_rtol`、`small_value`、`small_value_atol` 配置（表格为 NA）
- int 类统一使用 `BinaryCompareStandard`

**完整模板规范**：参考 [yaml-template.md](references/yaml-template.md)

## 使用脚本工具

### generate_precision_yaml.py

**功能**：根据输入参数生成精度标准 YAML 文件

> ⚠️ **必须参数**：`--aclnn-md` 或 `--output-dtypes` 二选一，不能同时省略！
> - 使用 `--aclnn-md`：脚本自动从 MD 文档提取输出 dtype
> - 使用 `--output-dtypes`：用户手动指定输出 dtype（仅当用户明确告知时使用）

**计算类 - 商业标准用法（推荐：从 MD 文档提取）**：
```bash
python scripts/generate_precision_yaml.py \
    --operator-name aclnnAdd \
    --level L1 \
    --operator-type 计算类 \
    --precision-standard 商业标准 \
    --aclnn-md docs/aclnnAdd.md \
    --output precision_standard.yml
```

**手动指定 dtype 用法（仅当用户明确告知 dtype 时）**：
```bash
# ⚠️ 注意：仅当用户明确告知输出 dtype 时才使用此方式，否则必须使用 --aclnn-md
python scripts/generate_precision_yaml.py \
    --operator-name aclnnAdd \
    --level L1 \
    --operator-type 计算类 \
    --precision-standard 商业标准 \
    --output-dtypes float16 bfloat16 float32 int64 \
    --output precision_standard.yml
```

**非计算类用法**：
```bash
# 非计算类也必须从 MD 文档提取 dtype
python scripts/generate_precision_yaml.py \
    --operator-name aclnnTranspose \
    --level L0 \
    --operator-type 非计算类 \
    --precision-standard 商业标准 \
    --aclnn-md docs/aclnnTranspose.md \
    --output precision_standard.yml
```

**量化类用法**：
```bash
python scripts/generate_precision_yaml.py \
    --operator-name aclnnQuantize \
    --level L1 \
    --operator-type 量化类 \
    --precision-standard 商业标准 \
    --aclnn-md docs/aclnnQuantize.md \
    --output precision_standard.yml
```

**随机类用法**：
```bash
# 随机类也必须从 MD 文档提取 dtype
python scripts/generate_precision_yaml.py \
    --operator-name aclnnRand \
    --level L0 \
    --operator-type 随机类 \
    --precision-standard 社区标准 \
    --aclnn-md docs/aclnnRand.md \
    --output precision_standard.yml
```

**自定义阈值用法**：
```bash
python scripts/generate_precision_yaml.py \
    --operator-name aclnnCustomOp \
    --level L1 \
    --operator-type 计算类 \
    --precision-standard 自定义 \
    --aclnn-md docs/aclnnCustomOp.md \
    --custom-thresholds '{"float16":{"avg_re_rtol":2.0,"max_re_rtol":8.0}}' \
    --output precision_standard.yml
```

**批量生成用法**：
```bash
python scripts/generate_precision_yaml.py \
    --batch-config batch_config.yml \
    --output-dir ops/
```

**批量配置文件格式**：
```yaml
operators:
  - operator_name: aclnnAdd
    level: L1
    operator_type: 计算类
    precision_standard: 商业标准
    output_dtypes: [float16, bfloat16, float32, int64]
    source_document: ops/add/docs/REQUIREMENTS.md
    notes: LLM常用算子
    
  - operator_name: aclnnTranspose
    level: L0
    operator_type: 非计算类
    precision_standard: 商业标准
    output_dtypes: [float16, float32]
    source_document: ops/transpose/docs/REQUIREMENTS.md
```

## 配置规则

1. **NA 不配置**：表格中标注 NA 的字段，在 YAML 中不填写
2. **按 dtype 分组**：每个 dtype 单独配置阈值
   - ⚠️ **dtype 全集必须从 MD 文档提取**，禁止猜测或使用默认值
   - 仅当用户明确指定 `--output-dtypes` 时可跳过 MD 文档提取
3. **standard 字段必填**：每个 dtype 配置中必须包含 standard 字段
4. **int 类和 bool 使用 BinaryCompareStandard**：整数类型和布尔类型仅需 standard 字段
5. **bool 不区分 Level 和算子类型**：bool 统一使用 BinaryCompareStandard
6. **complex64 与 float32 一致**：complex64 使用 float32 的阈值
7. **complex32 与 float16 一致**：complex32 使用 float16 的阈值
8. **complex128 与 float32 一致**：complex128 使用 float32 的阈值
9. **社区标准 float 类型使用 experimental_standard**：`precision_standard_type` 和各 dtype 的 `standard` 均为 `experimental_standard`

## TuringAclnn 仓精度标准 YAML 转换

当用户明确说明需要生成 TuringAclnn 仓精度标准 YAML 时，在框架最后阶段使用转换脚本将元 YAML 转换为 TuringAclnn 格式。

> ⚠️ **重要警告**：TuringAclnn 框架精度标准有严格要求，不符合条件的场景一律报错！

### 支持转换的场景

| 场景 | 元 YAML 特征 | TuringAclnn 格式 |
|------|-------------|-----------------|
| 商业标准浮点计算类 | **必须包含全部5个阈值字段**：avg_re_rtol、max_re_rtol、rmse_rtol、small_value、small_value_atol | BenchmarkCompareStandard |
| int类/bool/非计算类 | standard: BinaryCompareStandard | BinaryCompareStandard |

**关键要求**：浮点类型必须同时包含以下5个字段才能转换：
- avg_re_rtol
- max_re_rtol
- rmse_rtol
- small_value
- small_value_atol

### 不支持转换的场景（一律报错）

| 场景 | 元 YAML 特征 | 报错信息 |
|------|-------------|---------|
| 社区标准浮点类型 | 缺少 rmse_rtol、small_value、small_value_atol | 缺少必需阈值字段 [...]，不支持 TuringAclnn 框架精度测试 |
| 随机类 | 含 p 字段 | 随机类算子（含 p 字段）不支持 TuringAclnn 框架精度测试 |
| 量化类 int 输出 | 含 atol 字段 | 量化类 int 输出（含 atol 字段）不支持 TuringAclnn 框架精度测试 |
| 其他不完整阈值 | 缺少任意必需字段 | 缺少必需阈值字段 [...]，不支持 TuringAclnn 框架精度测试 |

**注意**：社区标准浮点类型只包含 avg_re_rtol 和 max_re_rtol，缺少 rmse_rtol、small_value、small_value_atol，因此**不支持转换为 TuringAclnn 格式**！

### 转换格式对比

**元 YAML 格式**：
```yaml
precision_standard:
  operator_name: aclnnAdd
  level: L1
  operator_type: 计算类
  precision_standard_type: commercial_standard
  thresholds:
    float16:
      avg_re_rtol: 1.5
      max_re_rtol: 5.0
      rmse_rtol: 1.5
      small_value: 0.00048828125
      small_value_atol: 0.0000152587890625
      standard: commercial_standard
    int64:
      standard: BinaryCompareStandard
```

**TuringAclnn YAML 格式** (op_precision_standard_vector.yml)：
```yaml
aclnnAdd:
  float16:
    avg_re_rtol: 1.5
    max_re_rtol: 5.0
    rmse_rtol: 1.5
    small_value: 0.00048828125
    small_value_atol: 0.0000152587890625
    standard: BenchmarkCompareStandard
  int64:
    standard: BinaryCompareStandard
```

### 转换规则

1. **算子名称**：保留原始名称（aclnnAdd → aclnnAdd）
2. **standard 字段映射**：
   - commercial_standard → BenchmarkCompareStandard
   - experimental_standard → BenchmarkCompareStandard
   - BinaryCompareStandard → BinaryCompareStandard
3. **阈值字段保留**：avg_re_rtol、max_re_rtol、rmse_rtol、small_value、small_value_atol
4. **输出文件名**：固定为 `op_precision_standard_vector.yml`
5. **输出目录**：`result/`

### 使用转换脚本

**单文件转换**：
```bash
python scripts/convert_to_turing_aclnn.py \
    --source precision_standard.yml \
    --output result/op_precision_standard_vector.yml
```

**批量转换**：
```bash
python scripts/convert_to_turing_aclnn.py \
    --source precision_standard1.yml precision_standard2.yml \
    --output result/op_precision_standard_vector.yml \
    --append
```

**追加模式**：如果 `op_precision_standard_vector.yml` 已存在，新增算子会追加到文件末尾，不会覆盖已有内容。

### 完整工作流程示例

当用户请求生成 TuringAclnn 仓精度标准时：

```bash
# Step 1: 生成元 YAML
python scripts/generate_precision_yaml.py \
    --operator-name aclnnAdd \
    --level L1 \
    --operator-type 计算类 \
    --precision-standard 商业标准 \
    --output-dtypes float16 bfloat16 float32 int64 \
    --output result/aclnnAdd_precision_standard.yml

# Step 2: 转换为 TuringAclnn 格式
python scripts/convert_to_turing_aclnn.py \
    --source result/aclnnAdd_precision_standard.yml \
    --output result/op_precision_standard_vector.yml \
    --append
```

## 参考文件

### 技能文档

- **[precision-standard-table.md](references/precision-standard-table.md)** - 完整精度标准阈值表格及配置示例
- **[level-classification.md](references/level-classification.md)** - Level等级分类指南
- **[operator-category.md](references/operator-category.md)** - 算子类别判断规则
- **[yaml-template.md](references/yaml-template.md)** - YAML输出模板规范

### 自动化工具

- **[scripts/generate_precision_yaml.py](scripts/generate_precision_yaml.py)** - 精度标准 YAML 生成脚本
- **[scripts/convert_to_turing_aclnn.py](scripts/convert_to_turing_aclnn.py)** - TuringAclnn 仓格式转换脚本
# 约束编写指南

本文档为编写 `04_constraints.py` 约束模块提供完整参考：先通过**场景枚举**（§0）确保每条约束的语义空间被完整覆盖，再按 `@solves` 规范（§1-§4）实现约束函数。

---

## 0. 场景枚举（@solves 前置步骤）

约束关系被正确识别 ≠ 约束被正确实现。最常见的缺陷是**语义折叠**：@solves 只实现了最简子场景（如将"广播"实现为"完全相同 shape"），覆盖率报告不会报警。场景枚举在写 @solves 之前显式列出每条约束的所有合法子场景，作为实现的设计依据。

### 0.1 识别需要枚举的约束

从 `01_parameter_description.md` 的"补充说明"列提取所有参数间约束关系，按关键词判断是否需要枚举：

| 关键词 | 子场景数 | 说明 |
|--------|---------|------|
| 广播 / broadcast | ≥ 3 | 含：完全相同、含 size=1 维、ndim 不同 |
| 可转换 / convertible / 兼容 | ≥ 2 | 含：exact match、兼容但不同 |
| 或 / 或者（"A或广播后满足B"） | ≥ 2 | 两种路径各自独立 |
| 若 A 则 X 否则 Y | ≥ 2 | 两分支 |
| 满足公式 / 满足以下公式 | ≥ 2 | 公式中各变量的边界组合 |
| 一致 / 相同 / 等于 | 1 | 不需要枚举（单一场景） |

判断规则：子场景数 ≥ 2 → 必须枚举；只有一种合法输出 → 跳过。

### 0.2 预设场景库

以下为常见约束关键词的标准子场景清单，直接取用：

**关键词：广播 / broadcast**

| 子场景 | 描述 | shape_list 示例（2 个 tensor） |
|--------|------|-------------------------------|
| S1 | 完全相同 shape | `[[2,3], [2,3]]` |
| S2 | 含 size=1 维度的可广播 shape | `[[1,3], [2,3]]` 或 `[[2,1], [2,3]]` |
| S3 | ndim 不同的可广播 shape | `[[3], [2,3]]` |

当 `dimensions` 因子包含 0 时，增加 S4：0D 标量参与广播 `[[], [2,3]]`。

**关键词：可转换 / convertible**

| 子场景 | 描述 | dtype 对 |
|--------|------|---------|
| S1 | 完全相同 dtype | `(float32, float32)` |
| S2 | 不同但可转换的 dtype 对 | `(float16, float32)` |

**关键词：若 A 则 X 否则 Y**

| 子场景 | 描述 |
|--------|------|
| S1 | 条件 A=true 时，返回 X 分支的值 |
| S2 | 条件 A=false 时，返回 Y 分支的值 |

**关键词：满足公式**

对公式中每个变量取边界值和典型值组合：

| 子场景 | 变量取值 |
|--------|---------|
| S1 | 全部变量取最小值（各变量 = 下界） |
| S2 | 全部变量取最大值（各变量 = 上界） |
| S3 | 典型中间值 |
| S4 | 变量间的边界组合（部分上界 + 部分下界） |

当预设场景库不适用时，对约束关系的语义空间做正交分解：识别自由度 → 列举合法取值 → 取笛卡尔积。

### 0.3 枚举表输出格式

将结果保存至 `ops/{operator_name}/tests/st/design/03_scenario_enumeration.md`，格式如下：

```markdown
# {算子名} 场景枚举

## 约束关系清单

| ID | 约束描述 | 涉及参数 | 关键词 | 需要枚举 | @solves target |
|----|---------|---------|--------|---------|---------------|
| C1 | ... | ... | 广播 | 是 | indices.shape_list |
| C2 | ... | ... | 一致 | 否 | values.dtype |

## 子场景枚举

### C1: {约束描述}

| 子场景 ID | 描述 | @solves 应生成的值示例 |
|----------|------|---------------------|
| C1-S1 | ... | ... |

## 场景覆盖验证

（步骤 4 阶段A 执行后回填）

| 子场景 ID | 是否出现 | 出现次数 | 备注 |
|----------|---------|---------|------|
```

### 0.4 反模式与自检

场景枚举的目的是防止以下 @solves 实现反模式：

| 反模式 | 代码特征 | 后果 | 修复 |
|--------|---------|------|------|
| **复制传播** | `[list(shape)] * N` | TensorList 中所有 tensor 永远相同 | 独立生成每个 tensor 的 shape |
| **单一返回** | 始终返回 `sources[0]` | 永远只覆盖 exact match | 使用 `Candidates()` 或随机分支 |
| **忽略广播** | 取 `shape_list[0]` 作为广播结果 | 广播结果 shape 错误 | 实现完整的广播结果计算 |
| **分支缺失** | 只有 if 没有 else | 某条件下的子场景永远不出现 | 补全所有分支 |

**自检方法**：编写完 @solves 函数后，用固定参数调用 100 次，统计不同输出的种类数。种类 < 5 → 语义折叠风险高，检查函数实现。

### 0.5 生成后验证

步骤 4 阶段A（约束校验）完成后，回填枚举表的"场景覆盖验证"节，确认每个子场景至少出现一次。若某子场景未出现，定位对应 @solves 函数修复。

---

## 1. `@solves` 装饰器规范

```python
from solver import solves, Candidates, SKIP, NOT_APPLICABLE

@solves(target, sources)
def solve_xxx(source_1_value, source_2_value, ...):
    ...
```

| 参数 | 说明 |
|------|------|
| `target` | `str`，目标因子名，如 `'out.shape'` |
| `sources` | `list[str]`，依赖的源因子列表，顺序与函数参数一一对应 |

**`sources=[]` 语义**：无依赖，值由函数逻辑确定。拓扑排序中归入 Level 0。典型场景：固定维度数（`return 3`）。

### 返回值语义

| 返回值 | 引擎行为 | 适用场景 |
|--------|---------|---------|
| 单个值（`3`、`"FLOAT16"`） | 直接赋值 | 固定推导 |
| 单个列表（`[1,2,3]`） | 直接赋值（shape 等） | shape 计算 |
| `Candidates([v1, v2, ...])` | 扩展 BC 组合，每个值生成独立用例 | convertible、broadcast |
| 空列表 `[]` | 设为空值 | dim 为空 |
| `SKIP` | 保留原始域采样值，不覆盖 | 条件域缩小 |
| `NOT_APPLICABLE` | 标记因子不适用 | 可选参数不存在 |

**`Candidates`** 是 `list` 的子类，仅用于标记"多候选值"，消除普通列表（shape）与候选列表的歧义。建议单次返回不超过 128 个候选值。

**`SKIP`**：仅对推导中间因子有效。`@solves` 函数在条件不满足时返回 `SKIP`，引擎保留 Level 0 采样的原始域值。

**`NOT_APPLICABLE`**：用于可选参数不存在时。引擎将 target 标记为不适用，后续依赖此因子的函数将收到 `None`。

**函数内 assert**：可使用 `assert` 表达约束校验。失败时引擎跳过当前组合，不影响其他组合。

---

## 2. 方向选择规则

`@solves` 是单向声明。当参数间存在双向约束关系时，需显式选择一个方向。选择方向 = 决定谁是锚点 = 决定**不写** `@solves` 的那个因子。

### 优先级规则

| 条件 | 锚点（不写 @solves） | 推导（写 @solves 的 target） |
|------|---------------------|---------------------------|
| A 是 input，B 是 output | A | B |
| A 是 Tensor，B 是 Scalar | A | B |
| A 的 dtype 域 ⊃ B 的 dtype 域 | A | B |
| A 在函数原型中先于 B | A | B |
| A 是主参数（如 self），B 是辅参数 | A | B |

### 示例：多参数推导链

```
函数原型: addbmm(self, batch1, batch2, beta, alpha, out)

类型约束链:
  batch1.dtype → 锚点（matmul 主输入）
  batch2.dtype ← 从 batch1.dtype 推导
  self.dtype   ← 从 batch1 + batch2 联合推导
  out.dtype    ← 等于 self.dtype（output ← input）
```

```python
@solves('batch2.dtype', sources=['batch1.dtype'])
def solve_batch2_dtype(batch1_dtype):
    ...

@solves('self.dtype', sources=['batch1.dtype', 'batch2.dtype'])
def solve_self_dtype(batch1_dtype, batch2_dtype):
    ...

@solves('out.dtype', sources=['self.dtype'])
def solve_out_dtype(self_dtype):
    return self_dtype
```

---

## 3. 中间因子

### 3.1 定义

部分算子存在共享语义变量（如 `batch`、`dim`），它们驱动多个参数的 shape/value，但本身不是算子参数。在 `02_test_factors.yaml` 中新增 `intermediate` 区段定义：

**值域随机采样**（推荐，适用于连续值域）：

```yaml
intermediate:
  _batch:
    type: int64_t
    factors:
      _batch.value_range: [[1, 8092]]
```

引擎为每个 combo 从 `[1, 8092]` 随机取一个值赋给 `_batch.value`。不参与锚点笛卡尔积，不导致组合爆炸。

**约束推导**（值域有额外约束时，value_range + `@solves` 约束函数）：

```yaml
intermediate:
  _dim:
    type: int64_t
    factors:
      _dim.value_range: [[128, 16384]]
```

```python
# 04_constraints.py
@solves('_dim.value', sources=['_dim.value_range'])
def solve_dim_value(value_range):
    import random
    lo, hi = value_range
    candidates = []
    for _ in range(20):
        v = random.randint(lo, hi)
        if v % 128 == 0:
            candidates.append(v)
    if not candidates:
        raise AssertionError(f"no valid value in [{lo}, {hi}] divisible by 128")
    return random.choice(candidates)
```

**显式枚举**（枚举值直接列出）：

```yaml
intermediate:
  _scenario: # 场景变量
    type: int64_t
    factors:
      _scenario.value: [0, 1, 2]
```

### 3.2 两类中间因子

| 行为 | 纯锚点中间因子（◆） | 推导中间因子（◇） |
|------|-------------------|-----------------|
| 识别条件 | 无 `@solves` 将其声明为 target | 有 `@solves` 将其声明为 target |
| 域定义 | **必须**在 YAML 中定义 | 可省略（值由 `@solves` 计算） |
| 求解方式 | Level 0 从域采样 | 按 `@solves` 拓扑排序后求解 |
| CSV 输出 | 排除 | 排除 |

### 3.3 识别信号

扫描 `01_parameter_description.md` 的以下信号：

| 信号 | 文本模式 | 含义 |
|------|---------|------|
| S1 | shape 公式中出现非参数名的变量 | `batch`、`dim` 是语义变量 |
| S2 | 变量有明确的值域约束 | 可提取中间因子的域 |
| S3 | 多个参数的 shape 依赖同一变量 | 该变量是共享维度 |
| S4 | 同一属性值下存在多个子场景 | 需要 `_scenario` 因子 |
| S5 | shape 描述含算术关系（如 `K-1+m`） | `m` 独立于参数 |

### 3.4 必要性判定

| 规则 | 条件 | 判定 |
|------|------|------|
| R1 | 该变量同时驱动 ≥ 2 个参数的 shape/value？ | 是 → 倾向需要 |
| R2 | 该变量不在任何单个参数的 shape 中可直接获取？ | 是 → 需要 |
| R3 | 该变量有独立的值域约束？ | 是 → 倾向需要 |
| R4 | 是否存在多个场景导致同一参数的 shape 结构不同？ | 是 → 需要 `_scenario` |
| R5 | 该变量在所有场景下均可从某个参数的 shape 中提取？ | 是 → **不需要**（排除规则，优先级最高） |

满足 ≥ 2 条（R5 除外）即需要中间因子。

### 3.5 域值生成

| 模式 | YAML 定义 | 生成方式 | 适用场景 |
|------|----------|---------|---------|
| 值域随机 | `_name.value_range: [[min, max]]` | 每个 combo 随机取一个值 | batch、seq_len 等连续值域 |
| 约束推导 | `_name.value_range` + `@solves` 约束函数 | 约束函数按条件生成合法值 | "128的倍数"、"偶数"等受限值域 |
| 显式枚举 | `_name.value: [v1, v2, ...]` | 直接使用 | 场景选择、枚举值（≤10 个） |

**约束推导要点**：

1. 在 YAML 中定义 `_name.value_range` 声明值域范围
2. 在 `04_constraints.py` 中写 `@solves('_name.value', sources=['_name.value_range'])` 约束函数
3. 函数内按约束条件（如 `v % 128 == 0`）从范围中筛选合法值
4. 无合法值时 `raise AssertionError()` 让引擎丢弃该组合

#### 3.5.1 模式选择决策树（强制）

对每个中间因子，**必须**按以下流程选择域值生成模式：

```
该变量的值域是否有文档明确约束？
├─ 是：约束是否将值域限制为有限离散集合？
│   ├─ 是：集合大小 ≤ 10？
│   │   ├─ 是 → 显式枚举（_name.value: [v1, v2, ...]）
│   │   └─ 否 → 约束推导（value_range + @solves）
│   └─ 否（约束为倍数、奇偶等无限集合）→ 约束推导（value_range + @solves）
└─ 否：变量是否为场景选择器（_scenario）或天然离散变量（如硬件枚举类型、有限布局选项）？
    ├─ 是 → 显式枚举（溯源标注：场景枚举表 / 硬件规格 / 接口定义）
    └─ 否 → 值域随机（_name.value_range: [[min, max]]）
```

**关键判断标准**：

- "文档明确约束"：指 `01_parameter_description.md` 的约束说明、取值范围列或补充说明列中有明确文本
- "天然离散变量"：指变量语义上只取有限个值（如硬件支持的布局类型有且仅有 3 种），需在溯源注释中注明依据
- 场景选择器（`_scenario`）是最常见的天然离散例外：无文档约束但使用显式枚举，因其语义是枚举场景编号

**反模式（禁止）**：

- ❌ 文档未约束的连续值域变量使用 `.value` 离散枚举（如 `_batch.value: [1,2,4,8,16,32]`）
- ❌ 在 `04_constraints.py` 中为无文档依据的上界添加 assert（如 `assert batch <= 32`）

#### 3.5.2 文档溯源（强制）

每个中间因子的域值定义**必须**在 YAML 注释中标注来源，格式为 `# 来源: {文档位置}`。

**示例**：

```yaml
intermediate:
  _scenario:
    type: int64_t
    factors:
      _scenario.value: [0, 1, 2, 3]
      # 来源: 03_scenario_enumeration.md C1 子场景 C1-S1~C1-S4

  _block_size:
    type: int64_t
    factors:
      _block_size.value_range: [[16, 1024]]
      # 来源: aclnn接口文档约束说明 "block_size取值为16的倍数，最大支持1024"

  _batch:
    type: int64_t
    factors:
      _batch.value_range: [[1, 64]]
      # 来源: 文档未约束B的取值范围，上界由测试资源预算确定
```

**溯源标注规则**：

| 模式 | 溯源要求 |
|------|---------|
| 显式枚举 | 标注每个枚举值的文档来源（如"场景枚举表 C1-S1~S4"、"文档取值范围列"） |
| 约束推导 | 标注约束条件的文档来源（如"约束说明：block_size 为 16 的倍数"） |
| 值域随机 | 标注"文档未约束"，上界/下界需注明确定依据（如"测试资源预算"、"硬件限制"） |

**自检规则**：若溯源标注为"文档未约束"，则**禁止**使用 `.value` 离散枚举，必须使用 `value_range`。

### 3.6 命名约定

- 以 `_` 前缀命名，与算子参数区分（如 `_batch`、`_dim`、`_scenario`）
- 因子名格式：`{name}.value`、`{name}.length` 等
- 约 70% 的算子无需中间因子

### 3.7 ②↔③ 迭代

中间因子的定义在步骤②，但必要性可能在步骤③编写 `@solves` 时才完全显现。此时回退步骤②补充 `intermediate` 区段。最大迭代 3 次。

**迭代触发信号**：编写 `@solves` 时，`sources` 列表中的因子名在 `02_test_factors.yaml` 中无对应定义。

---

## 4. 约束翻译模式

### 模式 1：类型等值

**识别关键词**：`一致`、`等于`、`相同`

```python
@solves('out.dtype', sources=['dtype.value'])
def solve_out_dtype(dtype_value):
    return dtype_value
```

### 模式 2：类型可转换

**识别关键词**：`可转换`、`兼容`、`满足转换关系`

```python
@solves('self.dtype', sources=['out.dtype'])
def solve_self_dtype(out_dtype):
    from utils import get_convertible_source_dtypes
    return Candidates(get_convertible_source_dtypes(out_dtype, DTYPE_DOMAIN))
```

### 模式 3：Shape 公式计算

**识别关键词**：`shape 计算规则`、`shape为`、`shape等于`

```python
@solves('out.shape', sources=['self.shape', 'dim.value', 'keepDim.value'])
def solve_out_shape(self_shape, dim_value, keepDim_value):
    ndim = len(self_shape)
    if not dim_value:
        return [1] * ndim if keepDim_value else []
    norm_dims = set(d + ndim if d < 0 else d for d in dim_value)
    if keepDim_value:
        return [1 if i in norm_dims else s for i, s in enumerate(self_shape)]
    return [s for i, s in enumerate(self_shape) if i not in norm_dims]
```

**要点**：将文字描述的 shape 计算规则直接编码为 Python 逻辑。注意处理边界情况（空 dim、负索引、keepDim 分支）。可使用 `solver.shapes` 中的工具函数简化实现。

### 模式 4：广播关系

**识别关键词**：`广播`、`broadcast`

广播兼容性约束（生成多候选 shape）：

```python
@solves('other.shape', sources=['self.shape'])
def solve_other_shape(self_shape):
    from solver.shapes import broadcast_shapes
    return Candidates(broadcast_shapes(self_shape))
```

广播结果计算：

```python
@solves('out.shape', sources=['self.shape', 'other.shape'])
def solve_out_shape(self_shape, other_shape):
    from utils import get_broadcast_result
    result = get_broadcast_result([self_shape, other_shape])
    if result is None:
        raise ValueError(f"不可广播: {self_shape}, {other_shape}")
    return result
```

### 模式 5：维度匹配

**识别关键词**：`必须等于`、`匹配`、`相同且`

```python
@solves('batch2.shape', sources=['batch1.shape'])
def solve_batch2_shape(batch1_shape):
    import random
    k = batch1_shape[2]  # batch1[2] == batch2[1]
    b = batch1_shape[0]
    n = random.randint(1, 100)
    return [b, k, n]
```

### 模式 6：Array 值约束（取值范围 + 唯一性）

**识别关键词**：`取值范围`、`不允许重复`、`不重复`、`唯一`

```python
@solves('dim.value', sources=['self.dimensions', 'dim.length'])
def solve_dim_value(self_dimensions, dim_length):
    if dim_length == 0:
        return []
    actual = min(dim_length, self_dimensions)
    import random
    positive = sorted(random.sample(range(0, self_dimensions), actual))
    result = []
    for v in positive:
        if v > 0 and random.random() < 0.5:
            result.append(v - self_dimensions)
        else:
            result.append(v)
    return result
```

**要点**：注意负索引等价（`-i` 等价于 `ndim - i`）；唯一性需考虑归一化后的唯一值数量；长度上界 = 有效唯一值数。

### 模式 7：存在性依赖

**识别关键词**：`可选`、`不存在时`、`忽略`

**情况 A**：可选参数的 dtype 推导

```python
@solves('bias.dtype', sources=['bias.exist'])
def solve_bias_dtype(bias_exist):
    if not bias_exist:
        return NOT_APPLICABLE
    return SKIP
```

**情况 B**：可选参数的 shape 推导（aclTensor 类型可选参数）

```python
@solves('bias.shape', sources=['bias.exist', 'self.shape'])
def solve_bias_shape(bias_exist, self_shape):
    if not bias_exist:
        return NOT_APPLICABLE
    return list(self_shape)
```

**情况 C**：依赖可选参数的其他因子

```python
@solves('out.shape', sources=['self.shape', 'bias.exist', 'bias.shape'])
def solve_out_shape(self_shape, bias_exist, bias_shape):
    if not bias_exist:
        return list(self_shape)
    return _get_broadcast_result([self_shape, bias_shape])
```

**情况 D**：可选 Scalar 参数（如 addr 的 betaOptional/alphaOptional）

```python
@solves('betaOptional.dtype', sources=['betaOptional.exist', 'self.dtype'])
def solve_beta_dtype(betaOptional_exist, self_dtype):
    if not betaOptional_exist:
        return NOT_APPLICABLE
    if _is_float_dtype(self_dtype):
        return Candidates(['float', 'float16', 'double', 'bfloat16'])
    elif self_dtype == 'bool':
        return 'bool'
    else:
        return Candidates(['int32', 'int64'])
```

**可选参数处理要点**：
1. 可选参数的每个 `@solves` 函数**必须**以 `if not exist: return NOT_APPLICABLE` 开头
2. 依赖可选参数的下游因子也必须处理 `exist=False` 的情况
3. `NOT_APPLICABLE` 表示引擎跳过该因子，不参与组合
4. 预留参数（必须为 nullptr）只需 exist=[false]，所有 @solves 返回 NOT_APPLICABLE

### 模式 8：条件化约束

**识别关键词**：`当...时`、`若...则`、`否则`、`条件`

```python
@solves('out.shape', sources=['shape_param.value', 'perm.value', 'transposeFirst.value'])
def solve_out_shape(shape_param, perm, transpose_first):
    from solver.shapes import transpose_shape
    if transpose_first:
        return transpose_shape(list(shape_param), perm)
    else:
        return list(shape_param)
```

### 模式 9：长度耦合

**识别关键词**：`长度一致`、`长度相同`、`个数相同`

```python
@solves('starts.length', sources=['axes.length'])
def solve_starts_length(axes_length):
    return axes_length

@solves('ends.length', sources=['axes.length'])
def solve_ends_length(axes_length):
    return axes_length

@solves('steps.length', sources=['axes.length'])
def solve_steps_length(axes_length):
    return axes_length
```

### 模式 10：长度上界推导

**识别关键词**：`（推断自：`、`长度上界`、`≤`

```python
@solves('dim.length_ranges', sources=['self.dimensions'])
def solve_dim_length_ranges(self_dimensions):
    return [[0, self_dimensions]]
```

### 模式 11：多场景 + 共享维度变量

**识别关键词**：`支持以下场景`、`场景一/二/三`、`prefill`、`decode`、`batch`、`dim 范围`

```yaml
# 02_test_factors.yaml
intermediate:
  _batch:
    type: int64_t
    factors:
      _batch.value_range: [[1, 8092]]
  _dim:
    type: int64_t
    factors:
      _dim.value_range: [[128, 16384]]
  _scenario:
    type: int64_t
    factors:
      _scenario.value: [0, 1, 2]
```

```python
@solves('x.shape', sources=['_batch.value', '_dim.value', 'runMode.value', '_scenario.value'])
def solve_x_shape(batch, dim, runMode, scenario):
    if runMode == 0:
        cu_seq_len = random.randint(batch, 65536)
        return [cu_seq_len, dim]
    elif scenario == 1:
        return [batch, random.randint(1, 6), dim]
    else:
        cu_seq_len = random.randint(batch, batch * 6)
        return [cu_seq_len, dim]
```

**要点**：当参数无法完全区分子场景时，引入 `_scenario` 中间因子；共享维度变量作为中间因子由多个 `@solves` 共同引用。

### 模式 12：值级跨参数耦合

**识别关键词**：`每个元素取值不超过`、`当前 batch 的`

```python
@solves('numAcceptedTokens.value', sources=['numAcceptedTokens.exist', 'queryStartLoc.value'])
def solve_numAcceptedTokens_value(exist, queryStartLoc_value):
    if not exist:
        return NOT_APPLICABLE
    batch = len(queryStartLoc_value) - 1
    token_counts = [queryStartLoc_value[i+1] - queryStartLoc_value[i] for i in range(batch)]
    return [random.randint(1, tc) for tc in token_counts]
```

**要点**：sources 引用提供数据的参数的 `.value` 因子；拓扑排序保证源值先于目标值求解；函数从源值中提取所需信息。

---

## 5. 翻译检查清单

| # | 检查项 | 方法 |
|---|--------|------|
| 1 | 每个 `@solves` 的 target 对应一个有约束关系的因子 | 对照补充说明列 |
| 2 | sources 中的因子都在更低的 Level | 查看拓扑文件 |
| 3 | 函数覆盖所有分支 | 若有"若...则...否则"，需有 if/else |
| 4 | 返回值类型正确 | 单值 vs Candidates vs SKIP vs NOT_APPLICABLE |
| 5 | 无遗漏约束 | 逐行扫描补充说明列 |
| 6 | 边界条件处理 | dim 为空、value 为 0、dimensions 为 1 |
| 7 | 是否需要中间因子 | 多参数共享 batch/dim 等语义变量 |
| 8 | 中间因子命名以 `_` 前缀开头 | 避免与算子参数冲突 |
| 9 | 值级耦合的 sources 引用 `.value` 因子 | 如 numAcceptedTokens.value 依赖 queryStartLoc.value |
| 10 | 对照场景枚举表验证子场景覆盖 | 枚举表中每个子场景 ID 在 @solves 中有对应分支/概率 |
| 11 | 无语义折叠反模式 | 检查：TensorList 是否用 `[shape]*N` 复制、是否始终返回 `sources[0]`、广播场景是否取 `shape_list[0]` |
| 12 | 每个 `@solves` 函数 return 前 assert 核心不变量 | 参照 assert 模板速查表（`.shape_list`→广播兼容、`.shape`→维度一致、`.dtype`→等值等） |
| 13 | assert 消息包含实际值 | `f"...: {actual_value}"` 便于定位问题 |
| 14 | 中间因子域值模式符合决策树（文档无约束 → value_range；有限离散集合 → .value） | 对照 §3.5.1 决策树逐因子检查 |
| 15 | 中间因子域值定义有文档溯源注释 | 检查 YAML intermediate 区段每条定义是否有 `# 来源:` 注释 |
| 16 | 中间因子相关的 `@solves` assert 上界可追溯到文档 | 逐个 assert 检查其边界值是否在 `01_parameter_description.md` 中有对应描述 |

---

## 6. 约束关系对照表

| 约束类型 | 表达方式 | 工具函数 |
|----------|---------|---------|
| 等值推导 | `return sources[0]` | 无需 |
| 公式计算 | 直接 Python 计算 | 无需 |
| 类型可转换 | `Candidates(兼容类型列表)` | `get_convertible_source_dtypes()` |
| 广播 shape | `Candidates(广播兼容 shape 列表)` | `solver.shapes.broadcast_shapes()` |
| 维度匹配 | 生成 target shape 时嵌入匹配逻辑 | 自行实现 |
| 存在性依赖 | 条件返回 `NOT_APPLICABLE`/`SKIP` | 自行实现 |
| 条件化 | if/else 分支 | 无需 |
| 长度耦合 | 等值返回 source 长度 | 无需 |
| 长度上界 | 返回 `[[min, max]]` | 无需 |

---

## 附录 A：场景枚举完整示例（aclnnIndexPutImpl）

### A.1 约束关系清单

| ID | 约束描述 | 涉及参数 | 关键词 | 需枚举 | @solves target |
|----|---------|---------|--------|-------|---------------|
| C1 | values 数据类型必须与 selfRef 一致 | selfRef, values | 一致 | 否 | values.dtype |
| C2 | indices 中 Tensor 个数不能超过 selfRef 的维度 | indices, selfRef | 上界 | 否 | indices.length_ranges |
| C3 | indices 中的 Tensor 会广播成相同 shape | indices 内各 tensor | 广播 | **是** | indices.shape_list |
| C4 | values.ndim = indices[i].ndim + (selfRef.ndim - indices.size()) | indices, selfRef, values | 满足公式 | **是** | values.dimensions, values.shape |
| C5 | values 的前半维度与 indices 广播后 shape 相同 | indices, values | 广播后 | **是** | values.shape |

### A.2 子场景枚举

**C3: indices 中的 Tensor 会广播成相同 shape**

| 子场景 ID | 描述 | shape_list 示例 |
|----------|------|---------------|
| C3-S1 | 完全相同 shape | `[[2,3], [2,3], [2,3]]` |
| C3-S2 | 含 size=1 维度的可广播 shape | `[[1,3], [2,1], [2,3]]` |
| C3-S3 | ndim 不同的可广播 shape | `[[3], [2,3]]` |

**C4: values.ndim 公式**

| 子场景 ID | 描述 | 公式变量取值 | values.ndim |
|----------|------|------------|------------|
| C4-S1 | 全部维度被标量索引 | idx_ndim=0, N=selfRef.ndim | 0 |
| C4-S2 | 部分维度被多维索引 | idx_ndim=2, N=2, selfRef.ndim=5 | 5 |
| C4-S3 | 只索引第一个维度 | idx_ndim=0, N=1, selfRef.ndim=3 | 2 |

**C5: values 前半维度与 indices 广播后 shape 相同**

| 子场景 ID | 描述 | indices.shape_list | 广播结果 | values.shape[:idx_ndim] |
|----------|------|-------------------|---------|----------------------|
| C5-S1 | indices 全部相同 → 广播结果 = 某个 indices shape | `[[2,3], [2,3]]` | `[2,3]` | `[2,3]` |
| C5-S2 | indices 含广播 → 广播结果 ≠ 任一 indices shape | `[[1,3], [2,1]]` | `[2,3]` | `[2,3]` |

### A.3 对照枚举表的 @solves 实现

C3 的 @solves 需能生成 S1/S2/S3 三种子场景：

```python
@solves('indices.shape_list', sources=['selfRef.shape', 'indices.dimensions', 'indices.length'])
def solve_indices_shape_list(selfRef_shape, indices_dimensions, indices_length):
    if indices_length == 0:
        return []
    target_shape = [random.randint(1, 4) for _ in range(indices_dimensions)]
    shapes = []
    for i in range(indices_length):
        shape = list(target_shape)
        for j in range(len(shape)):
            if random.random() < 0.3:
                shape[j] = 1
        shapes.append(shape)
    return shapes
```

C5 的 @solves 需用广播结果（而非 `indices_shape_list[0]`）：

```python
@solves('values.shape', sources=['selfRef.shape', 'indices.shape_list', 'indices.length'])
def solve_values_shape(selfRef_shape, indices_shape_list, indices_length):
    if not indices_shape_list:
        broadcast_shape = []
    else:
        broadcast_shape = list(indices_shape_list[0])
        for s in indices_shape_list[1:]:
            padded_s = [1] * (len(broadcast_shape) - len(s)) + list(s)
            padded_b = [1] * (len(s) - len(broadcast_shape)) + list(broadcast_shape)
            broadcast_shape = [max(a, b) for a, b in zip(padded_b, padded_s)]
    remaining_shape = list(selfRef_shape[indices_length:])
    return broadcast_shape + remaining_shape
```

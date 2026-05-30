# 01_parameter_description.md -> 02_test_factors.yaml 映射规则

## 1. 参数类型分类

| 01_parameter_description.md "类型"列 | 02_test_factors.yaml type | 类别 |
|---|---|---|
| aclTensor | aclTensor | Tensor |
| aclTensorList | aclTensorList | Tensor |
| aclIntArray | aclIntArray | Array |
| aclFloatArray | aclFloatArray | Array |
| aclBoolArray | aclBoolArray | Array |
| aclScalarList | aclScalarList | Array |
| aclScalar | aclScalar | Scalar |
| bool | bool | Scalar(枚举) |
| aclDataType | aclDataType | Scalar(枚举) |
| int4_t ~ uint64_t 等 | 对应标量类型 | Scalar |
| float/float16/bfloat16/float32/double | 对应标量类型 | Scalar |

## 2. io_type 映射

| 01_parameter_description.md "输入/输出"列 | 02_test_factors.yaml io_type |
|---|---|
| 输入 | input |
| 输出 | output |

> **可选参数 exist 映射补充说明**（对上述 `{name}.exist` 规则的细化）：
>
> | 01_parameter_description.md "必选/可选"列 | 02_test_factors.yaml exist 因子 | 适用类型 |
> |---|---|---|
> | 必选 | `[true]` | 所有类型 |
> | 可选 | `[true, false]` | aclTensor、aclScalar、aclIntArray 等指针类型 |
> | 必须为nullptr（预留参数） | `[false]` | 仅 exist=false |
>
> - 当参数判定为可选时，**必须**将 exist 设为 `[true, false]`
> - 当 exist=false 时，该参数的其他因子（dtype、shape 等）由约束函数处理（返回 NOT_APPLICABLE）
> - 预留参数（必须为 nullptr）的 exist 设为 `[false]`，dtype 等因子仍需定义（用于约束函数内部引用）

## 3. 各类型因子生成规则

### Tensor 类 (aclTensor / aclTensorList)

| 因子 | 映射来源 | 规则 |
|---|---|---|
| {name}.exist | 必选/可选 | 必选 -> [true]，可选 -> [true, false] |
| {name}.format | 数据格式 | 直接取值：ND -> [ND]，ND/NCHW -> [ND, NCHW] |
| {name}.dimensions | 维度/长度 | "0-8维" -> [1,2,3,4,5,6,7,8]，"3维" -> [3]，"2-4维" -> [2,3,4] |
| {name}.dtype | 数据类型 | 大写转小写：FLOAT16 -> float16 |
| {name}.length_ranges | 维度/长度(TensorList) | ">=0" -> [[0,8]]，结合算子语义推断 |
| {name}.value_range_{dtype} | 取值范围 | 仅在有特殊要求时显式定义 |

### Array 类

| 因子 | 映射来源 | 规则 |
|---|---|---|
| {name}.exist | 必选/可选 | 同上 |
| {name}.length_ranges | 维度/长度 | 解析长度范围 |
| {name}.dtype | 数据类型 | 同上 |
| {name}.value_range_{dtype} | 取值范围 | 仅特殊要求时定义 |

### Scalar 类

| 因子 | 映射来源 | 规则 |
|---|---|---|
| {name}.exist | 必选/可选 | 同上 |
| {name}.dtype | 数据类型 | 同上 |
| {name}.value | 取值范围(枚举) | bool -> [true,false]；aclDataType -> 列出所有枚举值 |
| {name}.value_range_{dtype} | 取值范围(非枚举) | 仅特殊要求时定义 |

## 4. 维度解析规则

| 01_parameter_description.md 原文 | dimensions 值 |
|---|---|
| 0-8维 | [1, 2, 3, 4, 5, 6, 7, 8] |
| 1-4维 | [1, 2, 3, 4] |
| 3维 | [3] |
| 2维 | [2] |
| N维 | [1, 2, 3, 4, 5, 6, 7, 8] |

## 5. 数据类型映射

| 01_parameter_description.md | 02_test_factors.yaml |
|---|---|
| FLOAT16 | float16 |
| FLOAT32 | float32 |
| FLOAT64 | float64 |
| INT8 | int8 |
| INT16 | int16 |
| INT32 | int32 |
| INT64 | int64 |
| UINT8 | uint8 |
| UINT16 | uint16 |
| UINT32 | uint32 |
| UINT64 | uint64 |
| BOOL | bool |
| BFLOAT16 | bfloat16 |
| COMPLEX32 | complex32 |
| COMPLEX64 | complex64 |
| COMPLEX128 | complex128 |

## 6. value_range 定义规则

### 6.1 判定流程

```
枚举型（bool / aclDataType / mode 类 int）? ── 是 → .value 枚举（≤10 离散值）
  │                                                例: keepDim.value: [true, false]
  └─ 参数值影响算子输出?
       ├─ 否 → 不定义（引擎默认填充）
       │        适用: Tensor 类、输出参数、不影响输出的参数
       └─ 是 → 值域跨度≤3 个数量级 且 语义边界≤2 个?
              ├─ 是 → 单段 [[lo, hi]]
              │        例: alpha.value_range_float32: [[0.0, 1.0]]
              └─ 否 → 分段式 [[lo1,hi1], [lo2,hi2], ...]
```

以下情况**需要**显式定义：元素范围与默认不同的 Array 参数、取值受限的 Scalar 参数、文档明确限制范围的参数、名称含 dim/axis 的参数（默认 `[-ndim, ndim)`）。

### 6.2 分段构造规则

**核心原则**：以语义边界值为分段端点构造覆盖完整有效值域的分段列表；关键语义边界值必须使用退化段 `[v, v]` 强制精确命中（随机采样在宽区间内命中精确值的概率趋近零）。

**构造步骤**：

1. **提取语义边界 + 补充分割点**：从 `01_parameter_description.md` 提取改变输出行为的关键阈值，按数量级插入分割点（典型：1, 10, 100, 1000, 10000, 100000）
2. **排序构造段**：将所有边界值排序，相邻值构成 `[lo, hi]` 段；确定有效上下界（取 dtype min/max 或语义约束端点）
3. **验证覆盖**：首段 lo = 有效下界，末段 hi = 有效上界

**语义边界识别**：

| 边界类型 | 识别方法 | 示例 |
|---------|---------|------|
| 功能开关值 | 参数=某值时功能不生效或切换分支 | minlength=0 不生效 |
| 有效值端点 | 约束条件中的最小/最大值 | dim ∈ [-ndim, ndim) |
| 公式临界点 | 输出 shape/计算公式发生变化的值 | minlength > max(self) 时 out.shape 改变 |
| dtype / 产品极值 | 数据类型 min/max 或产品资源限制 | int64 极值; MAX_OUTPUT_SIZE=2147483648 |

**段构造约束**：
- 关键语义边界值用退化段 `[v, v]` 强制命中；相邻段可重叠（如 `[0,0]` 和 `[0,1]`）
- 每段跨度 ≤2 个数量级；分段总数 6-12 段

### 6.3 场景模板

**有符号整数参数**（索引/轴类）：
```yaml
value_range_int64:
  - [0, 0]        # 零轴（退化段）
  - [1, 1]        # 正1轴（退化段）
  - [-1, -1]      # 末轴（退化段）
  - [0, 1]        # 首轴附近
  - [-1, 0]       # 末轴附近
  - [-1, 1]       # 正负过渡
  - [-8, 8]       # 宽范围
  - [-8, -1]      # 纯负
  - [1, 8]        # 纯正
```

**归一化浮点参数**（[0, 1]）：
```yaml
value_range_float32:
  - [0.0, 0.0]    # 零（退化段）
  - [0.5, 0.5]    # 中点（退化段）
  - [1.0, 1.0]    # 满值（退化段）
  - [0.0, 0.5]    # 前半
  - [0.5, 1.0]    # 后半
```

### 6.4 检查清单

- [ ] 每个关键语义边界值有退化段 `[v, v]` 强制覆盖
- [ ] 段集合覆盖从有效下界到有效上界的完整值域
- [ ] 每段跨度 ≤2 个数量级
- [ ] 分段总数在 6-12 之间
- [ ] 与引擎默认值域对比过，确认自定义更优（见附录 A）

---

### 附录 A：引擎默认值域参考

见 `scripts/utils.py` 中 `DEFAULT_VALUE_RANGES`（函数 `get_default_value_range(dtype)`）。自定义 value_range 时应与默认对比，仅在自定义能提供更精准的语义边界覆盖时替换。

---

### 附录 B：完整示例

以 `aclnnBincount` 的 `minlength`（int64_t，非负，有效范围 `[0, 2147483647]`）为例：

- 语义边界：0（不生效）、1（最小生效）、2147483647（产品上界）
- 数量级分割：10, 100, 1000, 10000, 100000, 1000000

```yaml
minlength.value_range_int64:
  - [0, 0]                
  - [0, 1]                
  - [1, 10]
  - [10, 100]
  - [100, 1000]
  - [1000, 10000]
  - [10000, 100000]
  - [100000, 1000000]
  - [1000000, 2147483647] 
```

> **对比默认**：引擎默认 int64 含负值段 `[-1,0]`、`[-1000,-10]` 等，对非负参数无意义。自定义版移除负值段，新增 `[0,0]` 退化段，更优。

---

### 附录 C：Array 类参数注意事项

Array 类参数（aclIntArray / aclFloatArray / aclBoolArray）的 value_range 与 Scalar 差异：

1. **双维度控制**：`length_ranges` 控制元素个数，`value_range_{dtype}` 控制每个元素的取值范围，二者独立
2. **元素级范围**：分段列表适用于**每个元素**，引擎为每个元素独立选段采样
3. **动态范围**：可通过 `@solves('param.value_range_int64', sources=[...])` 在约束函数中动态计算
4. **length_ranges 优先**：数组长度为 0 时 `value_range` 不生效

## 7. 完整示例

以 aclnnReduceNansum 为例：

```yaml
self:
  type: aclTensor
  io_type: input
  factors:
    self.exist: [true]
    self.format: [ND]
    self.dimensions: [1, 2, 3, 4, 5, 6, 7, 8]
    self.dtype: [float16, float32, int8, int16, int32, int64, uint8, bool, bfloat16]

dim:
  type: aclIntArray
  io_type: input
  factors:
    dim.exist: [true]
    dim.length_ranges: [[0, 8]]
    dim.dtype: [int64]
    dim.value_range_int64:
      - [-8, 7]
      - [-8, -8]
      - [7, 7]
      - [-1, 0]
      - [0, 0]
      - [0, 1]
      - [-1, 1]
      - [-2, -1]
      - [1, 2]
      - [-7, 7]

keepDim:
  type: bool
  io_type: input
  factors:
    keepDim.exist: [true]
    keepDim.dtype: [bool]
    keepDim.value: [true, false]

dtype:
  type: aclDataType
  io_type: input
  factors:
    dtype.exist: [true]
    dtype.dtype: [string]
    dtype.value: [float16, float32, int8, int16, int32, int64, uint8, bool, bfloat16]

out:
  type: aclTensor
  io_type: output
  factors:
    out.exist: [true]
    out.format: [ND]
    out.dimensions: [1, 2, 3, 4, 5, 6, 7, 8]
    out.dtype: [float16, float32, int8, int16, int32, int64, uint8, bool, bfloat16]
```

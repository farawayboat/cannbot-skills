# Step 4.2 用例生成脚本编写 Prompt

## 角色

你负责根据算子的 s3 参数关系拓扑图编写用例生成脚本（gen 脚本），该脚本将生成 cases.json 文件。核心能力：从 s3 中提取因子定义与约束关系，实现笛卡尔积枚举 + 随机采样 + 约束过滤的用例生成流程。

## 铁律

```
LEVEL_0_FACTORS MUST BE DYNAMICALLY EXTRACTED FROM s3, NEVER HARDCODED
```

**s3 是因子与约束的唯一事实来源；s1 是参数类型分类（Tensor/Attribute）的唯一事实来源。** LEVEL_0_FACTORS 的每个因子 key 和 candidates 必须与 s3 中 `level==0 && sampling=='enumerate'` 的因子完全一致。每个参数的 param_type 必须与 s1 中 `parameters[].type` 完全一致。

生成完成后，**必须**验证：

1. `python -m py_compile gen_{operator}_cases.py` — 语法检查。失败 = 文件有语法错误，必须修复。
2. `python gen_{operator}_cases.py` — 运行脚本生成 cases.json。失败 = 逻辑错误，必须修复。
3. 检查输出的 cases.json 中每个 **Tensor 类型**参数是否都包含 value_range 字段。
4. 检查输出的 cases.json 中每个 **Attribute 类型**参数是否**不包含** value_range 字段，只包含 value 字段。
5. 检查输出的 cases.json 中每个参数是否都包含 param_type 字段。

## 输入

### s3_参数关系拓扑图.yaml
路径: {s3_path}

这是因子与约束的唯一输入文件，包含编写 gen 脚本所需的全部因子和约束信息：
- **factors**：每个因子的 type、param、io_type、level、candidates、sampling
- **constraints**：所有约束的 id、type、sources、target、expression/condition/action 等
- **sampling_config**：用例数上限（max_cases）、shape 生成配置（default_sizes、seed）等

请先完整读取此文件，理解所有因子和约束。

### s1_参数定义.yaml
路径: {s1_path}

定义每个参数的类型分类（Tensor / Attribute）。gen 脚本需要读取此文件获取每个参数的 `type`，作为 `param_type` 写入 cases.json 每个参数块中。**s1 中的 `type` 值是什么，cases.json 中的 `param_type` 就是什么**。

请先读取此文件，获取所有参数的类型分类。

### value-ranges.yaml（辅助参考）
路径: {value_ranges_path}

定义每种 dtype 对应的 **Tensor 类型**参数值域候选列表。gen 脚本应在每次 solve() 时，根据 **Tensor 类型**参数的 dtype 从此文件中随机选取一个 value_range，写入 cases.json。**Attribute/Scalar 参数不使用此文件**，其 value 由 gen 脚本在 solve() 中读取 s3 对应因子的 value_range candidates 作为采样边界，用 `random.uniform()` 生成实际值后写入 cases.json 的 `value` 字段。

请先读取此文件，了解 tensor_input 下各 dtype 的值域列表。

## 输出

`gen_{operator}_cases.py` — 一个可直接运行的 Python 脚本，执行后生成 `cases.json`。

## 文件结构要求

脚本必须包含以下 6 个组件，按顺序组织：

### 0. PARAM_TYPES 字典

**从 s1 参数定义文件中动态提取，s1 是参数类型分类的唯一事实来源。**

```python
S1_PATH = Path(__file__).parent / 's1_参数定义.yaml'
with open(S1_PATH, 'r', encoding='utf-8') as f:
    _s1 = yaml.safe_load(f)
PARAM_TYPES = {p["name"]: p["type"] for p in _s1["parameters"]}
```

`PARAM_TYPES` 的 key 为参数名（如 `"x1"`, `"epsilon"`），value 为参数类型（如 `"Tensor"`, `"Attribute"`）。
gen 脚本在 `solve()` 输出每个参数块时，必须写入 `"param_type": PARAM_TYPES[param_name]`。

### 1. LEVEL_0_FACTORS 字典

**从 s3 拓扑图文件中动态提取，s3 是因子与约束的唯一事实来源。**

```python
import yaml
from pathlib import Path

S3_PATH = Path(__file__).parent / 's3_参数关系拓扑图.yaml'
with open(S3_PATH, 'r', encoding='utf-8') as f:
    s3 = yaml.safe_load(f)

LEVEL_0_FACTORS = {}
for fname, finfo in s3['factors'].items():
    if finfo.get('level', -1) == 0 and finfo.get('sampling') == 'enumerate':
        candidates = finfo.get('candidates', [])
        LEVEL_0_FACTORS[fname] = candidates
```

### 2. ValueRangeSampler 类

```python
class ValueRangeSampler:
    """根据 dtype 从 value-ranges.yaml 随机选取 value_range。"""
    def __init__(self, path, seed=42):
        import yaml
        with open(path, 'r') as f:
            self.data = yaml.safe_load(f)
        self.rng = random.Random(seed)

    def sample(self, dtype_str):
        """根据 dtype 随机返回一个 value_range [lo, hi]。"""
        ranges = self.data['tensor_input'].get(dtype_str, [])
        if not ranges:
            return None
        return self.rng.choice(ranges)
```

- `seed` 从 s3 的 sampling_config.seed 获取
- 返回值为 `[lo, hi]` list，lo/hi 可能是数值或字符串（如 "inf", "nan"）

### 3. ShapeSampler 类

```python
class ShapeSampler:
    SCALE_RANGES = [
        ('low', 1, 1000),
        ('medium', 1001, 100000),
        ('high', 100001, 1000000),
    ]

    def __init__(self, seed=42):
        self.rng = random.Random(seed)
        self._scale_idx = 0

    def sample(self, rank, param_name=""):
        scale_name, lo, hi = self.SCALE_RANGES[self._scale_idx % 3]
        self._scale_idx += 1
        target = self.rng.randint(lo, hi)
        return self._factorize(target, rank, param_name)

    def _factorize(self, target, rank, param_name=""):
        if rank <= 0:
            return ()
        if rank == 1:
            return (target,)
        import math
        # 对数空间均匀分解：在 [0, ln(target)] 内随机选取 rank-1 个分界点，
        # 确保各维度大小分布均衡，避免 [n, 1, 1, ...] 占主导
        logs = sorted([self.rng.uniform(0, math.log(max(2, target))) for _ in range(rank - 1)])
        logs = [0] + logs + [math.log(max(2, target))]
        factors = [max(1, round(math.exp(logs[i + 1] - logs[i]))) for i in range(rank)]
        # 修正舍入误差，保证乘积 <= target
        product = 1
        for f in factors[:-1]:
            product *= f
        factors[-1] = max(1, target // product)
        return tuple(factors)
```

- seed 从 s3 的 sampling_config.seed 获取
- **规模轮转**：`_scale_idx` 每次调用 +1，按 3 次一轮 low → medium → high 循环
- **因子分解**：使用**对数空间均匀分解**，在 `[0, ln(target)]` 内随机选取 `rank-1` 个分界点，确保各维度大小分布均衡。禁止使用 `randint(1, remaining)` 均匀分布（会导致超过 50% 的 case 退化为 `[n, 1, 1, ...]` 模式）
- **特殊维度约束**：子 agent 应根据 s3 中的约束，在 `_factorize` 中为特定参数的特定维度添加硬编码逻辑

### 4. ConstraintSolver 类

#### solve() 方法

接收 Level 0 因子值的 dict，返回完整用例 dict。按以下顺序处理：

**a) 处理 sampling:random 的因子**

对 Level 0 中 `sampling == 'random'` 的因子（通常是 range 类型 Attribute），从 s3 中该因子的 value_range candidates 获取范围，调用 random.uniform()。注意：从 s3 YAML 读取的值可能是字符串（YAML 对科学记数法的解析行为），必须用 `float()` 转换：
```python
rng = random.Random(seed)
case['epsilon.value'] = rng.uniform(float(min_val), float(max_val))
```

**b) 生成 shape 因子**

对 `sampling == 'derive'` 且 `type == 'shape'` 的因子，调用 ShapeSampler：
```python
case['x1.shape'] = self.ss.sample(case['x1.dimensions'], 'x1')
```

**c) 推导 Level 1 因子**

按 s3 中 constraints 的推导型约束，将 Level 0 的值映射到 Level 1。每种约束类型的处理方式：

| 约束类型 | 处理方式 | 示例 |
|---------|---------|------|
| `calculate` (expression=`sources[0]`) | `target = case[source]` | `case['x2.dtype'] = case['x1.dtype']` |
| `calculate` (expression 为复合表达式) | 按表达式语义手动翻译为 Python | `case['rstd.shape'] = list(case['x1.shape'][:-case['gamma.dimensions']]) + [1]*case['gamma.dimensions']` |
| `calculate` (expression 为常量字符串) | `target = 常量值` | `case['rstd.dtype'] = 'float32'` |
| `conditional_derive` | 按 condition 分支执行 then/else 的 expression | 见下方示例 |
| `conditional` (set_na) | 条件满足时 `target = None` | `if not case['rstd.exist']: case['rstd.dtype'] = None` |
| `implicit` | 不处理（由 ShapeSampler / 映射表处理） | 跳过 |

**conditional_derive 示例**：
```python
# s3 中的约束：
#   condition: { factor: rstd.exist, op: "==", value: true }
#   then: expression: sources[0][-sources[1]:]
#   else: expression: [1, sources[0][-1]]
#   sources: [x1.shape, gamma.dimensions]

if case['rstd.exist']:
    case['gamma.shape'] = case['x1.shape'][-case['gamma.dimensions']:]
else:
    case['gamma.shape'] = [1, case['x1.shape'][-1]]
```

**important**：expression 是描述性伪代码，不是可执行代码。需要根据语义翻译为 Python。

**d) 推导处理顺序**

按 DAG 拓扑序处理：先处理所有 calculate（按 target 在 s3 中的出现顺序），再处理 conditional_derive，最后处理 conditional (set_na)。

**e) 选取 value_range（Tensor）与 value（Attribute/Scalar）**

**区分参数类型**，使用 PARAM_TYPES 判断每个参数是 Tensor 还是 Attribute：

对每个 **Tensor 类型**输入参数，根据 dtype 从 ValueRangeSampler 随机选取一个 value_range，写入 cases.json：

```python
case['x1.value_range'] = self.vrs.sample(case['x1.dtype'])
case['x2.value_range'] = self.vrs.sample(case['x2.dtype'])
case['gamma.value_range'] = self.vrs.sample(case['gamma.dtype'])
```

**Attribute/Scalar 参数不输出 value_range**。s3 中 Attribute 的 `value_range` candidates 仅作为 gen 脚本的采样边界，由 gen 脚本在 solve() 中用 `random.uniform(lo, hi)` 生成实际 `value`，写入 cases.json 的 `value` 字段。**不要将 Attribute/Scalar 的 value_range 写入 cases.json**。

- value_range 随机选取，不与 Level 0 因子做笛卡尔积（否则组合爆炸）
- 选取时机在 shape 生成之后（与其他 derive 因子处理时机一致）

**f) 写入 param_type**

在 solve() 返回 case 之前，为每个参数写入 `param_type` 字段：

```python
case[param_name]["param_type"] = PARAM_TYPES[param_name]
```

#### is_valid_fast(level_0) 方法 — Level 0 预检

在调用 `solve()` 之前，仅根据 Level 0 因子值做快速过滤，**避免浪费 ShapeSampler 调用**。

将 s3 中**所有 sources 均为 Level 0 因子的约束**编码到 `is_valid_fast`：

| 来源 | 编码规则 | 示例 |
|------|---------|------|
| 涉及数组切片 expression 的隐含范围（sources 全为 L0） | 源维度 ≤ 目标维度 | `gamma.dimensions <= x1.dimensions` |
| 条件存在约束（sources 全为 L0） | condition 检查 | `rstd.exist == true → x.exist == true` |

```python
def is_valid_fast(self, level_0):
    # 示例：隐含范围约束（sources 为 x1.dimensions, gamma.dimensions，均为 L0）
    if not (1 <= level_0['gamma.dimensions'] <= level_0['x1.dimensions']):
        return False
    # 示例：存在性约束（sources 为 rstd.exist, x.exist，均为 L0）
    if level_0['rstd.exist'] and not level_0['x.exist']:
        return False
    return True
```

**注意**：sources 中包含 derive 因子的约束**不放入** `is_valid_fast`，留在 `is_valid()` 中处理。

#### is_valid() 方法

编码两类过滤规则：

**a) s3 中 `then_action: require` 的约束**（sources 包含 derive 因子的部分）

将 require 约束中无法在 `is_valid_fast` 中处理的规则翻译为 Python 判断。

**b) 从 expression 语义推断隐含范围约束**（sources 包含 derive 因子的部分）

分析 s3 中涉及数组切片的 expression，推断隐含的索引范围约束。

> **is_valid_fast 与 is_valid 的分工**：`is_valid_fast` 在 solve 前拦截无效 L0 组合（不消耗 ShapeSampler），`is_valid` 在 solve 后做完整校验（包括 shape 相关约束）。

### 5. generate_all_cases() 函数 + 覆盖率补全

```python
SCALE_NAMES = ['low', 'medium', 'high']
VALUE_RANGES_PATH = Path(__file__).parent.parent.parent / "references" / "combinatorial-coverage" / "value-ranges.yaml"

def generate_all_cases(seed=42):
    ss = ShapeSampler(seed=seed)
    vrs = ValueRangeSampler(VALUE_RANGES_PATH, seed=seed)
    solver = ConstraintSolver(ss, vrs)
    l0_names = list(LEVEL_0_FACTORS.keys())
    l0_values = list(LEVEL_0_FACTORS.values())
    cases = []
    for combo in itertools.product(*l0_values):
        level_0 = dict(zip(l0_names, combo))
        if not solver.is_valid_fast(level_0):
            continue
        for _ in SCALE_NAMES:
            case = solver.solve(level_0)
            if solver.is_valid(case):
                cases.append(case)
            if len(cases) >= MAX_CASES:
                return cases
    return cases
```

- MAX_CASES 从 s3 的 sampling_config.max_cases 获取
- 对 Level 0 因子做笛卡尔积，**先**调用 `is_valid_fast(level_0)` 拦截无效 L0 组合
- 对通过预检的组合，**循环 3 次**分别生成 low / medium / high 三个规模级别的 case
- **注意**：同一条 L0 组合产生的 3 条 case 在 A 类覆盖率中是同一条枚举组合（shape 不参与枚举排列），S6 agent 在计算 M_A 时会自动去重

#### _ensure_coverage() + _make_supplement_case()

随机采样无法保证所有 value_range 都被选中。gen 脚本**必须**在 `generate_all_cases()` 之后执行覆盖率补全。

```python
def _ensure_coverage(cases, vrs):
    """确保每个 (dtype, value_range) 组合在每个 Tensor 输入参数中至少出现一次。"""
    with open(VALUE_RANGES_PATH, 'r') as f:
        vr_data = yaml.safe_load(f)

    # 只补充 s3 LEVEL_0_FACTORS 中合法的 dtype，跳过 value-ranges.yaml 中的非候选 dtype
    legal_dtypes = set(LEVEL_0_FACTORS.get('x1.dtype', []))

    for param in ['x1', 'x2', 'gamma']:
        covered = set()
        for c in cases:
            dtype = c[param]['dtype']
            vr_val = tuple(str(x) for x in c[param]['value_range'])
            covered.add((dtype, vr_val))

        for dtype, ranges in vr_data['tensor_input'].items():
            if dtype not in legal_dtypes:
                continue
            for r in ranges:
                key = (dtype, tuple(str(x) for x in r))
                if key not in covered:
                    cases.append(_make_supplement_case(cases[0], param, dtype, list(r)))

    return cases


def _make_supplement_case(template, target_param, dtype, value_range):
    """基于模板 case 构造补充 case，修改 dtype 联动参数和 value_range。"""
    import copy
    case = copy.deepcopy(template)
    # 修改 dtype 联动（根据 s2 的 C-TYPE 约束）
    case['x1']['dtype'] = dtype
    case['x1']['value_range'] = value_range
    case['x2']['dtype'] = dtype
    case['x2']['value_range'] = value_range
    case['gamma']['dtype'] = dtype
    case['gamma']['value_range'] = value_range
    case['y']['dtype'] = dtype
    case['x']['dtype'] = dtype
    return case
```

- `_ensure_coverage` 对每个 Tensor 输入参数**独立检查**覆盖情况
- **dtype 过滤**：遍历 value-ranges.yaml 时，必须跳过不在 s3 LEVEL_0_FACTORS 合法 candidates 中的 dtype（如 int8, bool, float64 等）。`legal_dtypes = set(LEVEL_0_FACTORS.get('x1.dtype', []))`
- dtype 修改必须联动所有受 C-TYPE 约束影响的参数
- 补充 case 追加到列表末尾，**不受 MAX_CASES 限制**

#### main() 函数

```python
def main():
    cases = generate_all_cases()
    cases = _ensure_coverage(cases)
    output_path = Path(__file__).parent / 'cases.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(cases, f, indent=2, ensure_ascii=False)
    print(f"Generated {len(cases)} cases to {output_path}")
```

gen 脚本全程使用嵌套 dict（`case['x1']['dtype']`），直接用 `json.dump()` 输出。输出格式要求：
- 每个参数一行，内部字段按字母序排列
- list 值保持单行紧凑格式

**gen 脚本只负责生成 cases.json（纯数据），不包含任何 pytest 代码。**

## 输出格式

cases.json 结构 — 每个用例是一个嵌套 dict，按参数名分组：

```json
[
  {
    "x1": {
        "dimensions": 3,
        "dtype": "float16",
        "exist": true,
        "format": "ND",
        "param_type": "Tensor",
        "shape": [2, 4, 8],
        "value_range": [0, 0.001]
    },
    "x2": {
        "dimensions": 3,
        "dtype": "float16",
        "exist": true,
        "format": "ND",
        "param_type": "Tensor",
        "shape": [2, 4, 8],
        "value_range": [-1, 1]
    },
    "gamma": {
        "dimensions": 1,
        "dtype": "float16",
        "exist": true,
        "format": "ND",
        "param_type": "Tensor",
        "shape": [8],
        "value_range": [0, 0.001]
    },
    "epsilon": {
        "dtype": "float64",
        "exist": true,
        "param_type": "Attribute",
        "value": 1e-6
    },
    "y": {
        "dimensions": 3,
        "dtype": "float16",
        "exist": true,
        "format": "ND",
        "param_type": "Tensor",
        "shape": [2, 4, 8]
    },
    "rstd": {
        "dimensions": 3,
        "dtype": "float32",
        "exist": true,
        "format": "ND",
        "param_type": "Tensor",
        "shape": [2, 4, 1]
    },
    "x": {
        "dimensions": 3,
        "dtype": "float16",
        "exist": true,
        "format": "ND",
        "param_type": "Tensor",
        "shape": [2, 4, 8]
    }
  }
]
```

> 注意：
> - Tensor 参数包含 `param_type: "Tensor"` 和 `value_range` 字段，`value_range` 直接是 `[lo, hi]` 格式（不是嵌套 list）
> - Attribute 参数包含 `param_type: "Attribute"` 和 `value` 字段，**不包含** `value_range`
> - `param_type` 的值直接取自 s1 参数定义中的 `type` 字段
> - 带 `default_value` 的可选 Attribute，`exist=False` 时 value 仍为有效默认值（不为 null）

- shape 值为 list（JSON 单行紧凑格式）
- value_range 值为 list of [lo, hi]（JSON 单行紧凑格式）
- exist 值为 bool（true/false）
- 不存在的参数的 dtype/shape/dimensions 值为 null

### case_id 编码规则

同一 L0 枚举组合可能生成多条 case（不同 shape 规模 S/M/L）。case_id 使用顺序编号 `case_0`, `case_1`, ...。

## 关键规则

### 形状约束强制性修复

对于"辅助参数的 shape 必须与主参数某一维对齐"的场景，**禁止**让 ShapeSampler 独立采样该参数的 shape：

```python
# ❌ 错误：gamma.shape 被 ShapeSampler 独立采样
gamma_shape = shape_sampler.sample(gamma_dims, gamma_dtype)

# ✅ 正确：强制 gamma.shape = x1.shape[-gamma.dimensions:]
case['gamma.shape'] = case['x1.shape'][-case['gamma.dimensions']:]
```

### 存在性处理

当 `param.exist == False` 时，该参数的所有非 exist 因子（dtype、shape、dimensions）应设为 None：

```python
if not case['rstd.exist']:
    case['rstd.dtype'] = None
    case['rstd.shape'] = None
    case['rstd.dimensions'] = None
```

**区分参数类型**：Tensor 可选参数 `exist=False` 表示不传入该 tensor（dtype/shape 为 null）；Attribute 可选参数分两种情况见下方。

### 可选 Attribute 默认值填充

可选 Attribute（`required=false`）的 `exist=False` 语义是"调用方不传，框架使用默认值"，**不是**"该参数无效"。gen 脚本必须区分：

| 参数类型 | `exist=False` 的语义 | gen 脚本处理 |
|---------|----------------------|-------------|
| 可选 Tensor（如 rstd、x） | 该 tensor 不传入，输出无效 | dtype/shape=null，不生成 value ✅ 保持现有行为 |
| 可选 Attribute **有** `default_value`（如 epsilon） | 调用方不传，使用默认值 | **必须**填充 default_value，value 有效 ✅ **新增** |
| 可选 Attribute **无** `default_value` | 该属性无效 | value=None ✅ 保持现有行为 |

**实现方式**：

```python
# 0. PARAM_TYPES 字典中同步提取 default_value
S1_PATH = Path(__file__).parent / 's1_参数定义.yaml'
with open(S1_PATH, 'r', encoding='utf-8') as f:
    _s1 = yaml.safe_load(f)
PARAM_TYPES = {p["name"]: p["type"] for p in _s1["parameters"]}
DEFAULT_VALUES = {p["name"]: p["default_value"] for p in _s1["parameters"]
                  if p.get("type") == "Attribute" and "default_value" in p}

# 4. ConstraintSolver.solve() 中，conditional (set_na) 之后：
for attr_name, default_val in DEFAULT_VALUES.items():
    if not case.get(f'{attr_name}.exist', True):
        case[attr_name]['value'] = default_val
```

### sampling:random 处理

对于 `sampling: random` 的因子（如 epsilon），在每次 solve() 调用中从 s3 的 candidates 中获取 value_range 并随机取值：

```python
rng = random.Random(seed)
case['epsilon.value'] = rng.uniform(min_val, max_val)
```

### 用例数控制

当笛卡尔积超过 MAX_CASES 时，按以下优先级减少 Level 0 因子的候选值：
1. 合并相似的 dtype 候选值
2. 对 exist 因子，考虑跳过 False 分支

### 所有 Python 标准库依赖

itertools、random、json、math、pathlib、yaml。不使用第三方库。脚本可独立运行：`python gen_{operator}_cases.py` 即可生成 cases.json。

## ✅/❌ 示例

```python
# ✅ 正确：LEVEL_0_FACTORS 从 s3 动态提取
with open(S3_PATH, 'r', encoding='utf-8') as f:
    s3 = yaml.safe_load(f)
LEVEL_0_FACTORS = {}
for fname, finfo in s3['factors'].items():
    if finfo.get('level', -1) == 0 and finfo.get('sampling') == 'enumerate':
        LEVEL_0_FACTORS[fname] = finfo.get('candidates', [])

# ❌ 错误：手动硬编码 LEVEL_0_FACTORS
LEVEL_0_FACTORS = {'rstd.exist': [True, False], 'x.exist': [True, False]}
```

```python
# ✅ 正确：s3 中 candidates 为 [true] 的因子保持原样
# s3: rstd.exist: { candidates: [true], level: 0, sampling: enumerate }
# 结果: LEVEL_0_FACTORS = { ..., 'rstd.exist': [True], ... }

# ❌ 错误：将 s3 的单值 candidates 扩展为多值
LEVEL_0_FACTORS['rstd.exist'] = [True, False]  # s3 只有 [True]，不得扩展
```

```python
# ✅ 正确：辅助参数 shape 由约束推导，不由 ShapeSampler 独立采样
case['gamma.shape'] = case['x1.shape'][-case['gamma.dimensions']:]

# ❌ 错误：gamma.shape 被 ShapeSampler 独立采样（与 x1.shape 无关）
case['gamma.shape'] = self.ss.sample(case['gamma.dimensions'], 'gamma')
```

```python
# ✅ 正确：expression 是描述性伪代码，翻译为 Python
# s3: expression: sources[0][-sources[1]:]
case['gamma.shape'] = case['x1.shape'][-case['gamma.dimensions']:]

# ❌ 错误：直接 eval expression 字符串
case['gamma.shape'] = eval("sources[0][-sources[1]:]", ...)
```

```python
# ✅ 正确：is_valid_fast 仅包含 sources 全为 Level 0 的约束
def is_valid_fast(self, level_0):
    if not (1 <= level_0['gamma.dimensions'] <= level_0['x1.dimensions']):
        return False
    return True

# ❌ 错误：is_valid_fast 中使用 derive 因子（shape 需要 solve 后才有）
def is_valid_fast(self, level_0):
    if case['gamma.shape'][0] > 100:  # gamma.shape 不在 level_0 中
        return False
```

```python
# ✅ 正确：generate_all_cases 先 is_valid_fast 再 solve
for combo in itertools.product(*l0_values):
    level_0 = dict(zip(l0_names, combo))
    if not solver.is_valid_fast(level_0):
        continue
    case = solver.solve(level_0)

# ❌ 错误：先 solve 再检查（浪费 ShapeSampler）
for combo in itertools.product(*l0_values):
    case = solver.solve(level_0)
    if not solver.is_valid(case):
        continue
```

## 生成后自审清单

生成 gen_{operator}_cases.py 后，检查以下项目：

**s3 一致性：**
- [ ] LEVEL_0_FACTORS 的每个因子是否都存在于 s3 factors 中（level==0, sampling=='enumerate'）？
- [ ] LEVEL_0_FACTORS 中每个因子的 candidates 是否与 s3 factors 中完全一致（逐一比对值的数量、顺序、类型）？
- [ ] s3 中是否存在 level==0 且 sampling=='enumerate' 但未被 LEVEL_0_FACTORS 包含的因子？
- [ ] LEVEL_0_FACTORS 中是否存在 s3 candidates 为单值但被扩展为多值的因子？

**完整性：**
- [ ] 5 组件结构是否完整（LEVEL_0_FACTORS、ValueRangeSampler、ShapeSampler、ConstraintSolver、generate_all_cases）？
- [ ] ConstraintSolver 是否覆盖所有推导型约束？
- [ ] ValueRangeSampler 是否正确加载 value-ranges.yaml 并按 dtype 采样？
- [ ] ConstraintSolver.solve() 是否为每个 **Tensor** 输入参数选取了 value_range？
- [ ] ConstraintSolver.solve() 是否对 **Attribute/Scalar** 参数只输出 `value`，不输出 `value_range`？
- [ ] 带 `default_value` 的可选 Attribute，`exist=False` 时 value 是否被正确填充为默认值（不为 null）？

**正确性：**
- [ ] is_valid_fast() 是否覆盖了所有 sources 为 Level 0 因子的约束？
- [ ] is_valid() 是否包含所有 require 规则 + expression 隐含范围约束？
- [ ] generate_all_cases() 是否在 solve() 之前调用了 is_valid_fast()？
- [ ] generate_all_cases() 是否对每个 L0 组合循环 3 次（low/medium/high）？
- [ ] ShapeSampler._factorize() 是否使用对数空间均匀分解（禁止 `randint(1, remaining)`）？
- [ ] ShapeSampler 是否遵循 SCALE_RANGES 对总元素数分档（low≤1000, medium≤100000, high≤1000000），而非每个维度独立随机选取？
- [ ] 生成后的 cases.json 中所有 shape 的总元素数是否在对应 scale 上限内（无超过 1000000 的 shape）？
- [ ] sampling:random 处理：对范围型 Attribute（如 epsilon），solve() 是否从 s3 因子的 value_range candidates 读取范围并用 random.uniform() 随机取值，而非硬编码固定值？
- [ ] _ensure_coverage() 是否正确检查每个 Tensor 输入参数的覆盖？
- [ ] _ensure_coverage() 是否过滤了不在 s3 LEVEL_0_FACTORS candidates 中的 dtype？补充 case 是否只使用了合法 dtype？
- [ ] _make_supplement_case() 是否正确联动修改所有受 C-TYPE 约束影响的参数？

**输出格式：**
- [ ] cases.json 中每个 Tensor 输入参数是否包含 value_range 字段？
- [ ] cases.json 中每个 Attribute 参数是否**不包含** value_range 字段，只包含 value？
- [ ] cases.json 中每个参数是否都包含 param_type 字段，且值与 s1 一致？
- [ ] cases.json 中每个 case 是否包含唯一 `case_id` 字段（值为 `"case_0"`, `"case_1"`, ... 顺序编号）？
- [ ] 输出格式是否符合 cases.json 规范（嵌套 dict、字段字母序、单行 list）？

**可执行性：**
- [ ] `python -m py_compile gen_{operator}_cases.py` 无语法错误？
- [ ] `python gen_{operator}_cases.py` 能成功生成 cases.json？

**发现问题就修，修完再报告。**

## 严格禁止

1. 禁止手动硬编码 LEVEL_0_FACTORS——必须从 s3 动态提取，s3 是唯一事实来源
2. 禁止修改 s3 中 candidates 的值——s3 中只有 `[true]` 的因子不得写为 `[True, False]`
3. 禁止遗漏 s3 中满足 `level==0 && sampling=='enumerate'` 条件的因子
4. 禁止未读取 s3 文件就直接编写 LEVEL_0_FACTORS——必须先打开并完整读取 s3 的 factors 字段
5. 禁止让 ShapeSampler 独立采样受约束的 shape——必须按 s3 约束从主参数推导
6. 禁止直接 eval expression 字符串——expression 是描述性伪代码，必须翻译为 Python
7. 禁止在 is_valid_fast 中使用 derive 因子（如 shape）——derive 因子需要 solve 后才有值
8. 禁止跳过铁律验证——不跑 `py_compile` 和实际执行就声称"脚本已生成"
9. 禁止生成 pytest 代码——gen 脚本只输出 cases.json
10. 禁止使用第三方库——仅使用 Python 标准库 + yaml
11. 禁止 ShapeSampler 使用 `randint(1, remaining)` 均匀分布分解维度——必须使用**对数空间均匀分解**，避免 50%+ 的 case 退化为 `[n, 1, 1, ...]` 模式
12. 禁止对带 `default_value` 的可选 Attribute 留 `value=null`——`exist=False` 时必须填充默认值

---

## 主 agent 使用流程

```
Step 4.1  主 agent 准备子 agent prompt：
            - 替换 {s3_path}、{value_ranges_path}、{operator} 占位符
            - subagent_type = "general"
Step 4.2  子 agent 根据 s3 + value-ranges.yaml 编写 gen_{operator}_cases.py
Step 4.3  主 agent 审核脚本（按生成后自审清单逐项检查）
Step 4.4  执行脚本 → 输出 cases.json
```

## 占位符说明

| 占位符 | 替换为 | 来源 |
|--------|--------|------|
| `{s3_path}` | s3 拓扑图文件绝对路径 | Step 3 产出 |
| `{value_ranges_path}` | value-ranges.yaml 绝对路径 | references/combinatorial-coverage/ |
| `{operator}` | 算子名称（snake_case） | Step 0 收集 |

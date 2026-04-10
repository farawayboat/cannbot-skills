# Step 4 用例生成脚本编写规范

## 角色

主 agent 根据 s3 参数关系拓扑图 + s1 参数类型 + is_valid_rules 兜底规则编写用例生成脚本（gen 脚本），该脚本将生成 cases.json 文件。核心能力：从 s3 中提取因子定义与约束关系，实现笛卡尔积枚举 + 随机采样 + 约束过滤的用例生成流程。

## 铁律

```
LEVEL_0_FACTORS MUST BE DYNAMICALLY EXTRACTED FROM s3, NEVER HARDCODED
```

**s3 是因子与约束的唯一事实来源；s1 是参数类型分类（Tensor/Attribute）的唯一事实来源。** LEVEL_0_FACTORS 的每个因子 key 和 candidates 必须与 s3 中 `level==0 && sampling=='enumerate'` 的因子完全一致。每个参数的 param_type 必须与 s1 中 `parameters[].type` 完全一致。

生成完成后，执行脚本生成 cases.json，确认：

1. 脚本语法正确，可成功运行生成 cases.json
2. cases.json 中每个 **Tensor 类型**参数包含 `value_range` 字段，每个 **Attribute 类型**参数包含 `value` 字段（不含 `value_range`）
3. cases.json 中每个参数包含 `param_type` 字段

**严格禁止**：

1. 硬编码 LEVEL_0_FACTORS 或修改 s3 candidates（含单值扩展为多值）
2. 未读取 s3 就编写 LEVEL_0_FACTORS
3. ShapeSampler 独立采样受约束 shape（必须从主参数推导）
4. eval expression 字符串（必须翻译为 Python）
5. is_valid_fast 中使用 derive 因子（如 shape）
6. 生成 pytest 代码或使用第三方库（仅 Python 标准库 + yaml）
7. ShapeSampler 使用 `randint(1, remaining)` 均匀分布（必须对数空间分解）
8. 带 `default_value` 的可选 Attribute 留 `value=null`

**附加规则**：

- **可选 Attribute 默认值**：可选 Attribute（`required=false`）的 `exist=False` 语义是"调用方不传，框架使用默认值"。需从 s1 提取 DEFAULT_VALUES 字典，在 solve() 中 conditional (set_na) 之后填充：
  ```python
  DEFAULT_VALUES = {p["name"]: p["default_value"] for p in _s1["parameters"]
                    if p.get("type") == "Attribute" and "default_value" in p}
  for attr_name, default_val in DEFAULT_VALUES.items():
      if not case[attr_name].get('exist', True):
          case[attr_name]['value'] = default_val
  ```
- **用例数控制**：笛卡尔积超过 MAX_CASES 时，按优先级减少 L0 候选值：1. 合并相似 dtype 候选值 2. 对 exist 因子跳过 False 分支
- **依赖**：itertools、random、json、math、pathlib、yaml。脚本可独立运行：`python gen_{operator}_cases.py`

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
- **特殊维度约束**：应根据 s3 中的约束，在 `_factorize` 中为特定参数的特定维度添加硬编码逻辑

### 4. ConstraintSolver 类

#### solve() 方法

接收 Level 0 因子值的 dict，返回完整用例 dict。按以下顺序处理：

**a) 处理 sampling:random 的因子**

对 Level 0 中 `sampling == 'random'` 的因子（通常是 range 类型 Attribute），从 s3 中该因子的 value_range candidates 获取范围，调用 random.uniform()。注意：从 s3 YAML 读取的值可能是字符串（YAML 对科学记数法的解析行为），必须用 `float()` 转换：
```python
rng = random.Random(seed)
case['epsilon']['value'] = rng.uniform(float(min_val), float(max_val))
```

**b) 生成 shape 因子**

对 `sampling == 'derive'` 且 `type == 'shape'` 的因子，调用 ShapeSampler：
```python
case['x1.shape'] = self.ss.sample(case['x1.dimensions'], 'x1')
```

> ⚠️ **规则**：辅助参数的 shape 必须从主参数推导（如 `case['gamma.shape'] = case['x1.shape'][-case['gamma.dimensions']:]`），禁止 ShapeSampler 独立采样受约束的 shape。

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

> ⚠️ **规则**：`exist=False` 时 Tensor 参数 dtype/shape/dimensions 设为 None；有 `default_value` 的可选 Attribute 必须填充默认值（不为 null）。无 `default_value` 的可选 Attribute 设 value=None。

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

**注意**：sources 中包含 derive 因子的约束**不放入** `is_valid_fast`，留在 `is_valid()` 中处理。**禁止**在 is_valid_fast 中使用 derive 因子（如 shape），derive 因子需要 solve 后才有值。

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
    VALUE_RANGES_PATH = Path("{value_ranges_path}")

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

**_ensure_coverage(cases, vrs)**：

- 遍历 s1 中所有 `type=="Tensor"` 且 `io_type=="input"` 的参数（从 `PARAM_TYPES` 和 s1 动态获取）
- 对每个参数，检查 cases.json 中已覆盖的 `(dtype, value_range)` 组合
- 从 value-ranges.yaml 中找出未覆盖的组合，调用 `_make_supplement_case` 补充
- 只补充 s3 LEVEL_0_FACTORS 中合法的 dtype（动态获取锚点输入 Tensor 的 dtype 因子名），跳过非候选 dtype
- 补充 case 追加到列表末尾，**不受 MAX_CASES 限制**

**_make_supplement_case(template, target_param, dtype, value_range)**：

- 深拷贝模板 case
- 修改 target_param 的 dtype 和 value_range
- **dtype 联动**：从 s3 constraints 提取完整的 dtype 关联链（正向 target + 反向溯源 source），联动修改

dtype 联动参考逻辑（基于 s3 constraints 构建完整的 dtype 关联参数集合）：

```python
# 正向提取：收集所有 dtype 约束的 target 参数（排除常量表达式和隐式约束）
DTYPE_LINKED_TARGETS = set()
for c in s3['constraints']:
    if c.get('implicit'):
        continue
    ctype = c.get('type', '')
    if ctype in ('calculate', 'inferable', 'inferable_filter', 'conditional_derive'):
        sources = c.get('sources', [])
        target = c.get('target', '')
        if any(s.endswith('.dtype') for s in sources) and target.endswith('.dtype'):
            expr = c.get('expression', '')
            if expr.startswith("'") and expr.endswith("'"):
                continue
            then_expr = c.get('then', {}).get('expression', '')
            if then_expr.startswith("'") and then_expr.endswith("'"):
                continue
            DTYPE_LINKED_TARGETS.add(target.split('.')[0])

# 反向追溯：沿约束链将源参数也加入关联集合
DTYPE_CHAIN = set(DTYPE_LINKED_TARGETS)
changed = True
while changed:
    changed = False
    for c in s3['constraints']:
        if c.get('implicit'):
            continue
        ctype = c.get('type', '')
        if ctype not in ('calculate', 'inferable', 'inferable_filter'):
            continue
        sources = c.get('sources', [])
        target = c.get('target', '')
        if not target.endswith('.dtype'):
            continue
        src_dtype = next((s for s in sources if s.endswith('.dtype')), None)
        if not src_dtype:
            continue
        src_param = src_dtype.split('.')[0]
        tgt_param = target.split('.')[0]
        expr = c.get('expression', '')
        is_const = expr.startswith("'") and expr.endswith("'")
        if tgt_param in DTYPE_CHAIN and src_param not in DTYPE_CHAIN and not is_const:
            DTYPE_CHAIN.add(src_param)
            changed = True
        if src_param in DTYPE_CHAIN and tgt_param not in DTYPE_CHAIN and not is_const:
            DTYPE_CHAIN.add(tgt_param)
            changed = True

# 联动修改
for param_name in DTYPE_CHAIN:
    if param_name != target_param and 'dtype' in case.get(param_name, {}):
        case[param_name]['dtype'] = dtype
        if 'value_range' in case[param_name]:
            case[param_name]['value_range'] = value_range
```

- `_ensure_coverage` 对每个 **Tensor 输入参数**独立检查覆盖情况（从 s1 `io_type=='input'` 动态获取）
- **dtype 过滤**：遍历 value-ranges.yaml 时，必须跳过不在 s3 LEVEL_0_FACTORS 合法 candidates 中的 dtype
- dtype 修改必须联动 dtype 关联链中的所有参数（正向 + 反向，从 s3 constraints 动态提取）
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
        "dimensions": 3, "dtype": "float16", "exist": true,
        "format": "ND", "param_type": "Tensor",
        "shape": [2, 4, 8], "value_range": [0, 0.001]
    },
    "epsilon": {
        "dtype": "float64", "exist": true,
        "param_type": "Attribute", "value": 1e-6
    },
    "y": {
        "dimensions": 3, "dtype": "float16", "exist": true,
        "format": "ND", "param_type": "Tensor",
        "shape": [2, 4, 8]
    }
    // ... 其他参数结构同上
  }
]
```

> 注意：
> - Tensor 参数包含 `param_type: "Tensor"` 和 `value_range` 字段，`value_range` 直接是 `[lo, hi]` 格式（不是嵌套 list）
> - Attribute 参数包含 `param_type: "Attribute"` 和 `value` 字段，**不包含** `value_range`
> - `param_type` 的值直接取自 s1 参数定义中的 `type` 字段
> - 带 `default_value` 的可选 Attribute，`exist=False` 时 value 仍为有效默认值（不为 null）
> - shape 值为 list（JSON 单行紧凑格式），exist 值为 bool（true/false）
> - 不存在的参数的 dtype/shape/dimensions 值为 null

### case_id 编码规则

同一 L0 枚举组合可能生成多条 case（不同 shape 规模 S/M/L）。case_id 使用顺序编号 `case_0`, `case_1`, ...。

# Step 6 测试覆盖率综合报告 Prompt

## 角色

你负责根据 s3 参数关系拓扑图和 cases.json，生成包含三个独立类别的测试覆盖率综合报告：

- **A. 参数组合覆盖率** — 枚举因子的有效取值组合是否被完整遍历
- **B. 值域覆盖率** — s3 定义的 value_range 边界类别是否被采样
- **C. Shape 规模覆盖率** — 小/中/大张量规模在每个 context 是否都有覆盖

三类别独立评分、独立判定，写入同一份报告。

## 铁律

```
N（理论覆盖数）：
  A 类：通过 s3 约束传播直推
  B 类：从 s3 value_range candidates 按类别分类统计
  C 类：固定 3 个规模级别 × context 数

M（实际覆盖数）：
  A 类：通过 cases_tool.py filter 逐步提取，去重
  B 类：允许写一次性脚本读取 cases.json，对 value_range 做语义分类后统计
  C 类：允许写一次性脚本读取 cases.json，对 shape 做规模分类后统计

禁止将整个 cases.json 读入 LLM 上下文——A 类只通过 cases_tool.py 交互；
B/C 类可用脚本提取后只报告统计结果（不逐条展示用例内容）。
```

## 输入

### s3_参数关系拓扑图.yaml
路径: {s3_path}

### cases.json
路径: {cases_path}

**不要将 cases.json 读入上下文。** 你只需读取 s3 YAML 来理解因子结构和约束关系，通过 cases_tool.py 与 cases.json 交互。B/C 类统计允许写一次性脚本提取 cases.json 中的 value_range/shape 并做分类，但脚本只输出统计结果。

## 核心概念

### A. 参数组合覆盖率

```
A = M_A / N_A × 100%

N_A = 理论上所有有效的枚举因子取值组合数（s3 约束直推）
M_A = cases.json 中实际出现的有效枚举因子取值组合数（filter 提取，去重）
阈值: ≥ 95%
```

**参与排列的因子**：从 s3 factors 中筛选 candidates 为有限离散值的所有因子（不论 L0/L1/derive）：

| 包含 | 排除 |
|------|------|
| dtype（float16, float32, bfloat16 等） | shape（连续随机值） |
| dimensions（1, 2, 3, ... 等整数） | value（连续随机值） |
| exist（true, false） | value_range（连续区间） |
| format（ND, NZ 等） | |
| enum attribute（如 mode 的离散候选） | |

**判断规则**：candidates 是一个 list，且每个元素都是不可细分的离散值（字符串、布尔、整数）。candidates 是 dict（如按 dtype 分组的嵌套结构）的因子不参与排列。

### B. 值域覆盖率

```
B = M_B / N_B × 100%

N_B = Σ 所有 (param, dtype) 的 s3 value_range 理论类别数
M_B = Σ 所有 (param, dtype) 的 cases.json 实际出现类别数
阈值: ≥ 80%
```

只对 s3 中 type == value_range 或 type == value 的因子统计。

**值域类别分类函数**（统一用于 s3 candidates 和 cases.json 两端）：

```
classify(lo, hi):
  lo_s, hi_s = str(lo).lower(), str(hi).lower()

  if 'nan' in lo_s or 'nan' in hi_s:
    return 'nan'
  if 'inf' in lo_s and 'inf' in hi_s:
    if '-' in lo_s and '-' not in hi_s: return 'full_range'
    elif '-' not in lo_s: return 'inf'
    else: return 'neg_inf'

  lo_f, hi_f = float(lo), float(hi)

  if lo_f == hi_f:
    return 'zero' if lo_f == 0 else 'point'
  if lo_f < 0 and hi_f > 0: return 'cross_zero'
  if lo_f < 0: return 'negative'
  return 'positive'
```

8 种类别：`positive`, `negative`, `cross_zero`, `zero`, `point`, `inf`, `neg_inf`, `nan`

对 type == value 的因子（如 epsilon.value），lo == hi，分类结果为 `positive`/`negative`/`zero`/`point`/`inf`/`neg_inf`/`nan` 之一。

### C. Shape 规模覆盖率

```
C = M_C / N_C × 100%

N_C = context 总数 × 3（每个 context 必须覆盖 S/M/L 三个规模）
M_C = 各 context 中实际出现的规模级别数之和
阈值: ≥ 80%
```

**规模分类**（基于 context 锚点参数的 shape 总元素数）：

| 级别 | 元素数范围 | 测试意义 |
|------|-----------|---------|
| S (small) | < 1,000 | 基本 tiling，无切分 |
| M (medium) | 1,000 ~ 100,000 | 标准 tiling |
| L (large) | > 100,000 | 大张量 tiling，可能触发多核 |

## 任务

### Step 0：生成算子定制 cases_tool.py

首先检查 `{operator_dir}/cases_tool.py` 是否已存在：

- **已存在** → 跳过生成
- **不存在** → 按以下逻辑生成

不论哪种情况，生成或已存在的脚本都要逐一执行以下测试，确认全部正常：

1. `python {operator_dir}/cases_tool.py {cases_path} summary --limit 5` — 确认能正常输出表格
2. `python {operator_dir}/cases_tool.py {cases_path} show 0` — 确认能正常展示单个 case
3. `python {operator_dir}/cases_tool.py {cases_path} filter --index=0-2` — 确认筛选功能正常
4. `python {operator_dir}/cases_tool.py {cases_path} diff 0 1` — 确认差异对比正常
5. `python {operator_dir}/cases_tool.py {cases_path} stats` — 确认统计功能正常

任一子命令报错则修复脚本后重新测试。

写一个临时 Python 脚本，读取 cases.json **第一个用例 cases[0]**（所有用例结构相同），自动分析用例结构，生成算子定制的 cases_tool.py 到 `{operator_dir}/cases_tool.py`。

脚本逻辑：

```python
import json, math, argparse, sys
from pathlib import Path

cases_path = '{cases_path}'
cases = json.load(open(cases_path))
sample = cases[0]  # 只读第一个用例，所有用例结构相同

params = list(sample.keys())
param_fields = {p: list(sample[p].keys()) for p in params}
```

生成的 cases_tool.py 必须支持以下子命令：

| 命令 | 功能 |
|------|------|
| `summary` | 一行一 case，显示关键变化字段（排除 exist/format 等常量字段） |
| `show INDEX` | 查看第 INDEX 个 case 的完整内容 |
| `filter --条件` | 按条件筛选 case |
| `diff A B` | 对比两个 case 的差异字段 |
| `stats` | 统计各字段分布、常量字段、派生字段 |

关键要求：
- summary 行字段自动适配当前算子参数名（从 cases[0] 提取）
- filter 支持通用语法：`--参数名.字段名=值`（如 `--x1.dtype=float16`）和 `--index=0,5,10-20`
- 生成的脚本可直接执行：`python {operator_dir}/cases_tool.py {cases_path} summary`

### Step 1：读取 s3，分析因子结构

**只读取 s3 YAML，不读 cases.json。** 逐步完成以下分析：

#### 1a. 提取枚举因子

```
对每个 factor:
    if candidates 是 list 且每个元素是离散值（str/bool/int）:
        加入枚举因子列表
    else:
        排除（shape/value/value_range/嵌套dict）
```

#### 1b. 分离 L0 和 derive 枚举因子

```
对每个枚举因子:
    if level == 0 且 sampling == enumerate → L0 枚举因子
    else → derive 枚举因子
```

#### 1c. 识别 context 维度

遍历所有 io_type=input 的 tensor 参数，按其在 s3 factors 中的定义顺序，找出 dtype 和 dimensions 均为 L0 enumerate 的参数，构成 context 锚点列表。

```
context_params = []

遍历 s3 factors 字典的定义顺序：
  对每个 factor_key:
    如果该 factor 尚未被加入 context_params 且对应的参数尚未被加入:
      param = factor.param
      param_dtype_factor = s3.factors.get(f'{param}.dtype')
      param_dims_factor  = s3.factors.get(f'{param}.dimensions')

      if (param_dtype_factor 和 param_dims_factor 都存在
          且 param_dtype_factor.level == 0 且 param_dtype_factor.sampling == 'enumerate'
          且 param_dims_factor.level == 0 且 param_dims_factor.sampling == 'enumerate'
          且该参数是 input):
        将 (param, f'{param}.dtype', f'{param}.dimensions') 加入 context_params
```

context 维度 = context_params 中所有参数的 (dtype, dimensions) 的笛卡尔积。

如果只有一个锚点参数 → context = (P.dtype, P.dimensions)
如果有多个锚点参数 → context = (P1.dtype, P1.dimensions, P2.dtype, P2.dimensions, ...)
  排序：按参数在 s3 factors 中的定义顺序

#### 1c-output. 输出 Context 声明段

在报告中，context 分组表之前必须输出以下声明（在 Step 4 生成报告时写入）：

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Context 定义
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

L0 输入参数枚举:
  {param1}     (input tensor):  dtype ∈ {候选值}  dimensions ∈ {候选值}  format ∈ {候选}  exist ∈ {候选}
  {param2}     (input tensor):  dtype derive←{param1}  dimensions ∈ {候选值}  format ∈ {候选}  exist ∈ {候选}
  {param3}     (input scalar):  dtype = {值}  exist ∈ {候选}
  ...

每个参数列出其所有枚举因子（dtype/dimensions/format/exist 等），不论候选值是单个还是多个。
derive 的因子标明来源（如 derive←{param1}），常量因子直接写值（如 = float64）。

Context 锚点: ({param1}.dtype, {param1}.dimensions)
  — {param1} 是唯一一个 dtype 和 dimensions 均为 L0 独立枚举的输入 tensor
  — {param2} 的 dtype 由 {param1} derive，不贡献额外 context 维度

Context 总数: {n_dtype} × {n_rank} = {total} 组

自由因子（context 内独立取值）:
  {factor1}  ∈ {候选}  （受 {constraint_id} 约束: {约束描述}）
  {factor2}  ∈ {候选}

被锁因子（derive/常量，不贡献自由度）:
  {param}.dtype={val}  {param}.dimensions={val}  ...
```

多锚点参数时的格式：

```
Context 锚点: ({param1}.dtype, {param1}.dimensions, {param2}.dtype, {param2}.dimensions)
  — {param1} 排在前（s3 factors 定义顺序中先出现）
  — {param2} 排在后（s3 factors 定义顺序中后出现）
  — 两者的 dtype 和 dimensions 均为 L0 独立枚举

Context 总数: {n_dtype1} × {n_rank1} × {n_dtype2} × {n_rank2} = {total} 组
```

#### 1d. 对每个 context 推导因子锁定状态

对 context 参数组合的每个取值组合，逐步推导：

**第一轮：直接锁定**
- 将 context 锚点参数的 dtype 和 dimensions 锁定为当前 context 对应的值

**第二轮：沿约束链传播锁定**

遍历 s3 constraints，应用以下规则推导哪些因子被锁定：

```
规则 1 — calculate (expression == "sources[0]"):
    source 已锁 → target 锁为相同值
    target 已锁 → source 锁为相同值
    注意: expression 为常量（如 "float32"）时不传播

规则 2 — conditional (then_action == "require"):
    condition.factor 已锁 且条件满足 → target 锁为 True

规则 3 — conditional (then_action == "set_na"):
    condition.factor 已锁 且条件满足 → target 标记为 NA（跳过）

规则 4 — conditional_derive (then.expression == "sources[0]"):
    condition.factor 已锁 且条件满足 且 then.sources[0] 已锁
    → target 锁为 then.sources[0] 的值

规则 5 — conditional_derive (else.expression 为常量如 "'2'"):
    condition.factor 已锁 且条件不满足
    → target 锁为该常量值

规则 6 — conditional_derive (then.expression == "keep"):
    condition.factor 已锁 且条件满足
    → target 保持其自身的候选自由（不锁定）
```

重复应用以上规则直到无新的锁定产生（最多 20 轮）。

**第三轮：识别自由因子**

未在锁定集合中，且未被标记为 NA 的枚举因子 = 自由因子。

#### 1e. 提取 value_range 定义（B 类数据源）

从 s3 factors 中找出所有 type == value_range 或 type == value 的因子。对每个因子：

1. 如果 type == value_range：其 candidates 是按 dtype 分组的嵌套 dict
   - 对每个 dtype 下的每个 range [lo, hi]，应用值域类别分类函数得到类别
   - 去重得到该 (param, dtype) 的理论类别集
2. 如果 type == value：其 candidates 可能是按 dtype 分组的 dict 或单值
   - 对每个值应用分类函数（lo == hi == value）
   - 去重得到该 (param, dtype) 的理论类别集

对于 dtype 是 derive 的参数（如 x2.dtype derive←x1.dtype），B 类按 derive 后的实际 dtype 统计。

### Step 2：计算理论覆盖数（s3 结构直推）

#### 2a. 计算 N_A（参数组合理论覆盖数）

对每个 context：

确定每个自由因子的有效候选集：

对每个自由因子 f：
1. 取其 s3 candidates 列表
2. 应用简单约束缩小候选：
   - **dim_leq**：`f.dimensions <= 已锁的 larger.dimensions` → 候选中只保留 <= rank_val 的整数
   - **cond_require 依赖**：如果 f 的值受其他自由因子条件约束，需要按条件分支分别处理（见 2b）

处理自由因子间的条件依赖：

如果自由因子之间存在条件依赖（如 `rstd.exist` 的值影响 `gamma.dimensions` 的有效候选集），需要按依赖源因子的取值分支分别计算：

```
对依赖源因子 f_dep 的每个取值 v:
    确定该分支下各受影响因子的有效候选数
    N_branch = 各受影响因子有效候选数 × 其他无依赖因子候选数
N_context = sum(N_branch)
```

如果自由因子之间无条件依赖：

```
N_context = 各自由因子有效候选数相乘
```

如果无自由因子（全部被锁）：

```
N_context = 1
```

汇总：

```
N_A = sum(N_context) 对所有 context
```

将每个 context 的 N_context 记录到 context 结果表中。

#### 2b. 计算 N_B（值域理论覆盖数）

```
N_B = Σ 所有 (param, dtype) 的理论类别数
```

对每个有 value_range 或 value 的参数：
- 如果参数的 dtype 是 derive 的，按 derive 后的实际 dtype 展开（与 A 类 context 中的 dtype 相同）
- 对每个 dtype，统计该 (param, dtype) 下 s3 定义的去重类别数
- 累加到 N_B

注意：如果参数的 dtype 由 context 锚点参数 derive（如 x2.dtype←x1.dtype），则 N_B 按 context 中的 dtype 展开，不重复计算。

#### 2c. 计算 N_C（Shape 规模理论覆盖数）

```
N_C = context 总数 × 3
```

每个 context 必须覆盖 S/M/L 三个规模级别。

### Step 3：获取实际覆盖数

#### 3a. 用 filter 获取 M_A（参数组合实际覆盖数）

对每个 context：

**按 context 筛选用例**

```
python {operator_dir}/cases_tool.py {cases_path} filter --{context_param}.dtype={dtype} --{context_param}.dimensions={rank}
```

多锚点参数时：

```
python {operator_dir}/cases_tool.py {cases_path} filter --{param1}.dtype={dtype1} --{param1}.dimensions={rank1} --{param2}.dtype={dtype2} --{param2}.dimensions={rank2}
```

如果 filter 无输出，说明 M_context = 0。

**提取自由因子快照**

从 filter 输出的每个 case 中，提取每个自由因子的取值，组成 tuple（按自由因子在 s3 中的出现顺序排列）。

去重后：

```
M_context = distinct tuple 数量
```

如果无自由因子（全部被锁），检查该 context 下是否有 case 存在即可：有则 M_context=1，无则 M_context=0。

**定位缺失组合**

如果 M_context < N_context：

用更细的 filter 条件逐个自由因子排查，定位具体缺失的组合。例如自由因子为 [rstd.exist, gamma.dimensions]：

```
python {operator_dir}/cases_tool.py {cases_path} filter --{context_param}.dtype=X --{context_param}.dimensions=D --rstd.exist=True
→ 从输出中提取 gamma.dimensions 的取值集合
```

将缺失的自由因子组合记录为 `(factor1=val1, factor2=val2, ...)` 格式。

**汇总**

```
M_A = sum(M_context) 对所有 context
```

#### 3b. 用脚本获取 M_B（值域实际覆盖数）

写一个一次性 Python 脚本，读取 cases.json，执行以下逻辑：

```python
import json

cases = json.load(open('{cases_path}'))

ALL_CATS = {'positive', 'negative', 'cross_zero', 'zero', 'point', 'inf', 'neg_inf', 'nan'}

def classify(lo, hi):
    lo_s, hi_s = str(lo).lower(), str(hi).lower()
    if 'nan' in lo_s or 'nan' in hi_s: return 'nan'
    if 'inf' in lo_s and 'inf' in hi_s:
        if '-' in lo_s and '-' not in hi_s: return 'full_range'
        elif '-' not in lo_s: return 'inf'
        else: return 'neg_inf'
    lo_f, hi_f = float(lo), float(hi)
    if lo_f == hi_f: return 'zero' if lo_f == 0 else 'point'
    if lo_f < 0 and hi_f > 0: return 'cross_zero'
    if lo_f < 0: return 'negative'
    return 'positive'

# 对每个有 value_range 的参数，按 (param, dtype) 统计实际出现的类别
results = {}
for c in cases:
    for param_name in ['{param1}', '{param2}', ...]:  # 从 s3 1e 步骤获取
        p = c.get(param_name, {})
        dtype = p.get('dtype')
        vr = p.get('value_range')
        if dtype and vr:
            key = (param_name, dtype)
            if key not in results:
                results[key] = set()
            results[key].add(classify(vr[0], vr[1]))

# 输出统计表
for key in sorted(results.keys()):
    param, dtype = key
    actual = results[key]
    missing = ALL_CATS - actual
    print(f'{param} [{dtype}]: {len(actual)}/8  miss: {sorted(missing) if missing else "none"}')
```

脚本只输出统计表，不逐条展示用例内容。

```
M_B = Σ 所有 (param, dtype) 的实际类别数
```

#### 3c. 用脚本获取 M_C（Shape 规模实际覆盖数）

写一个一次性 Python 脚本，读取 cases.json，执行以下逻辑：

```python
import json
from collections import defaultdict

cases = json.load(open('{cases_path}'))

def shape_scale(shape):
    total = 1
    for s in shape: total *= s
    if total < 1000: return 'S'
    elif total < 100000: return 'M'
    else: return 'L'

# 按 context 分组
ctx_scales = defaultdict(set)
for c in cases:
    dtype = c.get('{context_param}', {}).get('dtype')
    rank = c.get('{context_param}', {}).get('dimensions')
    shape = c.get('{context_param}', {}).get('shape', [])
    if dtype and rank:
        ctx_scales[(dtype, rank)].add(shape_scale(shape))

# 输出统计表
all_scales = {'S', 'M', 'L'}
for ctx in sorted(ctx_scales.keys()):
    actual = ctx_scales[ctx]
    missing = all_scales - actual
    marks = ''.join(s if s in actual else '✗' for s in ['S', 'M', 'L'])
    status = 'PASS' if not missing else f'FAIL miss:{sorted(missing)}'
    print(f'[{ctx[0]}, rank={ctx[1]}]  {marks}  {len(actual)}/3  {status}')
```

对 M_context < 3 的 context，记录缺失的规模级别。

```
M_C = Σ 各 context 的实际规模级别数
```

### Step 4：生成报告

根据 Step 2 的 N_A/N_B/N_C 和 Step 3 的 M_A/M_B/M_C，按输出格式模板整理为结构化报告。

**报告必须写入文件**：将完整报告写入 `{report_path}`。写入后打印文件路径确认。

## 输出格式

### 完整报告模板

```
=== 测试覆盖率综合报告 ===

算子: {operator}
用例总数: {total_cases}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Context 定义
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

L0 输入参数枚举:
  {param1}     (input tensor):  dtype ∈ {候选}  dimensions ∈ {候选}
  {param2}     (input tensor):  dtype derive←{param1}  dimensions ∈ {候选}  format ∈ {候选}  exist ∈ {候选}
  {param3}     (input scalar):  dtype = {值}  exist ∈ {候选}
  ...

Context 锚点: ({param1}.dtype, {param1}.dimensions)
  — {param1} 是唯一一个 dtype 和 dimensions 均为 L0 独立枚举的输入 tensor
  — {param2} 的 dtype 由 {param1} derive，不贡献额外 context 维度

Context 总数: {n_dtype} × {n_rank} = {total} 组

自由因子（context 内独立取值）:
  {factor1}  ∈ {候选}  （受 {constraint_id} 约束: {描述}）
  {factor2}  ∈ {候选}

被锁因子（derive/常量，不贡献自由度）:
  {param}.dtype={val}  {param}.dimensions={val}  ...

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
A. 参数组合覆盖率（枚举因子取值组合完备性）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

按 context 分组:
  [float16, rank=1]    2/2    100.0%  PASS   自由: gamma.dim∈{1}, eps.exist∈{T,F}
  [float16, rank=2]    4/4    100.0%  PASS   自由: gamma.dim∈{1,2}, eps.exist∈{T,F}
  [float16, rank=3]    5/6     83.3%  FAIL
    缺失 1: gamma.dimensions=3, epsilon.exist=False
  ...
  [bfloat16, rank=8]  16/16   100.0%  PASS

A 总计: M={M_A}/N={N_A} = {pct_A:.1f}%
A 判定: PASS (≥ 95%) / FAIL

缺失组合: {N_A - M_A} 个（仅展示 FAIL context 的缺失，最多 20 个）

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
B. 值域覆盖率（边界值类别覆盖完备性）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

按参数 × dtype 分组 (类别: positive/negative/cross_zero/zero/point/inf/neg_inf/nan):

  {param1} [float16]:   8/8  100.0%  PASS  ■■■■■■■■
  {param1} [float32]:   7/8   87.5%  PASS  ■■■■■■■□  miss: nan
  {param1} [bfloat16]:  6/8   75.0%  FAIL ■■■■□□■■  miss: point, inf
  {param2} [float16]:   ...
  ...

B 总计: M={M_B}/N={N_B} = {pct_B:.1f}%
B 判定: PASS (≥ 80%) / FAIL

值域类别图例:
  positive: 正值区间 (如 [0.01, 1])    negative: 负值区间 (如 [-1, -0.01])
  cross_zero: 跨零区间 (如 [-1, 1])    zero: 全零 ([0, 0])
  point: 精度边界单点 (如 [1.175e-38, 1.175e-38])
  inf: 正无穷    neg_inf: 负无穷    nan: NaN

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
C. Shape 规模覆盖率（张量规模分布完备性）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

规模定义 (基于 {context_param} 总元素数):
  S (<1000)  M (1000~100000)  L (>100000)

按 context 分组:
  [float16, rank=1]   S✓ M✓ L✓   3/3  PASS
  [float16, rank=2]   S✓ M✓ L✗   2/3  FAIL  miss: L
  ...
  [bfloat16, rank=8]  S✓ M✓ L✓   3/3  PASS

C 总计: M={M_C}/N={N_C} = {pct_C:.1f}%
C 判定: PASS (≥ 80%) / FAIL

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
综合判定
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  A. 参数组合:  {pct_A}%  {PASS/FAIL}
  B. 值域覆盖:  {pct_B}%  {PASS/FAIL}
  C. Shape规模: {pct_C}%  {PASS/FAIL}

综合: ALL PASS / 需改进
```

如果任一类别 FAIL，在"综合: 需改进"下方列出具体改进建议：

```
需改进:
  → B 类不达标: 缺失 x1[bfloat16].point, x1[bfloat16].inf
    建议在 gen 脚本中补充 bfloat16 下的精度边界点和正无穷值域采样
  → C 类不达标: 缺失 [float32, rank=2] 的 L 级 shape
    建议在 gen 脚本中确保 rank=2 时有元素数 >100000 的 shape
```

### 缺失组合展示格式（A 类）

每个缺失组合展示为一行，只显示自由因子的取值：

```
  缺失 1: gamma.dimensions=3, epsilon.exist=False
  缺失 2: gamma.dimensions=5, epsilon.exist=True
  ...
```

### 缺失类别展示格式（B 类）

每个缺失类别展示为一行：

```
  缺失 1: x1 [bfloat16] 缺少 point
  缺失 2: x1 [bfloat16] 缺少 inf
  ...
```

### 缺失规模展示格式（C 类）

每个缺失规模展示为一行：

```
  缺失 1: [float32, rank=2] 缺少 L
  缺失 2: [bfloat16, rank=5] 缺少 M
  ...
```

## 约束传播规则（用于 Step 1d 锁定推导）

在 Step 1d 中，沿 s3 constraints 传播锁定值，规则如下：

```
规则 1 — calculate (expression == "sources[0]"):
    正向: source 已锁 → target = source 的值
    反向: target 已锁 → source = target 的值
    注意: expression 为常量（如 "float32"）或数组切片（如 "sources[0][-sources[1]:]"）时不传播

规则 2 — conditional (then_action == "require"):
    condition.factor 已锁 且条件满足 → target = True

规则 3 — conditional (then_action == "set_na"):
    condition.factor 已锁 且条件满足 → target = NA（跳过，不参与覆盖计算）

规则 4 — conditional_derive:
    condition.factor 已锁 且条件满足:
        then.expression == "sources[0]" 且 then.sources[0] 已锁
            → target = then.sources[0] 的值
        then.expression == "keep"
            → target 保持自身候选（不锁定）
    condition.factor 已锁 且条件不满足:
        else.expression 为常量字符串（如 "'2'"）→ target = 常量值
```

## 自由因子候选缩小规则（用于 Step 2a）

```
dim_leq: 如果存在约束 smaller.dimensions <= larger.dimensions，
    且 larger.dimensions 已锁为 V，则 smaller.dimensions 的候选只保留 <= V 的整数

cond_require 依赖: 如果存在约束 "A==val → B==req"，
    且 A 是自由因子，则 A 取 val 时 B 必须为 req，
    此时 B 不是自由因子（被 A 的取值决定），只在 A!=val 时 B 才是自由的
```

## 严格禁止

1. A 类计算禁止写临时 Python 脚本——通过 cases_tool.py 的 filter/stats 子命令完成
2. B/C 类统计允许写一次性脚本读取 cases.json，但脚本只输出分类统计结果，禁止将 cases.json 逐条内容引入 LLM 上下文
3. 禁止跳过约束传播——因子的锁定状态必须沿 s3 约束链逐步推导
4. 禁止将连续值因子（shape/value/value_range）纳入 A 类组合计算
5. 禁止修改原始文件——cases_tool.py 和一次性脚本只读取 cases.json，不写入

---

## 主 agent 使用流程

```
Step 6.0  主 agent 准备子 agent prompt：
            - 替换 {s3_path}、{cases_path}、{operator_dir}、{operator}、{report_path} 占位符
            - subagent_type = "general"
Step 6.1  子 agent 生成/验证 cases_tool.py：
            - 检查 {operator_dir}/cases_tool.py 是否已存在
            - 不存在则读取 cases[0] 生成
            - 逐一测试 5 个子命令
Step 6.2  子 agent 读取 s3 YAML → 分析因子结构：
            - 识别枚举因子、L0/derive 分离
            - 识别 context 锚点参数（支持多 L0 输入，按 s3 定义顺序排列）
            - 输出 Context 声明段
            - 对每个 context 推导因子锁定状态和自由因子
            - 计算 N_A（s3 约束直推）、N_B（value_range 类别统计）、N_C（context×3）
Step 6.3  子 agent 获取实际覆盖数：
            - A 类：cases_tool.py filter → 自由因子快照去重 → M_A
            - B 类：一次性脚本读取 cases.json value_range 分类 → M_B
            - C 类：一次性脚本读取 cases.json shape 规模分类 → M_C
Step 6.4  生成综合报告：
            - 将完整报告写入 {report_path}
            - 主 agent 判定结果：
            ├─ A ≥ 95% 且 B ≥ 80% 且 C ≥ 80% → ALL PASS → 合格
            └─ 任一类别不达标 → FAIL → 列出各类别缺失项 → 修补 s3 → 回到 Step 4
```

## 占位符说明

| 占位符 | 替换为 | 来源 |
|--------|--------|------|
| `{s3_path}` | s3 拓扑图文件绝对路径 | Step 3 产出 |
| `{cases_path}` | cases.json 绝对路径 | Step 4 产出 |
| `{operator_dir}` | 算子结果目录绝对路径 | Step 4 产出 |
| `{operator}` | 算子名称（snake_case） | Step 0 收集 |
| `{report_path}` | 覆盖率报告输出路径（`{operator_dir}/s6_覆盖率报告.md`） | Step 6 产出 |

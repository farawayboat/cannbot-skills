# Step 6 枚举因子组合覆盖率校验 Prompt

## 角色

你负责根据 s3 参数关系拓扑图和 cases.json，计算测试用例的枚举因子组合覆盖率。核心思路：**每个 case 是一个完整的枚举因子取值快照，直接比较快照的覆盖程度。**

## 铁律

```
N（理论覆盖数）通过 s3 结构直推计算
M（实际覆盖数）通过 cases_tool.py filter 逐步提取
禁止写临时 Python 脚本——所有计算通过 cases_tool.py 完成
禁止将 cases.json 读入 LLM 上下文——只通过 cases_tool.py 交互
```

## 输入

### s3_参数关系拓扑图.yaml
路径: {s3_path}

### cases.json
路径: {cases_path}

**不要将 cases.json 读入上下文。** 你只需读取 s3 YAML 来理解因子结构和约束关系，通过 cases_tool.py 与 cases.json 交互。

## 核心概念

```
覆盖率 = M / N × 100%

N = 理论上所有有效的枚举因子取值组合数（s3 结构直推）
M = cases.json 中实际出现的有效枚举因子取值组合数（filter 提取，去重）
```

### 参与排列的因子

从 s3 factors 中筛选 candidates 为有限离散值的所有因子（不论 L0/L1/derive）：

| 包含 | 排除 |
|------|------|
| dtype（float16, float32, bfloat16 等） | shape（连续随机值） |
| dimensions（1, 2, 3, ... 等整数） | value（连续随机值） |
| exist（true, false） | value_range（连续区间） |
| format（ND, NZ 等） | |
| enum attribute（如 mode 的离散候选） | |

**判断规则**：candidates 是一个 list，且每个元素都是不可细分的离散值（字符串、布尔、整数）。candidates 是 dict（如按 dtype 分组的嵌套结构）的因子不参与排列。

### 不参与排列的因子

shape、value、value_range 这三类因子虽然出现在 case 中，但不参与组合计算。它们作为补充信息报告。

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

找 **唯一一个** L0 input tensor 参数（其 dtype 和 dimensions 都是 L0 enumerate）作为 context 维度。这个参数的 dtype × dimensions 的笛卡尔积定义了所有 context。

```
对每个 io_type=input 的 tensor 参数:
    if 其 .dtype 和 .dimensions 都是 L0 enumerate:
        确定为 context 参数（只取第一个，因为 derive 参数的 dtype/dimensions 由它决定）
        break
```

#### 1d. 对每个 context 推导因子锁定状态

对 context 参数 P 的每个 (dtype_val, rank_val) 组合，逐步推导：

**第一轮：直接锁定**
- `P.dtype` = dtype_val（已锁）
- `P.dimensions` = rank_val（已锁）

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

### Step 2：计算理论覆盖数 N（s3 结构直推）

对每个 context (dtype, rank)：

#### 2a. 确定每个自由因子的有效候选集

对每个自由因子 f：
1. 取其 s3 candidates 列表
2. 应用简单约束缩小候选：
   - **dim_leq**：`f.dimensions <= 已锁的 larger.dimensions` → 候选中只保留 <= rank_val 的整数
   - **cond_require 依赖**：如果 f 的值受其他自由因子条件约束，需要按条件分支分别处理（见 2b）

#### 2b. 处理自由因子间的条件依赖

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

#### 2c. 汇总

```
N = sum(N_context) 对所有 context
```

将每个 context 的 N_context 记录到 context 结果表中。

### Step 3：用 filter 获取实际覆盖数 M

对每个 context (dtype, rank)：

#### 3a. 按 context 筛选用例

```
python {operator_dir}/cases_tool.py {cases_path} filter --{context_param}.dtype={dtype} --{context_param}.dimensions={rank}
```

如果 filter 无输出，说明 M_context = 0。

#### 3b. 提取自由因子快照

从 filter 输出的每个 case 中，提取每个自由因子的取值，组成 tuple（按自由因子在 s3 中的出现顺序排列）。

去重后：

```
M_context = distinct tuple 数量
```

如果无自由因子（全部被锁），检查该 context 下是否有 case 存在即可：有则 M_context=1，无则 M_context=0。

#### 3c. 定位缺失组合

如果 M_context < N_context：

用更细的 filter 条件逐个自由因子排查，定位具体缺失的组合。例如自由因子为 [rstd.exist, gamma.dimensions]：

```
# 检查 rstd.exist=True 分支下 gamma.dimensions 的覆盖
python {operator_dir}/cases_tool.py {cases_path} filter --{context_param}.dtype=X --{context_param}.dimensions=D --rstd.exist=True
→ 从输出中提取 gamma.dimensions 的取值集合

# 检查 rstd.exist=False 分支下 gamma.dimensions 的覆盖
python {operator_dir}/cases_tool.py {cases_path} filter --{context_param}.dtype=X --{context_param}.dimensions=D --rstd.exist=False
→ 从输出中提取 gamma.dimensions 的取值集合
```

将缺失的自由因子组合记录为 `(factor1=val1, factor2=val2, ...)` 格式。

#### 3d. 汇总

```
M = sum(M_context) 对所有 context
```

### Step 4：生成报告

根据 Step 2 的 N 和 Step 3 的 M，按输出格式模板整理为结构化报告。

**报告必须写入文件**：将完整报告（主报告 + 补充信息）写入 `{report_path}`。写入后打印文件路径确认。

## 输出格式

### 主报告

```
=== 枚举因子组合覆盖率 ===

算子: {operator}
枚举因子: {K} 个（L0: {l0_count}, derive: {derive_count}）

按 context 分组:
  [float16, rank=1]    12/12   100.0%  PASS
  [float16, rank=2]    22/24    91.7%  FAIL
    missing: gamma.dimensions=4, rstd.exist=False
    missing: gamma.dimensions=5, rstd.exist=True
  [bfloat16, rank=1]   12/12   100.0%  PASS
  ...

总计: M={M}/N={N} = {pct:.1f}%
判定: PASS / FAIL

缺失组合: {N - M} 个（仅展示 FAIL context 的缺失，最多 20 个）

按因子覆盖统计:
  {factor1}: {covered}/{expected} [{marks}]
  {factor2}: {covered}/{expected} [{marks}]
  ...
```

### 补充信息

```
--- 补充信息（不参与覆盖率计算）---

用例总数: {total_cases}
L0 枚举因子: {l0_enum}
derive 枚举因子: {derive_enum}
不参与排列的因子: shape, value, value_range

shape scale level 分布:
  （通过 cases_tool.py stats 获取）
  low (<1000): {n_low} cases
  medium (1000~100000): {n_med} cases
  high (>100000): {n_high} cases

value 范围合规性:
  （检查 value 因子的值是否在 s3 定义的 value_range 内）
  {factor}: {in_range}/{total} in range
```

## 约束传播规则（用于 Step 1 锁定推导）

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

## 缺失组合展示格式

每个缺失组合展示为一行，只显示自由因子的取值：

```
  缺失 1: rstd.exist=False, gamma.dimensions=4
  缺失 2: rstd.exist=True, gamma.dimensions=5
  ...
```

## 严格禁止

1. 禁止写临时 Python 脚本——所有计算通过 cases_tool.py 的 filter/stats 子命令完成
2. 禁止跳过约束传播——因子的锁定状态必须沿 s3 约束链逐步推导
3. 禁止将连续值因子（shape/value/value_range）纳入组合计算
4. 禁止将 cases.json 读入 LLM 上下文——只通过 cases_tool.py 交互
5. 禁止修改原始文件——cases_tool.py 只读取 cases.json，不写入

---

## 主 agent 使用流程

```
Step 6.0  主 agent 准备子 agent prompt：
            - 替换 {s3_path}、{cases_path}、{operator_dir}、{operator} 占位符
            - subagent_type = "general"
Step 6.1  子 agent 生成/验证 cases_tool.py：
            - 检查 {operator_dir}/cases_tool.py 是否已存在
            - 不存在则读取 cases[0] 生成
            - 逐一测试 5 个子命令
Step 6.2  子 agent 读取 s3 YAML → 分析因子结构：
            - 识别枚举因子、L0/derive 分离、context 维度
            - 对每个 context 推导因子锁定状态和自由因子
            - 计算 N（s3 结构直推）
Step 6.3  子 agent 用 filter 逐步获取 M：
            - 按 context 调用 cases_tool.py filter
            - 提取自由因子快照 → 去重 → M_context
            - 覆盖率不足时用更细的 filter 定位缺失组合
Step 6.4  生成覆盖率报告：
            - 将完整报告写入 {report_path}
            - 主 agent 判定结果：
            ├─ 总覆盖率 >= 95% → PASS → 合格
            └─ 总覆盖率 < 95% → FAIL → 列出 FAIL context 及缺失组合 → 修补 s3 → 回到 Step 4
```

## 占位符说明

| 占位符 | 替换为 | 来源 |
|--------|--------|------|
| `{s3_path}` | s3 拓扑图文件绝对路径 | Step 3 产出 |
| `{cases_path}` | cases.json 绝对路径 | Step 4 产出 |
| `{operator_dir}` | 算子结果目录绝对路径 | Step 4 产出 |
| `{operator}` | 算子名称（snake_case） | Step 0 收集 |
| `{report_path}` | 覆盖率报告输出路径（`{operator_dir}/s6_覆盖率报告.md`） | Step 6 产出 |

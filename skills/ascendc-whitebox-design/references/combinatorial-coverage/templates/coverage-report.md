# 覆盖率报告模板

> 本模板供 Step 6 生成综合报告时使用。子 agent 必须按此 **Markdown 格式**输出报告内容，写入文件后缀 `.md`。

## 完整报告模板

```markdown
# {operator} 测试覆盖率综合报告

- **算子**: {operator}
- **用例总数**: {total_cases}

## Context 定义

**L0 输入参数枚举:**

| 参数 | 类型 | dtype | dimensions | format | exist |
|------|------|-------|------------|--------|-------|
| {param1} | input tensor | {候选} | {候选} | {候选} | {候选} |
| {param2} | input tensor | derive←{param1} | derive←{param1} | {候选} | {候选} |
| {param3} | input scalar | {值} | — | — | {候选} |

**Context 锚点**: `({param1}.dtype, {param1}.dimensions)`

- {param1} 是唯一一个 dtype 和 dimensions 均为 L0 独立枚举的输入 tensor
- {param2} 的 dtype 由 {param1} derive，不贡献额外 context 维度

**Context 总数**: {n_dtype} × {n_rank} = {total} 组

**自由因子**（context 内独立取值）:

| 因子 | 候选值 | 约束 |
|------|--------|------|
| {factor1} | {候选} | {约束描述} |
| {factor2} | {候选} | — |

**被锁因子**（derive/常量，不贡献自由度）: `{param}.dtype={val}` `{param}.dimensions={val}` ...

## A. 参数组合覆盖率（枚举因子取值组合完备性）

| Context | M | N | 覆盖率 | 状态 | free |
|---------|---|---|--------|------|------|
| ({param1}.dtype=float16, {param1}.dimensions=1) | 2 | 2 | 100.0% | PASS | {factor1}∈{1}, {factor2}∈{False, True} |
| ({param1}.dtype=float16, {param1}.dimensions=2) | 4 | 4 | 100.0% | PASS | {factor1}∈{1,2}, {factor2}∈{False, True} |
| ({param1}.dtype=float16, {param1}.dimensions=3) | 5 | 6 | 83.3% | **FAIL** | {factor1}∈{1,2,3}, {factor2}∈{False, True} |
| ... | ... | ... | ... | ... | ... |

> FAIL context 缺失项:
> - `({param1}.dtype=float16, {param1}.dimensions=3)`: 缺失 {factor1}=3, {factor2}=False

**A 总计**: M={M_A}/N={N_A} = {pct_A:.1f}%  **PASS** (≥ 95%) / **FAIL**

缺失组合: {N_A - M_A} 个

## B. 值域覆盖率（边界值类别覆盖完备性）

类别: positive / negative / cross_zero / zero / point / inf / neg_inf / nan

| (param, dtype) | N | M | 覆盖率 | 状态 | 缺失类别 |
|----------------|---|---|--------|------|----------|
| {param1} [float16] | 8 | 8 | 100.0% | PASS | — |
| {param1} [float32] | 8 | 7 | 87.5% | PASS | nan |
| {param1} [bfloat16] | 8 | 6 | 75.0% | **FAIL** | point, inf |
| ... | ... | ... | ... | ... | ... |

**值域类别图例:**

| 类别 | 含义 | 示例 |
|------|------|------|
| positive | 正值区间 | [0.01, 1] |
| negative | 负值区间 | [-1, -0.01] |
| cross_zero | 跨零区间 | [-1, 1] |
| zero | 全零 | [0, 0] |
| point | 精度边界单点 | [1.175e-38, 1.175e-38] |
| inf | 正无穷 | [inf, inf] |
| neg_inf | 负无穷 | [-inf, -inf] |
| nan | NaN | [nan, nan] |

**B 总计**: M={M_B}/N={N_B} = {pct_B:.1f}%  **PASS** (≥ 80%) / **FAIL**

## C. Shape 规模覆盖率（张量规模分布完备性）

规模定义 (基于 {context_param} 总元素数): **S** (<1000) / **M** (1000~100000) / **L** (>100000)

| Context | S | M | L | M_C | 状态 |
|---------|---|---|---|-----|------|
| ({param1}.dtype=float16, {param1}.dimensions=1) | ✓ | ✓ | ✓ | 3/3 | PASS |
| ({param1}.dtype=float16, {param1}.dimensions=2) | ✓ | ✓ | ✗ | 2/3 | **FAIL** |
| ... | ... | ... | ... | ... | ... |

> FAIL context 缺失项:
> - `({param1}.dtype=float16, {param1}.dimensions=2)`: 缺少 L

**C 总计**: M={M_C}/N={N_C} = {pct_C:.1f}%  **PASS** (≥ 80%) / **FAIL**

## 综合判定

| 类别 | 覆盖率 | 阈值 | 判定 |
|------|--------|------|------|
| A. 参数组合 | {pct_A}% | ≥ 95% | **PASS** / **FAIL** |
| B. 值域覆盖 | {pct_B}% | ≥ 80% | **PASS** / **FAIL** |
| C. Shape 规模 | {pct_C}% | ≥ 80% | **PASS** / **FAIL** |

**综合: ALL PASS** / **需改进**

## 守卫验证

| 守卫 | 结果 |
|------|------|
| M_A({M_A}) ≤ N_A({N_A}) | PASS / **FAIL** |
| M_B({M_B}) ≤ N_B({N_B}) | PASS / **FAIL** |
| M_C({M_C}) ≤ N_C({N_C}) | PASS / **FAIL** |
```

如果任一类别 FAIL，在"综合: 需改进"下方列出具体改进建议：

```markdown
## 改进建议

- **B 类不达标**: 缺失 {param} [{dtype}].{category}
  → 建议在 gen 脚本中补充 {dtype} 下的 {category} 值域采样
- **C 类不达标**: 缺失 Context ({param}.dtype={dtype}, {param}.dimensions={rank}) 的 {scale} 级 shape
  → 建议在 gen 脚本中确保 rank={rank} 时有元素数 {条件} 的 shape
```

## 格式要求

1. 报告必须是 **标准 Markdown** 格式（`.md` 文件），使用 `#` 标题、`|` 表格、`>` 引用、`-` 列表、`**粗体**` 强调
2. **禁止**使用 `===`、`━━━` 等纯文本分隔线作为标题，必须用 Markdown 标题语法
3. **禁止**使用纯文本手动画表格，必须用 Markdown 表格语法 `| col1 | col2 |`
4. Context 标签统一使用 `({param}.dtype={值}, {param}.dimensions={值})` 格式（不带 `Context` 前缀，在表格中已由表头说明）
5. free 字段使用完整 `param.field∈{val1, val2}` 格式
6. PASS/FAIL 状态对 PASS 用普通文本，对 FAIL 用 `**FAIL**` 粗体强调
7. 缺失项使用 `>` 引用块展示，保持层级清晰

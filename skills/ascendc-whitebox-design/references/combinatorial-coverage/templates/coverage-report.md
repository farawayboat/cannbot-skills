# 覆盖率报告模板

> 本模板供 Step 6 生成综合报告时使用。子 agent 必须按此格式输出报告内容。

## 完整报告模板

```
=== 测试覆盖率综合报告 ===

算子: {operator}
用例总数: {total_cases}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Context 定义
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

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

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
A. 参数组合覆盖率（枚举因子取值组合完备性）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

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

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
B. 值域覆盖率（边界值类别覆盖完备性）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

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

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
C. Shape 规模覆盖率（张量规模分布完备性）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

规模定义 (基于 {context_param} 总元素数):
  S (<1000)  M (1000~100000)  L (>100000)

按 context 分组:
  [float16, rank=1]   S✓ M✓ L✓   3/3  PASS
  [float16, rank=2]   S✓ M✓ L✗   2/3  FAIL  miss: L
  ...
  [bfloat16, rank=8]  S✓ M✓ L✓   3/3  PASS

C 总计: M={M_C}/N={N_C} = {pct_C:.1f}%
C 判定: PASS (≥ 80%) / FAIL

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
综合判定
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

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

## 缺失展示格式

### A 类：缺失组合

每个缺失组合展示为一行，只显示自由因子的取值：

```
  缺失 1: gamma.dimensions=3, epsilon.exist=False
  缺失 2: gamma.dimensions=5, epsilon.exist=True
  ...
```

### B 类：缺失类别

每个缺失类别展示为一行：

```
  缺失 1: x1 [bfloat16] 缺少 point
  缺失 2: x1 [bfloat16] 缺少 inf
  ...
```

### C 类：缺失规模

每个缺失规模展示为一行：

```
  缺失 1: [float32, rank=2] 缺少 L
  缺失 2: [bfloat16, rank=5] 缺少 M
  ...
```

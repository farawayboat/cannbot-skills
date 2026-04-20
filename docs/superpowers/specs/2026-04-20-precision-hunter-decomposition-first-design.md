# `ascendc-precision-hunter` Decomposition-First Precision Hunt — 设计规格

**日期**: 2026-04-20  
**状态**: Draft（待评审）  
**目标**: 为 `ascendc-precision-hunter` 增加一条正式的 `decomposition-first precision hunt` 能力，使其在整 op 未 assembly、whole-op runner 不可用、或黑盒症状过重时，能优先按代码里的天然边界拆成可验证单元，在目标 case 上逐段定位，再回到 assembly 和 end-to-end 验证。

---

## 1. TL;DR

当前 `ascendc-precision-hunter` 已经擅长：

- symptom-specific `Scout Burst`
- `3-5` 假设 + `two-wave pursuit`
- `attempt + verify`
- clean recheck
- round ledger / closeout lint

但它仍然默认把“调试对象”看成一个整体算子或一个单点 runtime failure。  
对于 `hc_pre` 这种 **先拆 fragment 开发、后 assembly** 的复杂算子，或那些虽然没拆 fragment 但 `compute` 很复杂的算子，存在一个真实缺口：

- 整 op precision case 已知失败，例如 `small_bs_3079`
- assembly 尚未完成，或 whole-op runner 尚未可用
- 当前 skill 没有正式告诉 agent：**可以先按天然边界拆解 target case，而不是只能等待整 op 跑通**

本设计增加一条新的正式策略：

**Decomposition-First Precision Hunt**

核心思想：

1. 先固定目标 case，而不是每个单元各自跑 smoke 小例子
2. 优先按代码里的天然边界拆成 `unit graph`
3. 先找 **first failing unit**
4. 对该 unit 继续执行完整的 `precision-hunter` round loop
5. 关键单元在目标 case 上通过后，再进入 assembly 或 end-to-end

一句话：

**先把 target case 沿天然边界逐段打绿，再 assembly；assembly 变成接线工作，而不是继续黑盒狩猎。**

---

## 2. 设计动机

### 2.1 当前策略的不足

如果直接从整 op 黑盒失败开始，有几个问题：

- assembly 尚未完成时，whole-op runner 本身不可用
- 各局部单元只跑 smoke case，无法回答 “目标 case 为什么挂”
- symptom 落在整 op 输出时，first wrong region 很可能已经距离真正根因很远
- agent 容易卡在：
  - “先 assembly 再说”
  - “先 whole-op 跑起来再看”
  - 或者只调当前局部小例子，失去对目标 case 的覆盖

### 2.2 decomposition-first 的适用场景

当满足以下任一条件时，应该允许进入 `decomposition-first precision hunt`：

- whole-op 还未 assembly
- whole-op runner 还不可用
- 已知 precision case 是整 op 级 case，但当前只能稳定运行局部直调
- whole-op symptom 过于黑盒，必须先拆分数据流或计算边界来找 first failing unit

典型例子：

- `small_bs_3079`
- 非整齐 tail shape
- 特定 `d / bs / group_k` 组合下的精度问题
- 只有沿天然边界逐段验证，才能分清是上游还是下游责任的 case

---

## 3. 新增能力概述

### 3.1 正式名称

建议在 skill 中把这条策略命名为：

- `decomposition-first precision hunt`

可选别名：

- `natural-boundary decomposition`
- `unit-first hunt`

主文档建议统一用：

**`decomposition-first precision hunt`**

### 3.2 与现有 mode 的关系

它不是新的 `mode`，而是 `multi-agent mode` / `single-agent mode` 下的一条 **执行策略分支**。

也就是说：

- session 仍然只有：
  - `multi-agent mode`
  - `single-agent mode`
- 但在 round 里可以声明当前策略为：
  - `whole-op hunt`
  - `decomposition-first precision hunt`

这样不会把 mode 体系再搞复杂，但能明确 agent 当前是在“整 op 狩猎”还是“按天然边界拆解狩猎”。

---

## 4. 进入条件（Decomposition Gate）

应新增一个正式 gate：

## `Decomposition Gate`

当满足以下任一条件时，master 可以进入 `decomposition-first precision hunt`：

1. whole-op assembly 尚未完成
2. whole-op runner 不可用或不稳定
3. 当前目标 case 已知是整 op 级 regression，但局部单元 runner 可用
4. whole-op symptom 黑盒性太强，无法稳定建立 first wrong region
5. 从历史 memory / design / implementation plan 可知该算子适合先拆边界再 assembly

禁止条件：

- whole-op runner 已稳定可用，且目标 case 可以直接在整 op 上低成本复现
- 当前问题已经明显是 assembly 接线错误，而不是局部单元自身数值或 contract 问题

换句话说：

**decomposition-first 是为了更快定位，不是为了永远回避 assembly。**

---

## 5. Unit Graph：按天然边界切分

进入 decomposition 后，master 不能只说“每个局部单元各自跑一下”。  
必须先建立一条明确的 **Unit Graph**。

### 5.1 切分原则

切分点来自代码里的**天然边界**，不来自预设的固定 stage taxonomy。

一级边界优先级：

1. **已有 fragment**
   - 如果工程本来就拆成 fragment，直接用 fragment 作为一级 unit

2. **否则默认三段式**
   - `copy-in`
   - `compute`
   - `copy-out`

3. **只对复杂 `compute` 继续递归展开**
   - 按函数
   - 按 helper
   - 按中间 tensor
   - 按循环阶段
   - 按关键条件分支

4. **如果连天然边界都不明显**
   - 退到 observation-driven anchors
   - 用 `PRINTF / DumpTensor / GetValue/SetValue` 临时打出可观测边界

### 5.2 规则

设计上要求：

- decomposition 不是“散点 probe”
- 必须是一条 **ordered unit graph**

这样 skill 才能真正支持：

- upstream/downstream 责任切分
- first failing unit 的确定
- assembly readiness 判定

### 5.3 对 `hc_pre` 的示例

对 `hc_pre` 这类项目，unit graph 可能直接等于 fragment graph：

1. `copy_x_and_params`
2. `vf_cast_nd2nz`
3. `compute_cube_mm_rms`
4. `compute_mix_pre_post`
5. `compute_comb_frag_sinkhorn`
6. `compute_y_weighted_sum`
7. `copy_out_results`

但这只是 **已有 fragment 的特例**，不是 skill 对所有算子的固定模板。

---

## 6. Target Case Propagation

这是本设计最重要的一条规则。

### 6.1 当前问题

现在局部直调通常只跑各自 smoke case，例如：

- `bs=8`
- 小 shape
- 方便编译和快速回归的本地样例

但这无法回答：

**整 op 的目标 case（例如 `small_bs_3079`）在局部单元级是否已经坏掉。**

### 6.2 新规则

进入 `decomposition-first precision hunt` 后，必须先锁定一个 **Target Case**：

- case name
- 关键 shape 参数
- golden contract
- 它在整 op 中的意义

例如：

- `small_bs_3079`
- `bs=3079, d=4096`

然后要求：

**该 target case 必须沿 unit graph 传播。**

也就是：

- 不允许每个单元自己偷偷跑不同的小样例
- 不允许用 smoke_4096 的 pass 去替代 target case 的证据

### 6.3 含义

这条规则保证：

- local pass 真正对整 op regression 有解释力
- `first failing unit` 是对目标 case 而不是对 smoke 的 first failing unit

---

## 7. Contract Chain

decomposition-first 不能只看“每个单元能不能独立跑”，还要看数据流 contract 是否连得上。

### 7.1 三种连接级别

从强到弱，允许 3 档：

1. **Source-faithful chain**
   - 上游 golden 输出直接喂给下游输入
   - 最理想

2. **Contract-faithful chain**
   - 上游/下游 shape、dtype、layout、语义合同对齐
   - 数据可重生成，但 contract 一致

3. **Synthetic stand-in**
   - 只保证尺寸能跑
   - 不能声称它代表真实 end-to-end 数据流

### 7.2 规则

进入 `decomposition-first precision hunt` 时，master 必须给每个 unit 标记它用的是哪一档连接级别。

如果是第 3 档，必须显式标注风险：

- 该单元的 pass 不能完全证明 downstream/assembly 正确

这样可以避免 agent 误把：

- “这个单元用随机输入过了”

说成：

- “整个数据流到这里都没问题”

---

## 8. Decomposition Coverage Ledger

decomposition 必须产出一份新的 ledger，而不是只在叙事里说“这些单元跑过了”。

建议新增结构：

## `decomposition_coverage`

每个 target case 至少记录：

- `unit_id`
- `unit_kind`
  - `fragment`
  - `phase`
  - `compute_helper`
  - `observation_anchor`
- `case_id`
- `contract_level`
- `status`
  - `untested`
  - `passed`
  - `failed`
  - `blocked`
- `evidence_ref`
- `owner_round`

### 8.1 关键导出信息

master 必须能从 ledger 自动读出：

- first untested unit
- first failing unit
- all-passed prefix
- blocked unit set

### 8.2 价值

这样后续 closeout 就能说得非常清楚：

- `small_bs_3079` 在 unit graph 上已通过到 `compute_cube_mm_rms`
- first failing unit 是 `compute_mix_pre_post`
- 后续 assembly 前，只需继续打该 unit

这比“目前大概前面几段没问题”强得多。

---

## 9. 与 Round State Machine 的结合

decomposition-first 不是替代 round loop，而是给 round loop 提供更小的狩猎目标。

### 9.1 外层循环

外层多一层：

1. choose target case
2. choose decomposition strategy
3. build unit graph
4. locate first failing unit

### 9.2 内层循环

对 first failing unit 继续跑完整 round：

1. classify unit symptom
2. `Scout Burst`
3. `reclassify?`
4. build `3-5` hypotheses
5. `two-wave pursuit`
6. `attempt + verify`
7. round outcome
8. update decomposition coverage ledger

### 9.3 关键原则

**decomposition-first 不降低 protocol 要求。**

也就是说：

- 不会因为“只是局部单元”就允许跳过 scout
- 不会因为“只是 intermediate tensor”就允许跳过 `attempt + verify`
- 不会因为“assembly 还没做”就允许跳过 recheck

---

## 10. Assembly Readiness Gate

decomposition-first 的最终目的不是永远停在局部层，而是给 assembly 创造更干净的入口。

所以需要一个正式 gate：

## `Assembly Readiness Gate`

建议要求：

1. 目标 case 的关键 units 全部 `passed`
2. `decomposition_coverage` 中不存在未解释的 `blocked`
3. 所有 target-unit 的 closeout 至少达到：
   - `candidate_fixed` 或更高
4. 合同链中的 synthetic stand-in 风险已显式列出

只有满足这些条件，master 才能说：

- 可以进入 assembly

否则只能说：

- decomposition-first 仍未收口，assembly 时机会放大不确定性

---

## 11. 对 `numeric_mismatch` 的专项增强

这个能力尤其适合接到 `numeric_mismatch-note`。

建议在该 note 里追加一个分支：

- 如果 whole-op 的 first wrong region 只能在最终输出看到，但 assembly 尚未完成或整 op 数据流过黑，优先考虑 `decomposition-first precision hunt`
- 先把 target case 沿 unit graph 逐段推进，定位 first failing unit，再对该 unit 继续 `first wrong region` 分析

这样 `numeric_mismatch` 就不再只是一条单 kernel/单输出的策略，而是能覆盖复杂流水线和未 assembly 算子。

---

## 12. 工具层建议

这版 spec 不要求立刻实现，但建议后续落在这些点：

1. `state_cli.py`
   - 新增 `strategy` 字段
   - 允许记录 `decomposition_coverage`

2. `report_merge.py`
   - 合并时附带 decomposition coverage 摘要

3. `closeout_lint.py`
   - 如果 session 标记为 `decomposition-first precision hunt`
   - 就要求：
     - target case 明确
     - first failing unit 明确
     - assembly readiness 判定明确

4. 新 reference
   - `decomposition-first-note.md`

---

## 13. 不在本次设计范围内

这版不做：

- 自动推导 unit graph
- 自动把上游 golden 串给下游
- 自动从 design/spec 生成 case adapters
- 自动完成 assembly

这版只先把 **协议和能力边界** 定清楚。

---

## 14. 成功标准

这个能力落地后，`precision-hunter` 应该能明确做到：

1. 当 whole-op 未 assembly 时，不再只能等待 assembly
2. 能把 target case 沿 unit graph 逐段推进
3. 能明确产出 first failing unit
4. 能区分 local pass 和 assembly-ready
5. 能把 decomposition-first 结果自然接回 assembly / end-to-end 验证

---

## 15. 一句话结论

**复杂算子优先做 decomposition-first；若已有 fragment 就 fragment-first，若没有 fragment 就按天然边界先拆 `copy-in / compute / copy-out`，再在复杂 `compute` 内继续递归展开。这样通常比直接黑盒 whole-op 更快、更稳，也更符合 precision-hunter 的“先收缩战场、再围猎根因”的原则。**

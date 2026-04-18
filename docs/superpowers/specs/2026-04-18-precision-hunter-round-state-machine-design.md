# `ascendc-precision-hunter` Round State Machine — 设计规格

**日期**: 2026-04-18
**状态**: Draft（待评审）
**目标**: 把 `ascendc-precision-hunter` 从“线性定位协议”升级成“带 scout gate、重分类、修改-验证-再入下一轮”的 round state machine，并明确两层并行结构：`斥候：猎鹰` 与 `前锋：猎犬`。

---

## 1. TL;DR

当前 `ascendc-precision-hunter` 已经具备：

- `multi-agent mode` / `single-agent mode`
- symptom-specific scout gate
- scout 后允许重分类
- 四类专项 note

但它仍有两个结构性缺口：

1. **缺少 round 闭环**
   现在 skill 仍可能停在“定位出问题 / 给出 patch 建议”，没有强制走到 `attempt_patch -> verify -> round_outcome -> next_round_action`。

2. **并行模型不分阶段**
   现在对“并行子 agent”只有粗粒度定义，没有区分：
   - 前置取证据的并行侦察
   - 基于互斥假设的并行推进

本设计把协议升级成两阶段并行、八步闭环：

1. `classify`
2. `scout burst`
3. `reclassify?`
4. `build hypotheses`
5. `dispatch vanguards`
6. `attempt patch`
7. `verify`
8. `round outcome / next round`

同时引入两类 agent 语义：

- **斥候：猎鹰**  
  负责 symptom-specific scout burst，快速取证、校正症状、给出 first-zero-stage / first-wrong-region / crash signature / stall boundary 一类证据。

- **前锋：猎犬**  
  负责围绕互斥假设推进修改、验证、复核，直到该 hypothesis 被 `fixed / refuted / reclassified / escalated` 收口。

---

## 2. 设计目标

### 2.1 解决的实际问题

本次重构要解决这些实际偏差：

- agent 按初始 symptom 一路往下跑，**中途证据已经推翻 symptom 也不回退**
- agent 定位出一个 plausible root cause 就停，**没有修改+验证闭环**
- `all-zero` / `numeric_mismatch` / `hang_timeout` 等专项 note 只是参考，不是 round 协议的一部分
- 并行只体现在“派几个 subagent”，没有把“先侦察、后围猎”制度化

### 2.2 不解决的事情

- 不改变 `memory` 作为唯一 runtime dependency 的原则
- 不引入新的外部 orchestration 服务
- 不把 skill 改成纯 Python orchestrator 接管整个调试过程

---

## 3. 总体模型

### 3.1 模式层

- **默认模式**：`multi-agent mode`
- **降级模式**：`single-agent mode`

这部分名称不再调整。  
新设计只强化：无论是哪种 mode，都必须按 round lifecycle 运行；差别只在于是否真的 dispatch 并行 agent。

### 3.2 两层并行

#### Phase A: Scout Burst

先发一批 **斥候：猎鹰**，目标不是修 bug，而是取证据。

建议并发预算：

- 默认：`3-5` 个猎鹰
- 少于 `3` 个需要说明原因
- 多于 `5` 个需要说明为什么不是重复取证

猎鹰的典型任务：

- 校验当前 symptom 是否分对
- 抓第一手边界证据
  - `first-zero-stage`
  - `first-wrong-region`
  - `last progress point`
  - `crash signature`
  - `required output missing point`
- 做参考实现 / good scaffold / 历史 memory 对照
- 判断是否需要重分类

**硬规则**：Scout Burst 未收口，不允许进入假设 dispatch。

#### Phase B: Hypothesis Push

Scout Burst 收口后，master 才建立一组尽可能充分、彼此互斥的 hypotheses，并派 **前锋：猎犬** 继续推进。

假设集目标：

- 推荐目标：`3-5` 个互斥 hypotheses
- 少于 `3` 个时，master 需要说明为什么 scout evidence 已经把空间压缩到了更小集合
- 多于 `5` 个时，master 需要说明为什么这些假设仍然足够清晰、彼此不重叠

这里的核心要求不是“固定凑数”，而是：在 scout 已经收口的前提下，尽量把仍然 plausible 的互斥方向都摆到台面上，避免过早收缩搜索空间。

每个 hypothesis 的猎犬预算：

- 默认：`2` 个猎犬
- 允许范围：`1-4`
- `1` 不是常态，需要 master 说明为什么单猎犬足够
- `3-4` 需要 master 说明拆分方式，避免重复劳动和写集冲突

Hypothesis Push 采用**两波追猎**，而不是所有假设一开始就满编：

- **首波追猎**：每个 hypothesis 先派少量前锋，做最小 patch / 最小 instrumentation / 最小 verify，目标是快速证伪、收缩搜索空间
- **二波追猎**：只给首波幸存的 hypothesis 继续补前锋，做更深的 patch、clean recheck、counterexample 和回归验证

这样做的目的是同时兼顾覆盖率和并发效率：

- 先尽量多提几个互斥假设
- 再用首波追猎快速筛掉弱假设
- 把更多资源集中到仍然活着的方向上

猎犬不是预设固定角色，但常见拆法包括：

- 一个负责 patch / instrumentation
- 一个负责独立 verify / skeptic review
- 额外的一个或两个负责 reference compare / clean recheck / counterexample

---

## 4. Round State Machine

### 4.1 八步主循环

每一轮必须严格经过这 8 步：

1. **Classify**
   - 设定当前 `symptom_kind`
   - 允许值：`numeric_mismatch` / `aic_error` / `hang_timeout` / `no_output` / `mixed`

2. **Scout Burst**
   - 派出 `3-5` 个 `斥候：猎鹰`
   - 收集 symptom-specific scout evidence

3. **Reclassify?**
   - 如果 scout 证据与当前 `symptom_kind` 冲突：
     - 记录冲突原因
     - 重分类
     - 回到步骤 1

4. **Build Hypotheses**
   - 基于已经稳定下来的 symptom 和 scout evidence，尽量构造 `3-5` 个互斥 hypotheses
   - 如果少于 `3` 个，必须说明为什么搜索空间已经被 scout 充分压缩

5. **Dispatch Vanguards**
   - 先进入**首波追猎**：为每个 hypothesis 派少量 `前锋：猎犬`
   - 默认基线是 `2`
   - 允许 `1-4`
   - 首波结束后，只对幸存 hypothesis 开启**二波追猎**

6. **Attempt Patch**
   - 每个 hypothesis 不允许停在“只解释问题”
   - 至少要做一次真实 attempt：
     - patch
     - instrumentation
     - contract adjustment
     - launch/path fix

7. **Verify**
   - 每次 attempt 后必须验证
   - 没有 verify，不算完成一个 attempt

8. **Round Outcome / Next Round**
   - 本轮只能收口到以下之一：
     - `fixed`
     - `reclassify`
     - `refuted`
     - `escalate`
     - `inconclusive`
   - 如果不是 `fixed`，必须明确：
     - 下一轮是否开启
     - 下一轮的 symptom 是否变化
     - 下一轮的主要证据是什么

### 4.2 关键闭环规则

#### Rule A: No Root-Cause-Only Closeout

以下情况都不允许作为 round 完成：

- “已经找到根因，但还没改”
- “已经给出 patch 建议，但没验证”
- “子 agent 说它修了，但 master 没验证”

#### Rule B: Verify Failure Must Re-enter the Loop

如果 attempt 后 verify 失败：

- 不能停在“根因应该是这个”
- 必须用失败后的新证据进入：
  - `reclassify`
  - `refuted`
  - `next round`

#### Rule C: Symptom Drift Must Be Structural

如果执行过程中 symptom 发生漂移，例如：

- `all-zero` -> `partial-zero`
- `hang_timeout` -> `numeric_mismatch`
- `aic_error` -> `no_output`

这不是“备注一下”，而是必须触发显式 `reclassify`

---

## 5. 场景协议升级

四个 scenario note 不再只是“怎么排查”，而要定义：

1. **Pre-Dispatch Scout**
2. **Reclassification Triggers**
3. **Typical Attempt Shapes**
4. **Typical Verify Expectations**

### 5.1 AIC Error

- Scout 关注：
  - crash signature
  - first bad stage
  - branch / address / launch mismatch
- 常见重分类：
  - crash 消失后只剩 wrong values -> `numeric_mismatch`
  - crash 消失但 output 丢失 -> `no_output`

### 5.2 Hang / Timeout

- Scout 关注：
  - last progress point
  - whether kernel entered target branch
  - first stalled stage
- 常见重分类：
  - run 能完成但结果漂移 -> `numeric_mismatch`
  - run 能完成但无输出 -> `no_output`

### 5.3 No Output / All Zero

- Scout 关注：
  - kernel-entry marker
  - first-zero-stage
  - input 是否本来就为零
- 强制重分类：
  - partial-zero / 部分区域正确 -> `numeric_mismatch` or `mixed`

### 5.4 Numeric Mismatch

- Scout 关注：
  - first wrong region
  - last correct anchor
- 强制重分类：
  - 如果根本没有 live region，只剩全零/无输出 -> `no_output`

---

## 6. 状态结构升级

### 6.1 `state.schema.json`

新增 round 级字段：

- `round_index`
- `active_symptom_kind`
- `initial_symptom_kind`
- `scout_burst`
- `reclassification_history`
- `hypothesis_set`
- `round_goal`
- `round_outcome`
- `next_round_action`

其中 `scout_burst` 至少应包含：

- `agents_planned`
- `agents_completed`
- `evidence_refs`
- `dominant_observation`
- `reclassify_recommended`

`reclassification_history` 应记录：

- `from`
- `to`
- `reason`
- `evidence_ref`

### 6.2 `subagent_report.schema.json`

扩展字段：

- `agent_role`
  - `scout_falcon`
  - `vanguard_hound`
- `round_index`
- `hypothesis_id`（猎犬必填，猎鹰可为空）
- `attempt_verify_result`
- `round_recommendation`
  - `continue_current_symptom`
  - `reclassify`
  - `refute_hypothesis`
  - `escalate`

### 6.3 `session_report` / merged report

合并报告必须显式包含：

- `scout_summary`
- `symptom_reclassification`
- `attempted_patches`
- `verify_results`
- `round_outcome`
- `next_round_gate`

---

## 7. Prompt / Template 升级

### 7.1 `subagent_prompt.md.j2`

根据 `agent_role` 渲染不同提示：

#### 斥候：猎鹰

必须强调：

- 目标是取证，不是直接修
- 要回答 symptom 是否分对
- 要给出 first-boundary evidence
- 如果证据推翻 symptom，要建议 `reclassify`

#### 前锋：猎犬

必须强调：

- 目标不是只分析，而是推进一个 hypothesis 到 `attempt + verify`
- 至少完成一次真实 attempt
- 若 verify 失败，必须给出：
  - 新证据
  - 是否建议 reclassify / refute / next round

### 7.2 `session_report.md.j2`

升级为 round-oriented closeout：

- current round summary
- scout burst summary
- reclassification history
- hound attempt matrix
- verify matrix
- next round recommendation

---

## 8. 脚本层升级

### 8.1 `state_cli.py`

支持：

- round open / close
- reclassification append
- scout burst summary write
- round outcome write

### 8.2 `render_subagent_prompt.py`

支持：

- 根据 `agent_role` 渲染猎鹰 / 猎犬 prompt
- scout prompt 不接受 patch-first 任务
- hound prompt 强制包含 attempt + verify 约束

### 8.3 `report_merge.py`

支持两级汇总：

1. Scout Burst 汇总
2. Hypothesis / Hound 汇总

合并逻辑不再只是“哪个 hypothesis 胜出”，还要给出：

- 当前 symptom 是否被保留
- 本轮是否应该重分类
- 是否值得下一轮

### 8.4 `recheck_runner.py`

语义保持不变，但 closeout 位置后移：

- 它只负责验证
- 不负责决定“找到根因就算结束”

---

## 9. 测试策略

### 9.1 必须新增的单测

1. 没有 scout burst，不允许宣称 `multi-agent mode`
2. scout 证据推翻 symptom 时，必须出现 reclassification record
3. `all-zero` note 必须明确 partial-zero 进入 `numeric_mismatch` / `mixed`
4. `numeric-mismatch` note 必须把 partial-zero / partially correct region 纳入本场景
5. subagent prompt 必须区分：
   - `斥候：猎鹰`
   - `前锋：猎犬`
6. 只定位不 patch / 不 verify 的 round 不能收口为成功
7. verify fail 后必须有：
   - reclassify / refute / next round action 之一

### 9.2 验证命令

第一阶段仍以：

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

为主 gate。

---

## 10. 实施建议

建议分三批做，不要一口气硬改：

### Batch 1: Protocol First

- 改 `SKILL.md`
- 改 `workflow.md`
- 改 `runtime-modes.md`
- 改 4 个 scenario notes
- 改 `hypothesis-catalog.md`
- 补单测

### Batch 2: Prompt + Schema

- 改 `state.schema.json`
- 改 `subagent_report.schema.json`
- 改 prompt / report templates
- 补模板相关测试

### Batch 3: Script Wiring

- 改 `state_cli.py`
- 改 `render_subagent_prompt.py`
- 改 `report_merge.py`
- 视需要微调 `recheck_runner.py`

---

## 11. 设计决策摘要

本 spec 的关键拍板如下：

- 默认仍是 `multi-agent mode`
- `single-agent mode` 只是降级，不是平级选项
- 并行分两层：
  - `Scout Burst` = **斥候：猎鹰**
  - `Hypothesis Push` = **前锋：猎犬**
- `Scout Burst` 默认建议并发 `3-5`
- hypothesis 集合推荐目标是 `3-5` 个互斥方向
- `Hypothesis Push` 采用两波追猎，不是一开始就给所有假设满编
- 每个 hypothesis 的 `前锋：猎犬` 默认 `2` 个，允许 `1-4`
- round 完成的最低标准不再是“定位到问题”，而是：
  - 至少一次真实 attempt
  - 至少一次 verify
  - 一个明确的 `round_outcome`
- symptom 漂移必须触发显式 `reclassify`

---

## 12. 成功标准

这个设计实现完成后，`precision-hunter` 应该能避免以下典型跑偏：

- 还没 scout 就直接派一堆子 agent 猜
- symptom 已经变了还继续沿旧 note 跑
- 找到 root cause 就停，不做 patch+verify
- verify 失败后不进入下一轮，只给“建议”

如果这些路径还能发生，说明 round state machine 还没真正落地。

# `ascendc-precision-hunter` Protocol Hardening — 设计规格

**日期**: 2026-04-20  
**状态**: Draft（待评审）  
**目标**: 收紧 `ascendc-precision-hunter` 的执行协议，避免 agent 在声称“已加载 skill”的情况下仍绕开 skill 自身定义的 subagent contract，或在运行时 skill source 与项目中的 canonical skill source 存在漂移时静默继续执行。

---

## 1. TL;DR

最近暴露出来的问题，不在 symptom 分类，而在协议执行层：

1. agent 说自己在按 `ascendc-precision-hunter` 执行
2. 但实际派发的 subagent 并不遵守 hunter 自己的 contract
3. 运行时真正读取的是哪一份 skill，也没有被清楚说明

因此需要两类 hardening：

1. **Subagent Contract Hardening**
   - 一旦进入 hunter 的正式 round loop，本轮官方 subagent 必须遵守 hunter 自己定义的角色、prompt、workspace、report contract

2. **Skill Source Hardening**
   - 执行前必须说明当前实际使用的是哪一份 runtime skill
   - 如果项目中存在 canonical skill source，则必须显式判断是否 drift

一句话：

**“加载了 skill” 不再足够；必须证明当前 round 用的是哪份 skill，以及 subagent 是否真的在这个 skill 的 contract 内运行。**

---

## 2. 触发这份设计的真实问题

真实偏差可以抽象成两类：

### 2.1 Dispatch 漂移

agent 可能：

- 先激活 `precision-hunter`
- 但实际派发的是某个外部 specialist、team agent、项目内特化 agent、或 ad-hoc debug agent

这些 agent 即使能力上“像调试 agent”，也未必满足 hunter 的协议要求，例如：

- 不使用 hunter 渲染的 prompt
- 不使用 hunter 的角色语义
- 不写 hunter 的结构化 report
- 没有 `attempt + verify` 闭环

这样会导致：

- 用户以为它在按 skill 执行
- 实际上 round state machine、merge、recheck、closeout 都可能被旁路

### 2.2 Skill Source 漂移

agent 可能会从某个运行时安装目录读取 skill，而不是从项目当前维护的 canonical source 读取。  
如果这两者不一致，就会出现：

- 设计已更新
- 运行时 skill 仍是旧版
- 但会话里仍然说“我按 skill 走了”

所以当前缺的不是更多 debug 手法，而是：

**protocol-level source and dispatch discipline**

---

## 3. 范围

本设计只处理协议层 hardening，不处理 symptom 或 root-cause 逻辑本身。

### 3.1 在范围内

- 限定什么叫“正式 subagent”
- 明确 runtime skill source disclosure
- 明确 canonical source 存在时的 drift 提示
- 把这些约束写进：
  - `SKILL.md`
  - `workflow.md`
  - `subagent-contract.md`
  - 相关测试

### 3.2 不在范围内

- 不新增新的 symptom kind
- 不修改 `memory` protocol
- 不替代 `root-cause overlay framework`
- 不要求特定平台必须有某种安装目录结构

---

## 4. Subagent Contract Hardening

### 4.1 新规则

当 `ascendc-precision-hunter` 被激活并进入正式 round loop 后，凡是被算作本轮官方 subagent 的，都必须满足 hunter 自己的 subagent contract。

换句话说：

- 不是“任何能调试的 agent”都可以自动算作 hunter subagent
- 只有满足 hunter contract 的 agent，才算本轮正式 `斥候：猎鹰` 或 `前锋：猎犬`

### 4.2 官方 subagent 的最低要求

官方 subagent 至少必须满足：

1. **角色语义**
   - 明确是 `斥候：猎鹰` 或 `前锋：猎犬`

2. **prompt contract**
   - 任务输入符合 hunter 的 prompt/render 约定

3. **workspace contract**
   - 有隔离 workspace

4. **report contract**
   - 输出符合 hunter 的结构化 report schema

5. **closure contract**
   - 对于 `前锋：猎犬`，必须走 `attempt + verify`

### 4.3 通用禁止规则

不能再用“外部 specialist 也能调试”作为理由，绕过上述 contract。

更通用的规则应该写成：

**任何未包装进 hunter subagent contract 的外部 specialist，都不能被算作本轮正式 hunter subagent。**

这条规则不依赖任何具体 agent 名字，也不依赖特定平台。

### 4.4 允许的例外：adapter

本设计允许未来存在一种通用 adapter 模式：

- 外部 specialist 仍可被复用
- 但必须先被包装进 hunter contract

即：

1. 明确映射成 hunter role
2. 使用 hunter 的任务载荷
3. 输出 hunter 认可的 report schema
4. 会话中显式说明这是 contract-compatible adapter

第一阶段建议**不实现 adapter 逻辑**，先把默认规则收紧到“不能旁路 contract”。

---

## 5. Skill Source Hardening

### 5.1 新规则

在进入 round loop 前，master 必须说明：

1. 当前实际使用的 **runtime skill source**
2. 如果项目中存在 **canonical skill source**，则说明两者是否一致

这里不预设具体目录结构。

### 5.2 什么叫 canonical skill source

canonical skill source 的含义是：

- 当前项目或当前工作环境里，被视为“应以此为准”的那份 skill 定义

如果项目本身维护 skill 源码，那么项目中的 skill 通常就是 canonical source。  
如果项目本身不维护 skill，只依赖运行时安装版本，则可以没有 canonical source。

### 5.3 为什么必须显式

如果不明确 runtime source 和 canonical source，用户无法判断：

- 当前 round 遵守的是哪一版协议
- 运行时是否已经落后于项目当前定义

所以“loaded skill”必须升级成：

- runtime skill source disclosure
- canonical source comparison（若存在）
- drift status

### 5.4 推荐表述

推荐在进入 hunter 时，先产出一条非常短的 disclosure：

```text
precision-hunter source:
- runtime skill source: <path-or-identifier>
- canonical skill source: <path-or-identifier or none>
- drift status: in-sync / drifted-but-compatible / drifted-risky / not-applicable
```

---

## 6. Drift Detection：什么时候必须提示

### 6.1 最低要求

若 canonical source 存在，master 必须做最少量的 drift 判断。

第一阶段不要求复杂 diff，但至少要回答：

- runtime source 和 canonical source 是否同一份
- 若不是，是否明显存在协议差异

### 6.2 必须提示的场景

只要满足任一条件，就必须显式提示：

1. runtime skill source 不等于 canonical source
2. canonical source 中存在比 runtime source 更新的协议变更
3. 当前执行依赖的关键文件（如 workflow / subagent contract / prompt renderer）存在版本差异

### 6.3 提示语义

提示不意味着必须停止执行。

建议统一为：

- `in-sync`
- `drifted-but-compatible`
- `drifted-risky`
- `not-applicable`

其中：

- `not-applicable`
  - 表示没有 canonical source 可以对照

- `drifted-but-compatible`
  - 可以继续，但要提示风险

- `drifted-risky`
  - 不能再宣称“严格按 canonical skill 执行”

---

## 7. 与现有文档的关系

### 7.1 `SKILL.md`

新增两条硬规则：

1. 进入 hunter round loop 后，官方 subagent 必须满足 hunter 自己的 contract
2. 会话开始时必须声明 runtime source；若存在 canonical source，还要声明 drift status

### 7.2 `workflow.md`

在 `Mode Gate` 前新增两个检查：

1. `Skill Source Check`
2. `Subagent Contract Check`

建议顺序变成：

1. `Skill Source Check`
2. `Mode Gate`
3. classify symptom
4. memory
5. scout
6. hypotheses
7. dispatch

### 7.3 `subagent-contract.md`

新增：

- 什么叫官方 hunter subagent
- 什么叫 contract-compatible adapter
- 明确“能调试”不等于“符合 hunter contract”

---

## 8. 测试建议

第一阶段只做文档和测试时，至少应补这些测试：

1. `SKILL.md` 提到：
   - runtime source disclosure
   - canonical source drift status
   - subagent contract hardening

2. `workflow.md` 提到：
   - `Skill Source Check`
   - `Subagent Contract Check`

3. `subagent-contract.md` 提到：
   - official hunter subagent contract
   - external specialist must be wrapped before counting as official hunter subagent

后续若脚本化 enforcement，再补：

- lint / prompt / state 层面的执行约束

---

## 9. 推荐落地顺序

### Phase 1：文档和测试 gate

- 改 `SKILL.md`
- 改 `workflow.md`
- 改 `subagent-contract.md`
- 改 `test_precision_hunter.py`

### Phase 2：轻量脚本 gate

可选增强：

- 在 prompt/render 或 closeout lint 中加入：
  - source disclosure presence check
  - contract-compatible subagent wording check

### Phase 3：更强 source drift tooling

可选增强：

- 轻量脚本比较 runtime source 和 canonical source 的关键文件

第一阶段先把规则写死，比一开始就上复杂检测脚本更稳。

---

## 10. 成功标准

这份 hardening 生效后，应达到：

1. agent 不能再一边说“按 precision-hunter 走”，一边用不受 hunter contract 约束的 subagent 作为本轮官方执行体
2. 用户能直接看出当前 round 实际使用的是哪份 runtime skill
3. 如果存在 canonical source，漂移不再被静默忽略
4. “Successfully loaded skill” 不再被误解成“已经严格按当前项目里的 skill contract 执行”

---

## 11. 非目标

本设计当前**不**做：

- 不禁止所有外部 specialist 的存在
- 不要求所有环境都必须有 canonical source
- 不要求一次性实现完整 diff 全部 skill 文件

它只解决两个最直接的协议问题：

1. **official subagent 不能绕过 hunter contract**
2. **runtime source 必须可见，canonical drift 必须可提示**

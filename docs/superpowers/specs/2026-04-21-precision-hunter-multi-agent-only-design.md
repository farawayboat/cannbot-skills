# `ascendc-precision-hunter` Multi-Agent Only — 设计规格

**日期**: 2026-04-21  
**状态**: Draft（待评审）  
**目标**: 将 `ascendc-precision-hunter` 收敛为单一合法执行形态：`multi-agent mode`。删除 `single-agent mode`，并把原先的降级路径改成 `preflight blocked` 硬阻断。

---

## 1. TL;DR

当前 `ascendc-precision-hunter` 保留了：

- `multi-agent mode`
- `single-agent mode`

这带来了一个长期问题：

1. 用户期待这是一个严格的多子代理狩猎协议
2. agent 却仍可能在条件不满足时退到 `single-agent mode`
3. 最终让“是否真正按 hunter 执行”变得混乱

本设计的结论是：

- **删除 `single-agent mode`**
- **只保留 `multi-agent mode` 作为唯一合法执行形态**
- 若运行前发现：
  - 无法派发官方子代理
  - 无法提供隔离 workspace
  - 运行时要求的 delegation 授权未满足
  - 其他导致 hunter round loop 无法成立的前提不满足
- 则：
  - **立即 `preflight blocked`**
  - **停止执行**
  - **不初始化 hunter round loop**
  - **不产出任何 hunter 结论**

一句话：

**以后不是“降级继续跑”，而是“条件不够就不允许称为 precision-hunter 执行”。**

---

## 2. 设计动机

### 2.1 当前问题

`single-agent mode` 原本是为了在运行条件不足时保留一条降级诊断路径。  
但实际使用里，它带来的负面效果更大：

1. 用户很容易把 `single-agent mode` 误认为“只是缩水版 hunter”
2. agent 很容易把本应 blocked 的情况记成 `single-agent mode`
3. 文档、schema、lint、closeout 都不得不维护两套路径
4. “已经按 hunter 执行了吗”这个问题变得越来越不清楚

### 2.2 新目标

`ascendc-precision-hunter` 应该是：

- **强协议**
- **高门槛**
- **可审计**

这意味着：

- 要么满足前提，按 `multi-agent mode` 完整执行
- 要么直接承认当前环境不允许 hunter 执行

而不是再保留一个“还能跑一点、还能说一点”的中间态。

---

## 3. 核心设计

### 3.1 唯一合法模式

`ascendc-precision-hunter` 只保留一个正式模式：

- `multi-agent mode`

以下术语全部移除：

- `single-agent mode`
- `provisional single-agent`
- `partial diagnosis under single-agent mode`

### 3.2 新的前置门禁：Preflight Gate

在任何 round loop、memory recall、Scout Burst、hypothesis dispatch 之前，先做 `preflight gate`。

必须同时满足：

1. 可以派发官方 hunter subagent
2. 可以为 hypothesis 准备隔离 workspace
3. 所需 delegation 授权已经满足
4. 官方 subagent contract 可以成立

如果任意一项不满足：

- 直接进入 `preflight blocked`
- 停止执行

### 3.3 `preflight blocked` 的语义

`preflight blocked` 不是 mode，不是 hunter closeout，也不是诊断结论。

它只是一个很薄的失败结果，用于说明：

- 为什么不能进入 hunter
- 缺了什么条件
- 恢复执行需要什么

允许输出：

- blocker reason
- missing capability
- required authorization
- next action to unblock

不允许输出：

- `candidate_fixed`
- `confirmed_fixed`
- `confirmed_unblocked`
- `partial diagnosis`
- 任何形式的 hunter round outcome

---

## 4. 新执行模型

### 4.1 旧模型

```text
preflight
  -> multi-agent mode
  -> single-agent mode
```

### 4.2 新模型

```text
preflight
  -> multi-agent mode
  -> preflight blocked
```

即：

- 通过 gate：进入 hunter
- 不通过 gate：停止，不进入 hunter

不再存在“降级后仍算 hunter”的路径。

---

## 5. 对文档层的影响

以下文档要同步收敛：

### 5.1 `SKILL.md`

需要改成：

- 默认且唯一合法执行形态是 `multi-agent mode`
- 若运行时需要明确授权且尚未满足，则必须在 preflight 阶段停止
- 不再描述 `single-agent mode`

### 5.2 `workflow.md`

需要改成：

- `Mode Gate` 改名或收敛为 `Preflight Gate`
- 去掉所有 “进入 `single-agent mode`” 的分支
- 明确：
  - 未满足条件 -> `preflight blocked`
  - 未进入 workspace preparation / dispatch / attempt+verify，则不算 hunter 执行

### 5.3 `runtime-modes.md`

需要彻底重写为：

- `multi-agent mode`
- `preflight blocked`

并删除：

- `single-agent mode`
- `single-agent` closeout 规范
- 单代理下的 provisional 叙事

### 5.4 `subagent-contract.md`

逻辑更简单：

- 该 contract 现在不再是 “仅在 multi-agent 时 mandatory”
- 而是 “hunter 执行成立的必要条件”

如果 contract 不能成立：

- 不进入 hunter

---

## 6. 对 schema / script 的影响

### 6.1 `state.schema.json`

当前：

- `mode: ["multi-agent", "single-agent"]`

需要改成：

- `mode: ["multi-agent"]`

并新增或强化一个非状态化的 blocked 语义：

- 不建议把 `preflight blocked` 塞成 mode
- 更推荐在工具输出或错误对象中表达

换句话说：

- **blocked 时，不应创建合法 hunter state**
- 或至少不应创建可继续进入 round loop 的 state

### 6.2 `state_cli.py`

需要改成：

- 初始化 state 时，不再接受 `single-agent`
- 若传入旧 state 且 `mode == single-agent`：
  - **直接报错**
  - 不做兼容转换

这是这次用户明确选择的策略：

- **旧的 `single-agent` state 一律视为非法状态文件**

### 6.3 `closeout_lint.py`

当前的部分规则是：

- `single-agent mode cannot close with a confirmed verdict`

需要改成更强：

- 任何非 `multi-agent` 的状态都不允许进入 closeout
- 若检测到旧 `single-agent` state：
  - 直接报错
- 若 preflight 未通过：
  - 禁止 closeout

### 6.4 `report_merge.py`

需要检查：

- 是否仍保留对 degraded/single-agent 叙事的兼容措辞

若有：

- 收敛成：
  - 只处理 `multi-agent` round merge
  - blocked 情况不进入 merge

---

## 7. 对测试的影响

`tests/unit/skills/test_precision_hunter.py` 需要翻转这些断言：

### 7.1 模式相关断言

当前包含：

- 文档中存在 `single-agent mode`
- schema 支持 `single-agent`
- lint 对 `single-agent` 特判

这些都要删或翻转。

### 7.2 新增测试

至少补这些：

1. `SKILL.md` 只承认 `multi-agent mode`
2. `runtime-modes.md` 不再出现 `single-agent mode`
3. `state.schema.json` 的 `mode` enum 只剩 `multi-agent`
4. `state_cli.py` 遇到旧 `single-agent` state 直接失败
5. `closeout_lint.py` 遇到旧 `single-agent` state 直接失败
6. preflight 未通过时，不允许形成合法 hunter closeout

---

## 8. 兼容策略

### 8.1 文档兼容

不保留软兼容。

文档里直接删掉 `single-agent mode`，避免继续误导。

### 8.2 状态文件兼容

用户已明确选择：

- **对旧 `single-agent` state 直接报错**

也就是：

- 不做迁移
- 不做只读兼容
- 不自动升级

这样做的好处是最干净：

- 不会再把历史降级状态继续带进新协议

代价也明确：

- 旧会话若还保留 `single-agent` state，需要人工删除或重建

本设计接受这个代价。

---

## 9. 不做的事

本设计不处理以下内容：

1. 不修改 symptom notes
2. 不改 root-cause overlay framework
3. 不改 decomposition-first 的主体逻辑
4. 不取消上层运行时对官方 subagent 授权的真实要求

最后一点尤其重要：

这个设计**不能**让平台层“从此不需要授权”。  
它能做的是：

- 不再把未授权误记成 `single-agent mode`
- 改成：未授权 -> `preflight blocked`

---

## 10. 推荐实施顺序

1. 改文档
   - `SKILL.md`
   - `workflow.md`
   - `runtime-modes.md`

2. 改 schema 和 CLI
   - `state.schema.json`
   - `state_cli.py`

3. 改 lint / merge
   - `closeout_lint.py`
   - 必要时 `report_merge.py`

4. 改测试
   - `tests/unit/skills/test_precision_hunter.py`

5. 跑全量 precision-hunter gate

---

## 11. 完成定义

这轮改完后，以下事情必须成立：

1. `precision-hunter` 文档里不再存在 `single-agent mode`
2. schema 不再接受 `single-agent`
3. 旧 `single-agent` state 会直接报错
4. 运行条件不满足时，只能 `preflight blocked`
5. 不再存在“单代理下也算 hunter 跑了一部分”的官方叙述空间

一句话：

**从这版开始，`ascendc-precision-hunter` 要么完整多 agent 执行，要么根本不算执行。**

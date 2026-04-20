# `ascendc-precision-hunter` Root-Cause Overlay Framework — 设计规格

**日期**: 2026-04-20  
**状态**: Draft（待评审）  
**目标**: 为 `ascendc-precision-hunter` 增加一套正式的 **root-cause overlay framework**，让 agent 在按 symptom note 路由后，仍能基于 `Scout Burst` 证据稳定激活跨场景根因家族，而不是只在 `numeric_mismatch / all-zero / aic_error` 等 note 中零散地提到高频底层问题。

---

## 1. TL;DR

当前 `ascendc-precision-hunter` 已经能很好地按外在症状路由：

- `numeric_mismatch`
- `no_output / all-zero`
- `aic_error`
- `hang_timeout`
- `mixed`

但大量真实 AscendC kernel 问题，并不是由 symptom 本身决定下一步，而是由某些**高频底层根因家族**决定：

- 地址 / 偏移 / 索引 / tail 边界
- 同步 / 排序 / drain / barrier
- UB 布局 / 分配 / 生命周期 / 复用
- tiling 参数 / valid count / loop trip / tile contract

这些问题有两个共性：

1. **跨 symptom**
   同一类根因可能表现成 `numeric_mismatch`、`partial-zero`、`aic_error`、甚至 `hang_timeout`。

2. **高频**
   它们在 AscendC kernel 调试里反复出现，远高于“纯数学公式写错”这类问题。

因此本设计不新增新的 symptom kind，而是新增一个框架：

**Root-Cause Overlay Framework**

路由方式变成两层：

1. 先按 symptom 进入主 note
2. 再由 `Scout Burst` 判定是否激活一个或多个 root-cause overlay

首批 overlay：

1. `addressing-offset overlay`
2. `sync-ordering overlay`
3. `ub-layout-lifetime overlay`
4. `tiling-contract overlay`

一句话：

**symptom note 决定“现象是什么”，overlay 决定“这一轮必须怀疑哪类底层根因”。**

---

## 2. 为什么需要 overlay framework

当前 skill 里已经零散覆盖了一些底层线索：

- `numeric-mismatch-note` 会提到 offset / tail / layout
- `all-zero-output-note` 会提到 dataflow / loop-count / output path
- `aic-error-note` 会提到 invalid access / tiling / buffer misuse
- `hang-timeout-note` 会提到 queue / drain / loop exit

这些都不是错，但有三个明显不足：

### 2.1 知识分散

同一类根因被拆散在多个 symptom note 中，agent 不容易意识到它们属于同一个家族。

### 2.2 触发不制度化

现在更多是“note 里提过”，不是“Scout Burst 命中后必须激活某个根因 overlay”。

### 2.3 hypothesis 覆盖不稳定

agent 可能已经正确进入了 `numeric_mismatch`，但仍只猜“数学体错了”，没有显式覆盖 `ADDR-*` / `SYNC-*` / `UB-*` / `TILING-*`。

所以更合理的设计是：

- 保留 symptom route 作为第一层
- 引入 overlay framework 作为第二层
- 由 scout 触发
- 由 overlay 改变 hypothesis coverage 和 observation priority

---

## 3. 这不是新的 symptom 系统

本设计明确：

- overlay **不是**新的 symptom kind
- overlay **不会替代**现有 note
- overlay **不改变** session 的 `symptom_kind`

它只改变这几件事：

1. 当前 round 必须覆盖的根因家族
2. hypothesis 构造的最低覆盖要求
3. observation plan 的默认优先级
4. round closeout 里需要保留的 overlay 证据

因此它的角色是：

- `symptom note`: 处理外在表现
- `root-cause overlay`: 处理 Scout 之后浮现出的高频底层怀疑方向

---

## 4. Overlay Framework：统一入口

建议在 `workflow.md` 里引入一个正式阶段：

## `Overlay Trigger Check`

位置：

- 在 `Scout Burst` 之后
- 在正式构建 hypotheses 之前

流程变成：

1. classify symptom
2. run `Scout Burst`
3. `reclassify?`
4. `overlay trigger check`
5. build hypotheses
6. `two-wave pursuit`
7. `attempt + verify`

### 4.1 硬规则

如果 scout evidence 命中了某个 overlay 的触发条件，则：

- master 必须在本轮显式激活该 overlay
- hypothesis set 里必须至少包含该 overlay 对应的一条模板假设
- observation plan 必须覆盖该 overlay 的默认证据方向

如果多个 overlay 同时命中，可以并存，但需要：

- 标出主 overlay
- 标出次 overlay
- 避免重复派完全同质的 hypothesis

---

## 5. 首批四类 overlay

### 5.1 `addressing-offset overlay`

适用问题家族：

- base pointer 绑错
- slot / workspace / tiling 位置错
- bytes vs elements 单位错
- global / local / block / tile offset 派生错
- tail valid count / copy span 错
- destination offset / alias / overlap 污染

#### 典型触发信号

- 前半对、后半错
- 只有 tail 区域错
- block 0 对、后续 block 错
- 整段像平移或错位
- 邻接区域被污染
- 小 shape 过，大 shape / 非对齐 shape 挂

#### 默认模板假设

- `ADDR-1` base / slot mismatch
- `ADDR-2` bytes-vs-elements mismatch
- `ADDR-3` block / tile / loop offset mismatch
- `ADDR-4` tail valid-count mismatch
- `ADDR-5` copy-out destination offset mismatch
- `ADDR-6` alias / overlap corruption

### 5.2 `sync-ordering overlay`

适用问题家族：

- barrier 缺失或顺序错误
- queue / event / drain 配对错误
- producer-consumer 可见性问题
- 先读后写、先写后刷、先 launch 后 sync 之类时序问题

#### 典型触发信号

- 行为不稳定、加日志后症状变化
- 某一段偶发全 0 或偶发错
- hang 只出现在某条分支或某个尾段
- `SetValue` / 输出写回后 host 仍读不到更新
- 加 DCCI / sync 后现象明显变化

#### 默认模板假设

- `SYNC-1` missing barrier / drain
- `SYNC-2` queue ownership mismatch
- `SYNC-3` store visibility / flush ordering mismatch
- `SYNC-4` event / tail contract mismatch
- `SYNC-5` read-before-producer-complete

### 5.3 `ub-layout-lifetime overlay`

适用问题家族：

- UB 分配大小错
- LocalTensor 复用或 reinterpret 布局错
- 生命周期结束后继续读写
- 同一块 UB 被不同逻辑路径覆盖
- queue buffer 大小和实际访问不一致

#### 为什么不用“UB 分配错误”

因为真实问题通常不只是“分配小了”，还包括：

- layout
- alias
- reuse
- lifetime
- reinterpret 边界

所以更准确的名字是：

**`ub-layout-lifetime overlay`**

#### 典型触发信号

- 某一中间 tensor 正常，下一次复用后异常
- 只有特定分支或第二轮循环开始出错
- 某些值像被前一个 tensor 污染
- 局部值在 UB 内就已经错，GM 输入却是对的

#### 默认模板假设

- `UB-1` under-sized local buffer
- `UB-2` overlapping local tensor layout
- `UB-3` stale reuse after lifetime boundary
- `UB-4` reinterpret width / shape mismatch
- `UB-5` queue buffer contract mismatch

### 5.4 `tiling-contract overlay`

适用问题家族：

- tiling data 计算错
- valid count / aligned count 错
- loop trip 派生错
- blockDim / core split / tile size 合同错
- host 推导和 kernel 消费不一致

#### 为什么不用“tilingdata 计算错误”

因为问题通常不只在“某个数算错”，而在：

- host-side contract
- kernel-side interpretation
- loop semantics
- tile boundary / valid range

所以更准确的名字是：

**`tiling-contract overlay`**

#### 典型触发信号

- 只在某个 shape 下错
- 只在 tail 或某个 tile 数量下错
- loop 不进或只进一部分
- 输出长度明显像按错误 bs / group / count 派生

#### 默认模板假设

- `TILING-1` host-side contract mismatch
- `TILING-2` valid-count vs aligned-count mismatch
- `TILING-3` loop-trip mismatch
- `TILING-4` core/tile split mismatch
- `TILING-5` kernel interprets tiling payload incorrectly

---

## 6. Overlay Trigger：怎么让 agent 往这方面怀疑

这是框架最关键的点。

因为 overlay 不是用户直接输入的 symptom，所以不能靠用户一句话路由进去。  
必须靠 `Scout Burst` 的模式识别。

### 6.1 统一触发语义

master 在 scout 结束后，必须回答：

1. 当前证据更像哪一类底层根因家族？
2. 是否已经足够激活一个 overlay？
3. 如果未激活，为什么还不足以激活？

### 6.2 Overlay 激活的最低要求

若命中一个 overlay：

- 该 overlay 名称必须进入 round 叙述
- hypothesis set 中必须至少有 1 条属于该 overlay 的模板假设
- Scout 证据要能解释“为什么是这个 overlay，而不是纯数学/纯偶发问题”

---

## 7. 统一状态语义

第一版可以先不把这些强制写进 schema，但概念上应固定：

- `active_overlays`
- `primary_overlay`
- `overlay_trigger_reason`
- `required_overlay_hypotheses`

后续如果 prompt / schema 要增强，就围绕这组概念展开。

---

## 8. 与现有文档的关系

### 8.1 `workflow.md`

新增：

- `Overlay Trigger Check`
- overlay 激活后的 hypothesis coverage 规则

### 8.2 `hypothesis-catalog.md`

新增：

- `Cross-Cutting Root-Cause Overlays`
- 4 类 overlay 及其模板假设索引

### 8.3 `numeric-mismatch-note.md`

新增 trigger 说明：

- 当 mismatch 呈边界型、错位型、tail-only、neighbor corruption、scale-dependent 时，检查 `addressing-offset` 或 `tiling-contract`

### 8.4 `all-zero-output-note.md`

新增 trigger 说明：

- 当部分区域正常、部分区域全 0，或信号只在边界后丢失时，先重分类到 `numeric_mismatch/mixed`，再检查 `addressing-offset` 或 `sync-ordering`

### 8.5 `aic-error-note.md`

新增 trigger 说明：

- 当 crash 明显贴着 tail / boundary / 特定 block / 特定 tile 时，优先检查 `addressing-offset` 或 `tiling-contract`

### 8.6 `hang-timeout-note.md`

新增 trigger 说明：

- 当 stall 与 queue/drain/可见性高度相关时，优先检查 `sync-ordering`

---

## 9. 实施策略：设计这轮一起定，落地分批做

这是本设计的另一个关键决策。

### 9.1 为什么不一次性全落

如果本轮把 4 类 overlay 一次性全实现，会同时打到：

- `workflow`
- `hypothesis-catalog`
- 多个 scenario note
- tests
- 可能还有 prompt / schema

改动会比较大，回归压力也高。

### 9.2 推荐节奏

**这轮设计：统一框架一次定清**

也就是：

- 先把 4 类 overlay 都写进同一份框架 spec
- 保证命名、层次、触发语义一致

**这轮实现：先落第一类**

- 第一优先级：`addressing-offset overlay`

**下一轮实现：按频率继续补**

- 第二优先级：`sync-ordering overlay`
- 第三优先级：`ub-layout-lifetime overlay`
- 第四优先级：`tiling-contract overlay`

这样能避免每加一类 overlay 都去重做一遍框架设计。

---

## 10. 成功标准

这个框架落地后，应满足：

1. agent 不再只按 symptom 机械猜测
2. Scout Burst 之后能稳定激活高频底层根因家族
3. hypothesis set 更稳定地覆盖真正高频路径
4. skill 不再把大量工程经验分散埋在不同 note 里
5. 第一版先把 `addressing-offset overlay` 做成样板，后续 overlay 可按同一模板扩展

---

## 11. 非目标

本设计当前**不**做：

- 不新增新的 symptom kind
- 不把 4 类 overlay 一次性全做成 schema 强制字段
- 不引入新的调试 API
- 不替代 `decomposition-first precision hunt`

它只解决一个问题：

**怎么在现有 symptom route 之后，为高频底层根因家族建立稳定、可扩展的第二层路由。**

---

## 12. 推荐第一阶段落地内容

第一阶段建议只做：

1. 新增 `addressing-offset-note.md`
2. 修改：
   - `workflow.md`
   - `hypothesis-catalog.md`
   - `numeric-mismatch-note.md`
   - `all-zero-output-note.md`
   - `aic-error-note.md`
3. 在测试里锁住：
   - overlay framework 被提到
   - `addressing-offset overlay` 被接入
   - symptom note 里有 overlay trigger

后续再继续补：

- `sync-ordering`
- `ub-layout-lifetime`
- `tiling-contract`

这样第一阶段改动小，但框架方向已经定死。

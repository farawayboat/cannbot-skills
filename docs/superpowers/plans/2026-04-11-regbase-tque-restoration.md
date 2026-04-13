# Regbase TQue 口径统一修正方案

**日期**: 2026-04-11
**范围**: ascend950 **纯 regbase**（非 DAG）的 UB 分配规约
**影响**: 文档 / 模板 / agent prompt / memory / knowledge index
**不涉及**: 910b membase、950 DAG、历史算子源码

---

## 1. 问题

`design-guidelines.md:72-93` 把 regbase 的 UB 分配硬性写成 "TPipe + TBuf<VECCALC>"，同步策略硬性写成 "跨阶段 PipeBarrier<PIPE_ALL>"。该规约与以下权威源**互相矛盾**：

| 源文件 | 正确描述 |
|---|---|
| `docs/knowledge/notes/api_reference/950/api_whitelist_regbase.md:338-342` | 明确声明 regbase 下 TPipe/TQue/TBuf 都合法 |
| `docs/knowledge/notes/knowledge_cards/operator_classification_common.md:84/146/208` | 三种复杂度的 regbase 算子都用 `TPipe + TQue<VECIN/VECOUT>(depth=2) + TBuf<VECCALC>` |
| `docs/knowledge/notes/knowledge_cards/performance_patterns_950.md:190` | 给出完整 regbase 双缓冲 TQue 示例 |
| `agents/ascendc-fusion-ops/implementer/950-regbase.md:5` | 实现指南说 "TPipe/TQue/TBuf 都可以用于 UB 内存分配" |
| `agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md:192/225` | 反方向硬规则："GM↔UB 数据 buffer 禁用 TBuf、必须 TQue" |
| 真实产线代码（如 `add_rms_norm_dynamic_quant_regbase_perf.h`） | 使用 `TQue<QuePosition::VECIN, 1>` |

**效果**：designer 按 guidelines 产出 TBuf-only 的设计 → cross-reviewer 按 L192/225 规则判 `error` → 反复拉扯。`PipeBarrier<PIPE_ALL>` 兜底同步也是同一个误导的副作用。

---

## 2. 正确的规则（结论）

> **在 ascend950 regbase 下**：
> - **GM↔UB 数据搬运**的 buffer：**推荐默认**使用 `TPipe + TQue<VECIN/VECOUT, 2>`（双缓冲 + 自动 MTE↔VEC event）
> - **VEC 内部的纯计算中间量**（reduce 累加、scratch、cast 临时量等）：用 `TBuf<VECCALC>`
> - **同步**：优先 `EnQue`/`DeQue` 的隐式同步；`PipeBarrier<PIPE_V>` 等细粒度 barrier 作为例外；**避免** `PipeBarrier<PIPE_ALL>` 作为默认
> - **禁止**：`LocalMemAllocator`（已废弃遗留写法）

关键词**"推荐默认"不是"强制"**。技术上 TBuf+DataCopy 在 regbase 下仍然合法，但如果作者选择这条路，需要在 design.md 里写清楚为什么（例如 "单次 load 的常量表，不需要 double buffer"）。这样 cross-reviewer 可以按 review 规则允许例外。

DAG 路径（`950_dag.asc.tpl`）**不在本次修改范围**：DAG 模式由 OpDag 编排 buffer，生命周期语义和 regbase 不同，本计划的任何规则都不改 DAG 文件。

---

## 3. 影响范围与修改计划

总计 8 个文件 + 1 个索引重建 + 1 个验证闭环。分 6 组执行：

### 组 A：权威规范（1 个 guideline 文件 + 1 个 template 文件）

#### A1. `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`
- **L72-74**：把 `regbase：TPipe + TBuf<VECCALC> 分配方案（禁止 LocalMemAllocator）` 改为分层描述：
  - 推荐默认：`TPipe + TQue<VECIN/VECOUT, depth≥2>`（双缓冲 GM↔UB 数据）
  - 补充（纯 VEC 中间量）：`TBuf<VECCALC>`，仅当数据不跨 DataCopy
  - 保留：禁止 `LocalMemAllocator`
  - 新增例外条款：单 tile Full-Load / UB 预算极限 / 常量表一次性加载 等场景可使用 TBuf + DataCopy，但必须在 design.md §7 Buffer 分配说明中给出理由
- **L92-93（同步设计段）**：把 `regbase：__VEC_SCOPE__ 块自带 MTE/VEC 隔离；跨阶段使用 PipeBarrier<PIPE_ALL>` 改为：
  - 默认通过 TQue 的 EnQue/DeQue 做跨 pipe 同步
  - `__VEC_SCOPE__` 块内由 framework 自动编排 MTE/VEC 交错
  - `PipeBarrier<PIPE_V>` 或更细粒度的 `SetFlag/WaitFlag` 作为例外
  - **不建议**把 `PipeBarrier<PIPE_ALL>` 当默认兜底，因为会引入整 pipeline stall

#### A2. `references/guidelines/design-template.md:132-195`
当前示例只展示 TBuf。**要同步修改 5 点**：

| 子项 | 原内容 | 新内容 |
|------|--------|--------|
| L132 注释 | `示例（regbase — 使用 TPipe + TBuf）` | `示例（regbase — 推荐：TPipe + TQue + TBuf 混合）` |
| L135-140 成员声明 | `TBuf<TPosition::VECCALC> inBuf; outBuf; tmpBuf;` | `TQue<QuePosition::VECIN,2> inQue_; TQue<QuePosition::VECOUT,2> outQue_; TBuf<TPosition::VECCALC> workBuf_;` |
| L141-143 InitBuffer | `pipe.InitBuffer(inBuf, tileBytes);` ×3 | `pipe.InitBuffer(inQue_, 2, tileBytes); pipe.InitBuffer(outQue_, 2, tileBytes); pipe.InitBuffer(workBuf_, tileBytes);` |
| L144 注释 | `regbase 禁止 LocalMemAllocator` | **保留**，不改 |
| L159-167 Compute 示例 | 增加 `auto x = inQue_.DeQue<T>(); ... outQue_.EnQue(y);` 结构；VEC_SCOPE 内部不变 |
| L183-189 同步段注释 | 删除 "跨 PipeBarrier<PIPE_ALL>" 的教导，改为 "TQue 自动 MTE↔VEC 同步；跨 VEC_SCOPE 复用 TBuf 时用 PipeBarrier<PIPE_V>" |

**注意：膀胱合页**：design-template 被 designer agent 按全文注入到 LLM 上下文里当示例，**任何一个子段没改都可能误导**。要全段一起改。

### 组 B：骨架模板（2 个 .asc.tpl，最易出 bug）

#### B1. `teams/.../references/templates/direct_invoke/kernel_skeleton/950_regbase.asc.tpl`

需要**同步修改的点**（不是只改成员名）：
1. **Line 5 文件头注释 `Style:`**：加 TQue
2. **Line 28/31 Section 头注释**：`Section 3: Kernel Class`，注明 buffer 策略
3. **Line 40-44 `Init()` 内的 `pipe.InitBuffer` 调用**：从 `pipe.InitBuffer(inBuf_, tileLen * sizeof(T))` 改为 `pipe.InitBuffer(inQue_, 2, tileLen * sizeof(T))` 等
4. **Line 50-70 `CopyIn/Compute/CopyOut` 函数体 TODO 注释**：原来的 "use inBuf_" 改为 "use inQue_.AllocTensor / DeQue / FreeTensor" 模式
5. **Line 90-95 `class` 成员声明**：`TBuf<VECCALC> inBuf_, outBuf_, tmpBuf_` → `TQue<VECIN,2> inQue_; TQue<VECOUT,2> outQue_; TBuf<VECCALC> tmpBuf_;`
6. **Line 100-110 `Process()` 骨架注释**：展示 `AllocTensor → DataCopy → EnQue → DeQue → ... → EnQue → DataCopy → FreeTensor` 的完整循环（而不是老的 `TBuf::Get` 直接用）

> **关键**：这 6 处必须一次性改完，否则骨架里会出现 "成员是 TQue 但 Init 还在 TBuf InitBuffer 签名" 这种前后不一致，cannsim 直接挂。

#### B2. `teams/.../references/templates/direct_invoke/fragment/950_regbase.asc.tpl`
同 B1，内部结构一致，6 处位置需要同步改（fragment 比 kernel_skeleton 精简一点，但有相同的 class 结构段）。

#### B3. `teams/.../references/templates/direct_invoke/fragment/950_dag.asc.tpl`
**不在范围内**。DAG 模式用 OpDag 编排，buffer 由 Vec:: API 内部管理，不走 TQue/TBuf 手动分配那套。本计划不动。

### 组 C：Agent prompts（4 处）

#### C1. `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md:334`
原：`| regbase | ascend950 的 buffer 策略（TPipe + TBuf）、VF 设计模式 |`
改：`| regbase | ascend950 的 buffer 策略（TPipe + TQue<VECIN/VECOUT,2> 为默认，TBuf<VECCALC> 作为 VEC 中间量）、VF 设计模式、PipeBarrier 使用纪律 |`

#### C2. `agents/ascendc-fusion-ops/implementer/950-regbase.md:16`
当前 "同步机制" 栏写的是："`__VEC_SCOPE__` 自动流水（TPipe/TQue/TBuf 可用于 UB 内存管理）"
改为："`TQue` EnQue/DeQue 提供 MTE↔VEC 同步（推荐）；`__VEC_SCOPE__` 内部由 framework 自动流水；禁止默认使用 PipeBarrier<PIPE_ALL>"

另外在 L456 附近（L5 **核心原则** 段）新增一段决策树：

```markdown
#### UB 分配决策树

1. 需要 GM↔UB 搬运？
   - 是 → **默认使用 TQue<VECIN/VECOUT, 2>** (双缓冲 + 自动 MTE↔VEC 同步)
   - 单次搬运，无双缓冲收益？ → 允许 TBuf + DataCopy，但 design.md 要说明理由
2. 需要 VEC 内纯中间量（reduce scratch、类型提升 temp）？
   - 是 → **使用 TBuf<VECCALC>**，通过 `.Get<T>()` 取 LocalTensor
3. 禁用：`LocalMemAllocator`（遗留 API）
```

#### C3. `agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md:L192/L224-L225`
cross-reviewer 现有规则方向是对的，但强度需要和新口径对齐，否则仍会把“写明理由的 TBuf 例外”误判为 error。

调整方式：
- 保留默认立场：`GM↔UB` 数据搬运 **默认应使用** `TQue<VECIN/VECOUT>`
- 保留对坏味道的拦截：`TBuf.Get + DataCopy` 作为常规流水方案应继续报 issue
- 新增例外条款：若 design.md 已明确说明 "单次搬运 / 常量表一次性加载 / 双缓冲无收益 / UB 极限约束" 等理由，则 reviewer 降级为 note 或直接放行，不再一刀切判 error
- 在规则旁引用修正后的 `design-guidelines.md` 作为来源，避免后续再次漂移

#### C4. `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md:L334`
更新模型对应表：
```diff
| regbase | ascend950 的 buffer 策略（TPipe + TBuf）、VF 设计模式
+| regbase | ascend950 的 buffer 策略（TPipe + TQue<VECIN/VECOUT, 2> + TBuf<VECCALC>）、VF 设计模式
```

---

### 组 D：记忆

#### D1. memory/`feedback_regbase_pattern.md`（重写）
当前内容：TBuf-only + 禁 LocalMemAllocator
新内容：见上面 "2. 正确口径"，附 why（cross-reviewer vs guideline 打架）

#### D2. memory/`MEMORY.md` 第 4 行
更新 description 一句话

### 组 E：知识卡片与索引一致性

#### E1. `docs/knowledge/notes/**/*.md`（仅命中项）
用 `rg` 扫描旧口径，不再绑定可能漂移的具体文件名：

```bash
rg -n "regbase.*只.*TBuf|regbase.*必须.*TBuf|禁.*TQue|PipeBarrier<PIPE_ALL>" docs/knowledge/notes
```

对命中的 note 逐条处理：
- 如果是在描述错误旧口径，改成“推荐默认 TQue，允许说明后偏离”
- 如果是在描述 `TBuf<VECCALC>` 作为中间量，保留
- 如果是在批评 `PipeBarrier<PIPE_ALL>` 默认化，保留

#### E2. `docs/knowledge/knowledge_index.json`
在 note 更新后执行一次索引重建，确保语义检索召回的是新口径，而不是旧摘要。

执行时补两条约束，避免无关漂移：
- 本次属于**局部 note 文案修正**，默认不要带 `--generate-summaries`，否则会把大量历史 `"相关"` summary 批量改写成标题首行，产生无关 diff
- `build_index.py` 只重建 note 主索引；若仓库当前依赖 `knowledge_index.json` 中的 heuristic `relations`，则需要**紧接着**再跑一次 `build_relations.py`，否则会把 `relations` 清空

---

## 4. 验证流程（必须跑完才算结束）

### 4.1 静态扫：grep 对照
```
grep -rn "默认.*TBuf\|必须.*TBuf\|PipeBarrier<PIPE_ALL>.*默认" teams/ascendc-fusion-ops-team/references/
grep -rn "regbase.*只.*TBuf\|regbase.*必须.*TBuf\|禁.*TQue" docs/knowledge/notes/
grep -rn "TPipe + TBuf" teams/ascendc-fusion-ops-team/references/templates/
```
**预期**：
- 不再出现“regbase 默认/必须 TBuf”或“默认 PipeBarrier<PIPE_ALL>”的表述
- 允许出现 `TBuf<VECCALC>`，但只用于“VEC 中间量 / 合法例外场景”
- 如果 grep 有命中，需要人工确认语义是否仍然合法，而不是简单追求零结果

### 4.2 动态扫：designer 端到端跑
选一个简单的 regbase 算子（例如 `elu`）作为 probe，从零跑一次：
1. `spec.json` → designer 生成 design.md
2. 检查 design.md §"UB 队列与 buffer 分配"：**应当**列 `TQue<VECIN/VECOUT, 2>` + `TBuf<VECCALC>`
3. cross-reviewer 跑 design_review：
   - 默认 TQue 设计：**不应**触发 "GM↔UB TBuf 搬运" 的 error
   - 如 probe 故意构造一个“单次搬运常量表”的例外设计，并在 design.md 写清理由：reviewer 应降级为 note 或放行，而不是一刀切报 error
4. implementer 生成 Phase 1 骨架：**应当**用 `pipe.InitBuffer(inQue_, 2, ...)`，而不是 `pipe.InitBuffer(inBuf_, ...)`

### 4.3 知识索引新鲜度
```bash
python scripts/fusion_ops/knowledge/build_index.py  # 从 knowledge notes 重建索引
python scripts/fusion_ops/knowledge/search_knowledge.py \
  --query "regbase GM UB 搬运用什么 buffer" \
  --index-path docs/knowledge/knowledge_index.json \
  --notes-base docs/knowledge \
  --budget 1200
```
期待：返回结果前部应命中 `performance_patterns_950.md` 的 3.2 节（TQue 双缓冲）或等价的新口径卡片，而不是旧的 TBuf-only 描述。

### 4.4 Agent prompt 校验（可选）
如果修改了 agents/*.md 且有对应的 AGENT.md 版本（用于 opencode 的 headless runner），运行：
```bash
python scripts/fusion_ops/gen_agent_md.py
```
**注意**：这是 `gen_agent_md.py`（不是 `build_agent_md.py`）。

---

## 5. 提交粒度

**建议一次 PR 内按文件分 4 个 commit**（方便后续回滚定位）：

1. `fix(guidelines): update regbase UB allocation from TBuf-only to TQue-preferred`
   - `references/guidelines/design-guidelines.md` L72-93
   - `references/guidelines/design-template.md` L131-192

2. `fix(templates): 950_regbase skeleton uses TQue for GM↔UB buffers`
   - `references/templates/direct_invoke/kernel_skeleton/950_regbase.asc.tpl`
   - `references/templates/direct_invoke/fragment/950_regbase.asc.tpl`

3. `fix(agents): align designer implementer and reviewer on regbase TQue-preferred rule`
   - `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md` L334
   - `agents/ascendc-fusion-ops/implementer/950-regbase.md` L15-30 + L450 附近
   - `agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md` L192/L224-L225 附近

4. `docs(memory): update regbase allocation memo and rebuild knowledge index`
   - `memory/feedback_regbase_pattern.md`
   - `memory/MEMORY.md`
   - `docs/knowledge/knowledge_index.json`

每个 commit 独立可回滚。**不建议**挤进一个 commit，否则出问题很难定位到底是哪一层的改动破坏了 pipeline。

---

## 6. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 历史 kernel 代码用的是 TBuf + PipeBarrier<PIPE_ALL>，新规则出来后会不会反报 warning | 规则措辞是 "推荐 / 应当 / 允许说明后偏离"，不是 "必须 / 禁止"。同时 cross-reviewer 文本同步改成“默认拦截 + 合理例外可放行”，存量代码不会因此新增 error。 |
| 改 guideline 后 cross-reviewer 会不会继续一刀切 | 组 C 明确要求同步修改 cross-reviewer，把“必须 TQue”调整成“默认 TQue，允许写明理由的例外”，这样 designer / reviewer / implementer 三方口径一致 |
| 改 template 时漏改 CopyIn/CopyOut 示例循环，骨架半成品 | 组 B 要求 "整对 6 处同步改"，checklist 必须全勾，不能只改成员声明 |
| DAG 路径有没有波及 | 本计划**明确排除** DAG（见 §1 第 2 句），`950_dag.asc.tpl` 不改 |
| memory 改了但旧会话缓存还在 | 重写 memory 后需要下次新 session 才生效；如果当前 session 仍在跑，手动 sanity check 即可 |
| 索引重建失败 | `build_index.py` 失败不影响 guideline 修改生效，只是语义检索可能仍返回旧片段，影响范围有限 |

---

## 7. 非目标（本次明确不做）

- ❌ 不改 950 DAG 模板 `950_dag.asc.tpl`
- ❌ 不改 ascend910b membase 相关任何文件
- ❌ 不追溯修复历史已生成的 operator 代码（存量算子代码保持不动）
- ❌ 不引入新的 tiling/scheduler 概念
- ❌ 不 touch `gen_agent_md.py`（agent md 的合并流程不变）

---

## 8. 实施顺序建议

1. **先** 组 A（guideline 文档）—— 这是其他修改的依据源
2. **再** 组 B（template skeleton）—— 和 A 同步，避免产出矛盾
3. **然后** 组 C（agent prompts）—— 让 designer / reviewer / implementer 按新规则说话
4. **接着** 组 D（memory）—— 更新 "规则记忆"
5. **随后** 组 E（知识卡片与索引）—— 清理旧 note 表述并 rebuild `knowledge_index.json`
6. **最后** 组 F（端到端验证）—— 跑 designer → cross-reviewer → implementer 闭环

每步都可以独立验证；中间任何一步失败都可以回滚到前一步。

---

## 附录：CLAUDE.md 规则约束

项目规则要求：
- 修改 guidelines 不需要重跑 `gen_agent_md.py`（该脚本是 CLAUDE.md → AGENT.md 同步）
- 修改后必须 memory 同步（本计划包含）
- 修改 skills 层级的文档时避免破坏 CONST section（本次不涉及）

本计划所有修改都在「文档 + 模板 + prompt + memory + knowledge index」层，不触及 kernel 运行时代码、编译流程或 scripts 逻辑。

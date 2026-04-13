# `ascendc-precision-hunter` Skill — 设计规格

**日期**: 2026-04-13
**状态**: Draft（待评审）
**目标**: 设计一个独立的工作流 skill，用于 AscendC 算子精度问题与 operator 级异常的多假设并行定位
**参考材料**: `/mnt/workspace/skill.txt`、`skills/memory/SKILL.md`、`skills/ascendc-precision-{debug,verify}/SKILL.md`、`skills/ascendc-runtime-debug/SKILL.md`

---

## 1. TL;DR

建立独立 skill `ascendc-precision-hunter`，采用"协议 + 轻量脚本"形式（不重构现有精度相关 skill）。核心机制：

- **Master Agent** 产出 ≤3 个互不相同的假设，每个交给一个 **Sub Agent** 在隔离 workspace 内验证，每个 Sub 最多 3 次 attempt。
- **问题范围**：既覆盖数值不一致、全 0、尾块错误，也覆盖与当前算子代码直接相关的 `AIC error / hang / timeout / no-output`。
- **Master 独立 recheck**：在干净 workspace + unseen case 上复现修复，且只依赖目标工程自身暴露的 `build/run[/verify]` 命令；不依赖其它精度 skill，才能认定 confirmed。
- **允许的观测手段**：`PRINTF/printf`、`DumpTensor`、`GetValue/SetValue -> 调试输出地址`，以及二分注释、early-return、checkpoint 插桩。
- **三层记忆**：session context → `state.json`（跨会话恢复）→ `memory` skill（长期经验）。
- **运行时只依赖 `memory` skill**；其它精度 skill 仅作为 **snapshot 文档**参考。
- **失败经验也写回** memory（作为 counter-example），避免未来重复踩坑。

---

## 2. 对 `skill.txt` 的诊断

### 2.1 已经写对的地方（保留）

| 设计点 | 为什么好 |
|---|---|
| Master 产出多个 hypothesis 并并行派子 Agent 验证 | 避免单路径试错，节约总时间 |
| 每个子 Agent 3 次 attempt 上限 | 强硬停止，防止陷入无效循环 |
| 主 Agent 独立复核 | 子 Agent 有可能自证成功，必须外部验证 |
| 三层记忆分层 | 对应 context/session/long-term 三种实际需求 |
| 失败记忆也要写回 | 防止 memory 只记"成功经验"导致系统偏见 |

### 2.2 需要补完的地方

| 原文含糊点 | 本 spec 的处理 |
|---|---|
| "并行"怎么实现隔离？ | 每个 hypothesis 分配独立 workspace；默认目录复制，满足 git 条件时再启用 `git worktree`；子 Agent 禁止跨 workspace 读写 |
| "3 次 attempt" 的定义？ | 一次 attempt = 一次 `编辑/插桩 → 编译 → 运行 → 校验或运行态检查` 的完整循环；编译失败也算 |
| "复核" 的实操？ | 主 Agent 在干净 workspace 上 apply sub 的 patch，重新编译并跑独立的测试集（strict superset） |
| 速查表放哪？ | 作为 snapshot 放到本 skill 的 `references/hypothesis-catalog.md`；非运行时依赖其他 skill |
| "记忆命中但失败" 怎么处理？ | 在 memory skill 里追加 `counter_example`，不做自动置信度衰减 |
| "怎么观测中间态/卡死位置？" | skill 内建三类观测手段：`PRINTF/printf` 看标量/分支、`DumpTensor` 看 Tensor 内容、`GetValue/SetValue` 把关键值镜像到输出；并支持二分注释/early-return/阶段性 copyout 缩小可疑区间 |

### 2.3 不在本 skill 的范围内

- 生成精度 ground-truth 引擎本身；本 skill 只消费目标工程已经存在的 `verify` 入口或人工给定 oracle
- 系统级环境、驱动、CANN 安装、工程入口缺失等与当前算子代码无关的问题
- 算子初写（新开发）流程

---

## 3. 候选方案比较

### 3.1 方案 A：纯协议 skill，无脚本

所有流程靠 master agent 按 SKILL.md 自行执行，不提供任何 CLI。

- ✅ 最小化维护
- ❌ 状态易丢失（long conversation 会漂移）
- ❌ 子 agent 调度、recheck 的独立性难以强制
- ❌ 不利于未来在 team workflow 中自动化

### 3.2 方案 B：协议 + 轻量脚本（推荐）

SKILL.md 描述协议；`scripts/` 提供 state I/O、workspace 隔离、recheck runner、memory bridge 四个小工具；`templates/` 存放子 agent prompt 与报告模板。

- ✅ 流程稳定、可回归测试
- ✅ Agent 只需跟着协议走
- ✅ 易与 fusion-ops team 的既有工具链对接
- ✅ 保持对 memory skill 的单一依赖
- ⚠️ 需要维护少量脚本

### 3.3 方案 C：完整工具链

自写 Python orchestrator，接管整个 dispatch/collect/recheck。不走 Claude Code 的 Agent tool，而是内部管理 subprocess。

- ❌ 失去 Claude Code 原生并行能力
- ❌ 与 multi-agent 架构哲学不一致
- ❌ 实现量大、维护成本高

### 3.4 推荐方案：方案 B（协议 + 轻量脚本）

只有方案 B 能同时满足：
- 运行时依赖只有 `memory`；
- 并行 hypothesis 执行借助 Claude 的 Agent tool（现有能力）；
- 强制 recheck 与状态一致性由脚本保证，agent 决策灵活。

### 3.5 关键设计拍板

- **runtime dependency**：仅 `memory`
- **oracle 来源**：目标工程本身必须提供 `build/run` 两个入口；`verify` 用于数值正确性确认。本 skill 不调用其他精度 skill 的 CLI
- **workspace 默认策略**：优先目录复制（`cp -a` / `rsync`），只有在目标路径处于可用 git repo 且需要 patch/reapply 时才启用 `git worktree`
- **成功等级**：
  - `confirmed_fixed`：clean workspace 上 runtime 症状消失，且 unseen case 上 `verify` 通过
  - `confirmed_unblocked`：原始症状是 `AIC error / hang / timeout / no-output`，clean workspace 上症状消失，但当前工程无可用 `verify`
  - `candidate_fixed`：子 Agent 自测通过，但未满足 recheck 条件

---

## 4. Skill 身份

### 4.1 命名与类别

- **name**: `ascendc-precision-hunter`
- **category**: workflow / debugging
- **description**（写入 SKILL.md frontmatter）:
  > 协同多假设与并行子 agent 来定位 AscendC 算子精度问题，以及与算子代码直接相关的 AIC error / hang / timeout / no-output；包含独立复核 (recheck) 与三层记忆 (session / cross-session / long-term) 的管理。

### 4.2 触发关键词

- "精度 bug" / "精度不对" / "精度偏差"
- "多路并行定位精度问题"
- "帮我找出 xxx 算子的精度根因"
- "AIC error" / "卡死" / "hang" / "timeout" / "不出输出"
- "通过打印 / DumpTensor / GetValue 定位"
- "precision regression hunt"

### 4.3 不触发的场景

- 系统级编译失败（环境、工具链、入口缺失）而不是当前算子代码导致
- 算子未实现 / 新算子从 0 开发 → 常规算子开发 workflow
- 性能调优（吞吐、延迟）
- 纯粹的 kernel coding 指导

---

## 5. Architecture

```
┌─────────────┐          ┌─────────────┐
│ user / team │──────────▶ Master Agent│
└─────────────┘          └──┬───┬───┬──┘
                            │   │   │
                            │   │   │   (1) 加载 state.json
                            │   │   │   (2) 查 memory skill
                            │   │   │   (3) 造假设列表
                            │   │   ▼
                            │   │  ┌────────────────┐
                            │   │  │  假设打包 + 派发│
                            │   │  └────────────────┘
                            │   ▼
                            │   ┌────────────┐  ┌────────────┐  ┌────────────┐
                            │   │sub Agent A │  │sub Agent B │  │sub Agent C │
                            │   │worktree A  │  │worktree B  │  │worktree C  │
                            │   └────┬───────┘  └────┬───────┘  └────┬───────┘
                            │        │    (同时运行，彼此隔离)        │
                            │        └──────────┬─────────────────────┘
                            │                   ▼
                            │           ┌───────────────┐
                            │           │收集 verdicts  │
                            │           └──────┬────────┘
                            │                  ▼
                            │           ┌───────────────┐
                            │           │ recheck 一轮  │
                            │           └──────┬────────┘
                            │                  ▼
                            └──▶ 成功 → memory.write(success)
                                 失败 → memory.write(counter_example) + 基于新证据决定是否下一轮
```

---

## 6. Master Agent 职责

1. **Bootstrap session**
   读取 `state.json`（如存在）或新建。调用 memory skill 搜索相似 pattern，并先判断当前症状属于 `numeric_mismatch / aic_error / hang_timeout / no_output / mixed` 中哪一类。

2. **Hypothesis generation**
   从 (a) 速查表 + (b) memory hits + (c) failing case 的特征中提炼 ≤3 条互补的 hypothesis。
   每条 hypothesis 必须带：`short_title`、`root_cause_theory`、`expected_fix_area`、`verification_criterion`、`observation_plan`。

3. **Dispatch**
   使用 `scripts/workspace_helper.py prepare` 为每条 hypothesis 建独立 workspace（默认目录复制；满足 git 条件时才启用 worktree）。
   使用 Agent 工具（Claude Code 原生）一次性发起多个 sub Agent，**并行**调用。

4. **Collect & recheck**
   等所有 sub 返回，读每个的 `report.json`。对 verdict=fixed 的 hypothesis，在独立 workspace 跑 `scripts/recheck_runner.py` 做 master-level 复核。

5. **Commit / loop**
   - `confirmed_fixed` / `confirmed_unblocked`：写 memory `pattern`，关闭 session 或进入下一任务；
   - recheck fail：必要时写 memory `counter_example`；只有出现新证据或新的 hypothesis 时才开启下一轮；
   - 若没有新证据、没有新 hypothesis，或继续尝试已无增量信息：转入 escalation / 人工分析。

6. **State persistence**：每个关键节点通过 `scripts/state_cli.py` 原子更新 `state.json`，并可被下一次调用恢复。

---

## 7. Sub Agent 契约

- 输入：Master 提供的 hypothesis JSON + workspace 路径 + 允许的工具列表 + 3 次 attempt 上限。
- 操作：子 Agent 必须在 workspace 内完成修改、编译、验证或运行态定位。允许通过插桩、注释、early-return、分段 copyout 的方式缩小问题范围。禁止调用 memory skill。
- 输出：结构化 `attempt_report.json`（见 `schemas/child_return.json`），包含：每次 attempt 的 diff、build/run log 引用、子 Agent 自评 verdict、final patch（如有）。
- 终止：达到三次 attempt 上限或自认为成功即退出；禁止无限循环。

**子 Agent 的硬约束**

1. 不得越权访问其他 workspace 或 state.json。
2. 不得直接写 memory skill（即不得调用 `skills/memory`）。
3. 不得 spawn 进一步的 sub agent（避免嵌套调度）。
4. 所有 attempt 必须留下可追溯的 diff（由 `scripts/snapshot_diff.py` 记录）。

### 7.1 允许的观测与插桩手段

1. **`PRINTF/printf`**
   - 适合打印标量、分支命中、tiling 值、阶段性 checkpoint。
   - 优先用于确认“代码有没有走到这里”“关键标量是不是异常”。
   - 参考官方文档：`docs/ascendc_dev_guide/02_编程指南/07_调试调优.md`、`04_API参考/04_基础API.md`、`04_API参考/07_AI_CPU_API.md`。

2. **`DumpTensor`**
   - 适合观察 LocalTensor/GlobalTensor 的整段或片段内容，定位某一阶段 Tensor 是否已经漂移、清零、越界或尾块异常。
   - 用于“看一段 Tensor 到底长什么样”，而不是只看单点。
   - 仅用于调测；打印会影响性能。单次 dump 数据量遵循官方接口约束。
   - 参考官方文档：`docs/ascendc_dev_guide/02_编程指南/07_调试调优.md`、`04_API参考/04_基础API.md`。

3. **`GetValue/SetValue -> 调试输出地址`**
   - 适合把少量关键标量、局部元素、阶段性中间值镜像到输出地址或专用 debug buffer，便于 host 侧直接读结果。
   - 用于 `printf` 太嘈杂、`DumpTensor` 太重，或需要对比精确数值时。
   - `GetValue/SetValue` 属于 Scalar 流水；如果工程关闭自动同步，需要显式插入相应同步。对 GM 的 `SetValue`/`GetValue` 还要考虑 DataCache 可见性，必要时清 cache 保证多核一致。
   - 这条路径只适合少量关键点，不适合大规模遍历整块数据。
   - 参考官方文档：`docs/ascendc_dev_guide/02_编程指南/08_概念原理和术语.md`、`04_API参考/03_基础数据结构.md`。

### 7.2 缩小可疑区间的方法

- 对 `AIC error / hang / timeout / no-output`，允许使用二分注释、二分 early-return、阶段性 copyout/checkpoint 的方法缩小到具体代码段、具体 fragment 或具体搬运/计算步骤。
- 对数值类问题，优先使用“入口打印 → 中间 Tensor dump → 输出镜像”三级观测，避免一开始就到处加重型 dump。
- 每个 hypothesis 的 `observation_plan` 必须说明：先看哪一级、预期看到什么、如果观测不符下一步切换到哪种手段。

---

## 8. Recheck Harness

Master 独立执行的"真 · 精度验证"阶段，使用 `scripts/recheck_runner.py`：

### 8.1 Recheck 前提

目标工程必须暴露以下入口中的等价命令：

- `build_cmd`
- `run_cmd`
- `verify_cmd`（数值确认时需要）

其中：
- `build_cmd`、`run_cmd` 是必需项；`verify_cmd` 是数值正确性确认项
- `verify_cmd` 必须返回结构化 PASS/FAIL，或至少可由本 skill 的脚本解析成 PASS/FAIL
- 如果原始症状是数值错误，但目标工程没有 `verify_cmd`，或无法构造 unseen case，则本 skill 最多只能给出 `candidate_fixed`
- 如果原始症状是 `AIC error / hang / timeout / no-output`，则 clean workspace 上运行症状消失即可晋升 `confirmed_unblocked`；若同时 `verify_cmd` 也通过，可进一步晋升 `confirmed_fixed`

### 8.2 Recheck 流程

1. 新建一个 clean workspace（不复用 sub Agent 的 workspace）。
2. Apply sub Agent 的 patch。
3. 运行（a）最小失败用例、（b）至少一个 sub Agent 未见过的用例、（c）回归用例子集。
4. 依次执行 `build_cmd -> run_cmd -> [verify_cmd if present]`；其中 `run_cmd` 必须检查退出状态、timeout、AIC error 关键字、预期输出文件是否落盘。
5. 输出结构化 JSON（`recheck_report.json`）：`{status: pass|fail, confidence: confirmed_fixed|confirmed_unblocked|candidate_fixed, failed_cases: [...], runtime_symptom: "...", elapsed_seconds: ...}`。
6. 由 Master 基于 JSON 决定是否晋升 confirmed。

**禁止**：使用 sub Agent 的本地构建缓存；共享 sub Agent 的 workspace；依赖 sub Agent 报告里的日志。

---

## 9. 三层记忆 & Memory skill 契约

| 层 | 载体 | 生命周期 | 谁能写 | 内容 |
|---|---|---|---|---|
| L1 会话内 | Master agent 的 conversation context + TodoWrite todos | 当前 session | Master | 当前 round 的临时摘要 |
| L2 跨会话 | `output/<op>/precision_hunter/<session>/state.json` | 直到 session 结束 | Master，通过 `scripts/state_cli.py` | 完整状态机、hypothesis ledger、recheck 历史 |
| L3 长期 | memory skill 的 markdown 条目（由 `memory_bridge.py` 写入） | 项目长期 | Master，仅在 recheck 验证后 | pattern 成功案例 + anti-pattern 失败案例（含数值类与 runtime-like 症状） |

### 9.1 Long-term memory 写入时机

- **recheck pass / confirmed_unblocked** → 写一条 `pattern` 条目（症状 → 根因 → 修复），并标注症状类型是数值类还是 runtime-like。
- **recheck fail 且假设来自 memory 推荐，且主 Agent 已确认失败证据稳定** → 追加 `counter_example` 到原条目。
- **一轮全败** → 可选写 `open_question` 条目（描述已试过但未定位的症状），便于下次再遇到时积累线索。

所有写入都要满足 memory skill 的 frontmatter schema（见 `skills/memory/SKILL.md`）。

### 9.2 记忆读取策略

- Bootstrap 阶段查一次：按 `(op_name, symptom_fingerprint)` 检索。
- 每轮 hypothesis 生成之前再查一次：允许引用新的 anti-pattern 来避免重复。

---

## 10. 状态文件 `state.json`

```jsonc
{
  "schema_version": "1",
  "session": {
    "id": "pl-2026-04-13T12-33-59Z-ops-rmsnorm",
    "op_name": "rmsnorm_dynamic_mx_quant",
    "started_at": "2026-04-13T12:33:59Z",
    "updated_at": "2026-04-13T12:51:10Z",
    "status": "running | awaiting_user | closed_success | closed_giveup"
  },
  "symptom_kind": "numeric_mismatch | aic_error | hang_timeout | no_output | mixed",
  "symptom_fingerprint": "<hash>",
  "memory_hits_used": [{"card_id": "...", "confidence": 0.81}],
  "rounds": [
    {
      "id": 1,
      "hypotheses": [
        {
          "id": "H-1",
          "title": "tail padding drift",
          "source": "memory-card:xxx",
          "workspace": "output/.../workspaces/R1H1",
          "attempts": [...],
          "verdict": "confirmed|refuted|inconclusive",
          "recheck": {"status": "passed", "report": "..."}
        }
      ]
    }
  ],
  "execution_limits": {
    "hypotheses_per_round": 3,
    "attempts_per_hypothesis": 3,
    "next_round_requires_new_evidence": true
  }
}
```

**写入规则**：Master 每做一次决策都要写一次 state。脚本 `state_cli.py` 接收 JSON patch 并原子写入。

---

## 11. 终止条件与 escalation

| 条件 | 行动 |
|---|---|
| 成功 recheck → 写 memory → 报告最终结论 | 结束 session |
| 所有 hypothesis refuted（当前 round） | 进入下一 round 或 escalate |
| baseline 在未修改状态下就编译失败，且证据指向环境/工具链/工程入口问题 | 停止当前 diagnosis session，标记为非本 skill 范围 |
| baseline 在未修改状态下出现 `AIC error / hang / timeout / no-output`，且证据指向当前算子代码 | 继续由本 skill 处理，优先走二分注释与插桩观测 |
| 某个 hypothesis 引入编译/运行失败 | 仅 refute 该 hypothesis，计入一次 attempt，不升级整个 session |
| 没有新证据、没有新 hypothesis、继续下一轮只会重复已证伪路径 | 停止 session，输出 best effort 结论 |
| sub agent 漂移到 workspace 外 | 强制 abort 该 hypothesis，不计入 attempt |

---

## 12. 目录结构建议

```
skills/ascendc-precision-hunter/
├── SKILL.md                              # 主协议（本 spec 的浓缩版）
├── references/
│   ├── workflow.md                       # 详细 workflow 描述
│   ├── subagent-contract.md              # 子 agent 输入/输出/限制
│   ├── recheck-rules.md                  # recheck 的判定标准
│   ├── memory-schema.md                  # memory 条目的 schema
│   ├── hypothesis-catalog.md             # 从 precision-debug snapshot 的速查表
│   ├── observation-playbook.md           # PRINTF / DumpTensor / GetValue-SetValue / 二分注释策略
│   └── escalation-protocol.md
├── scripts/
│   ├── state_cli.py                      # state.json CRUD
│   ├── workspace_helper.py               # 为 sub agent 准备独立目录
│   ├── render_subagent_prompt.py         # 基于模板生成子 Agent prompt
│   ├── snapshot_diff.py                  # 每次 attempt 的 diff 快照
│   ├── recheck_runner.py                 # 主 Agent 的 recheck 入口
│   ├── memory_bridge.py                  # 与 memory skill 的读写桥
│   └── report_merge.py                   # 汇总多路 hypothesis 结果
├── assets/
│   ├── schemas/
│   │   ├── state.schema.json
│   │   ├── hypothesis.schema.json
│   │   └── subagent_report.schema.json
│   └── templates/
│       ├── subagent_prompt.md.j2
│       └── session_report.md.j2
└── tests/
    ├── state_cli_test.py
    └── fixtures/
```

---

## 13. 验证 / 测试计划

- **单元测试**：
  - `state_cli.py` 读写、schema 校验；
  - `memory_bridge.py` 的去重与 counter-example 写入；
  - `recheck_runner.py` 的 `confirmed_fixed / confirmed_unblocked / candidate_fixed` 三条路径。
- **集成测试**：
  - 对一个历史已修复的精度 bug 回放，验证 diagnosis skill 能在 ≤2 round 内复现修复流程；
  - 刻意注入一个错误的 memory entry，验证 counter-example 能正确记录失败；
  - 构造一个 `AIC error` 或 `hang` case，验证 diagnosis skill 能通过二分注释和插桩把问题缩小到具体代码段。
- **端到端**：
  - 在 ops-nn 的一个算子上手工引入精度错误，让 diagnosis skill 跑完整流程，观察产出物。

---

## 14. 已拍板的默认值

1. **recheck 工具链**：自建 `recheck_runner.py`，只调用目标工程已有的 `build/run[/verify]` 命令；不依赖其它精度 skill CLI。
2. **memory 写入权限**：默认由 Master 直接写，但必须满足 gating：
   - `pattern` 必须 `recheck pass` 或 `confirmed_unblocked`
   - `counter_example` 必须由主 Agent 复核为稳定失败
3. **并行子 Agent 数量**：默认最多 3；先写入 `state.json execution_limits`，MVP 不再额外引入全局配置。
4. **状态文件位置**：固定为 `output/<op>/precision_hunter/<session>/state.json`，与 fusion-ops 现有布局兼容。
5. **workspace 隔离方式**：默认目录复制；只有在目标目录位于可用 git repo 且需要 patch/reapply 时才启用 `git worktree`。
6. **subagent_type**：MVP 使用通用 worker/default agent，不单独定义 `ascendc-precision-worker`。
7. **memory 去重策略**：默认 `op_name + symptom_fingerprint` 作为主键；不同 op 不自动合并为同一条长期记忆，只允许通过引用链接关联。
8. **默认观测顺序**：先 `PRINTF/printf` 看标量/路径，再 `DumpTensor` 看 Tensor 段值，最后才用 `GetValue/SetValue` 做精确镜像或 debug 输出；`AIC error / hang` 默认允许并优先使用二分注释/early-return。

---

## 15. 下一步

1. **按本 spec 进入 writing-plans**：不再等待 runtime dependency / recheck / worktree 的额外拍板。
2. **原型实现顺序**：先搭 `state_cli.py + workspace_helper.py + memory_bridge.py + recheck_runner.py` 的 MVP。
3. **再补 orchestration 配件**：`render_subagent_prompt.py + snapshot_diff.py + report_merge.py`。
4. **回流验证**：用一个已知的 precision bug 做端到端回放，比对 diagnosis skill 产出的 session report 与人工结论。

---

*本 spec 不包含代码实现。评审通过后，进入 writing-plans 阶段产出任务列表。*

# `ascendc-precision-locator` Skill — 设计规格

**日期**: 2026-04-13
**状态**: Draft（待评审）
**目标**: 设计一个独立的工作流 skill，用于 AscendC 算子精度 bug 的多假设并行定位
**参考材料**: `/mnt/workspace/skill.txt`、`skills/memory/SKILL.md`、`skills/ascendc-precision-{debug,verify}/SKILL.md`、`skills/ascendc-runtime-debug/SKILL.md`

---

## 1. TL;DR

建立独立 skill `ascendc-precision-locator`，采用"协议 + 轻量脚本"形式（不重构现有精度相关 skill）。核心机制：

- **Master Agent** 产出 ≤3 个互不相同的假设，每个交给一个 **Sub Agent** 在隔离 workspace 内验证，每个 Sub 最多 3 次 attempt。
- **Master 独立 recheck**：在干净 workspace + unseen case 上复现修复，才能认定 confirmed。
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

### 1.1 需要补完的地方

| 原文含糊点 | 本 spec 的处理 |
|---|---|
| "并行"怎么实现隔离？ | 每个 hypothesis 分配独立 workspace；推荐 `git worktree`，回落 rsync；子 Agent 禁止跨 workspace 读写 |
| "3 次 attempt" 的定义？ | 一次 attempt = 一次 `编辑 → 编译 → 运行精度测试` 的完整循环；编译失败也算 |
| "复核" 的实操？ | 主 Agent 在干净 workspace 上 apply sub 的 patch，重新编译并跑独立的测试集（strict superset） |
| 速查表放哪？ | 作为 snapshot 放到本 skill 的 `references/pitfall-catalog.md`；非运行时依赖其他 skill |
| "记忆命中但失败" 怎么处理？ | 在 memory skill 里写一条 `counter_example` entry，并降低原 entry 的置信度 |

### 1.2 不在本 skill 的范围内

- 生成精度 ground-truth（交给 `ascendc-precision-verify` 或上游人工）
- 编译/运行时错误（交给 `ascendc-runtime-debug`）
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

### 2.2 推荐方案：方案 B（协议 + 轻量脚本）

只有方案 B 能同时满足：
- 运行时依赖只有 `memory`；
- 并行 hypothesis 执行借助 Claude 的 Agent tool（现有能力）；
- 强制 recheck 与状态一致性由脚本保证，agent 决策灵活。

---

## 4. Skill 身份

### 4.1 命名与类别

- **name**: `ascendc-precision-locator`
- **category**: workflow / debugging
- **description**（写入 SKILL.md frontmatter）:
  > 协同多假设与并行子 agent 来定位 AscendC 算子精度问题，包含独立复核 (recheck) 与三层记忆 (session / cross-session / long-term) 的管理。

### 4.2 触发关键词

- "精度 bug" / "精度不对" / "精度偏差"
- "多路并行定位精度问题"
- "帮我找出 xxx 算子的精度根因"
- "precision regression hunt"

### 4.3 不触发的场景

- 编译失败 → `ascendc-runtime-debug`
- 算子未实现 / 新算子从 0 开发 → `ascendc-operator-dev`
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
                                 失败 → memory.write(anti_pattern) + 下一轮 or escalate
```

---

## 6. Master Agent 职责

1. **Bootstrap session**  
   读取 `state.json`（如存在）或新建。调用 memory skill 搜索相似 pattern。

2. **Hypothesis generation**  
   从 (a) 速查表 + (b) memory hits + (c) failing case 的特征中提炼 ≤3 条互补的 hypothesis。
   每条 hypothesis 必须带：`short_title`、`root_cause_theory`、`expected_fix_area`、`verification_criterion`。

3. **Dispatch**  
   使用 `scripts/workspace.py prepare` 为每条 hypothesis 建独立 workspace（优先 git worktree；fallback rsync）。
   使用 Agent 工具（Claude Code 原生）一次性发起多个 sub Agent，**并行**调用。

4. **Collect & recheck**  
   等所有 sub 返回，读每个的 `report.json`。对 verdict=fixed 的 hypothesis，在独立 workspace 跑 `scripts/recheck.py` 做 master-level 复核。

5. **Commit / loop**  
   - recheck pass：写 memory `pattern`，关闭 session 或进入下一任务；
   - recheck fail：写 memory `anti_pattern` + `counter_evidence`，如 budget 可用则开启下一轮 hypothesis；
   - budget 耗尽：转入 escalation（调用 `escalation_playbook` 中的人工介入流程）。

6. **State persistence**：每个关键节点通过 `scripts/state_cli.py` 原子更新 `state.json`，并可被下一次调用恢复。

---

## 7. Sub Agent 契约

- 输入：Master 提供的 hypothesis JSON + workspace 路径 + 允许的工具列表 + 3 次 attempt 预算。
- 操作：子 Agent 必须在 workspace 内完成修改、编译、验证。禁止调用 memory skill。
- 输出：结构化 `attempt_report.json`（见 `schemas/child_return.json`），包含：每次 attempt 的 diff、build/run log 引用、子 Agent 自评 verdict、final patch（如有）。
- 终止：三次 attempt 耗尽或自认为成功即退出；禁止无限循环。

**子 Agent 的硬约束**

1. 不得越权访问其他 workspace 或 state.json。
2. 不得直接写 memory skill（即不得调用 `skills/memory`）。
3. 不得 spawn 进一步的 sub agent（避免嵌套调度）。
4. 所有 attempt 必须留下可追溯的 diff（由 `scripts/snapshot_diff.py` 记录）。

---

## 8. Recheck Harness

Master 独立执行的"真 · 精度验证"阶段，使用 `scripts/recheck.py`：

1. 新建一个 clean worktree（不复用 sub Agent 的 workspace）。
2. Apply sub Agent 的 patch。
3. 运行（a）最小失败用例、（b）至少一个 sub Agent 未见过的用例、（c）回归用例子集。
4. 输出结构化 JSON（`recheck_report.json`）：`{status: pass|fail, failed_cases: [...], elapsed_seconds: ...}`。
5. 由 Master 基于 JSON 决定是否晋升 confirmed。

**禁止**：使用 sub Agent 的本地构建缓存；共享 sub Agent 的 workspace；依赖 sub Agent 报告里的日志。

---

## 9. 三层记忆 & Memory skill 契约

| 层 | 载体 | 生命周期 | 谁能写 | 内容 |
|---|---|---|---|---|
| L1 会话内 | Master agent 的 conversation context + TodoWrite todos | 当前 session | Master | 当前 round 的临时摘要 |
| L2 跨会话 | `output/<op>/precision_locator/<session>/state.json` | 直到 session 结束 | Master，通过 `scripts/state_cli.py` | 完整状态机、hypothesis ledger、recheck 历史 |
| L3 长期 | memory skill 的 markdown 条目（由 `memory_bridge.py` 写入） | 项目长期 | Master，仅在 recheck 验证后 | pattern 成功案例 + anti-pattern 失败案例 |

### 9.1 Long-term memory 写入时机

- **recheck pass** → 写一条 `pattern` 条目（症状 → 根因 → 修复）。
- **recheck fail 且假设来自 memory 推荐** → 追加 `counter_example` 到原条目。
- **一轮全败** → 写 `open_question` 条目（描述已试过但未定位的症状），便于下次再遇到时积累线索。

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
  "budget": {"rounds_max": 3, "hypotheses_max": 3, "attempts_max": 3, "wallclock_min": 20}
}
```

**写入规则**：Master 每做一次决策都要写一次 state。脚本 `state_cli.py` 接收 JSON patch 并原子写入。

---

## 11. 终止条件与 escalation

| 条件 | 行动 |
|---|---|
| 成功 recheck → 写 memory → 报告最终结论 | 结束 session |
| 所有 hypothesis refuted（当前 round） | 进入下一 round 或 escalate |
| rounds 达上限 | escalate：归档 state.json，向用户报告 best effort |
| 预算 / wallclock 达上限 | 同上 |
| 检测到 runtime/编译错误而非精度问题 | 停止并推荐 `ascendc-runtime-debug` |
| sub agent 漂移到 workspace 外 | 强制 abort 该 hypothesis，不计入 attempt |

---

## 12. 目录结构建议

```
skills/ascendc-precision-locator/
├── SKILL.md                              # 主协议（本 spec 的浓缩版）
├── references/
│   ├── workflow.md                       # 详细 workflow 描述
│   ├── subagent-contract.md              # 子 agent 输入/输出/限制
│   ├── recheck-rules.md                  # recheck 的判定标准
│   ├── memory-schema.md                  # memory 条目的 schema
│   ├── hypothesis-catalog.md             # 从 precision-debug snapshot 的速查表
│   └── escalation-protocol.md
├── scripts/
│   ├── state_cli.py                      # state.json CRUD
│   ├── render_subagent_prompt.py         # 基于模板生成子 Agent prompt
│   ├── recheck_runner.py                 # 主 Agent 的 recheck 入口
│   ├── memory_bridge.py                  # 与 memory skill 的读写桥
│   └── worktree_helper.py                # 为 sub agent 准备独立目录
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
  - `recheck.py` 的 golden/no-golden 两条路径。
- **集成测试**：
  - 对一个历史已修复的精度 bug 回放，验证 locator 能在 ≤2 round 内复现修复流程；
  - 刻意注入一个错误的 memory entry，验证 counter-example 能正确记录失败。
- **端到端**：
  - 在 ops-nn 的一个算子上手工引入精度错误，让 locator 跑完整流程，观察产出物。

---

## 14. 未决问题（need review）

1. **recheck 工具链的调用方式**：是走 `ascendc-precision-verify` 的 CLI 还是自建？若复用，需不需要声明为依赖？
2. **memory 写入的权限**：目前假设主 Agent 直接写 memory。是否需要人类确认门槛？
3. **并行子 Agent 的最大数量**：目前默认 3，配置项放哪里？
4. **状态文件位置**：`output/<op>/precision_locator/<session>/state.json` 是否与 fusion_ops 的既有布局冲突？
5. **worktree 隔离方式**：git worktree vs rsync？默认用哪一种？
6. **subagent_type**：用 general-purpose 还是专门定义一个 `ascendc-precision-worker`？
7. **memory 去重策略**：按 symptom signature 去重时，同一症状不同 op 是否都共享同一记忆项？

---

## 15. 下一步

1. **评审本 spec**：确认方案 B（协议+脚本）的选择与三层记忆的粒度。
2. **确认未决问题（§14）**：尤其是 subagent_type 和 memory 去重策略。
3. **写实施 plan**：用 `superpowers:writing-plans` skill 把本 spec 转化为可执行的 task list。
4. **原型实现**：先搭 state_cli + dispatch + memory_bridge 三个脚本做 MVP，再添加 recheck runner 与 pitfall snapshot。
5. **回流验证**：用一个已知的 precision bug 做端到端回放，比对 locator 产出的 session report 与人工结论。

---

*本 spec 不包含代码实现。评审通过后，进入 writing-plans 阶段产出任务列表。*

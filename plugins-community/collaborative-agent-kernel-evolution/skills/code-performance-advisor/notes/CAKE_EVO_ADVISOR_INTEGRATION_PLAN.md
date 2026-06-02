# Advisor × cake / cake_evo 集成设计方案

**状态**: 设计完成，待实现
**日期**: 2026-03-02
**涉及文件**:
- `agents/cake_evo.md` — 主要改动（加入 AIC + PMR 协议）
- `agents/cake.md` — 次要改动（加入 full 模式后置阶段）
- `scripts/analysis_engine/workflow.py` — 无需改动（利用现有 APPLY 暂停机制）
- `subskills/rule_update.md` — 无需改动（直接调用）

---

## 一、背景与核心约束

### 1.1 三个组件的角色

| 组件 | 角色 | 关键特性 |
|------|------|----------|
| `cake.md` | 单次生成 Agent | 顺序 9 阶段，本地/远程双模式 |
| `cake_evo.md` | 并行进化 Agent | N 轮 × M 并行子 agent，Task 工具 |
| `code-performance-advisor` | 规则引擎 + 知识库 | Session 隔离，状态机 INIT→...→DONE |

### 1.2 关键技术约束（有代码为证）

1. **Advisor 仅支持本地模式** — APPLY/BUILD/EVALUATE 依赖本地 CANN 编译与 msprof，远程模式完全跳过 Advisor 集成
2. **APPLY 暂停是天然终止点** — `workflow.py` 在 APPLY 阶段无论 interactive/auto 模式都 `raise WorkflowPaused`，进程退出，建议已持久化到 `session_dir/suggestions/*.md`，**无需修改 workflow.py**
3. **applied_patterns 扫描代码本身** — SCORE 阶段通过扫描 `op_kernel/*.cpp` 检测已实现的模式（`AppliedPatternDetector`），已实现的规则得分降至 5%，**天然去重**
4. **路由升级依赖 session 连续性** — Fast→Moderate→Deep→Scalar-Locked 的升级需要在同一 session 内多次 APPLY→EVALUATE 循环后触发，因此跨轮次必须 **resume 同一 session**，而非每轮新建
5. **Session 完全隔离** — 不同 op 可并行，同一 op 多实例有标注缓存竞争风险（本方案每轮串行触发，无此问题）
6. **rule_update 可独立调用** — 不依赖 session 状态，直接接受 base_code + good_code + profiling → 生成新规则

---

## 二、两种集成模式

### 模式 A：consult 模式（用于 cake_evo）

```
Advisor 只运行: INIT → TAG → SCORE → ROUTE → SUGGEST → [APPLY 暂停，停止]
职责划分:
  Advisor  → 诊断分析，输出结构化建议
  子 Agent → 消费建议，实现代码（扮演 APPLY 角色）
```

**关键设计**：持久化同一个 advisor session 贯穿所有进化轮次，每轮刷新代码和 profiling 后 `resume --force-retag`，保持路由升级连续性。

### 模式 B：full 模式（用于 cake）

```
Advisor 运行完整流程: INIT → TAG → SCORE → ROUTE → SUGGEST → APPLY → BUILD → EVALUATE → COMPARE → UPDATE → DONE
触发条件: 本地模式 + 精度通过 + speedup 未达目标
```

---

## 三、cake_evo 完整更新流程

```
[阶段0] 配置收集
  └─ 算子名、描述、轮数 N、并行数 M、目标加速比
  └─ 检测 CANN: which npu-smi
  └─ 若本地模式: 确认 bootstrap.sh 已运行（规则索引已初始化）
  └─ 创建 {evo_dir}/advisor_state.json（初始结构见§五）

[阶段1] 创建 Evo 根目录: output/{op}_evo_{timestamp}/

════════════════ 每轮迭代 Round r = 1..N ════════════════

  [步骤1] 创建 output/{op}_evo_{ts}/round_{r}/

  [步骤2] 并行启动 M 个子 Agent（Task tool, run_in_background=true）
    每个子 agent prompt 包含:
      - 算子描述
      - ★ 上轮 Advisor 建议（若有，见§四 AIC-3 的格式）
      - 元提示（分块/向量化/归约等多样性策略）

  [步骤3] 收集结果（TaskOutput, block=true, timeout=1800000）
    读取每个 parallel_{p}/evaluation_results.json

  [步骤4] 分类（good 30% / medium 40% / poor 30%）

  ★★★ [步骤4.5] AIC 协议（仅本地模式，见§四）★★★

  [步骤5] 选灵感
    good 层 top-1: 使用 AIC-3 输出的结构化建议（若 AIC 执行成功）
    medium/poor 层: 原版代码片段（保持多样性，不加 advisor 建议）

  [步骤6] 显示轮次摘要（含 advisor 路由信息，若有）

  [步骤7] 终止检查
    - 达目标加速比 → 停止
    - 无成功实现 → 停止
    - 达最大轮数 → 停止

═══════════════════════════════════════════════════════

★★★ [阶段2] PMR 协议（进化后复盘，见§五）★★★
  触发: 本地模式 AND final_best_speedup > round_1_top1_speedup

[阶段3] 最终结果
  - top-3 实现及指标
  - advisor_state.json 建议轨迹摘要（每轮路由 + 主要建议）
  - 若 PMR 执行: 打印新规则路径
```

---

## 四、AIC 协议（轮间 Advisor 咨询）

> 每步有明确命令、明确产物、明确验证。验证失败则跳过，不阻塞主流程。

**工作目录**: `skills/code-performance-advisor/`

### AIC-0：前置检查

```bash
# 检查本地模式
if [ "$MODE" != "local" ]; then echo "跳过 AIC（非本地模式）"; exit 0; fi

# 检查本轮有精度通过的实现
if [ "$HAS_PASSED_IMPL" != "true" ]; then echo "跳过 AIC（无通过实现）"; exit 0; fi
```

### AIC-1：准备 Advisor 工作区

```bash
TOP1_DIR="output/{op}_evo_{ts}/round_{r}/parallel_{best_p}/"

# 首轮（SESSION_ID 不存在）
if [ -z "$SESSION_ID" ]; then
  rm -rf output/{op}_adv_ws/
  mkdir -p output/{op}_adv_ws/
  cp -r ${TOP1_DIR}/{OpName}Custom  output/{op}_adv_ws/
  cp -r ${TOP1_DIR}/profiling        output/{op}_adv_ws/
  python scripts/analysis_engine/init_workspace.py --op {op}_adv_ws
fi

# 后续轮（SESSION_ID 已存在）
if [ -n "$SESSION_ID" ]; then
  cp -r ${TOP1_DIR}/{OpName}Custom  output/{op}_adv_ws/
  cp -r ${TOP1_DIR}/profiling        output/{op}_adv_ws/
  python scripts/analysis_engine/init_workspace.py --op {op}_adv_ws --overwrite
fi
```

**✅ 验证**: `ls output/{op}_adv_ws/profiling/op_summary*.csv` → 文件存在则继续，否则跳过 AIC

### AIC-2：运行 Workflow（到 APPLY 暂停点自然停止）

```bash
# 首轮：新建 session
if [ -z "$SESSION_ID" ]; then
  python scripts/analysis_engine/workflow.py run \
    --op {op}_adv_ws \
    --mode auto
  # workflow 执行: INIT→TAG→SCORE→ROUTE→SUGGEST→APPLY暂停（进程退出，状态已保存）

  # 提取 session_id（最新一个）
  SESSION_ID=$(python scripts/analysis_engine/session_manager.py list \
    --op {op}_adv_ws --limit 1 | awk 'NR==2{print $1}')

  # 写入 advisor_state.json
  # （见§六 advisor_state.json 结构）
fi

# 后续轮：resume 同一 session，强制 retag（代码已变更）
if [ -n "$SESSION_ID" ]; then
  python scripts/analysis_engine/workflow.py resume \
    --op {op}_adv_ws \
    --session-id ${SESSION_ID} \
    --force-retag
  # TAG→SCORE→ROUTE→SUGGEST→APPLY暂停（进程退出）
fi
```

**✅ 验证**: `ls workspace/sessions/${SESSION_ID}/suggestions/*.md` → 文件存在则继续 AIC-3

**⚠️ 若 workflow 报错**：记录错误日志，跳过 AIC-3，本轮不注入 advisor 建议（不阻塞进化）

### AIC-3：提取建议，结构化写入状态

读取以下文件：
- `workspace/sessions/${SESSION_ID}/suggestions/*.md` — 具体建议
- `workspace/sessions/${SESSION_ID}/scored_results.json` — 路由信息和规则得分

提取并写入 `{evo_dir}/advisor_state.json`：

```json
{
  "round_{r}": {
    "top1_path": "output/{op}_evo_{ts}/round_{r}/parallel_{p}/",
    "top1_speedup": 1.8,
    "route": "moderate",
    "max_score": 0.65,
    "top_rules": ["R_DOUBLE_BUFFER", "R_ACCURACY_UPCAST_ACCUM"],
    "suggestions_file": "workspace/sessions/{SESSION_ID}/suggestions/suggest.md",
    "suggestions_summary": "建议启用 double buffering 以隐藏传输延迟（带宽利用率 42%）"
  }
}
```

**注入到下一轮子 Agent prompt 的格式**：

```
【Advisor规则引擎分析 - 基于 Round {r} Top-1 profiling】
分析路由: {route}（规则置信度: {max_score:.2f}）

优先考虑以下优化方向（有 profiling 数据支撑）:
{top_rules 及各自的一句话建议}

注意:
- 以上建议来自规则库匹配，非强制要求
- 保持变体间多样性，不要所有变体采用相同策略
- 可以采纳建议，也可以探索其他优化路径
```

**✅ 验证**: `cat {evo_dir}/advisor_state.json` 中 `round_{r}` 字段存在

---

## 五、PMR 协议（进化后复盘）

### PMR-0：触发条件检查

```
条件1: 本地模式（is_local == true）
条件2: final_best_speedup > round_1_top1_speedup
条件3: advisor_state.json 存在且有 round_1 记录

全部满足 → 执行 PMR-1..4
任一不满足 → 打印跳过原因，进入[阶段3]最终结果
```

### PMR-1：识别有效建议

从 `advisor_state.json` 读取每轮的 `top_rules` 和 `top1_speedup`。

对比 `final_best` 代码的 applied_patterns（扫描其 `op_kernel/*.cpp`）：
- 若某规则建议的模式在 `final_best` 中被检测到 **且** 该轮后 speedup 有提升 → 该规则有效
- 收集 `new_patterns`：在 `advisor_state.json` 的 top_rules 中，但 **不在** `assets/manifests/index.json` 现有规则 ID 列表中的 → 这是进化过程中发现的新模式

若 `new_patterns` 为空 → 打印"未发现新模式，跳过规则提炼"，进入[阶段3]

### PMR-2：准备 rule_update 输入

```bash
# 输入文件路径
BASE_CODE_DIR="output/{op}_evo_{ts}/round_1/parallel_{best_p}/{OpName}Custom/op_kernel/"
GOOD_CODE_DIR="output/{op}_evo_{ts}/final_best/{OpName}Custom/op_kernel/"
PROFILING_BEFORE="output/{op}_evo_{ts}/round_1/parallel_{best_p}/profiling/op_summary*.csv"
PROFILING_AFTER="output/{op}_evo_{ts}/final_best/profiling/op_summary*.csv"
OP_DESC="output/{op}_evo_{ts}/round_1/parallel_0/{op}_op_desc.json"
```

**✅ 验证**: 以上所有路径文件存在 → 继续 PMR-3

### PMR-3：执行 rule_update subskill

按照以下文件的指引执行：
`skills/code-performance-advisor/subskills/rule_update.md`

提供输入：
- **算子描述**: `{OP_DESC}` 内容
- **base_code**: `{BASE_CODE_DIR}` 的 .cpp 文件内容（进化起点）
- **good_code**: `{GOOD_CODE_DIR}` 的 .cpp 文件内容（最终最优）
- **profiling before**: `{PROFILING_BEFORE}` CSV 内容
- **profiling after**: `{PROFILING_AFTER}` CSV 内容
- **优化方向**: `new_patterns` 的文字描述（来自 AIC 建议摘要）

rule_update 自动执行：
1. Gap 分析（识别哪些信息可自动提取，哪些需标注）
2. 生成规则文档 `assets/rules/special_rules/R_{ID}/R_{ID}.md`
3. 生成 tag 文件 `R_{ID}_tags.json`
4. 验证 tags：`python scripts/analysis_engine/tag_validator.py {rule_id}`
5. 更新索引：`python scripts/analysis_engine/cli.py update-index --rule assets/rules/.../R_{ID}.md`

**✅ 验证**:
```bash
ls assets/rules/special_rules/R_{NEW_RULE_ID}/
# 应包含: R_{ID}.md + R_{ID}_tags.json
```

### PMR-4：完成标记

写入 `{evo_dir}/advisor_state.json`：
```json
{
  "rule_update_done": true,
  "new_rules": ["R_{NEW_RULE_ID}"],
  "rule_update_timestamp": "2026-03-02T..."
}
```

打印：
```
✅ 进化后复盘完成
新规则: R_{NEW_RULE_ID}
位置: assets/rules/special_rules/R_{NEW_RULE_ID}/
规则索引已更新，下次 Advisor 运行将自动匹配新规则
```

---

## 六、advisor_state.json 完整结构

存放位置：`output/{op}_evo_{timestamp}/advisor_state.json`

```json
{
  "version": "1.0",
  "op_name": "FastGELU",
  "evo_dir": "output/FastGELU_evo_20260302_143022",
  "advisor_ws_op": "FastGELU_adv_ws",
  "session_id": "",
  "is_local_mode": true,
  "baseline_speedup": 1.0,
  "rounds": {
    "1": {
      "top1_path": "",
      "top1_speedup": 0.0,
      "route": "",
      "max_score": 0.0,
      "top_rules": [],
      "suggestions_file": "",
      "suggestions_summary": "",
      "aic_status": "pending | success | skipped | error"
    }
  },
  "final_best_speedup": 0.0,
  "rule_update_done": false,
  "new_rules": [],
  "pmr_status": "pending | success | skipped | error"
}
```

---

## 七、cake.md 的 full 模式集成（次要改动）

在 `cake.md` 的阶段9（ascendc_evalution）完成后，新增**阶段10（可选）**：

```
阶段10: Advisor 精炼（仅本地模式 + speedup 未达目标时触发）

触发条件:
  - 本地模式
  - 精度评估通过（correctness passed）
  - speedup < 1.5x（或用户指定目标）

执行:
  1. init_workspace.py --op {op_name}（直接读 output/{op_name}/，已有 profiling）
  2. workflow.py run --op {op_name} --mode auto
     （完整流程: INIT→TAG→SCORE→ROUTE→SUGGEST→APPLY→BUILD→EVALUATE→COMPARE→UPDATE）
  3. 若 COMPARE 确认改善 → UPDATE 阶段触发 rule_update
  4. 最终打印对比: 优化前 speedup vs 优化后 speedup

失败处理: Advisor 任何阶段失败，降级到阶段11（总结），不阻塞主流程
```

**需在 cake.md 的 skills 列表中添加**: `code-performance-advisor`

---

## 八、实现优先级与文件改动清单

### 改动文件

| 文件 | 改动内容 | 优先级 |
|------|----------|--------|
| `agents/cake_evo.md` | 加入阶段0的 advisor_state.json 初始化、步骤4.5 AIC 协议、阶段2 PMR 协议 | P0 |
| `agents/cake.md` | skills 列表加 code-performance-advisor，加阶段10 | P1 |
| `workflow.py` | **无需改动**（利用 APPLY 暂停机制） | — |
| `subskills/rule_update.md` | **无需改动** | — |

### 实现顺序

1. **先实现 cake_evo.md 的 AIC 协议**（步骤4.5）— 核心交互逻辑
2. **再实现 PMR 协议**（阶段2）— 依赖 AIC 产出的 advisor_state.json
3. **最后实现 cake.md 的 full 模式**（阶段10）— 相对独立

### 断点续传说明

- `advisor_state.json` 的 `aic_status` 和 `pmr_status` 字段标记每步执行状态
- 恢复时：检查 `session_id` 是否存在 → 存在则 resume，不存在则重新 init
- PMR 恢复：检查 `rule_update_done` → true 则跳过，false 则从 PMR-0 重新判断

---

## 九、不需要改动的确认

以下组件经代码验证无需修改：

- `workflow.py` — APPLY 暂停机制天然支持 consult 模式，session resume 机制支持跨轮连续性
- `session_manager.py` — Session 隔离完整，不同 op 并行无冲突
- `init_workspace.py` — `--op` + `--overwrite` 参数已满足需求
- `rule_update.md` — 可独立调用，不依赖 session 上下文
- `subskills/suggest.md` / `deep_research.md` / `algorithm_redesign.md` — 按现有机制自动触发

---

*本文档为完整设计方案，可直接作为 cake_evo.md 改写的规格说明。*

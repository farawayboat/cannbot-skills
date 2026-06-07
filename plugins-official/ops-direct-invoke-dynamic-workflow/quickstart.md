# CANNBot Dynamic Workflow 快速入门

> 适用：Ascend C Kernel 直调算子开发——用 Claude Code **动态 Workflow** 一键跑完「环境检查→设计→串讲→开发→审查→修复→性能验收→汇报」全流程。

---

## 0. 这是什么

把原 CANNBot 的 Step 1-7 散文式编排，重写为一段 **640 行确定性 JS 脚本**：

- 用 `agent({ agentType })` 直接复用三个已注册的真实 Subagent（自带各自 skills）；
- 用 `schema` 让每个 worker 干完活直接返回结构化结果作门禁（取代脆弱的文本抠 JSON）；
- 用普通 JS 控制流驱动门禁 / 循环 / 回退（设计重试、串讲分支、设计问题回退、修复循环上限）。

实测：与精品手工算子代码（如早期 `abs_custom`）**同档性能**，一次调用 ~40 min 端到端跑完，产出代码 + 文档 + 性能数据齐全。详见 [`workflows/WORKFLOW.md`](./workflows/WORKFLOW.md)。

---

## 1. 环境前置

| 条件 | 说明 |
|------|------|
| CANN Toolkit | ≥ 9.0.0（配套关系查 [CANN Release Notes](https://www.hiascend.com/cann/document)） |
| NPU 设备 | Atlas A2/A3 系列、Ascend 910B/950PR 等 |
| Claude Code | 已安装并能启动 `claude` |
| 共享 skills | 安装时依赖原 `ops-direct-invoke-skills`（与原版相同） |

---

## 2. 安装

> **本纯净版只支持 Claude Code**。需要 OpenCode/Trae/Cursor 请用原版 `ops-direct-invoke`。

**首选：`install.sh` 脚本（一键）**

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd cannbot-skills/plugins-official/ops-direct-invoke-dynamic-workflow

bash install.sh                          # 安装到当前目录（项目级）
# 或
bash install.sh /path/to/your_project    # 安装到指定项目
# 或
bash install.sh --global                 # 全局安装（~/.claude/）
```

`install.sh` 会做四件事：
1. 把 `agents/{architect,developer,reviewer}.md` 软链到 `.claude/agents/`；
2. 把 `workflows/cannbot-ops-direct-invoke.js` 软链到 `.claude/workflows/`（这样 Workflow 工具能按**名字**发现）；
3. 把共享 skills 软链到 `.claude/skills/`（依赖父目录 `ops/`）；
4. 在项目根创建 `CLAUDE.md`（指向本仓库的 Workflow 用法）。

### 验证安装

```bash
ls .claude/agents/         # 应看到 3 个 ascendc-kernel-* .md
ls .claude/workflows/      # 应看到 cannbot-ops-direct-invoke.js
cat .claude/cannbot-manifest.json   # 安装清单
```

启动 `claude` 后任何会话里：
```
> 列出可用的 workflows
```
应能看到 `cannbot-ops-direct-invoke`。

---

## 3. 调用

### 方式 A：自然语言（推荐）

启动 `claude`，直接说：
```
> 用 Workflow 帮我开发一个 abs 算子，支持 float16，shape 主要是 [1,128]、[4,2048]、[32,4096]
```
CANNBot 会照此发起 Workflow 调用。

### 方式 B：显式按名字调用

```
> Workflow({
    name: "cannbot-ops-direct-invoke",
    args: {
      operator_name: "abs_custom",
      requirement: "支持 float16，shape [1,128]/[4,2048]/[32,4096]"
    }
  })
```

### 方式 C：按路径调用（无需先安装）

```
> Workflow({
    scriptPath: "ops-direct-invoke-dynamic-workflow/workflows/cannbot-ops-direct-invoke.js",
    args: { operator_name: "abs_custom", requirement: "..." }
  })
```

---

## 4. args 参数

```jsonc
{
  "operator_name": "abs_custom",          // 必填：算子名（= operators/<name>/ 目录名）
  "requirement":   "支持 float16，shape [1,128]/[4,2048]/[32,4096]", // 建议
  "workflows_dir": "ops-direct-invoke-dynamic-workflow/workflows",  // 可选：覆盖资源目录
  "operators_dir": "operators"            // 可选：覆盖算子输出根目录
}
```

- 缺 `operator_name` → 直接报错返回 `{ status: 'bad_args' }`。
- `requirement` 缺省时设计阶段会按算子名 + 既有环境推断（不推荐留空）。
- `workflows_dir` / `operators_dir` 仅在非默认安装位置才需要传。

---

## 5. 跑完会得到什么

### 产出物落盘

```
operators/<operator_name>/
├── CMakeLists.txt
├── README.md                              # 算子说明
├── run.sh                                 # 一键运行脚本
├── op_kernel/
│   ├── <op>_kernel.asc                    # Kernel 实现
│   └── <op>_tiling.h                      # Tiling 结构体
├── op_host/
│   ├── <op>.asc                           # Host + main
│   └── data_utils.h
├── op_extension/                          # PyTorch 扩展
│   ├── <op>_torch.cpp
│   ├── register.cpp
│   └── ops.h
├── scripts/
│   ├── gen_data.py / golden.py / verify_result.py / test_torch.py
└── docs/
    ├── environment.json                   # Phase 1
    ├── DESIGN.md + PLAN.md                # Phase 2
    ├── WALKTHROUGH.md                     # Phase 3（含 Architect 回应 / 仲裁）
    ├── REVIEW.md                          # Phase 5（含 7 维度评分）
    └── perf/round_NNN/                    # Phase 7（CSV + summary.txt）
```

### 返回值

```jsonc
{
  "operator": "abs_custom",
  "status":   "completed | review_not_passed | env_failed | npu_unavailable | ...",
  "verdict":  "PASS | PASS WITH NOTES | FAIL",
  "totalScore": 86,
  "codePath": "operators/abs_custom/",
  "walkthrough": { "blockers": 0, "discussions": 1, "suggestions": 2, "resolved": true },
  "perf": { "archived": true, "taskDuration": "...", "dominantPipeline": "...", "meetsTarget": true },
  "keyIssues": []
}
```

---

## 6. 各阶段做了什么（phase ↔ Step 1-7 对照）

| Phase | 对应原 Step | 角色（agentType） | 门禁判据（schema） |
|-------|------------|-------------------|---------------------|
| 环境检查 | Step 1 | 中立 agent | `allPassed` & `npuAvailable` |
| 架构设计 | Step 2 | architect | DESIGN + PLAN 双文件均存在（缺则重试，≤2 次） |
| 设计串讲 | Step 2.5 | developer → architect →（分歧则）中立仲裁 | 无阻塞/讨论 → 跳过；有遗留分歧 → 仲裁。严格 1 轮 |
| 算子开发 | Step 3 | developer | `codeFilesExist`；`hasDesignIssue` → 回退重设计（≤2 次） |
| 代码审查 | Step 4 | reviewer | `verdict / totalScore / mustFixCount` |
| 修复循环 | Step 5 | developer + reviewer | 仅 FAIL 触发，`while FAIL && round<3` |
| 性能验收 | Step 6 | developer | `perfDataArchived` |
| 完成汇报 | Step 7 | （JS 拼装，无额外 agent） | 返回结构化结果 |

---

## 7. 常见问题

**Q：跑到一半中断怎么办？**
返回结果带 `runId`。同会话内可：
```
> Workflow({ scriptPath: "...", resumeFromRunId: "wf_xxx" })
```
已完成的 agent 会从缓存取，从中断处继续。

**Q：性能验收阶段总采集 [32,4096]？**
默认采集 spec 内最大 shape 用于上板验证。要全采三 shape 请在 `requirement` 里说明，developer agent 会按需调整。

**Q：能不能跳过设计串讲？**
不能。串讲是质量关卡（Architect ↔ Developer），但只跑 1 轮、无阻塞/讨论级问题时会自动跳过回应与仲裁——开销很小。

**Q：什么时候用原版 `ops-direct-invoke`、不用本纯净版？**
- 想由 LLM 主控按散文流程自主推进、每步人工拍板 → 用原版。
- OpenCode/Trae/Cursor 用户 → 用原版（纯净版只支持 Claude Code）。
- 想一键自动跑完、要求确定性可复现 → 用本纯净版。

---

## 8. 与原版差异速览

| | 原版 `ops-direct-invoke` | 本纯净版 |
|---|---|---|
| 文件数 | 22 | 15 |
| 入口文档 | `AGENTS.md`（含 Step 1-7 全流程） + `quickstart.md` | `README.md` + `quickstart.md` |
| Prompt 源 | `workflows/task-prompts.md` | **已内联进 JS 脚本** |
| Hooks | `hooks/` 整目录注入 AGENTS.md | **去掉**（无需主控注入） |
| Plugin 包装 | `.claude-plugin/plugin.json` | **去掉** |
| install.sh | 适配 4 工具 + global/project，复杂 | **仅 Claude Code，简洁** |

详细去留依据见父目录原版与本仓库的目录对比。

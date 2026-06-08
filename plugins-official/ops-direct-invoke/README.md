# CANNBot · ops-direct-invoke

> **Ascend C Kernel 直调算子开发** — 从环境检查到性能验收的完整工程化交付。

本插件提供两种安装形态,**默认散文形态兼容所有下游 CLI**,**`--dynamic-workflow` 形态仅 Claude Code 可用**:

| | 散文形态(默认) | 动态 Workflow 形态(opt-in) |
|---|---|---|
| 编排方式 | LLM 主控按 `AGENTS.md` / `CLAUDE.md` 的 Step 1-7 散文自主推进 | 一段确定性 JS 脚本(`workflows/cannbot-ops-direct-invoke.js`)一次跑完 8 阶段 |
| 支持的 CLI | OpenCode / Claude Code / Trae(IDE/Plugin/CLI) / Cursor / Copilot | **仅 Claude Code** |
| 人工介入 | 任意 Step 可随时介入仲裁 | 全程脚本驱动,关键节点自动门禁;失败/暂停时回主线让用户决断 |
| 适用 | 单步细粒度调试、想看每一步推理 | 一行命令端到端跑完,要求确定性 / 可重入 |

两种形态**共用同一份** agent / skill / 工作流资源(`agents/`、`workflows/`),仅入口不同。

---

## 安装

```bash
# 默认散文形态(各 CLI)
bash init.sh                          # Project-level, OpenCode(默认 tool)
bash init.sh project claude           # Project-level, Claude Code(散文形态)
bash init.sh global claude            # Global-level,  Claude Code(散文形态)
bash init.sh project trae             # Project-level, Trae
bash init.sh project cursor           # Cursor
bash init.sh project copilot          # Copilot

# 启用动态 Workflow 形态(必须 tool=claude)
bash init.sh project claude --dynamic-workflow
bash init.sh global  claude --dynamic-workflow

# 帮助
bash init.sh --help
```

`init.sh` 完成后会输出 `cannbot-manifest.json`,其中 `"dynamic_workflow": true|false` 标记当前安装形态。

**误用拦截**:在非 Claude tool 上传 `--dynamic-workflow` 会直接 `exit 1` 并提示原因,不会做任何副作用安装。

---

## 调用

### 散文形态(默认)

启动对应 CLI(`claude` / `opencode` / IDE),自然语言告诉 CANNBot:

```
帮我开发一个 abs 算子,支持 float16,shape 主要是 [1,128]、[4,2048]、[32,4096]
```

CANNBot 会按 `AGENTS.md` / `CLAUDE.md` 的 Step 1-7 散文流程逐步推进。

### 动态 Workflow 形态(`--dynamic-workflow` 启用后)

启动 `claude`,任一会话里:

**按名字调用(推荐):**
```
Workflow({
  name: "cannbot-ops-direct-invoke",
  args: { operator_name: "abs_custom",
          requirement:   "支持 float16,shape [1,128]/[4,2048]/[32,4096]" }
})
```

**按脚本路径调用(始终可用):**
```
Workflow({
  scriptPath: "<plugin_root>/workflows/cannbot-ops-direct-invoke.js",
  args: { operator_name: "...", requirement: "..." }
})
```

**自然语言触发(CANNBot 会据此发起上面的调用):**
```
用 Workflow 跑一遍 abs_custom 算子开发,支持 float16,shape [1,128]/[4,2048]/[32,4096]
```

---

## 动态 Workflow 详细说明(`--dynamic-workflow` 形态)

### args

```jsonc
{
  "operator_name": "abs_custom",   // 必填:算子名(= operators/<name>/ 目录名)
  "requirement":   "支持 ...",     // 建议:算子需求描述
  "workflows_dir": "ops-direct-invoke/workflows", // 可选:覆盖工作流资源目录
  "operators_dir": "operators"     // 可选:覆盖算子输出根目录
}
```

- 缺 `operator_name` → 直接返回 `{status:'bad_args'}`,不进入任何 phase。
- `requirement` 缺省时,设计阶段会按算子名 + 既有设计/环境推断。

### 8 个 phase ↔ 散文 Step 1-7 对照

| Phase | 散文 Step | 角色(agentType) | 门禁 / 控制(schema 结构化判据) |
|---|---|---|---|
| 环境检查 | Step 1 | 中立 agent(跑脚本 + 读 environment.json) | `allPassed=false` → 终止;`npuAvailable=false` → 暂停上报 |
| 架构设计 | Step 2 | architect | `designExists && planExists`;否则提醒拆双文件重试(≤2 次) |
| 设计串讲 | Step 2.5 | developer → architect →(分歧时)中立仲裁 | 无阻塞/讨论 → 跳过回应;有遗留分歧 → 仲裁写入 WALKTHROUGH.md。严格 1 轮 |
| 算子开发 | Step 3 | developer | `hasDesignIssue` → 回退重设计(≤2 次);无代码产出 → 终止 |
| 代码审查 | Step 4 | reviewer | 解析 `verdict` / `totalScore` |
| 修复循环 | Step 5 | developer + reviewer | 仅 `FAIL` 触发;`while FAIL && round<3`;3 轮仍 FAIL → 暂停上报 |
| 性能验收 | Step 6 | developer | 校验 `perfDataArchived` |
| 完成汇报 | Step 7 | (JS 拼装,无额外 agent) | 返回判定 / 总分 / 代码路径 / 性能概要 / 关键问题 |

### 返回值

```jsonc
{
  "operator": "abs_custom",
  "status": "completed | review_not_passed | env_failed | npu_unavailable | design_failed | dev_failed | ...",
  "verdict": "PASS | PASS WITH NOTES | FAIL",
  "totalScore": 86,
  "codePath": "operators/abs_custom/",
  "walkthrough": { "blockers": 0, "discussions": 1, "suggestions": 2, "resolved": true },
  "perf": { "archived": true, "taskDuration": "...", "dominantPipeline": "...", "meetsTarget": true },
  "keyIssues": []
}
```

中间产物落盘到 `operators/<operator_name>/docs/`(`DESIGN.md` / `PLAN.md` / `WALKTHROUGH.md` / `REVIEW.md` / `perf/`),**与散文形态完全一致**——两种形态产出格式互通,可混合使用。

### 设计要点

- **复用真实 Subagent**:通过 `agent({ agentType: 'ascendc-kernel-architect', ... })` 直接调用已注册角色,自带各自 skills;不在脚本里粘角色定义,严格遵守「禁止改写 agent prompt」约束。
- **schema 结构化门禁**:每个 worker 干完活直接返回结构化对象(如 reviewer 返回 `{verdict, totalScore, ...}`),JS 据此判分支;不再起额外 reader agent 从自由文本抠 JSON。
- **可重入**:脚本内不调用 `Date.now()/Math.random()`,轮次用循环下标;支持 `Workflow({ resumeFromRunId })` 续跑。

---

## 目录结构

```
ops-direct-invoke/
├── README.md                      # 本文件
├── init.sh                        # 多 CLI 安装脚本(支持 --dynamic-workflow)
├── quickstart.md                  # 散文形态快速入门
├── AGENTS.md                      # 散文形态 Step 1-7 编排(LLM 主控)
├── .claude-plugin/                # Claude Code plugin 包装
├── hooks/                         # session-start hook(跨平台)
├── agents/                        # 3 个 Subagent(architect/developer/reviewer)
└── workflows/
    ├── cannbot-ops-direct-invoke.js   # 动态 Workflow JS 脚本(--dynamic-workflow 才暴露)
    ├── task-prompts.md                # 散文形态 Subagent 任务原文
    ├── development-guide.md           # 编码规范 + 审查清单
    ├── scripts/                       # verify_environment.sh / init_operator_project.sh / ...
    ├── templates/                     # DESIGN / PLAN / environment 模板
    └── references/                    # Reviewer 7 维度评分清单与最终轮交付件
```

---

## License

CANN-2.0(详见仓库根 LICENSE)。

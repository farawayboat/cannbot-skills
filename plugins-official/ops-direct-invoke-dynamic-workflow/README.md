# CANNBot · Dynamic Workflow 

> **Ascend C Kernel 直调算子开发的 Claude Code 动态 Workflow** — 一次调用，确定性跑完「环境检查 → 设计 → 串讲 → 开发 → 审查 → 修复 → 性能验收 → 汇报」全流程。

本仓库是 [`ops-direct-invoke`](https://gitcode.com/cann/cannbot-skills) 的**动态 Workflow 纯净版**：只保留 Workflow 链路实际需要的件，去掉散文式手动编排（Step 1-7 prose / hooks / 多工具 init / Plugin 包装）。

- 适合：想用一行 `Workflow({ ... })` 自动跑完算子开发流的用户。
- 不适合：想由 LLM 主控按 Step 1-7 散文流程自主推进、人工随时介入的用户（请使用原版 `ops-direct-invoke`）。

详细使用说明见 [`quickstart.md`](./quickstart.md)；Workflow 内部细节见 [`workflows/WORKFLOW.md`](./workflows/WORKFLOW.md)。

---

## 设计哲学

| | 原版 `ops-direct-invoke` | 本纯净版 |
|---|---|---|
| 主要驱动 | LLM 主控读 prose 自主决策 | 确定性 JS Workflow 脚本 |
| 调 Subagent | Task 工具 + 散文规则 S1-S4 | `agent({ agentType, schema })` 直接复用真实角色 |
| 安装 | `init.sh` 适配 4 个工具 + global/project | **仅 Claude Code**，`install.sh` 一键软链 |
| Plugin 包装 | `.claude-plugin/` + `hooks/` 一应俱全 | **去掉**，避免与 install.sh 双轨 |
| 编排文档 | `AGENTS.md` 含完整 Step 1-7 prose + `task-prompts.md` 原文 | **删去**（prompt 已内联进 JS 脚本） |
| 文件数 | 22 | **15**（13 核心 + README + quickstart + install.sh） |

> 删的不是「冗余」，是**手动流程专属的件**。Workflow 链路实际加载的件**一份没少**。

---

## 目录结构

```
ops-direct-invoke-dynamic-workflow/
├── README.md                              # 本文件
├── quickstart.md                          # 5 分钟上手
├── install.sh                             # 一键软链到 .claude/{agents,workflows}/
├── .gitignore
├── agents/                                # 3 个真实 Subagent（Workflow 经 agentType 复用）
│   ├── ascendc-kernel-architect.md
│   ├── ascendc-kernel-developer.md
│   └── ascendc-kernel-reviewer.md
└── workflows/
    ├── cannbot-ops-direct-invoke.js       # ★ 主交付物：8 phase 确定性状态机
    ├── WORKFLOW.md                        # 脚本用法文档（args / 调用方式 / phase↔Step）
    ├── development-guide.md               # 编码规范 + 审查清单（developer/reviewer 加载）
    ├── scripts/
    │   ├── init_operator_project.sh       # Phase 1 项目初始化
    │   ├── verify_environment.sh          # Phase 1 环境验证 → environment.json
    │   └── verify_cmake_config.py         # Reviewer 用：CMakeLists.txt 合规校验
    ├── templates/
    │   ├── design-template.md             # Architect 输出 DESIGN.md 的参考
    │   └── plan-template.md               # Architect 输出 PLAN.md 的参考
    └── references/
        ├── review-checklist.md            # Reviewer 7 维度评分清单
        └── review-final-round.md          # Reviewer 最终轮交付件 D1-D8
```

每个件**都被运行时实际加载**（agent 定义里直接引用，或 JS 脚本内引用），可独立 grep 验证。

---

## 安装

```bash
git clone <repo> && cd ops-direct-invoke-dynamic-workflow
bash install.sh                          # 安装到当前工作目录（项目级）
bash install.sh /path/to/your_project    # 安装到指定项目
```

`install.sh` 把 `agents/` 与 `workflows/` 软链到目标项目的 `.claude/agents/` 与 `.claude/workflows/`（同 Claude Code 标准发现路径），并依赖 `ops/` 目录下的共享 skills（与原版一致）。

详见 [`quickstart.md`](./quickstart.md)。

---

## 调用

```
Workflow({
  scriptPath: "ops-direct-invoke-dynamic-workflow/workflows/cannbot-ops-direct-invoke.js",
  args: { operator_name: "abs_custom", requirement: "支持 float16，shape [1,128]/[4,2048]/[32,4096]" }
})
```

或在自然语言里说：「**用 Workflow 跑一遍 abs_custom 算子开发**」，CANNBot 会照此发起调用。

安装后新会话也可按名字调：`Workflow({ name: "cannbot-ops-direct-invoke", args: {...} })`。

---

## 产出

- 落盘到 `operators/<operator_name>/`：`op_kernel/*.asc`、`op_host/*.asc`、`op_extension/*.cpp`、`CMakeLists.txt`、测试脚本、PyTorch 扩展。
- 文档到 `operators/<operator_name>/docs/`：`environment.json` → `DESIGN.md` + `PLAN.md` → `WALKTHROUGH.md` → `REVIEW.md` → `perf/round_NNN/`。
- 工作流结束返回结构化对象（`verdict / totalScore / codePath / perf / keyIssues`），并 `log` 出汇报摘要。

---

## License

MIT（与原 [`ops-direct-invoke`](https://gitcode.com/cann/cannbot-skills) 一致）。

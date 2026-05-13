# Model Infer Plugin 化迁移方案

## 目标

将当前 `model/teams/infer-model-optimize-team` 旧式 team 布局迁移到仓库现行的 plugin 化主线：

- `model/skills/` 保留为模型推理优化的共享原子 skills 包。
- `plugins-official/model-infer-optimize/` 作为用户安装和使用的应用 plugin。
- 端到端优化流程继续保留为 workflow skill，但通过 marketplace skills package 暴露给 Claude plugin 安装机制。
- `model-infer-analyzer`、`model-infer-implementer`、`model-infer-reviewer` 迁入 plugin-local `agents/`。
- `init.sh` 继续保留，用于 OpenCode / Trae / Cursor / standalone Claude 脚本安装兼容。

用户视角只安装一个应用 plugin：

```text
/plugin install model-infer-optimize@cannbot
```

内部由 marketplace 依赖自动带起：

```text
model-infer-optimize
├── model-infer-skills
└── model-infer-optimize-workflow
```

## 当前仓库惯例核对

对照当前 `_tmp_skills` 最新结构，已经落地的惯例如下：

| 惯例 | 当前样例 | 对 model infer 的要求 |
| --- | --- | --- |
| 共享 skills 通过 marketplace `category: "skills"` 暴露 | `ops-direct-invoke-skills`、`pypto-op-orchestrator-skills`、`torch-npugraph-ex-skills` | 新增 `model-infer-skills`，source 指向 `./model/skills` |
| 应用 plugin 放在 `plugins-official/` | `ops-direct-invoke`、`pypto-op-orchestrator`、`torch-compile` | 新增 `plugins-official/model-infer-optimize` |
| 应用 plugin 的 marketplace 条目用 `dependencies` 引入 skills 包 | `ops-direct-invoke -> ops-direct-invoke-skills` | `model-infer-optimize -> model-infer-skills + model-infer-optimize-workflow` |
| plugin 自身 metadata 放在 `.claude-plugin/plugin.json` | `plugins-official/ops-direct-invoke/.claude-plugin/plugin.json` | 新增同名 plugin.json，声明 agents 和 dependencies |
| subagent 放在 plugin-local `agents/` | `plugins-official/torch-compile/agents/torch-npugraph-ex.md` | 迁移 `model/agents/model-infer-*.md` |
| hooks 用 `hooks/hooks.json` + `run-hook.cmd` | `ops-direct-invoke`、`pypto-op-orchestrator`、`torch-compile` | 迁移旧 hooks，并补 `hooks.json`、`run-hook.cmd` |
| `AGENTS.md` 是 plugin/script install 入口约束，不宜放超重工作流 | `torch-compile` 偏路由，`ops-registry-invoke` 强制加载 workflow | model infer 的 `AGENTS.md` 改薄，重流程保留在 workflow skill |
| `workflow/SKILL.md` 目前只在 `ops-registry-invoke` 的脚本安装里成熟使用 | `ops-registry-invoke/init.sh` 手动 link `workflow/` | model infer 不应仅依赖非标准 `workflow/` 路径；workflow 需要作为 skills package 暴露 |

结论：**model infer 应采用“应用 plugin + 原子 skills 包 + workflow skills 包”的结构**。这样既符合当前 marketplace dependency 机制，又避免 workflow 只在脚本安装可见、plugin 安装不可见。

## 改造前结构

```text
model/
├── agents/
│   ├── model-infer-analyzer.md
│   ├── model-infer-implementer.md
│   └── model-infer-reviewer.md
├── skills/
│   ├── model-infer-fusion/
│   ├── model-infer-graph-mode/
│   ├── model-infer-kvcache/
│   ├── model-infer-migrator/
│   ├── model-infer-multi-stream/
│   ├── model-infer-parallel-analysis/
│   ├── model-infer-parallel-impl/
│   ├── model-infer-precision-debug/
│   ├── model-infer-prefetch/
│   ├── model-infer-runtime-debug/
│   └── model-infer-superkernel/
└── teams/
    └── infer-model-optimize-team/
        ├── AGENTS.md
        ├── hooks/
        │   ├── post_tool_use.py
        │   ├── pre_tool_use.py
        │   ├── subagent_stop.py
        │   └── time_reminder.py
        ├── init.sh
        ├── model-infer-optimize/
        │   ├── SKILL.md
        │   ├── scripts/
        │   └── templates/
        └── quickstart.md
```

问题：

- `model/teams` 已经偏离当前 `plugins-official` 主线。
- model infer 未出现在 `.claude-plugin/marketplace.json` 中，无法通过 `/plugin install` 使用。
- `package.json` 未包含 `model`，发布包中可能缺失 model skills。
- 旧 `init.sh` 会 clone `cann-recipes-infer` 到 team 目录，应用仓和 plugin 仓边界不清。
- workflow、agents、hooks 和共享 skills 混在旧 team 目录逻辑里，不利于后续 plugin 分仓。

## 改造后结构

```text
model/
└── skills/
    ├── model-infer-fusion/
    ├── model-infer-graph-mode/
    ├── model-infer-kvcache/
    ├── model-infer-migrator/
    ├── model-infer-multi-stream/
    ├── model-infer-parallel-analysis/
    ├── model-infer-parallel-impl/
    ├── model-infer-precision-debug/
    ├── model-infer-prefetch/
    ├── model-infer-runtime-debug/
    └── model-infer-superkernel/

plugins-official/
└── model-infer-optimize/
    ├── .claude-plugin/
    │   └── plugin.json
    ├── AGENTS.md
    ├── agents/
    │   ├── model-infer-analyzer.md
    │   ├── model-infer-implementer.md
    │   └── model-infer-reviewer.md
    ├── hooks/
    │   ├── hooks.json
    │   ├── post_tool_use.py
    │   ├── pre_tool_use.py
    │   ├── run-hook.cmd
    │   ├── subagent_stop.py
    │   └── time_reminder.py
    ├── init.sh
    ├── quickstart.md
    └── skills/
        └── model-infer-optimize/
            ├── SKILL.md
            ├── scripts/
            └── templates/
```

说明：

- `model/skills/` 只放可复用原子技能。
- `plugins-official/model-infer-optimize/skills/model-infer-optimize/` 放端到端 workflow skill。
- workflow skill 虽然物理上在应用 plugin 目录下，但需要在 marketplace 中作为 `model-infer-optimize-workflow` skills package 显式暴露。
- 用户仍然只安装 `model-infer-optimize` 应用 plugin，依赖由 marketplace 自动解析。

## 职责拆分

| 层级 | 位置 | 职责 |
| --- | --- | --- |
| 原子 skills | `model/skills/model-infer-*` | KVCache、并行、融合、图模式、精度/运行时调试等可复用能力 |
| workflow skill | `plugins-official/model-infer-optimize/skills/model-infer-optimize` | 阶段 0-5、确认点、progress.md、重试、验证门禁、subagent 调度规则 |
| primary 入口 | `plugins-official/model-infer-optimize/AGENTS.md` | 身份、触发边界、必须加载 workflow、路径策略、角色边界 |
| subagents | `plugins-official/model-infer-optimize/agents` | analyzer / implementer / reviewer 的职责、权限、输出契约 |
| hooks | `plugins-official/model-infer-optimize/hooks` | 角色越界保护、progress.md 读取约束、自验证和重试限制 |
| 脚本安装 | `plugins-official/model-infer-optimize/init.sh` | 非 Claude plugin 场景的分平台软链部署 |

## marketplace 改造

在 `.claude-plugin/marketplace.json` 新增三个条目。

### 1. 原子 skills 包

```json
{
  "name": "model-infer-skills",
  "description": "NPU 模型推理优化原子 Skills。覆盖框架适配、并行策略、KVCache/FA、融合算子、图模式、精度/运行时调试、多流、预取和 SuperKernel。",
  "source": "./model/skills",
  "strict": false,
  "version": "1.0.0",
  "author": {
    "name": "CANNBot"
  },
  "keywords": ["model-infer", "npu", "pytorch", "inference", "skills"],
  "category": "skills",
  "skills": [
    "./model-infer-migrator",
    "./model-infer-parallel-analysis",
    "./model-infer-parallel-impl",
    "./model-infer-kvcache",
    "./model-infer-fusion",
    "./model-infer-graph-mode",
    "./model-infer-precision-debug",
    "./model-infer-runtime-debug",
    "./model-infer-multi-stream",
    "./model-infer-prefetch",
    "./model-infer-superkernel"
  ]
}
```

### 2. workflow skills 包

```json
{
  "name": "model-infer-optimize-workflow",
  "description": "NPU 模型推理端到端优化 workflow skill。负责编排分析、实施、验证三类 Subagent 按阶段推进优化。",
  "source": "./plugins-official/model-infer-optimize/skills",
  "strict": false,
  "version": "1.0.0",
  "author": {
    "name": "CANNBot"
  },
  "keywords": ["model-infer", "workflow", "orchestrator"],
  "category": "skills",
  "skills": [
    "./model-infer-optimize"
  ]
}
```

### 3. 应用 plugin

```json
{
  "name": "model-infer-optimize",
  "source": "./plugins-official/model-infer-optimize",
  "description": "NPU 模型推理端到端优化 Plugin。含 workflow、分析/实施/验证 Subagent，覆盖并行、KVCache/FA、融合算子、图模式、多流、预取和 SuperKernel。",
  "version": "1.0.0",
  "author": {
    "name": "CANNBot"
  },
  "keywords": ["model-infer", "npu", "pytorch", "inference", "orchestrator"],
  "category": "development",
  "dependencies": [
    "model-infer-skills",
    "model-infer-optimize-workflow"
  ]
}
```

## plugin.json 改造

新增 `plugins-official/model-infer-optimize/.claude-plugin/plugin.json`：

```json
{
  "name": "model-infer-optimize",
  "description": "NPU 模型推理端到端优化 Plugin。含 workflow、分析/实施/验证 Subagent，覆盖并行、KVCache/FA、融合算子、图模式、多流、预取和 SuperKernel。",
  "version": "1.0.0",
  "author": {
    "name": "CANNBot"
  },
  "homepage": "https://gitcode.com/cann/cannbot-skills",
  "repository": "https://gitcode.com/cann/cannbot-skills",
  "license": "MIT",
  "dependencies": [
    "model-infer-skills",
    "model-infer-optimize-workflow"
  ],
  "agents": [
    "./agents/model-infer-analyzer.md",
    "./agents/model-infer-implementer.md",
    "./agents/model-infer-reviewer.md"
  ]
}
```

## AGENTS.md 策略

`AGENTS.md` 改为轻入口，不承载完整阶段流程。

建议保留内容：

- plugin 身份：NPU 模型推理优化 primary。
- 触发边界：PyTorch 模型推理优化、昇腾 NPU 适配、并行切分、KVCache/FA、融合算子、图模式、多流、预取、SuperKernel。
- 强制规则：端到端优化请求必须先加载 `/model-infer-optimize` workflow skill。
- 角色边界：primary 只做编排，不直接改模型代码；实施交给 implementer，验证交给 reviewer。
- 路径策略：目标应用仓来自用户输入、当前工作区或 `CANN_RECIPES_INFER_HOME`。

完整流程继续保留在 `skills/model-infer-optimize/SKILL.md`。

## init.sh 策略

`init.sh` 继续对齐现有官方 plugin 的脚本安装风格：

- 有 `INCLUDED_SKILLS` 白名单。
- 有 `INCLUDED_AGENT_PATTERN` 白名单。
- 安装共享 `model/skills` 中的原子 skills。
- 安装 plugin-local workflow skill：`skills/model-infer-optimize`。
- 安装 plugin-local agents。
- 安装 hooks。
- 生成或链接 `AGENTS.md` / `CLAUDE.md`。

需要注意：当前 `tests/unit/install/test-init-install.sh` 的技能路径检查默认优先查 `ops/`，再查 team-local skill 和 `workflow/`。model infer 引入 `model/skills` 后，建议同步扩展测试逻辑，允许 plugin installer 声明非 `ops` 的 shared skill root，或在 init.sh 中明确处理 `model/skills`。

## 应用仓路径策略

旧脚本会把 `cann-recipes-infer` clone 到 team 目录。迁移后不建议保留这个默认行为。

推荐查找顺序：

1. 用户明确给出的模型目录或仓库目录。
2. 当前工作区，如果具备 `models/`、`executor/`、`module/` 等 `cann-recipes-infer` 特征。
3. 环境变量 `CANN_RECIPES_INFER_HOME`。
4. 信息不足时询问用户。

这样能避免 plugin 仓和应用仓耦合，也方便后续 plugin 分仓。

## 迁移步骤

1. 新建 `plugins-official/model-infer-optimize/`。
2. 迁移 `model/agents/model-infer-*.md` 到 plugin-local `agents/`。
3. 迁移 `model/teams/infer-model-optimize-team/model-infer-optimize/` 到 plugin-local `skills/model-infer-optimize/`。
4. 迁移 hooks，并补齐 `hooks/hooks.json` 和 `hooks/run-hook.cmd`。
5. 新增 `.claude-plugin/plugin.json`。
6. 重写 `AGENTS.md` 为轻入口。
7. 重写 `init.sh`，兼容 OpenCode / Trae / Cursor / standalone Claude。
8. 更新 `quickstart.md`，同时描述 plugin 安装和脚本安装。
9. 更新 `.claude-plugin/marketplace.json`，新增 `model-infer-skills`、`model-infer-optimize-workflow`、`model-infer-optimize`。
10. 更新 `package.json` 的 `files`，加入 `model`。
11. 更新根 `README.md` 的快速开始、plugin 安装表和整体架构图。
12. 旧 `model/teams/infer-model-optimize-team` 先保留 deprecated 指针，待兼容期后删除。

## 兼容策略

第一阶段建议：

- `model/skills/` 保持不动。
- 新增 plugin 路径，不立即删除旧 team。
- 旧 team 的 README / quickstart 指向新 plugin，避免两套活跃工作流继续分叉。
- 不保留两个独立可编辑的 workflow 正本；旧路径只做迁移指引。

第二阶段：

- 确认 plugin 安装、脚本安装和文档都稳定后，删除 `model/agents/` 和 `model/teams/` 旧结构。

## 验证清单

静态验证：

```bash
bash tests/unit/install/test-init-install.sh
bash tests/unit/teams/test-structure.sh
bash tests/unit/teams/test-version.sh
bash tests/unit/skills/test-structure.sh
```

必要时同步调整测试：

- `test-init-install.sh` 需要识别 `model/skills` 作为共享 skill root。
- `test-version.sh` 需要能通过 marketplace dependency 解析 `model-infer-skills` 和 `model-infer-optimize-workflow`。

人工核对：

- marketplace 中 `model-infer-optimize` 的 dependencies 能解析到两个 skills 包。
- plugin.json 中 agents 路径存在。
- workflow skill 的 frontmatter 保持 `name: model-infer-optimize`。
- subagent frontmatter 引用的 `model-infer-*` skills 均在 `model-infer-skills` 中。
- `init.sh project opencode` 能安装原子 skills、workflow skill、agents。
- `init.sh project claude` 能安装等价组件和 hooks。
- README 不再把 `model/teams/infer-model-optimize-team` 作为主入口。

## 风险与注意事项

- Claude plugin 安装和脚本安装的暴露机制不同，不能只验证 `.claude/skills` 软链。
- 只把 workflow 放在 `workflow/SKILL.md` 或 plugin 内部目录，不足以保证 plugin 安装可见；必须通过 marketplace skills package 或当前 plugin 规范支持的 skills 声明暴露。
- 旧脚本自动 clone 应用仓会破坏 plugin / 应用分离，需要调整为路径发现或用户确认。
- 旧 team 和新 plugin 并存期间，workflow 正本必须只有一份，否则很快漂移。

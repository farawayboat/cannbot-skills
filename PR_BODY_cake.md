## 描述

**新特性**：`【CAKE2 cake】新增 plugins-community/collaborative-agent-kernel-evolver` —— 进化式 AscendC 算子生成 Team（仅 Vector 算子）。

含 3 个 Agent 与 19 个内置 Skill，覆盖「算子描述生成 → PyTorch 参考 → functional 转换 → AscendDSL baseline → DSL lowering 到 AscendC → 编译评估 →（可选）进化式多变体性能优化」全流程：

- `cake`（primary）：标准单算子生成主流程
- `cake-evo`（primary）：并行多变体进化优化
- `cake-partial`（subagent）：被 cake-evo 调度的半程生成子任务

自包含单插件（目录 `plugins-community/collaborative-agent-kernel-evolver/`，对齐 `ops-easyasc-dsl` 自包含形态），agents + skills + hooks 同根以保留紧耦合路径 `${CLAUDE_PLUGIN_ROOT}/skills/X`。复用 cannbot `ascendc-docs-search`（在插件内以 `cake-docs-search` 瘦版改编并标明来源）；同名技能 `code-review` / `docs-search` 已重命名为 `cake-*` 避免冲突。

## 关联的Issue

关联 Issue #<填你的 Issue 编号>

## 测试

- **L1 结构门禁 `skill_validator.py`**：19 skills + 3 agents **0 error**（warn-only：6× S-CON-05、2× S-CON-06「缺错误处理章节」，不阻断）
- **`tests/run-tests.sh --fast`**：10 项全过（初次 `test-line-endings` 报 6 个 CRLF 文件，均为插件内 vendored 外部文档，已全部转 LF，复跑 PASS）
- **`infra/cannbot-skill-reviewer`（判例法质量评分）**：19 skills 全部 **Blocking findings: 0**；综合评分区间 43.8–80.8/100（5 CONDITIONAL / 14 REJECT，均为质量建议性扣分，无硬阻塞）。主要扣分维度：验证证据、边界条件覆盖、检查点设计。

## 文档更新

- 新增 `plugins-community/collaborative-agent-kernel-evolver/`（含 README / docs / tests）
- 根 `.claude-plugin/marketplace.json` 注册 cake（source `./plugins-community/collaborative-agent-kernel-evolver`，category development）
- 更新根 `CHANGELOG.md`（2026-06-02 条目）

## 类型标签

- [x] 🌟 新特性

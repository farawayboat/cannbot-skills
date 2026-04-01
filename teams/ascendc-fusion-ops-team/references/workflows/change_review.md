# 系统变更审查协议

所有对系统核心文件的变更必须经 architect 审查。

**受保护路径**：见 `scripts/fusion_ops/hooks/protected_paths.conf`（单一数据源）。pre-commit hook 和本文档均从该文件获取受保护路径列表，新增/删除路径只需修改该配置文件。

**例外路径**（无需审查）：`output/`、`logs/`、`reviews/`（审查记录本身）、`scripts/driver/`（已废弃）、`scripts/experiment/experiment.json`（实验清单）、`ops-*` 仓库下的算子代码

**流程**：
1. 变更完成后，获取 staged files 的 git diff
2. 读取 `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` § 架构审查模板，调度 architect，传入实际 diff
3. Architect 从 5 个维度审查：过拟合、全局一致性、隐性回归、技术正确性、简洁性
4. 按结果执行：APPROVE → 提交；ISSUES_FOUND → 修复后重新审查

**用户覆盖**：用户可在 ISSUES_FOUND 后决定是否接受建议。

**Pre-commit 强制**：`scripts/fusion_ops/hooks/pre-commit`（通过 `core.hooksPath` 生效）从 `protected_paths.conf` 动态加载受保护路径，检查 `reviews/` 目录下是否有近 2 小时内的 APPROVE 记录。`procedure_guard.py` 阻止 `--no-verify` 绕过。

# Skill 入库审查 Rubric

本 Rubric 参考 `model-agent/ascend-skills-eval` 的九维评分思路，并结合 CANNBot 已有 `tests/lib/skill_validator.py`、`docs/STANDARDS.md` 和 PR 入库场景做了适配。

## 评分维度

| # | 维度 | 权重 | 合格标准 |
|---|------|-----:|----------|
| 1 | Frontmatter 质量 | 8 | `name`、`description`、`license` 清晰；命名 kebab-case；描述包含做什么、何时触发、关键能力 |
| 2 | 工作流清晰度 | 15 | 有可执行步骤；步骤有输入、处理、输出；不会让执行者猜流程 |
| 3 | 边界条件覆盖 | 10 | 明确失败、缺失输入、环境不可用、fallback、回滚或降级路径 |
| 4 | 检查点设计 | 7 | 写操作、风险操作、范围扩大、模式切换前有用户确认或人工复核点 |
| 5 | 指令具体性 | 15 | 命令、路径、格式、参数、输出模板具体；避免“适当处理”等模糊表达 |
| 6 | 资源整合度 | 5 | `references/`、`scripts/`、`assets/` 路径有效；大段知识放入 references 渐进披露 |
| 7 | CANNBot 架构适配性 | 15 | 放在合适领域目录；遵守单一职责；能与现有 `ops`、`model`、`graph`、`infra` 分层协同 |
| 8 | 领域可信度与安全边界 | 10 | 技术事实来自 CANN 官方、仓库内规范或用户提供材料；不越权读写，不引入未知网络/依赖风险 |
| 9 | 验证证据 | 15 | 给出本地门禁、行为测试、ST 评测、NPU 实测或 dry-run 证据；说明未验证项 |

## 结论阈值

| 结论 | 条件 |
|------|------|
| `PASS` | 无自动门禁 `error`，总分 >= 80，且关键维度无明显低分 |
| `CONDITIONAL` | 无自动门禁 `error`，总分 70-79，或存在需要修改的重要 warning |
| `REJECT` | 有自动门禁 `error`，总分 < 70，或存在安全/可信源硬伤 |

## 阻塞项

出现以下任一情况应直接给 `REJECT`：

- `tests/lib/skill_validator.py` 输出 `error`
- `SKILL.md` 缺少 frontmatter 或正文为空
- `name` 与目录名不一致
- `description` 无触发条件，且未显式设置 `disable-model-invocation: true`
- skill 声称可完成硬件、API、性能或精度结论，但没有可信来源或验证路径
- 要求执行未知外部脚本、安装未知依赖、上传本地文件或读取凭据
- 把多个职责混在一个 skill 内，无法判断边界和触发条件

## 建议审查命令

单个 skill 审查：

```bash
python infra/skill-reviewer/scripts/review_skill.py <path-to-skill-or-dir>
```

只看现有硬性门禁：

```bash
python tests/lib/skill_validator.py validate-skill <path-to-SKILL.md>
```

全仓快速门禁：

```bash
bash tests/run-tests.sh --fast
```

若 skill 涉及真实 NPU、CANN、torch_npu、性能或精度结论，还需要补充对应环境命令或标记为 `dry_run`。

## 报告要求

报告必须包含：

- 审查对象：skill 名称、路径、来源
- 入库结论：`PASS` / `CONDITIONAL` / `REJECT`
- 总分和九维分
- 自动门禁输出摘要
- 必须修复项和非阻塞建议
- 已运行的验证命令、结果、未验证项

不要只给“整体不错”这类泛化评价；每条意见都应指向具体文件、章节或规则。

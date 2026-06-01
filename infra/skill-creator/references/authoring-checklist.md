# 编写与验收检查清单

读取时机：实际落文件前后读取，用于检查 CANNBot Skill 是否可进入 PR。

## Frontmatter

- `name` 与目录名一致，使用 kebab-case，不超过规则阈值。
- `description` 同时说明“做什么、何时触发、关键能力”。
- 面向用户触发的 skill，description 必须出现触发条件，例如“当用户需要...”。
- 技术类或算子类 skill，description 至少包含一个领域关键词，如 `算子`、`Ascend`、`NPU`、`测试`、`调试`、`性能`。
- 使用 `license: CANN-2.0`，与仓库现有新增 skill 保持一致。

## SKILL.md 正文

必须回答：

1. 这个 skill 的单一职责是什么？
2. 输入来自哪里？
3. 执行步骤是什么？
4. 每一步的输出是什么？
5. 什么时候停止、询问用户或标记 blocked？
6. 需要读取哪些 references？
7. 最后如何验证？

建议结构：

```markdown
# <Skill Title>

## 核心原则

## 输入识别

## 工作流程

### Step 1：...

## 错误处理

## 输出格式

## 参考资料
```

## References

适合放入 references 的内容：

- profile 矩阵
- 长检查表
- API 细节
- 多框架差异
- 案例库
- 大段模板

不适合放入 references 的内容：

- 与 skill 无关的背景文章
- README 式介绍
- 与 `SKILL.md` 重复的流程描述

## Scripts

只有在满足全部条件时新增脚本：

- 操作可重复且确定性强
- 由模型每次手写容易出错
- 能在本地运行代表性测试
- 不需要未知网络、未知权限或隐式环境破坏

脚本型 skill 必须在 `SKILL.md` 中写清命令、参数、输出和失败处理。

## Assets

只有当文件会被复制、生成或作为产物模板使用时才新增 assets。纯说明文档不要放 assets。

## 写操作检查点

以下动作前要确认范围或给出清晰说明：

- 修改多个目录或跨领域移动 skill
- 创建远端 Issue/PR/评论
- 运行会改写大量文件的格式化、生成或清理命令
- 引入新依赖、网络访问或硬件实测要求

## 验证命令

单 skill 门禁：

```bash
python tests/lib/skill_validator.py validate-skill <path-to-skill>/SKILL.md
```

治理 reviewer：

```bash
python infra/cannbot-skill-reviewer/scripts/review_skill.py <path-to-skill>
```

全仓快速测试：

```bash
bash tests/run-tests.sh --fast
```

## PR 就绪标准

- 自动门禁无 `error`。
- reviewer 结论至少为 `CONDITIONAL`，且阻塞项已清零。
- `CHANGELOG.md` 已记录新增能力。
- 用户可直接触发的 skill 已补 `docs/skills-usage.md`。
- 最终说明列出未验证项，不夸大能力。

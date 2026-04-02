# CANN Agent 开发平台 - 待办事项

## 高优先级

- [x] 确定 teams 目录结构（已选择 teams/）
- [ ] 用 Skills 加速项目维护（参考 OpenAI 实践）
  - [ ] 创建 code-change-verification skill：代码变更时自动运行格式化、lint、类型检查、测试
  - [ ] 创建 docs-sync skill：审计文档与代码的一致性
  - [ ] 创建 pr-draft-summary skill：任务完成后自动生成分支名、PR标题和描述草稿
  - [ ] 创建 release-review skill：发布前对比上一版本，检查兼容性和回归问题
  - [ ] 优化现有 skill 的 description 字段，明确触发条件和适用场景
  - [ ] 将机械性操作下沉到 scripts/，让模型专注于解读和判断
  - [ ] 支持双语
- [ ] 建立测试和评测体系
- [ ] 细化 skill-creator 使用流程
- [ ] 给 agent teams 增加短期 memory 机制
- [ ] 优化 teams 的体验，中断开发时能稳定进入子 agent 工作
- [ ] 优化 operator agent teams 的工作效果，将开发日志和问题解决日志分开
- [ ] 优化 operator agent teams，优化需求分析输出件格式，将算子设计和测试设计并行
- [x] 编写算子生成工程手册（参考飞书文档）- 已完成 docs/CANNBot算子生成工程实践.md
- [ ] 需求分析阶段输出标准接口文档，使详细设计和 ST 设计可并行
- [ ] 将开发日志中的进度记录和详细问题分离（PROGRESS.md + ISSUES.md）
- [ ] 增加 git worktree 管理能力，支持多算子并行开发
- [ ] 增加性能优化/功能拓展的开发流程（区别于全新算子开发）

## 中优先级

- [ ] 优化穿刺的任务格式，动态决定
- [ ] 文档模板建一个新的skill
- [ ] 自定义算子功能补充ACLNN.md、example，ACLNN接口默认开发
- [ ] 定义具体的评测指标和方法
- [ ] 建立代码质量检查流程
- [ ] 统一直调和自定义算子开发的文档命名风格
- [x] 创建开发工具和脚本（init_skill.py, package_skill.py）- 已完成 init_dev.py
- [ ] 正式发布时删除各个 agent 和 skill 中的修改记录
- [ ] 在 SDD 开发流程中，建立 ST 开发与测试设计的连接

## 低优先级

- [ ] 完善文档和示例
- [ ] 建立持续集成流程

## 外部资源

- [OpenCode 文档](https://opencode.ai)
- [Python PEP 8](https://peps.python.org/pep-0008/)
- [Superpowers](https://github.com/obra/superpowers)
- [Oh My Openagent](https://github.com/code-yeongyu/oh-my-openagent)
- [Every Claude Code](https://github.com/affaan-m/everything-claude-code)
- [OpenAI 官方博客：用 Skills 加速开源项目维护](https://mp.weixin.qq.com/s/xiGwSmmJiUK4C8FqPWkiXw) - Skills 加速项目维护的最佳实践

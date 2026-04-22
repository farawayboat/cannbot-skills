# CANN Agent 开发平台 - 待办事项

## 高优先级

- [x] 确定 teams 目录结构（已选择 teams/）
- [ ] 集成白盒测试到开发流程
- [ ] 给穿刺增加重试机制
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
- [x] 优化 operator agent teams 的工作效果，将开发日志和问题解决日志分开
- [ ] 优化 operator agent teams，优化需求分析输出件格式，将算子设计和测试设计并行
- [ ] 优化 ops-registry-invoke 迭代流程，正常迭代结果无需用户审批，自动进入下一迭代
- [x] 编写算子生成工程手册（参考飞书文档）- 已完成 docs/CANNBot算子生成工程实践.md
- [x] 需求分析阶段输出标准接口文档，使详细设计和 ST 设计可并行
- [ ] 增加 git worktree 管理能力，支持多算子并行开发
- [x] 增加性能优化的开发流程（区别于全新算子开发）- 已完成 ops/teams/ops-perf-optimize
- [ ] 增加功能拓展的开发流程（区别于全新算子开发）
- [ ] 开发完成后修改方案或代码时，增加设计事项一致性检查

## 中优先级

- [ ] 优化穿刺的任务格式，动态决定
- [ ] 文档模板建一个新的skill
- [x] 自定义算子功能补充ACLNN.md、example，ACLNN接口默认开发
- [ ] 定义具体的评测指标和方法
- [ ] 建立代码质量检查流程
- [ ] 统一直调和自定义算子开发的文档命名风格
- [x] 创建开发工具和脚本（init_skill.py, package_skill.py）- 已完成 init_dev.py
- [ ] 正式发布时删除各个 agent 和 skill 中的修改记录
- [x] 在 SDD 开发流程中，建立 ST 开发与测试设计的连接

## 低优先级

- [ ] 完善文档和示例
- [ ] 建立持续集成流程

## 基于 Claude Code 仓库分析的建设建议

### 元数据驱动架构（P0）

- [ ] 建立 metadata/ 目录统一管理 Skill/Agent/Team 元数据快照
- [ ] 创建 skills_snapshot.json - 技能模块元数据
- [ ] 创建 agents_snapshot.json - Agent 元数据
- [ ] 创建 teams_snapshot.json - 团队配置元数据
- [ ] 实现元数据加载与查询脚本（index.py）

### 状态追踪（P0）

- [ ] 为每个 Skill/Agent 增加 status 字段（experimental/active/deprecated）
- [ ] 实现状态可视化和查询能力

### 路由匹配（P1）

- [ ] 实现 route_prompt() 功能 - 根据用户输入智能匹配最相关的 skills
- [ ] 优化 Skill 触发条件和适用场景识别

### 技能审计机制（P1）

- [ ] 创建 skill_audit.py - 技能完整性审计
- [ ] 创建 coverage_report.py - 覆盖率报告
- [ ] 创建 quality_metrics.py - 质量指标统计

### 查询引擎（P2）

- [ ] 构建多维度知识查询系统（按领域/阶段/角色）
- [ ] 实现摘要渲染能力

### 插件扩展机制（P2）

- [ ] 设计插件注册中心（registry.py）
- [ ] 建立插件市场索引（marketplace.json）
- [ ] 支持第三方 Skill 注册和加载

### Agent 记忆系统（P3）

- [ ] 实现会话记忆 - 跨任务上下文保持
- [ ] 实现项目记忆 - 项目级知识积累
- [ ] 实现用户偏好记忆 - 个性化工作流

### 多模态 Agent 协作（P3）

- [ ] 支持管道模式（Agent A → Agent B → Agent C）
- [ ] 支持竞争模式（多 Agent 并行解决同一问题）
- [ ] 支持审查模式（开发 Agent + 审查 Agent 协同）

### 远程 Agent 网络（P3）

- [ ] 支持跨机器 Agent 调度
- [ ] 实现资源池化管理
- [ ] 实现负载均衡

## 外部资源

- [OpenCode 文档](https://opencode.ai)
- [Python PEP 8](https://peps.python.org/pep-0008/)
- [Superpowers](https://github.com/obra/superpowers)
- [Oh My Openagent](https://github.com/code-yeongyu/oh-my-openagent)
- [Everything Claude Code](https://github.com/affaan-m/everything-claude-code)
- [OpenAI 官方博客：用 Skills 加速开源项目维护](https://mp.weixin.qq.com/s/xiGwSmmJiUK4C8FqPWkiXw) - Skills 加速项目维护的最佳实践

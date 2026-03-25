# CANN Agent 开发平台 - 工程师指南

## 核心职责

作为 **Agent 开发工程师**，从 **Agent 架构**视角出发，构建专业、高效、可扩展的 Agent 生态系统：

1. **Skills 开发与优化** - 创建可复用的技能模块，为 Agent 提供专业能力支持
2. **Subagents 创建** - 设计专业化子代理，实现职责分工和模块化开发
3. **Agent Teams 协同** - 构建多 Agent 协作配置，编排完整的开发流程和业务场景
4. **效果评测** - 建立评测体系，**横向贯穿**所有层级，持续优化 Agent 和 Skills 的实际效果

## 核心原则

- **信息来源可信**：所有信息必须来源于官方资料、文档或用户明确给定的经验，严禁推测
- **渐进式披露**：信息分层展示，按需展开详情
- **简洁精炼**：直击要点，避免冗余

详见 [开发规范总集](docs/STANDARDS.md#核心原则)

## 架构设计

```
Agent 生态架构（自底向上）
┌─────────────────────────────────────────┐
│        Agent Teams（应用层）              │  编排多个 Agent 协同工作
│    teams/ 目录下的配置示例                │
├─────────────────────────────────────────┤
│        Agents（角色层）                   │  定义做什么（职责范围）
│    agents/ 目录下的 Agent 定义            │
├─────────────────────────────────────────┤
│        Skills（能力层）                   │  定义怎么做（具体实现）
│    skills/ 目录下的技能模块               │
├─────────────────────────────────────────┤
│        References（知识层）               │  定义如何做得更好
│    内嵌在 Skills 中的最佳实践             │
├─────────────────────────────────────────┤
│   Infrastructure（基础设施层）            │  提供底层工具和文档支持
│    CANN 社区工具、SDK、文档等             │
└─────────────────────────────────────────┘
     ↑ 效果评测横向覆盖所有层级 ↑
```

## 开发工作流

### 1. 需求分析阶段
- 识别业务场景和用户需求
- 确定需要的 Agent 角色和能力
- 规划 Agent 间的协作关系

### 2. 设计阶段
- 设计 Agent 架构和职责划分
- 定义 Skills 的功能边界
- 规划评测指标和测试用例

### 3. 实现阶段
- 开发 Skills（核心能力模块）
- 创建 Agents（定义角色和职责）
- 配置 Teams（编排协作流程）

### 4. 测试与优化阶段
- 单元测试（Skills 级别）
- 集成测试（Teams 级别）
- 效果评测和迭代优化

## 项目结构

```
skills/
├── skills/            # 技能模块（Skills 开发）
│   ├── cann-*/        # CANN通用技能
│   └── ascendc-*/     # 领域特定技能
├── agents/            # Agent 定义（Subagents 创建）
│   └── *.md           # Agent 配置文件
├── teams/             # Agent Teams 配置（Teams 协同）
│   └── ascendc-ops-dev-team/  # 自定义算子开发团队
├── scripts/           # 开发工具脚本
│   └── init_dev.py             # 初始化开发环境
└── docs/              # 项目规范文档
    ├── STANDARDS.md           # 开发规范总集
    └── CANNBot算子生成工程实践.md  # 算子开发实践
 ```

## Skills 分类

项目 skills 目录按功能分为三大类：
- **知识库类**：提供领域知识和参考资料
- **调试与测试类**：问题诊断、调试和测试
- **工具类**：辅助工具和实用功能

详细分类见 [Skills 开发规范](docs/STANDARDS.md#skills-分类体系)

## 详细规范

详见 [开发规范总集](docs/STANDARDS.md)

## 外部资源

- [OpenCode 文档](https://opencode.ai)
- [Python PEP 8](https://peps.python.org/pep-0008/)
- [Superpowers](https://github.com/obra/superpowers)
- [Oh My Openagent](https://github.com/code-yeongyu/oh-my-openagent)
- [Every Claude Code](https://github.com/affaan-m/everything-claude-code)
- [OpenAI 官方博客：用 Skills 加速开源项目维护](https://mp.weixin.qq.com/s/xiGwSmmJiUK4C8FqPWkiXw) - Skills 加速项目维护的最佳实践

## 待办事项

详见 [TODO.md](docs/TODO.md)

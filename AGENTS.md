# CANN Agent 开发平台 - 工程师指南

## 核心职责

作为 **Agent 开发工程师**，从 **Agent 架构**视角出发，构建专业、高效、可扩展的 Agent 生态系统：

1. **Skills 开发与优化** - 创建可复用的技能模块，为 Agent 提供专业能力支持
2. **Subagents 创建** - 设计专业化子代理，实现职责分工和模块化开发
3. **Agent Teams 协同** - 构建多 Agent 协作配置，编排完整的开发流程和业务场景
4. **效果评测** - 建立评测体系，**横向贯穿**所有层级，持续优化 Agent 和 Skills 的实际效果

## 核心原则

开发 Skills、Agents、Teams 时遵循以下原则：

### 1. 信息来源可信

技术信息必须来自可信源，禁止编造：
- **可信来源**：CANN 官方文档、[社区代码仓](https://gitcode.com/cann)、CANN 安装路径下的文件、用户明确提供
- **禁止行为**：编造 API/参数、推测未验证的行为
- **不确定时**：明确标注，引导用户验证

### 2. 渐进式披露

模块设计分层，按需展开：
- SKILL.md/AGENT.md 只写核心内容
- 详细参考放 references/ 目录
- 用户需要时再深入

### 3. 简洁精炼

输出直击要点：
- 先给结论，再说原因
- 使用列表、表格等结构化表达
- 一个段落只讲一个要点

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

## 项目结构

```
skills/
├── skills/            # 技能模块（Skills 开发）
│   ├── cann-*/        # CANN通用技能
│   └── ascendc-*/     # 领域特定技能
├── agents/            # Agent 定义（Subagents 创建）
│   └── *.md           # Agent 配置文件
├── teams/             # Agent Teams 配置（Teams 协同）
│   ├── ascendc-ops-dev-team/        # 自定义算子开发团队
│   └── ascendc-ascendc-fusion-ops-team/     # 融合算子开发团队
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

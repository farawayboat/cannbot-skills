# CANNBot Skills

## 项目概述

### 项目定位

**CANNBot** 是面向CANN开发的智能体技能体系，本仓库提供 Skills、Agents、Teams 三层架构，目前已覆盖 Ascend C 算子直调和 PyPTO 算子开发两大场景。

### 项目架构

```
skills/
├── skills/                          # 技能模块（Skills 层）
│   ├── ascendc-*/                   #   Ascend C 相关技能
│   ├── pypto-*/                     #   PyPTO 算子开发技能
│   └── ops-*/                       #   通用算子技能
├── agents/                          # Agent 定义（Agents 层）
│   ├── ascendc-*/                   #   Ascend C Agent
│   └── pypto-*/                     #   PyPTO Agent
├── teams/                           # 多 Agent 协同（Teams 层）
│   ├── ops-direct-invoke/           #   Ascend C 直调开发场景
│   └── pypto-op-orchestrator/                #   PyPTO 算子开发场景
├── docs/                            # 项目规范文档
└── tests/                           # 自动化测试
```

### 目标用户

- CANN 社区开发者
- Ascend C / PyPTO 算子开发者
- 希望借助 AI Agent 提升开发效率的工程师

## 快速开始

### Ascend C 算子开发

```bash
git clone https://gitcode.com/cann/skills.git
cd skills/teams/ops-direct-invoke
bash init.sh project opencode   # OpenCode 用户
bash init.sh project claude     # Claude Code 用户
```

详见 [teams/ops-direct-invoke/quickstart.md](teams/ops-direct-invoke/quickstart.md)

### PyPTO 算子开发

```bash
cd skills/teams/pypto-op-orchestrator
bash init.sh project opencode
```

详见 [teams/pypto-op-orchestrator/quickstart.md](teams/pypto-op-orchestrator/quickstart.md)

### 手动安装

仅需将 skills/ 和 agents/ 链接到 IDE 配置目录：

```bash
# OpenCode 用户
mkdir -p .opencode && ln -s ../skills .opencode/skills && ln -s ../agents .opencode/agents
# Claude Code 用户：将 .opencode 替换为 .claude
```

## 逻辑架构

项目采用 **Teams → Agents → Skills** 三层架构：

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  TEAMS（场景编排层）                                                         │
│  ┌───────────────────────┐  ┌───────────────────────┐                       │
│  │  ops-direct-invoke    │  │  pypto-op-orchestrator         │                       │
│  │  Ascend C 算子开发     │  │  PyPTO 算子开发        │                       │
│  └──────────┬────────────┘  └──────────┬────────────┘                       │
├─────────────┼───────────────────────────┼───────────────────────────────────┤
│             ▼                           ▼                                   │
│  AGENTS（执行角色层）                                                        │
│                                                                             │
│  Ascend C:                              PyPTO:                              │
│    architect · reviewer                   orchestrator · analyst            │
│    kernel-developer · kernel-reviewer     developer · perf-tuner            │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  SKILLS（能力层）                                                            │
│                                                                             │
│  ┌ 知识库 ─────────────────────┐  ┌ 工程模板 ──────────────────────┐        │
│  │ npu-arch · tiling-design    │  │ direct-invoke-template         │        │
│  │ api-best-practices          │  │ registry-invoke-to-direct      │        │
│  │ ops-precision-standard      │  │ golden-generate                │        │
│  └─────────────────────────────┘  └────────────────────────────────┘        │
│  ┌ 开发 ───────────────────────┐  ┌ 调试与测试 ───────────────────┐        │
│  │ op-design · op-develop      │  │ precision-debug · runtime-debug│        │
│  │ api-explore · intent-       │  │ ops-profiling · env-check      │        │
│  │ understand · op-perf-tune   │  │ ut-develop · st-design         │        │
│  └─────────────────────────────┘  │ code-review · whitebox-design  │        │
│                                   └────────────────────────────────┘        │
╚═══════════════════════════════════════════════════════════════════════════════╝
```

> 标注 ⬆ 的组件在规划中，后续会在社区上线

## Skills 技能库

### Ascend C 算子开发

| Skill | 功能 |
|-------|------|
| **ascendc-api-best-practices** | API 使用最佳实践 |
| **ascendc-npu-arch** | NPU 架构知识、芯片型号映射 |
| **ascendc-docs-search** | API 文档索引 + 在线搜索 |
| **ascendc-env-check** | NPU 设备查询、CANN 环境检测 |
| **ascendc-tiling-design** | Tiling 设计方法论，按算子类别分类 |
| **ascendc-precision-debug** | 精度调试与症状速查 |
| **ascendc-runtime-debug** | 运行时错误调试，错误码解析 |
| **ascendc-ut-develop** | UT 开发与覆盖率增强 |
| **ascendc-st-design** | ST 用例设计，aclnn 接口测试 |
| **ascendc-code-review** | 代码检视规则，5 大类别规范 |
| **ascendc-task-focus** | 长任务聚焦，防止"迷失在中间" |
| **ascendc-whitebox-design** | 白盒测试方案设计 |
| **ascendc-direct-invoke-template** | Kernel 直调工程模板 |
| **ascendc-registry-invoke-to-direct-invoke** | 注册调用算子转 kernel 直调 |
| **ops-profiling** | NPU 性能采集与分析，CSV 指标解读、瓶颈定位 |
| **ops-precision-standard** | 算子精度标准，按 dtype 分类提供 atol/rtol 精度比对标准 |

### PyPTO 算子开发

| Skill | 功能 |
|-------|------|
| **pypto-intent-understand** | 需求理解与算子规格提取 |
| **pypto-api-explore** | API 探索与可行性分析 |
| **pypto-op-design** | 算子设计方案生成 |
| **pypto-golden-generate** | Golden 参考实现生成（纯 PyTorch） |
| **pypto-op-orchestratorelop** | 算子代码实现与调试 |
| **pypto-precision-debug** | 精度问题诊断与修复 |
| **pypto-precision-compare** | 精度中间结果对比分析 |
| **pypto-op-perf-tune** | 算子性能调优 |

## Agents

### Ascend C

| Agent | 角色 |
|-------|------|
| **ascendc-ops-architect** | 算子架构师，需求分析与方案设计 |
| **ascendc-ops-reviewer** | 代码检视，快速 / 完整两种模式 |
| **ascendc-kernel-architect** | Kernel 直调架构师 |
| **ascendc-kernel-developer** | Kernel 直调开发、编译、测试 |
| **ascendc-kernel-reviewer** | Kernel 直调代码评审 |

### PyPTO

| Agent | 角色 |
|-------|------|
| **pypto-op-orchestrator** | 编排 Agent，驱动完整开发流程 |
| **pypto-op-analyst** | 需求分析、Golden 生成、方案设计 |
| **pypto-op-orchestratoreloper** | 算子实现、精度调试 |
| **pypto-op-perf-tuner** | 性能分析与调优 |

## 测试

```bash
cd tests && python -m pytest
```

## 许可证

本项目遵循华为 CANN 社区许可协议，详见 [LICENSE](LICENSE)。

## 免责声明

感谢您关注 CANNBot Skills 项目！

1. 本仓库处于 **experimental** 阶段，内容仅供参考，建议在测试环境充分验证后再用于生产场景。
2. 由于技术快速迭代，部分内容可能已过时，如发现问题欢迎提 Issue。

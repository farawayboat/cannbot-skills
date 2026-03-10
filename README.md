# CANN Agent 开发项目

CANN Agent 开发平台项目，提供模块化的 Skills、Agents 和 Agent Teams 生态系统。

## 仓库内容

| 目录 | 说明 |
|------|------|
| `skills/` | 技能模块（14 个） |
| `agents/` | Agent 定义（6 个） |
| `examples/` | Agent Teams 配置示例（2 个） |
| `docs/` | 项目规范文档 |
| `scripts/` | 开发工具脚本 |

详细架构和开发指南见 [AGENTS.md](AGENTS.md)

---

## 使用流程

### 方式一：Kernel 直调开发

快速原型验证、简单算子开发

```bash
cd examples/kernel-develop-agents/
# 参考 examples/kernel-develop-agents/quickstart.md
```

### 方式二：端到端算子开发

算子仓正式开发（ops-math/ops-nn/ops-cv/ops-transformer）

```bash
cd examples/operator-develop-agents/
# 参考 examples/kernel-develop-agents/quickstart.md
```

---

## 新开发/优化 Skill 和 Agent

```bash
# 1. 初始化开发环境
python scripts/init_dev.py

# 2. 在 Agent IDE/CLI 中打开项目，自动载入 AGENTS.md 进行开发
```

---

## 详细文档

- [快速开始](quickstart.md)
- [Skills 开发规范](docs/skill-development.md)
- [Agent 开发规范](docs/agent-development.md)
- [Teams 配置](docs/teams.md)
- [评测体系](docs/evaluation.md)

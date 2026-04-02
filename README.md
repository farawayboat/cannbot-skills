# CANN Agent 开发项目

CANN Agent 开发平台项目，提供模块化的 Skills、Agents 和 Agent Teams 生态系统。

## 仓库内容

| 目录 | 说明 |
|------|------|
| `skills/` | 技能模块 |
| `agents/` | Agent 定义 |
| `teams/` | Agent Teams 配置 |
| `docs/` | 项目规范文档 + 知识库 |
| `scripts/` | 开发工具脚本 |

详细架构和开发指南见 [AGENTS.md](AGENTS.md)

---

## 使用流程

### 方式一：融合算子开发（全平台）

支持 ascend950(regbase/dag) + ascend910b(membase) 全平台算子开发

```bash
cd teams/ascendc-ascendc-fusion-ops-team/
# 参考 teams/ascendc-ascendc-fusion-ops-team/quickstart.md
```

### 方式二：Kernel 直调开发

快速原型验证、简单算子开发

```bash
cd teams/ascendc-kernel-dev-team/
# 参考 teams/ascendc-kernel-dev-team/quickstart.md
```

### 方式三：端到端算子开发

完整的自定义算子工程开发

```bash
cd teams/ascendc-ops-dev-team/
# 参考 teams/ascendc-ops-dev-team/quickstart.md
```

---

## 新开发/优化 Skill 和 Agent

```bash
# 1. 初始化开发环境
python scripts/init_dev.py

# 2. 在 Agent IDE/CLI 中打开项目，自动载入 AGENTS.md 进行开发
```

## Skills 技能库

| Skill | 功能 |
|-------|------|
| **ascendc-kernel-develop-workflow** | 7 阶段工作流：环境准备 → 需求分析 → 算子实现 → 测试 → 问题处理 → 总结 → 文档 |
| **ascendc-api-best-practices** | API 使用最佳实践、参数限制 |
| **ascendc-npu-arch** | NPU 架构知识、芯片型号映射 |
| **ascendc-docs-search** | API 文档索引 + 在线搜索 |
| **ascendc-env-check** | NPU 设备查询、CANN 环境验证 |
| **ascendc-tiling-design** | Tiling 设计方法论，按算子类别分类 |
| **ascendc-precision-debug** | 精度调试，症状-原因速查、常见陷阱 |
| **ascendc-runtime-debug** | 运行时错误调试，错误码解析、Kernel 挂起排查 |
| **ascendc-ut-develop** | UT 开发与覆盖率增强 |
| **ascendc-st-design** | aclnn 接口测试用例设计、L0/L1 用例生成 |
| **ascendc-code-review** | 代码检视方法论、5 大类别规范 |
| **ascendc-task-focus** | 任务聚焦，解决长任务"迷失在中间"问题 |
| **ascendc-whitebox-design** | 白盒测试用例生成 |
| **ascendc-custom-op-to-kernel-launch** | 自定义算子转 `<<<>>>` kernel 直调 |
| **ascendc-compile** | 编译工具链 |
| **ascendc-ttk** | TBEToolkits 集成 |
| **ascendc-perf-tuning** | 性能分析与调优 |
| **ascendc-precision-verify** | 精度验证与调试 |
| **cannsim** | 仿真器执行 |
| **gitcode** | GitCode 平台集成 |
| **ascendc-log-analyze** | 日志分析与知识提取 |

## Agents 智能代理

| Agent | 功能 |
|-------|------|
| **ascendc-ops-architect** | 算子架构师，支持需求分析和方案设计两种场景 |
| **ascendc-ops-reviewer** | 代码检视专家，支持快速检视和全功能检视两种模式 |
| **fusion-ops (20 agents)** | 融合算子多 Agent 系统：需求分析 → 设计 → 实现 → 验证 → 测试 → 调试 |

## Teams 智能助手

| Team | 功能 |
|------|------|
| **ascendc-ascendc-fusion-ops-team** | 全平台融合算子开发（MasterAgent 编排 11 个专业 Agent） |
| **ascendc-kernel-dev-team** | Kernel 直调开发 |
| **ascendc-ops-dev-team** | 端到端自定义算子工程开发 |
| **ascendc-review-team** | 代码检视 |

## 测试框架

自动化测试验证 Skills 和 Agents 的正确性，确保技能模块和智能代理的行为符合预期。
详见 [tests/README.md](tests/README.md)。

## 许可证

本项目遵循华为 CANN 社区许可证协议，详见 [LICENSE](LICENSE) 文件。

## 免责声明

感谢您关注 CANN Skills 项目！我们希望这些技能和知识能帮助您更好地进行 CANN 开发。

在使用之前，有几点需要您了解：

---

## 详细文档

- [开发规范总集](docs/STANDARDS.md)

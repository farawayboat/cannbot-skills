# Ascend C Fusion Ops — Kernel 直调开发团队

面向昇腾 NPU 的 **Kernel 直调（Kernel Direct-Invoke）** 多 Agent 开发系统。通过 MasterAgent 协调规格、设计、实现、调试、精度验证等子 Agent，将用户需求一步步落地为可运行的单文件 `.asc` 直调项目。

本仓库**只支持 kernel 直调模式**，即生成可通过 `bash build.sh` 直接编译运行的单目录算子工程，**不再涉及完整算子仓库（ops-math/ops-nn 等）的多文件算子开发、修改已有算子、系统变更审查、批量实验评估等场景**。

---

## 快速开始

**第一步：进入目录，启动 Claude Code**

```bash
cd teams/ascendc-fusion-ops-team
claude
```

**第二步：用一句话描述你要的 kernel**

例如：

```
帮我写一个 rmsnorm_quant 的 kernel 直调项目，输入 bf16，输出 int8，ascend950 regbase
```

或

```
我要一个 fused softmax + topk 的 direct-invoke 项目，ascend910b，输入 fp16
```

**第三步：按提示确认 spec、设计、代码**

MasterAgent 会按 D1→D8 流程依次生成：

1. `spec.json` — 算子规格
2. `design.md` — 架构与 tiling 设计
3. `output/{op_name}/{op_name}.asc` — kernel 源码
4. `build.sh` / `CMakeLists.txt` — 编译脚本
5. `scripts/gen_data.py`、`scripts/verify_result.py` — 数据与精度验证
6. 编译运行 → 精度报告

> 首次运行前请确认 `config.yaml` 中的 `cann.home` 指向有效的 CANN 安装，或导出 `ASCEND_HOME_PATH`。

---

## 工作模式

本团队仅支持 **Kernel 直调（direct-invoke）** 工作流，详见 [`references/workflows/kernel_direct_invoke.md`](references/workflows/kernel_direct_invoke.md)。

| 用户诉求 | 入口 |
|---------|------|
| 写一个新的融合 kernel | MasterAgent 进入 D1→D8 主流程 |
| 调试编译错误 | 直接 dispatch `compile_debugger` |
| 调试精度问题 | 直接 dispatch `precision_debugger` |
| 咨询 API / tiling / 最佳实践 | 直接检索 `references/` 或 `skills/*/references/` 回答 |
| 配置环境 | 参考 `references/setup/setup_guide.md` |

**历史功能说明**：早期版本支持完整算子模式（new_operator）、修改已有算子（modify_operator）、系统变更审查（change_review）和批量实验（experiment），这些模式已从本团队下线。如需使用，请到其他团队或历史提交记录查阅。

---

## 目录结构

```
teams/ascendc-fusion-ops-team/
├── CLAUDE.md              # MasterAgent 主指令（本团队入口）
├── AGENT.md               # CLAUDE.md 的 headless 镜像（自动生成）
├── README.md              # 本文件
├── ARCHITECTURE.md        # 系统架构说明
└── references/
    ├── workflows/
    │   ├── kernel_direct_invoke.md   # 核心流程（D1-D8）
    │   └── session_recovery.md       # 上下文恢复
    ├── guidelines/
    │   ├── design-guidelines.md      # design.md 编写规范
    │   └── kernel-decomposition-guidelines.md  # fragment 分解规范
    ├── api_reference/                # 平台 API 白名单
    ├── conventions/                  # 编码规范
    ├── knowledge_cards/              # 精选技术模式卡片
    ├── templates/                    # .asc 骨架模板
    └── operator_catalog.json         # 算子目录
```

---

## 子 Agent

本团队使用的 Agent（均位于 `agents/` 目录）：

| Agent | 作用 |
|-------|------|
| `ascendc-fusion-ops-designer` | 生成 `design.md`（仅 delegated 模式） |
| `ascendc-fusion-ops-implementer` | 填充 `.asc` 骨架为可编译代码（含 skeleton / fragment / assembly 三个 phase） |
| `ascendc-fusion-ops-compile-debugger` | 编译失败时定位与修复 |
| `ascendc-fusion-ops-precision-debugger` | 精度失败时定位与修复 |
| `ascendc-fusion-ops-tester` | 生成 `gen_data.py`、`verify_result.py` 与测试 shape 列表 |

> 其他 agent 文件（`knowledge`、`cross-reviewer`、`spec-reviewer`、`validator`、`architect` 等）保留在 `agents/ascendc-fusion-ops/` 下以便其他团队复用，但本团队的 Kernel 直调主流程不会调用它们。

---

## 环境准备

参见 `references/setup/setup_guide.md`。
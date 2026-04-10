# Ascend C Kernel 直调开发（Fusion-Ops Team）

本团队面向 Ascend C Kernel 直调模式（`<<<>>>` 单文件 `.asc`）的快速原型和开发流程，由 MasterAgent 调度多个专业 Agent 协作完成 Spec → Design → Code → Compile → Precision Test 的闭环。

## 快速开始

1. 启动会话后告诉 MasterAgent 你要开发的算子，例如：

   ```
   帮我在 ascend910b 上写一个 leaky_relu 直调 kernel
   ```

2. MasterAgent 会依次执行：

   - 收集 spec（平台 / kernel_mode / dtype / shape）
   - 生成 design.md
   - 从 `references/templates/direct_invoke/` 生成 `.asc` 骨架
   - 调度 implementer 填充 kernel
   - 编译 + 生成 gen_data.py / verify_result.py
   - 运行精度验证
   - 失败时调度 precision-debugger / compile-debugger 循环修复

## 工作流程

详细步骤见 `references/workflows/kernel_direct_invoke.md`。概要：

| 阶段 | 输出 | 负责 Agent |
|------|------|-----------|
| D1 spec | `output/{op}/spec.json` | MasterAgent |
| D2 design | `output/{op}/design.md` | MasterAgent / designer |
| D3 plan | 单 Task 实施计划 | MasterAgent |
| D4 skeleton | `output/{op}/{op}.asc` 骨架 | MasterAgent（从模板生成） |
| D5 fill | 填充 .asc kernel 代码 | implementer |
| D5.1 compile | `bash build.sh` | MasterAgent；失败 → compile-debugger |
| D6 test scripts | `gen_data.py`、`verify_result.py` | tester |
| D7 precision | 精度测试循环 | MasterAgent；失败 → precision-debugger |
| D8 report | 最终汇总 | MasterAgent |

## Agent 一览

| Agent | 模型 | 职责 |
|-------|------|------|
| MasterAgent | Opus | 流程编排、spec/design/plan、触发 dispatch |
| designer | Opus | 委托模式下替 MasterAgent 写 design.md |
| implementer | Opus | 填充 .asc 文件（skeleton / fragment / assembly / 一次性填充） |
| tester | Sonnet | 生成 gen_data.py / verify_result.py |
| compile-debugger | Opus | 修复编译错误 |
| precision-debugger | Opus | 修复精度偏差 |

## 目录结构

| 目录 | 说明 |
|------|------|
| `references/workflows/` | 工作流定义（kernel_direct_invoke.md、change_review.md、experiment.md、session_recovery.md） |
| `references/guidelines/` | Design 指南 |
| `references/api_reference/` | AscendC API 参考（按 950/910b 分类） |
| `references/conventions/` | 编码规范（按平台分） |
| `references/operator_catalog/` | 算子目录和模板索引 |
| `references/operator_cards/` | 可复用算子卡片 |
| `references/templates/direct_invoke/` | .asc 骨架模板和构建脚本 |
| `references/setup/` | 环境搭建（configure.sh、init.sh） |

## 快速开始

1. 运行 `bash references/setup/configure.sh` 配置环境
2. 在 MasterAgent（Claude Code）会话中描述算子需求
3. 按 MasterAgent 提示逐步确认或让它走默认路径
4. 最终在 `output/{op_name}/` 获取 `.asc` 文件和测试脚本

## 知识源配置

MasterAgent 支持两种知识模式（由 `config.yaml` 中的 `knowledge.mode` 切换）：

- **skills 模式**（默认）：各 Agent 自行读取 `skills/` 下的对应 skill references
- **repo 模式**：MasterAgent 通过 `scripts/fusion_ops/knowledge_match.py` 主动匹配知识并注入 prompt

详情见 `teams/ascendc-fusion-ops-team/CLAUDE.md`。

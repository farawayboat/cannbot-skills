# Ascend C 算子开发多智能体系统 — 架构说明

本文档说明 `ascendc-fusion-ops-team` 在 Kernel 直调模式下的总体架构与设计决策。

## 1. 背景与目标

Ascend C 属于华为 NPU 的算子开发 DSL，其 API、编码规范、硬件约束细节多、官方训练语料稀缺。我们的目标是：让大模型在有限的上下文中、依赖少量结构化知识，可靠地完成一个 Kernel 直调（`.asc`）形式的完整算子开发，并具备独立的精度验证闭环。

## 2. 系统范围

本子系统只覆盖 Kernel 直调模式：

- 输入：自然语言算子需求 + 目标平台（ascend910b / ascend950）+ kernel_mode（regbase / dag / membase）
- 输出：一个 `{op}.asc` 文件 + 配套 `build.sh` / `scripts/gen_data.py` / `scripts/verify_result.py`，可在 CANN 环境直接编译运行并给出精度结论

完整算子打包（带 `op_host/` + `op_kernel/` 目录结构的工程）不在本子系统范围内。

## 3. Agent 角色划分

| Agent | 模型 | 关键职责 |
|-------|------|----------|
| MasterAgent | Claude Opus | 意图识别、spec 制定、design.md 草稿、计划编写、调度子 Agent、闭环控制 |
| designer | Claude Opus | 当 `context ≤ 200k` 时由 MasterAgent 委派编写 design.md |
| implementer | Claude Opus | 按 skeleton / fragment / assembly 三种模式填充 `.asc` |
| tester | Claude Sonnet | 基于 spec.json 生成 `gen_data.py` 和 `verify_result.py` |
| compile-debugger | Claude Opus | 编译错误定位与修复 |
| precision-debugger | Claude Opus | 精度偏差定位和修复 |

## 4. 知识来源

- `skills/` 目录下的通用 Ascend C 知识（API 用法、硬件约束、精度陷阱等），由子 Agent 按需 Read
- `references/api_reference/{950,910b}/` 下的平台 API 参考
- `references/templates/direct_invoke/` 下的 .asc / CMake 骨架模板
- `references/operator_cards/` 下的可复用算子实现卡片

## 5. 流程概览

详见 `references/workflows/kernel_direct_invoke.md`：

```
D1 spec → D2 design → D3 plan → D4 skeleton → D5 implement → D5.1 compile
 → D6 tester → D7 precision → D8 报告
```

失败重试路径：
- D5.1 编译失败 → compile-debugger 最多 3 轮
- D7 精度失败 → precision-debugger 最多 3 轮

## 6. 目标平台约束

- ascend910b：membase 范式（TQue/TBuf/DataCopy/Vec 接口）
- ascend950：regbase 范式（MicroAPI + VF 框架）或 DAG 框架
- 每个 Kernel .asc 文件运行时通过 `bash build.sh` 编译，`./run.sh` 执行

## 7. 失败重试与问题诊断

- Compile failure → `compile-debugger` 读取 build log，结合 `op_issues.json` 修复
- Precision failure → `precision-debugger` 读取 precision_report.json、verify_result 输出，排查 dtype/tiling/同步问题
- 两种 debugger 都把定位经验写回 `op_issues.json` 作为后续 agent 的参考

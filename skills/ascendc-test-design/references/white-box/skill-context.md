# 白盒测试用例生成 — 详细流程上下文

> 此文件在用户选择白盒模式后加载。包含输入收集、最终产物、资源索引。

## 输入收集

所有未在用户消息中显式提供的项，无论有无默认值，都要一次性问完；可选项展示默认值供确认。

| 输入 | 必选/可选 | 默认值 | 说明 |
|------|----------|--------|------|
| 算子名称（operator_name） | 必选 | 无 | |
| 算子源码路径 | 必选 | 无 | |
| 目标平台 | 可选 | ascend950 | ascend910b（48 核, 192KB UB）、ascend950（64 核, 240KB UB） |
| 覆盖档位 | 可选 | medium | **low**：常见网络 shape（~10-30 个）；**medium**：Pairwise + 常见网络 shape（~100-300 个）；**high**：全笛卡尔积 + 常见网络 shape（~1000+ 个） |
| 输出目录 | 可选 | `{算子源码路径}/tests/whitebox/` | |

用户输入后，先展示完整参数，再声明目标平台信息，等待确认：

> "即将为 {算子名称} 生成白盒测试用例：
> - 算子名称：{算子名称}
> - 算子源码路径：{算子源码路径}
> - 目标平台：{platform}
> - 覆盖档位：{coverage_level}（{描述}）
> - 输出目录：{输出目录}
>
> 目标平台 {platform}，将使用 {核数} 核、{UB}KB UB。结果输出到 {输出目录}。如需修改核数、UB 大小，或有额外特殊条件需添加，请告知。确认后开始分析。"

## 最终产物

```
{算子源码路径}/tests/whitebox/
├── path_list.json           # Step 2 (Agent A + Agent D)
├── param_def.json          # Step 2
├── test_design.md           # Step 2 + Step 3 验证结论（用户检视文档）
├── verification_report.json # Step 3
├── cases.json              # Step 4
├── coverage_report.json     # Step 4（覆盖率报告）
├── review_report.json       # Step 5
└── test_{op_name}.py        # Step 6
```

## 资源文件

| 文件 | 何时加载 | 用途 |
|------|----------|------|
| `references/white-box/workflow.md` | 首次使用 | 详细 6 步执行流程 |
| `references/white-box/prompts/code-analyzer.md` | Step 2 Phase 1 | 源码分析提示词 (Agent A) |
| `references/white-box/prompts/param-derivation.md` | Step 2 Phase 2 | 路径分析 + 参数推导提示词 (Agent D) |
| `references/white-box/prompts/test-design-template.md` | Step 2 | test_design.md 模板 |
| `references/white-box/prompts/test-design-checker.md` | Step 3 | 验证提示词 |
| `references/white-box/prompts/result-checker.md` | Step 5 | 审查提示词 |
| `references/white-box/prompts/pytest-generator.md` | Step 6 | pytest 生成提示词 |
| `scripts/white-box/run.py` | Step 4 | CLI 入口 |

## 运行前提

- Python 3.7+
- 算子源码（tiling 代码 + kernel 代码，或 torch 接口）
- 无额外 pip 依赖（仅 stdlib）

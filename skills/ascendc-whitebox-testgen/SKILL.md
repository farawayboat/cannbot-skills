---
name: ascendc-whitebox-testgen
description: Ascend C 算子白盒 Pytest 用例生成系统。分析算子源码提取参数维度，自动枚举参数组合，生成可直接 pytest 执行的测试文件。支持 low/medium/high 三档覆盖级别。触发场景：(1) "为 X 算子生成 pytest 用例" (2) "whitebox test generation" (3) "生成白盒测试"。
---

## 概述

AI 驱动的白盒 Pytest 用例生成系统，6 步工作流程：

1. **Step 1**: 用户输入（算子路径、平台、覆盖档位）
2. **Step 2**: 并行分析源码 → `dimensions.json` + `test_design.md`
3. **Step 3**: 交叉验证 → `verification_report.json`
4. **Step 4**: 枚举参数组合 → `params.json`
5. **Step 5**: 审查参数组合 → `review_report.json`
6. **Step 6**: 生成 `test_{op_name}.py`

详细执行流程参考：[`references/workflow.md`](references/workflow.md)

## 输入

缺失项主动询问，一次性问完。询问时展示档位和平台说明。

| 输入 | 必选/可选 | 默认值 | 说明 |
|------|----------|--------|------|
| 算子源码路径 | 必选 | 无 | |
| 目标平台 | 可选 | ascend950 | ascend910b（48核, 192KB UB）/ ascend950（64核, 240KB UB），用户可自定义核数和 UB |
| 覆盖档位 | 可选 | medium | **low**：常见网络 shape（~10-30 组）；**medium**：Pairwise + 常见网络 shape（~100-300 组）；**high**：全笛卡尔积 + 常见网络 shape（~1000+ 组） |
| 输出目录 | 可选 | `./whitebox_result/{op_name}/` | |

## 最终产物

```
whitebox_result/{op_name}/
├── dimensions.json          # Step 2
├── test_design.md           # Step 2 + Step 3 验证结论（用户检视文档）
├── verification_report.json # Step 3
├── params.json              # Step 4
├── review_report.json       # Step 5
└── test_{op_name}.py        # Step 6
```

## 资源文件

| 文件 | 何时加载 | 用途 |
|------|----------|------|
| `references/workflow.md` | 首次使用 | 详细执行流程 |
| `references/prompts/code-analyzer.md` | Step 2 | 源码分析提示词 |
| `references/prompts/test-design-checker.md` | Step 3 | 验证提示词 |
| `references/prompts/result-checker.md` | Step 5 | 审查提示词 |
| `references/prompts/pytest-generator.md` | Step 6 | pytest 生成提示词 |
| `scripts/run.py` | Step 4 | CLI 入口 |

## 运行前提

- Python 3.10+
- 算子源码（tiling 代码 + kernel 代码，或 torch 接口）
- 无额外 pip 依赖（仅 stdlib）

---
name: ascendc-whitebox-design
description: Ascend C 算子测试用例生成系统，支持白盒和组合覆盖两种测试模式。触发场景：(1) "为 X 算子生成测试用例" (2) "算子白盒/组合覆盖用例生成" (3) "generate test cases for operator"。
---

## 当用户触发此 skill 时

CRITICAL: 必须使用 `question` 工具让用户选择测试模式，选择后再按路由规则加载对应模式的详细内容。禁止在选择模式之前展示任何模式的具体细节（如输入表、产物清单等）。

调用 `question` 工具，header 为"选择测试模式"，options 为：
- white-box: 白盒测试用例生成（分析算子源码，枚举参数组合）
- combinatorial-coverage: 组合覆盖测试用例生成（基于算子描述文档，生成约束感知的 pytest）

## 路由规则

用户选择模式后，按以下规则处理：

- **white-box**：
  读取 `references/white-box/workflow.md`，从 Step 1 开始完整执行。
- **combinatorial-coverage**：读取 `references/combinatorial-coverage/workflow.md`，从 Step 0 开始完整执行。

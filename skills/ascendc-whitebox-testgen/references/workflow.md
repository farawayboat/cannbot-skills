# White-box Pytest Test Generation Workflow

## 流程全景

```
Step 1  用户输入算子路径、平台、覆盖档位、输出目录
           │
Step 2  子 agent 并行分析源码（A: tiling, B: kernel, C: 接口, D: 网络 shape）
           ├─→ dimensions.json    （维度定义 + constraints + low_configs）
           └─→ test_design.md     （人可读设计文档）
           │
        ──── 如有未确认项，向用户提问（一次性问完）────
           │
Step 3  test-design-checker 子 agent 交叉验证
           └─→ verification_report.json
           │    fail → 回 Step 2 修正，最多 3 轮
           │
        ──── 向用户展示 test_design.md 摘要，确认后继续 ────
           │
Step 4  run.py 调用 enumerator（消费 dimensions + constraints + low_configs）
           └─→ params.json
           │
Step 5  result-checker 子 agent 审查 params.json
           └─→ review_report.json
           │    fail → 回 Step 2 或 Step 4 修正
           │
Step 6  主 Claude 生成 pytest（验证 py_compile + collect-only）
           └─→ test_{op_name}.py
```

## 最终产物

```
whitebox_result/{op_name}/
├── dimensions.json          # Step 2
├── test_design.md           # Step 2 + Step 3 验证结论
├── verification_report.json # Step 3
├── params.json              # Step 4
├── review_report.json       # Step 5
└── test_{op_name}.py        # Step 6
```

## 各步骤详细说明

参见 `SKILL.md` 中的 Step 1 ~ Step 6 章节。

## 参考提示词

| Step | 提示词 | 执行方式 |
|------|--------|---------|
| 2 | `references/prompts/code-analyzer.md` | 子 agent 并行 |
| 3 | `references/prompts/test-design-checker.md` | 独立子 agent |
| 5 | `references/prompts/result-checker.md` | 独立子 agent |
| 6 | `references/prompts/pytest-generator.md` | 主 Claude |

---
name: skill-eval-helper
description: Skill 测试助手。为现有 skill 生成触发测试用例和功能测试用例，运行测试并分析结果。使用方法：提供目标 skill 路径，要求生成测试用例或运行测试。触发：当用户提到"测试 skill"、"生成测试用例"、"运行触发测试"、"验证 skill 效果"等时。
---

# Skill 测试助手

本 skill 用于为现有 skill 生成测试用例并运行测试，包括：
1. **触发测试**：验证 skill 的 description 是否能在正确场景下触发
2. **功能测试**：验证 skill 的实际功能是否符合预期

## 一键测试

使用自动化脚本完成完整测试流程：

```bash
python /path/to/test-skill-eval.py <skill-path> [options]
```

**参数说明**：
| 参数 | 说明 | 默认值 |
|------|------|--------|
| `skill_path` | 目标 skill 目录路径（必填） | - |
| `--no-llm` | 不使用 LLM 生成测试用例 | false |
| `--runs N` | 触发测试每查询运行次数 | 3 |
| `--skip-trigger` | 跳过触发测试 | false |
| `--skip-functional` | 跳过功能测试 | false |

**示例**：
```bash
# 完整测试
python test-skill-eval.py /path/to/skill

# 跳过功能测试
python test-skill-eval.py /path/to/skill --skip-functional

# 使用默认测试用例
python test-skill-eval.py /path/to/skill --no-llm
```

---

## 完整测试流程

### 触发测试流程

#### Step 1: 准备测试用例

创建 `evals/trigger-test/eval-set.json`：

```json
[
  {"query": "应该触发 skill 的查询", "should_trigger": true},
  {"query": "不应该触发 skill 的查询", "should_trigger": false}
]
```

**查询编写原则**：
- **should_trigger (8-10个)**：覆盖不同表达方式，正式/口语、不同角度的提问
- **should_not_trigger (8-10个)**：近似概念但实际需要不同 skill 的场景
- 查询要有实际内容，不要过于简单

#### Step 2: 运行触发测试

```bash
cd <skill-eval-helper> && python -m scripts.run_eval \
  --eval-set <path-to-eval-set.json> \
  --skill-path <path-to-target-skill> \
  --verbose \
  --runs-per-query 3
```

**参数**：
| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--eval-set` | 测试用例 JSON 文件路径 | 必填 |
| `--skill-path` | 目标 skill 目录路径 | 必填 |
| `--runs-per-query` | 每个查询运行次数 | 3 |
| `--trigger-threshold` | 触发率阈值 | 0.5 |
| `--timeout` | 单次查询超时(秒) | 30 |
| `--num-workers` | 并行工作数 | 10 |
| `--verbose` | 显示详细输出 | 否 |

#### Step 3: 查看结果

结果保存到 `evals/trigger-test/results.json`：

```json
{
  "summary": {"passed": 8, "total": 15, "failed": 7},
  "results": [
    {"query": "...", "should_trigger": true, "trigger_rate": 0.33, "pass": false}
  ]
}
```

---

### 功能测试流程

#### Step 1: 准备测试用例

创建 `evals/evals.json`：

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "用户任务描述",
      "expected_output": "期望的输出描述",
      "files": []
    }
  ]
}
```

#### Step 2: 创建工作空间

```
<skill>-workspace/
└── iteration-1/
    ├── eval-1/
    │   ├── with_skill/
    │   │   ├── outputs/        # 输出文件
    │   │   └── run-1/grading.json
    │   ├── without_skill/
    │   │   ├── outputs/
    │   │   └── run-1/grading.json
    │   └── eval_metadata.json
    └── ...
```

#### Step 3: 启动 Subagent 执行测试

**With-skill 版本**（传入 skill 路径）：
```
Execute this task:
- Skill path: <path-to-skill>
- Task: <eval prompt>
- Save outputs to: <workspace>/iteration-1/eval-<ID>/with_skill/outputs/
```

**Without-skill 版本**（不传 skill 路径）：
```
Execute this task:
- Task: <eval prompt>
- Save outputs to: <workspace>/iteration-1/eval-<ID>/without_skill/outputs/
```

#### Step 4: 评分

为每个测试用例创建 `grading.json`：

```json
{
  "eval_id": 1,
  "expectations": [
    {"text": "断言描述", "passed": true, "evidence": "证据"}
  ],
  "summary": {
    "pass_rate": 1.0,
    "passed": 5,
    "failed": 0,
    "total": 5
  }
}
```

#### Step 5: 聚合结果

```bash
python -m scripts.aggregate_benchmark <workspace>/iteration-1 --skill-name <name>
```

生成 `benchmark.json` 和 `benchmark.md`。

#### Step 6: 启动评估查看器

```bash
python eval-viewer/generate_review.py <workspace>/iteration-1 \
  --skill-name "my-skill" \
  --benchmark <workspace>/iteration-1/benchmark.json \
  --static <output-path>/review.html
```

---

## 可用脚本

| 脚本 | 用途 |
|------|------|
| `scripts/run_eval.py` | 运行触发测试 |
| `scripts/run_loop.py` | 自动化优化 skill description |
| `scripts/aggregate_benchmark.py` | 聚合测试结果 |
| `scripts/generate_report.py` | 生成测试报告 |
| `eval-viewer/generate_review.py` | 启动评估结果查看器 |

---

## 输出结构

测试结果保存在目标 skill 目录下：

```
<skill>/
├── evals/
│   ├── evals.json                    # 功能测试用例
│   └── trigger-test/
│       ├── eval-set.json             # 触发测试用例
│       └── results.json              # 触发测试结果
└── <skill>-workspace/
    └── iteration-1/
        ├── eval-1/
        │   ├── with_skill/
        │   │   ├── outputs/          # 输出文件
        │   │   └── run-1/grading.json
        │   ├── without_skill/
        │   │   ├── outputs/
        │   │   └── run-1/grading.json
        │   └── eval_metadata.json
        ├── benchmark.json            # 聚合结果
        ├── benchmark.md              # 结果报告
        └── review.html               # 评估查看器
```

---

## 触发测试 vs 功能测试对比

| 方面 | 触发测试 | 功能测试 |
|------|----------|----------|
| 目的 | 验证 description 能否正确触发 | 验证 skill 功能质量 |
| 测试内容 | skill 是否被加载 | 输出是否符合预期 |
| 执行方式 | `run_eval.py` 自动化 | Subagent 并行执行 |
| 对比维度 | with_skill vs 无 | with_skill vs without_skill |
| 结果指标 | 触发率 | 断言通过率 |

---

## 优化 skill description

当触发测试通过率较低时，可以自动优化：

```bash
python -m scripts.run_loop \
  --eval-set <path-to-trigger-eval.json> \
  --skill-path <path-to-skill> \
  --max-iterations 5 \
  --verbose
```

这会自动尝试多种 description 变体，选择在测试集上表现最好的版本。

---

## 参考文档

- `references/schemas.md` - 测试用例和结果的 JSON Schema
- `agents/grader.md` - 如何对测试结果进行评分
- `agents/analyzer.md` - 如何分析测试结果
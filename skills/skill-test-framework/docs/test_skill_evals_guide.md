# test_skill_evals.py 使用指南

## 功能概述

`test_skill_evals.py` 是一个基于 pytest 的 OpenCode Skill 自动化评估测试框架，用于验证 Skill 在给定提示词下的执行结果是否符合预期。

### 核心功能

1. **自动化执行**: 通过 `OpencodeRunner` 调用 OpenCode 执行 Skill
2. **结果验证**: 支持语义理解和字符串匹配两种验证方式
3. **多 Skill 支持**: 可同时测试多个 Skill 的多个评估用例
4. **灵活配置**: 通过 `evals.json` 配置测试用例

---

## 快速开始

### 1. 前置条件

- OpenCode CLI 已安装并可用
- Python 3.8+ 环境
- pytest 已安装

### 2. 目录结构

```
skills/
├── skill-test-framework/
│   ├── evals/
│   │   └── evals.json          # 评估用例配置
│   └── scripts/
│       ├── test_skill_evals.py # 测试脚本
│       └── opencode_runner.py  # OpenCode 执行器
├── ascendc-golden-generator/
│   └── evals/
│       └── evals.json
└── ...
```

### 3. 运行测试

```bash
# 进入 scripts 目录
cd skills/skill-test-framework/scripts

# 运行所有 Skill 的所有评估用例
pytest test_skill_evals.py

# 运行指定 Skill 的评估用例
pytest test_skill_evals.py --skill=ascendc-golden-generator

# 运行指定评估用例
pytest test_skill_evals.py --skill=ascendc-golden-generator --eval-id=1

# 生成 HTML 报告
pytest test_skill_evals.py --html=../results/report.html --self-contained-html
```

---

## evals.json 配置说明

### 文件结构

```json
{
  "skill_name": "your-skill-name",
  "evals": [
    {
      "id": 1,
      "prompt": "用户输入的提示词",
      "expected_output": "预期结果描述（语义验证）",
      "files": [],
      "expectations": [
        {"type": "contains", "pattern": "关键词"},
        {"type": "file_exists", "path": "relative/path/to/file"},
        {"type": "not_contains", "pattern": "不应出现的内容"}
      ]
    }
  ]
}
```

### 字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `skill_name` | string | 是 | Skill 名称，需与目录名一致 |
| `id` | int | 是 | 评估用例唯一标识 |
| `prompt` | string | 是 | 发送给 OpenCode 的提示词 |
| `expected_output` | string | 否 | 预期结果描述，用于语义验证 |
| `files` | array | 否 | 关联文件列表（暂未使用） |
| `expectations` | array | 否 | 结构化验证规则列表 |

### expectations 类型

| 类型 | 说明 | 示例 |
|------|------|------|
| `contains` | 输出包含指定字符串 | `{"type": "contains", "pattern": "成功"}` |
| `file_exists` | 文件存在检查 | `{"type": "file_exists", "path": "output.py"}` |
| `not_contains` | 输出不包含指定字符串 | `{"type": "not_contains", "pattern": "错误"}` |

---

## 验证机制

### 1. 语义验证（expected_output）

当配置了 `expected_output` 时，测试框架会：

1. 执行完 Skill 后，继续对话询问模型
2. 发送检查提示词，要求模型判断结果是否符合预期
3. 模型返回 JSON 格式结果：`{"status": "pass/fail", "reason": "..."}`
4. 解析结果，若 `status="fail"` 则测试失败

**检查提示词示例**:
```
请检查你刚才执行的操作结果。

**预期结果**: 门禁检查通过

请判断实际结果是否符合预期，并以JSON格式回复：
{"status": "pass", "reason": ""}
或
{"status": "fail", "reason": "具体失败原因"}
```

### 2. 结构化验证（expectations）

支持三种验证类型：

- **contains**: 检查输出文本是否包含指定模式
- **file_exists**: 检查 Skill 目录下是否存在指定文件
- **not_contains**: 检查输出文本是否不包含指定内容

---

## 命令行参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `--skill` | 指定要测试的 Skill | `--skill=ascendc-golden-generator` |
| `--eval-id` | 指定要运行的评估用例 ID | `--eval-id=1` |
| `--html` | 生成 HTML 测试报告 | `--html=report.html` |
| `-v` | 详细输出模式 | `-v` |
| `-s` | 显示 print 输出 | `-s` |

---

## 完整示例

### 示例 1: 简单输出验证

```json
{
  "skill_name": "skill-test-framework",
  "evals": [
    {
      "id": 1,
      "prompt": "运行 main.py 进行门禁检查",
      "expected_output": "门禁检查通过",
      "files": [],
      "expectations": []
    }
  ]
}
```

### 示例 2: 多条件验证

```json
{
  "skill_name": "ascendc-golden-generator",
  "evals": [
    {
      "id": 1,
      "prompt": "生成 aclnnAdd 算子的 golden 函数",
      "expected_output": "生成包含 __golden__ 注册的 golden 文件",
      "files": [],
      "expectations": [
        {"type": "contains", "pattern": "__golden__"},
        {"type": "file_exists", "path": "aclnnAdd.py"}
      ]
    }
  ]
}
```

### 示例 3: 运行命令

```bash
# 运行单个评估
pytest test_skill_evals.py --skill=ascendc-golden-generator --eval-id=1 -v -s

# 运行所有评估并生成报告
pytest test_skill_evals.py --html=../results/eval_report.html --self-contained-html
```

---

## 输出与日志

### Session 日志

每次测试执行后，Session 数据会保存到：

```
skills/skill-test-framework/logs/
├── {skill_name}_case_{eval_id}.json  # Session 数据
```

### 测试报告

HTML 报告包含：
- 测试结果统计
- 每个 Case 的执行详情
- 错误信息和堆栈

---

## 最佳实践

### 1. 编写清晰的 prompt

- 描述具体任务目标
- 指明输入输出要求
- 包含必要的上下文信息

### 2. 合理设置 expected_output

- 使用描述性语言，而非精确字符串
- 关注核心功能点，而非实现细节
- 允许合理的实现方式多样性

### 3. 组合使用验证方式

```json
{
  "expected_output": "生成符合规范的 golden 文件",
  "expectations": [
    {"type": "contains", "pattern": "__golden__"},
    {"type": "file_exists", "path": "aclnnAdd.py"},
    {"type": "not_contains", "pattern": "TODO"}
  ]
}
```

### 4. 调试技巧

- 使用 `-s` 参数查看实时输出
- 检查 Session 日志了解完整对话过程
- 单独运行失败的 Case 进行排查

---

## 常见问题

### Q: 测试运行缓慢？

A: 语义验证需要额外的对话轮次，建议：
- 仅在关键 Case 使用 `expected_output`
- 其他 Case 使用 `expectations` 结构化验证

### Q: 如何跳过某个 Case？

A: 使用 pytest 标记：

```python
@pytest.mark.skip(reason="临时跳过")
```

或在 evals.json 中添加标记：

```json
{
  "id": 1,
  "skip": true,
  "skip_reason": "等待依赖修复"
}
```

### Q: 如何处理依赖关系？

A: 按顺序设计 Case，确保前置条件满足：

```json
{
  "evals": [
    {"id": 1, "prompt": "创建目录"},
    {"id": 2, "prompt": "在目录中生成文件"}
  ]
}
```

---

## 相关文件

| 文件 | 说明 |
|------|------|
| `test_skill_evals.py` | 主测试脚本 |
| `opencode_runner.py` | OpenCode 执行器封装 |
| `session_stats.py` | Session 统计分析工具 |
| `test_skill_basic.py` | 基础验证测试 |

---

## 更新日志

- **2026-05-14**: 新增语义验证功能
- **2026-05-14**: 新增 Session 统计工具
- **2026-05-11**: 初始版本
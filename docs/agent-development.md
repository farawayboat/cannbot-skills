# Agent 开发规范

## 命名规范

### 类别前缀规则

Agents 采用**类别前缀**命名方式，与 Skills 保持一致：

- **通用 Agent**（跨领域协作）：`cann-{agent-name}`
- **特定领域 Agent**：`{domain}-{agent-name}`

### 命名建议

1. 使用小写字母和连字符（kebab-case）
2. 前缀应与相关 Skills 前缀保持一致
3. agent-name 应清晰表达角色职责
4. 避免使用缩写，除非是广泛认可的

## 创建 Agent

```markdown
# agents/{agent-name}/AGENT.md
---
description: Agent 的简短描述
mode: subagent
skills:
  - skill-1
  - skill-2
---

## 职责范围

### 负责
- 任务1

### 不负责
- 任务2
```

## 参考示例

查看 `agents/` 目录下的 Agent 实现：
- `ascendc-operator-developer` - 算子开发工程师
- `ascendc-operator-test-engineer` - 算子测试工程师

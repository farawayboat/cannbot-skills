---
name: ascendc-kernel-develop-workflow
description: Ascend C 算子开发标准流程（Kernel 直调）。包含7个阶段：环境准备 → 需求分析与方案设计 → 算子实现 → 全面测试 → 问题处理 → 开发结果总结 → 编写算子文档。触发：用户提出算子开发需求。**不适用于**算子仓（ops-*）开发。
---

# Ascend C 算子开发工作流程

> ⚠️ **强制工作流**：所有算子开发任务必须按以下顺序执行
> 
> **阶段0 → 阶段1(设计+评估) → 阶段2 → 阶段3 → 阶段4-6**
> 
> **禁止**：直接开始写代码、凭经验实现、跳过设计阶段

---

## 快速检查清单

- [ ] 阶段0：环境准备完成？（environment.json 存在）
- [ ] 阶段1：设计文档 + 评分 >= 8.5？（CP-1）← **必须先完成**
- [ ] 阶段2：编译 + 测试通过？（CP-2）
- [ ] 阶段3：全面测试完成？（CP-3）

> **主 Agent 启动时自检**：
> - 我是主 Agent，正在处理算子开发需求
> - 我**没有**直接开始写代码
> - 我**没有**凭经验直接实现
> - 我准备按流程执行：先设计评估 → 后编码实现

---

## 流程概览

```
阶段0: 环境准备
    ↓
阶段1: 需求分析与方案设计  ← Task工具(设计) + Task工具(评估)
    ↓
阶段2: 算子实现             ← Task工具(实现+审视) + Task工具(验收)
    ↓
阶段3: 全面测试
    ↓
阶段4-6: 问题处理与交付
```

**所有阶段必须按顺序执行，不可跳过。**

**阶段详细指南**：
- 阶段0 环境准备：[references/phase0-environment.md](references/phase0-environment.md)

---

## 强制检查点

| 检查点 | 触发时机 | 检查内容 |
|--------|---------|---------|
| CP-0 | 阶段0完成后 | environment.json 存在 |
| CP-1 | 阶段1完成后 | design.md 存在 + 评分 >= 8.5 |
| CP-2 | 阶段2每分支完成后 | 审查报告 + 编译产物 + 测试通过 |
| CP-3 | 阶段3完成后 | 测试通过记录 |

---

## 阶段1：需求分析与方案设计

**模式**：使用 Task 工具调度通用 Agent

```
主 Agent
 ├─ Task工具: 通用Agent(设计) → 步骤1-7 → 设计文档
 └─ Task工具: 通用Agent(评估) → 评分 >= 8.5 准出
```

**详细指南**：[references/phase1-design.md](references/phase1-design.md)

---

## 阶段2：算子实现

**模式**：每个分支独立执行 Task 工具调度

```
for each branch:
    Task工具: 通用Agent(实现+审视) → 编译 → 测试 → 返回报告
    Task工具: 通用Agent(验收) → 审查 → 复跑测试 → 评分
    评分 >= 8.5? → 下一分支 : 修复后重审
```

**详细指南**：
- 概览：[references/phase2-implementation.md](references/phase2-implementation.md)
- 详细：[references/phase2-detailed-guide.md](references/phase2-detailed-guide.md)
- 审视清单：[references/code-review-checklist.md](references/code-review-checklist.md)

---

## 阶段3-6：测试与交付

| 阶段 | 内容 |
|-----|------|
| 阶段3 | 全面测试（Level 0-4） |
| 阶段4 | 问题处理（按需） |
| 阶段5 | 开发结果总结 |
| 阶段6 | 编写算子文档 |

**详细指南**：[references/phase3-testing.md](references/phase3-testing.md)

---

## 快速索引

### 模板
- 设计文档：[templates/design-template.md](templates/design-template.md)
- CMakeLists：[templates/CMakeLists-template.md](templates/CMakeLists-template.md)
- 分支实现：[templates/branch-implementation-prompt.md](templates/branch-implementation-prompt.md)

### 脚本
- `init_operator_project.sh` - 初始化算子目录
- `verify_environment.sh` - 环境验证
- `verify_cmake_config.py` - CMake 配置验证
- `verify_test_coverage.py` - 测试覆盖率验证

### 相关技能
- `ascendc-operator-kernel-design` - 算子设计指南
- `ascendc-api-best-practices` - API 最佳实践
- `ascendc-precision-debug` - 精度调试
- `ascendc-runtime-debug` - 运行时调试
- `ascendc-npu-arch` - NPU 架构

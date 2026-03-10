---
name: ascendc-kernel-develop-workflow
description: Ascend C 算子官方直调模式开发完整工作流程。覆盖需求分析、方案设计、算子实现、构建测试、结果总结、文档编写六个阶段。当用户需要开发 Ascend C 算子时触发：(1) 创建新算子 (2) 实现自定义 Kernel (3) 算子开发全流程指导 (4) 需要遵循官方开发规范。
---

# Ascend C 算子开发工作流程（官方直调模式）

## 工作流程图

```
用户输入算子需求
        |
        ▼
┌───────────────────┐
│   环境准备检查    │ ───▶ asc-devkit 不存在 ──▶ Clone asc-devkit
└───────────────────┘        git clone https://gitcode.com/cann/asc-devkit
        | 准备就绪
        ▼
┌─────────────────────────────────────┐
│         阶段一：方案设计             │
│  调用 /ascendc-npu-arch             │
│  调用 /ascendc-operator-kernel-     │
│  design 获取设计指导                │
│  调用 /ascendc-api-best-practices   │
└─────────────────────────────────────┘
        | plan 自动保存到 @docs/{算子名称}.md
        ▼
┌─────────────────────────────────────┐
│         阶段二：算子实现             │
│  创建目录、编写代码、测试脚本        │
└─────────────────────────────────────┘
        |
        ▼
┌─────────────────────────────────────┐
│      阶段三：构建和测试             │
│  Level 0~N 多级用例测试             │
└─────────────────────────────────────┘
        |
        ▼
   ┌─────────┐
   │遇到问题？│─── Yes ──▶ 调用 /ascendc-precision-debug
   └─────────┘
        | No
        ▼
┌─────────────────────────────────────┐
│      阶段四：结果总结               │
│      阶段五：文档编写               │
└─────────────────────────────────────┘
```

---

## 相关 Skills 协作

| Skill | 调用时机 | 作用 |
|-------|---------|------|
| `/ascendc-npu-arch` | 阶段一 | 查询目标芯片架构特性、架构条件编译 |
| `/ascendc-operator-kernel-design` | 阶段一 | 获取该类算子的详细设计指导和 Tiling 方法论 |
| `/ascendc-api-best-practices` | 阶段一/编码前 | 确认 API 正确用法，避免常见错误 |
| `/ascendc-precision-debug` | 阶段三/问题调试 | 精度问题诊断、分析和解决 |
| `/ascendc-docs-search` | 本地文档不足时 | 搜索华为昇腾官方文档 |

---

## 开始前必读

**在开始任何阶段前，必须先阅读以下两个核心参考文件：**

1. **[coding-standards.md](references/coding-standards.md)** - 目录结构、三条黄金法则、硬件适配性、常见错误
   - 包含：正确/错误的目录结构示例、禁止写死硬件参数的规则、全局聚合操作处理方法
   - 读取时机：阶段一开始前

2. **[examples.md](references/examples.md)** - 官方示例代码路径和用途说明
   - 包含：高性能模板路径、双缓冲+流水线示例位置
   - 读取时机：阶段二编码前

---

## 阶段详情参考

| 阶段 | 参考文件 | 内容 |
|-----|---------|------|
| 阶段一 | [phase1-design.md](references/phase1-design.md) | 需求分析、NPU架构查询、API映射、精度评估 |
| 阶段二 | [phase2-implementation.md](references/phase2-implementation.md) | 目录结构、CMake配置、核心实现、精度编码 |
| 阶段三 | [phase3-build-test.md](references/phase3-build-test.md) | 多级用例、精度测试顺序 |
| 阶段四 | [phase4-debug.md](references/phase4-debug.md) | 问题处理流程、常见问题排查 |
| 阶段五 | [phase5-summary.md](references/phase5-summary.md) | 开发结果总结 |
| 阶段六 | [phase6-documentation.md](references/phase6-documentation.md) | 文档编写 |

---

## 快速开始

### 阶段一：方案设计

1. 理解需求，明确数学公式
2. 调用 `/ascendc-npu-arch` 确认目标芯片架构
3. 调用 `/ascendc-operator-kernel-design` 获取设计指导
4. 调用 `/ascendc-api-best-practices` 确认 API 用法
5. 识别全局聚合操作，评估精度需求

**详细步骤**：[phase1-design.md](references/phase1-design.md)

### 阶段二：算子实现

1. 创建算子目录 `ops/{算子名}/`
2. 编写 `.asc` 文件、`CMakeLists.txt`
3. 遵循硬件适配性法则，使用基础矢量 API
4. 精度意识编码

**详细步骤**：[phase2-implementation.md](references/phase2-implementation.md)

### 阶段三：构建和测试

1. 创建验证脚本
2. 执行 Level 0~N 多级用例测试
3. 按精度测试顺序验证

**详细步骤**：[phase3-build-test.md](references/phase3-build-test.md)

### 阶段四~六：完成开发

- 遇到问题：调用 `/ascendc-precision-debug`
- 总结结果：[phase5-summary.md](references/phase5-summary.md)
- 编写文档：[phase6-documentation.md](references/phase6-documentation.md)

---

## 进度跟踪

使用 TaskList 查看当前任务状态，按 ID 顺序执行任务。

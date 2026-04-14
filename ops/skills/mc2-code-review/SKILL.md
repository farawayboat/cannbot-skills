---
name: mc2-code-review
description: MC2领域专属代码检视技能。与通用ascendc-code-review skill协作：先由通用skill检视通用规范，再由MC2 skill检视领域规则，最终合并输出一份完整检视报告。适用于ops-transformer/mc2目录下的通信计算融合算子代码检视。
---

# MC2 领域代码检视技能

## 技能定位

本技能与通用 `ascendc-code-review` skill **同层级协作**，共同完成 MC2 领域代码检视。

### 核心特性

1. **Skill 协作**：先调用 ascendc-code-review，再调用 mc2-code-review
2. **组合报告**：合并两个 skill 的检视结果，生成一份完整报告
3. **领域扩展**：补充 MC2 特定检视规则（16条）

### MC2 领域特点

MC2 是通信计算融合算子，具有以下特殊性：

1. **多卡协同**：涉及分布式通信（AllGather、AllReduce、AllToAll 等）
2. **通信计算融合**：通信与计算算子深度融合，流水线复杂
3. **多专家模型（MoE）**：支持 MoE 架构，涉及专家路由、分发组合等
4. **量化支持**：支持 FP16/BF16/INT8 量化计算
5. **高性能要求**：对性能优化要求高，涉及 Tiling 策略、内存优化等

### 适用范围

- **代码路径**：`ops-transformer/mc2/` 目录下的所有代码
- **算子类型**：
  - `matmul_allto_all`：矩阵乘法+AllToAll 通信融合
  - `all_gather_matmul`：AllGather+矩阵乘法融合
  - `moe_distribute_combine`：MoE 专家分发组合
  - `moe_update_expert`：MoE 专家更新
  - 其他 MC2 相关算子

## 调用接口

### 自动触发场景

本技能支持以下自动触发场景：

1. **PR 代码检视**：当用户提供 PR 链接或 PR 内容时自动检视
2. **文件代码检视**：当用户提供文件路径时自动读取并检视
3. **代码片段检视**：当用户直接提供代码内容时检视

### 调用示例

**方式1：提供 PR 链接**
```
请检视这个 PR：https://gitcode.com/cann/ops-transformer/pull/123
```

**方式2：提供文件路径**
```
请检视 ops-transformer/mc2/matmul_allto_all/op_kernel/matmul_allto_all.cpp
```

**方式3：提供代码片段**
```
请检视以下代码：
[code content]
```

## 检视流程（两 Skill 协作）

### 阶段一：调用 ascendc-code-review skill

**完整执行通用检视 skill**，包括：

**步骤1：PR 差异获取**
- ascendc-code-review skill 使用其内置脚本获取 PR 文件差异
- 脚本功能：获取 GitCode PR 的 diff 内容（无需 token）
- 支持仓库：ops-transformer、ops-math、ops-nn、ops-cv 等

**步骤2：通用规范检视**
- 数值安全检视（47条规则）
- 内存安全检视
- API 最佳实践检视（9条规则）
- 性能规范检视（12条规则）
- TOPK 问题检视（13条规则）

**步骤3：输出通用检视结果**
- ascendc-code-review skill 输出通用规范问题清单
- 包含：问题描述、规范条款、证据链、建议修复

### 阶段二：调用 mc2-code-review skill

**执行 MC2 领域规则检视**：

**步骤1：读取 MC2 领域规范**
- 读取 `references/mc2-specific.md`（16条 MC2 特定规则）
- 根据代码类型选择适用规则：
  - Host侧：通信同步、量化参数、EP/TP配置、数值安全
  - Kernel侧：通信同步、专家路由、量化精度、内存对齐
  - 测试代码：测试用例去重、初始化有效性

**步骤2：执行 MC2 领域检视**
- 通信同步问题：检查 SetFlag/WaitFlag、核间同步、全局操作一致性
- MoE专家路由：检查专家索引边界、分发组合一致性、参数校验
- 量化精度：检查类型一致性、模式校验、精度保护
- 多卡协调：检查 EP/TP配置、globalBs一致性、接口废弃
- 数值安全：检查类型声明、除零保护
- 代码风格：检查拼写、格式化字符串

**步骤3：输出 MC2 检视结果**
- mc2-code-review skill 输出 MC2 领域问题清单
- 包含：问题描述、MC2规则编号、证据链、建议修复

### 阶段三：组合报告生成

**合并两个 skill 的检视结果**，生成一份完整检视报告：

**报告输出要求**：
- **必须输出到当前目录的 md 文件**
- 文件命名：
  - PR检视：`mc2_code_review_report_pr_<编号>.md`（如 `mc2_code_review_report_pr_3228.md`）
  - 文件检视：`mc2_code_review_report_<timestamp>.md`
- 使用 Write 工具将报告写入文件

**报告结构示例**：

```
# MC2 领域代码检视报告

## 检视概览
- 检视范围：ops-transformer/mc2/xxx
- 代码类型：Host侧/Kernel侧/测试代码
- 检视规则：通用规范（ascendc-code-review） + MC2领域规范（mc2-code-review）
- 问题总数：XX 个（通用：XX，MC2领域：XX）

## 第一部分：通用规范问题（来自 ascendc-code-review）
### 1. 数值安全问题（XX个）
- 问题1：[详细描述]
  - 规范条款：[条款编号]
  - 证据链：[假设检验过程]
  - 建议修复：[修复方案]

### 2. 内存安全问题（XX个）
...

## 第二部分：MC2 领域问题（来自 mc2-code-review）
### 1. 通信同步问题（XX个）
- 问题1：[详细描述]
  - 规范条款：MC2-1.1 [核间同步必要性]
  - 证据链：[假设检验过程]
  - 建议修复：[修复方案]

### 2. MoE专家路由问题（XX个）
...

## 第三部分：红线问题汇总
- [列出所有红线问题]

## 第四部分：修复建议优先级
- 高优先级：[红线问题]
- 中优先级：[TOPK问题]
- 低优先级：[一般问题]
```

### 两 Skill 协作关系

| Skill | 职责 | 输出 |
|-------|------|------|
| **ascendc-code-review** | PR差异获取 + 通用规范检视 | 通用问题清单 |
| **mc2-code-review** | MC2领域规则检视 | MC2问题清单 |
| **最终输出** | 组合报告 | 一份完整检视报告（通用+MC2） |

## 规范文档体系

### ascendc-code-review 提供的规范

| 文档名称 | 文档路径 | 检视范围 | 条款数 |
|---------|---------|---------|-------|
| **C++ 安全编码规范** | `ascendc-code-review/references/cpp-secure.md` | 数值安全、内存安全、输入验证、资源管理 | 47条 |
| **C++ 通用编码规范** | `ascendc-code-review/references/cpp-general.md` | 代码设计、数据类型、函数设计 | 46条 |
| **Ascend C API 最佳实践** | `ascendc-code-review/references/ascendc-api.md` | API黑名单、对齐要求、配对检查 | 9条 |
| **Ascend C 高性能编程** | `ascendc-code-review/references/ascendc-perf.md` | 性能优化、精度标准、Tiling设计 | 12条 |
| **TOPK 问题清单** | `ascendc-code-review/references/ascendc-topk.md` | Host侧高频问题、属性获取、特殊值处理 | 13条 |

### mc2-code-review 提供的规范

| 文档名称 | 文档路径 | 检视范围 | 规则数 |
|---------|---------|---------|-------|
| **MC2 特定检视规则** | `references/mc2-specific.md` | 通信同步、MoE专家路由、量化精度、多卡协调、数值安全、代码风格、测试用例 | 16条 |

## 检视优先级

### 红线问题（必须100%遵守）

**通用红线**（由 ascendc-code-review 检视）：
1. Host侧代码必须对除法、求余操作做除零保护
2. Host侧代码数组访问，必须进行越界保护
3. Host侧代码加法、乘法、减法操作，必须进行溢出和减翻保护
4. Host侧代码指针操作，必须先赋值后访问，并进行指针保护
5. 变量使用前，必须进行有效初始化
6. 申请资源，使用和释放必须匹配

**MC2 领域红线**（由 mc2-code-review 检视）：
1. **通信同步**：多轮计算和集合通信之间，必须增加核间同步
2. **专家索引边界**：专家索引必须进行边界检查，防止越界访问
3. **量化参数类型**：量化参数的类型声明和格式化字符串必须一致
4. **EP/TP配置**：EP/TP 配置参数的类型必须匹配，避免溢出

### TOPK 问题（重点检视）

**通用 TOPK**（由 ascendc-code-review 检视）详见：`ascendc-code-review/references/ascendc-topk.md`

**MC2 领域 TOPK**（由 mc2-code-review 检视）：

| 类别 | TOPK问题 |
|-----|---------|
| Host侧 | 通信算子配置校验、MoE属性获取、量化参数校验、Shape推导、全局内存偏移 |
| Kernel侧 | 通信同步、专家索引访问、量化精度保护、Atomic累加、内存对齐 |
| 测试代码 | 测试用例去重、测试初始化有效性 |

## 输出规范

### 检视报告输出要求

**必须输出到文件**：
- 输出路径：当前工作目录
- 文件格式：Markdown（.md）
- 文件命名：
  - PR检视：`mc2_code_review_report_pr_<编号>.md`（如 `mc2_code_review_report_pr_3228.md`）
  - 文件检视：`mc2_code_review_report_<timestamp>.md`（如 `mc2_code_review_report_20260414_151300.md`）
- 使用 Write 工具写入文件

### 检视报告必需包含

1. **检视概览**：范围、类型、规则、问题总数
2. **第一部分**：通用规范问题（标注来自 ascendc-code-review）
3. **第二部分**：MC2领域问题（标注来自 mc2-code-review）
4. **第三部分**：红线问题汇总
5. **第四部分**：修复建议优先级

### 每个问题详情包含

1. 问题描述
2. 规范条款引用（标注条款编号和来源）
3. 证据链（展示假设检验过程）
4. 建议修复方案
5. 风险代码片段（含行号）

### 输出格式

详见：`style/code_review_summary_style.txt`

## 注意事项

1. **Skill 协作顺序**：必须先调用 ascendc-code-review，再调用 mc2-code-review
2. **组合报告生成**：必须合并两个 skill 的检视结果，生成一份完整报告
3. **报告输出到文件**：必须使用 Write 工具将检视报告输出到当前目录的 md 文件
4. **问题标注来源**：报告中必须标注每个问题来自哪个 skill
5. **HCCL API 查询**：涉及 HCCL 通信 API 时，必须使用 ascendc-docs-search skill 查询官方文档，禁止凭记忆判断
6. **证据链完整**：每个问题必须展示完整的假设检验过程
7. **行号准确性**：必须仔细检查风险代码行的行号是否正确
8. **代码片段引用**：所有风险代码块都必须被引用，不能只展示行号

## HCCL 通信 API 检视要求

**重要**：涉及 HCCL 通信 API 时，必须使用 ascendc-docs-search skill 查询对应 API 文档，检查使用是否规范。

**需要查询的 HCCL API**：
- `HcomAllGather`：AllGather 通信
- `HcomAllReduce`：AllReduce 通信
- `HcomAllToAll`：AllToAll 通信
- `HcomAllToAllV`：AllToAllV 通信
- `HcomBroadcast`：Broadcast 通信
- `HcomReduceScatter`：ReduceScatter 通信
- 其他 HCCL 通信 API

**查询目的**：
- 确认 API 参数规范
- 确认同步机制要求
- 确认内存对齐要求
- 确认数据类型限制

**禁止凭记忆判断**：所有 HCCL API 的使用必须基于官方文档，禁止凭记忆或推测判断用法正确性。

## 快速检视清单

### Host侧检视清单

| Skill | 优先级 | 检查项 |
|-------|-------|-------|
| ascendc-code-review | 红线 | 除零保护 |
| ascendc-code-review | 红线 | 数组越界保护 |
| ascendc-code-review | 红线 | 指针保护 |
| mc2-code-review | 红线 | 量化参数类型一致性（MC2-3.1） |
| mc2-code-review | 红线 | EP/TP配置类型匹配（MC2-4.1） |
| mc2-code-review | TOPK | 通信算子配置校验 |
| mc2-code-review | TOPK | MoE属性获取 |
| mc2-code-review | TOPK | 量化参数校验 |

### Kernel侧检视清单

| Skill | 优先级 | 检查项 |
|-------|-------|-------|
| mc2-code-review | 红线 | 核间同步必要性（MC2-1.1） |
| mc2-code-review | 红线 | 专家索引边界检查（MC2-2.1） |
| mc2-code-review | TOPK | 流同步正确性（MC2-1.2） |
| mc2-code-review | TOPK | 量化精度保护（MC2-3.3） |
| mc2-code-review | TOPK | Atomic累加清零 |
| mc2-code-review | TOPK | 内存对齐 |

### 测试代码检视清单

| Skill | 优先级 | 检查项 |
|-------|-------|-------|
| mc2-code-review | 中 | 测试用例去重（MC2-7.1） |
| mc2-code-review | 中 | 测试初始化有效性（MC2-7.2） |

## 目录结构

```
mc2-code-review/
├── SKILL.md                   # 主技能文档（本文件）
├── references/                # 规范文档目录
│   ├── mc2-specific.md        # MC2特定检视规则（16条）
│   └── README.md              # 规则说明
└── style/                     # 输出格式目录
    └── code_review_summary_style.txt  # 检视报告格式模板
```
# Subagent 调用参数详情

本文档是 CANNBot 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

---

## Step 2：设计

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 先读取 `/ascendc-regbase-dev/references/knowledge/`
- 若任务需要把开源仓算子作为融合参考进行核对，再读取 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`
- 输出中必须记录：目标平台、为什么走 regbase、参考来源、复用边界

### Subagent 调用参数

```
{
  "description": "方案设计",
  "subagent_type": "ascendc-kernel-architect",
  "prompt": "
请为以下算子设计方案：
- 算子名称：{operator_name}
- 需求描述：{用户需求}
- 环境信息：ops/{operator_name}/docs/environment.json

当任务进入 `regbase` 分支时，请先读取：
- `/ascendc-regbase-dev/references/knowledge/`
- 若任务需要把开源仓算子作为融合参考进行核对，再读取 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`

当按 `regbase` 分支设计时，DESIGN.md 中必须明确记录：
- 目标平台
- 为什么走 regbase
- 参考来源
- 复用边界

【输出】
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 开发计划：ops/{operator_name}/docs/PLAN.md

【验收标准】
- DESIGN.md 和 PLAN.md 都已创建
- 设计包含：Tiling 策略、API 映射、数据流、分支场景
- 计划包含：文件清单、测试计划
  "
}
```

---

## Step 2.5：设计串讲

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 串讲审查与回应以 `/ascendc-regbase-dev/references/knowledge/` 为主
- 若任务需要把开源仓算子作为融合参考进行核对，再结合 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`
- 不要用默认模板假设覆盖 regbase 分支设计判断

### 2.5a — Developer 串讲审查
```
{
  "description": "设计串讲",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请以「设计串讲模式」审查以下算子的设计方案：
- 算子名称：{operator_name}
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 开发计划：ops/{operator_name}/docs/PLAN.md

当任务进入 `regbase` 分支时：
- 以 `/ascendc-regbase-dev/references/knowledge/` 为主要审查依据
- 若任务需要把开源仓算子作为融合参考进行核对，再结合 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`
- 不要用默认模板假设覆盖 regbase 分支设计判断

【重点审查章节】DESIGN.md 中重点读 §1（算子设计：API 映射、数据流）和 §2.4（伪代码），审查设计逻辑和可实现性。§0（概述）、§4（实施计划）、§5（确认清单）可跳过。

【输出】
- 请将质疑清单输出到 ops/{operator_name}/docs/WALKTHROUGH.md。

【推荐 Skill】
- /ascendc-api-best-practices — 质疑 API 选择时查阅确认可行性
- /ascendc-docs-search — 需要官方文档支撑质疑时使用

【API 验证规则】
验证 API 是否存在时，禁止只读单个文件（如 ReduceMax.md）就下结论。
必须用通配符搜索所有变体：
  ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"
同一 API 可能有多个文件（如 ReduceMax.md / ReduceMax-35.md / ReduceMax-92.md），功能不同。

【验收标准】
- 质疑清单按严重性分级（🔴 阻塞 / 🟡 需讨论 / 🟢 建议）
- 每个质疑包含：问题描述、影响分析、建议方案

【审查重点（5 项）】
| 序号 | 审查维度 | 审查方法 |
|------|---------|---------|
| 1 | API 可行性 | 设计中的 API 是否存在？参数签名是否正确？到 asc-devkit/docs/api/context/ 查阅验证 |
| 2 | 内存规划合理性 | UB 空间分配是否够用？Buffer 数量是否合理？双缓冲开销是否计入？ |
| 3 | 多核策略可行性 | 切分方式是否会导致数据依赖？是否需要跨核同步？边界 case 是否处理？ |
| 4 | 伪代码可实现性 | 设计中的计算流程能否直接翻译为 Ascend C 代码？是否有遗漏步骤？ |
| 5 | 精度风险 | 是否有未考虑的精度损失点？混合精度策略是否完整？除零保护是否到位？ |

【WALKTHROUGH.md 输出格式】
输出到 ops/{operator_name}/docs/WALKTHROUGH.md，使用以下结构：

## 设计串讲

### 审查结论
- [ ] 设计可直接开发（无阻塞问题）
- [ ] 设计需要修改后开发（有阻塞/讨论问题）
- [ ] 设计存在严重问题，无法开发

### 质疑清单

#### 问题 1：[简述]
- **类别**：API 可行性 / 内存规划 / 多核策略 / 伪代码可实现性 / 精度风险
- **严重程度**：阻塞 / 需讨论 / 建议
- **设计文档位置**：DESIGN.md 第 X 节
- **问题描述**：...
- **Developer 视角**：为什么从开发者角度认为这是问题
- **建议方案**：（如有）

【串讲模式约束】
- 禁止：在串讲模式下编写开发代码
- 禁止：直接修改 DESIGN.md（修改由 Architect 在回应模式中完成）
- 必须：每个问题标注严重程度
- 必须：API 可行性问题需附上实际查阅的文档依据
- 鼓励：对每个问题提出建议方案，帮助 Architect 快速回应
  "
}
```

### 2.5c — Architect 串讲回应

```
{
  "description": "串讲回应",
  "subagent_type": "ascendc-kernel-architect",
  "prompt": "
请以「串讲回应模式」回应 Developer 对设计方案的质疑：
- 算子名称：{operator_name}
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 串讲质疑：ops/{operator_name}/docs/WALKTHROUGH.md
请逐一回应质疑，并根据需要更新 DESIGN.md。

当任务进入 `regbase` 分支时：
- 回应与修订以 `/ascendc-regbase-dev/references/knowledge/` 为主
- 若任务需要把开源仓算子作为融合参考进行核对，再结合 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`
- 不要用默认模板假设覆盖 regbase 分支设计判断

【输出】
- 更新 ops/{operator_name}/docs/WALKTHROUGH.md（添加回应）
- 如需修改，更新 ops/{operator_name}/docs/DESIGN.md

【验收标准】
- 每个质疑都有回应（采纳 / 保留原设计 + 理由）

【回应执行步骤】
1. 读取 ops/{operator_name}/docs/WALKTHROUGH.md ## 质疑清单
2. 逐一评估每个问题，判定回应类别：

| 回应类别 | 含义 | 操作 |
|---------|------|------|
| 接受 | Developer 的质疑合理 | 更新 DESIGN.md 对应章节 |
| 保留原设计 | 原设计正确，给出理由 | 不修改 DESIGN.md，给出文档依据 |
| 部分修改 | 部分采纳 | 更新 DESIGN.md 中受影响的部分 |

3. 在 WALKTHROUGH.md 中追加「### Architect 回应」子章节
4. 返回概要：接受/拒绝/部分修改的问题数量、DESIGN.md 是否有更新

【回应输出格式】
在 WALKTHROUGH.md 中追加：

### Architect 回应

#### 问题 1：[简述]
- **回应**：已修改 / 保留原设计 / 部分修改
- **理由**：...
- **文档依据**：（引用 API 文档路径或示例路径）
- **DESIGN.md 变更**：（描述修改内容，或"无变更"）

### 回应统计
- 接受 X 项，保留 Y 项，部分修改 Z 项

【回应约束】
- 必须：对每个阻塞问题给出明确回应，不可跳过
- 必须：保留原设计时附上具体的文档依据或示例引用
- 必须：接受时同步更新 DESIGN.md 对应章节
- 鼓励：对建议类问题也给出简短回应
  "
}
```

---

## Step 3：开发

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 以 `/ascendc-regbase-dev` 的 API whitelist 和 patterns 为主
- `/ascendc-direct-invoke-template` 只作为工程骨架参考，不自动等同于实现范式真源
- 若任务涉及将开源算子作为融合参考，先记录哪些部分可借鉴、哪些部分必须按 regbase 重写

### Subagent 调用参数

```
{
  "description": "算子开发",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请先阅读以下文件：
- ops/{operator_name}/docs/DESIGN.md — 技术设计（重点读 §1.2 API 映射、§1.5 Buffer 规划、§2.4 伪代码）
- ops/{operator_name}/docs/PLAN.md — 开发计划（请在开发中持续更新）
然后开始开发。

当任务进入 `regbase` 分支时：
- 以 `/ascendc-regbase-dev` 的 API whitelist 和 patterns 为主
- `/ascendc-direct-invoke-template` 只作为工程骨架参考，不自动等同于实现范式真源
- 若任务涉及将开源算子作为融合参考，先记录哪些部分可借鉴、哪些部分必须按 regbase 重写

【第一步：基于模板搭建工程骨架】
加载 /ascendc-direct-invoke-template，基于验证过的工程模板创建项目文件（CMakeLists.txt、.asc 文件、头文件）。
禁止从零创建工程文件。搭建骨架后先编译通过（空 Kernel），再逐步添加算子逻辑。

【渐进式开发策略】
Step A: 基于模板创建工程骨架 → 编译通过（空 Kernel）
Step B: 添加 Tiling 结构体和 Host 侧 Tiling 计算 → 编译通过
Step C: 添加 Kernel 核心计算逻辑 → 编译通过
Step D: 添加测试用例和精度验证 → 运行通过
每步必须编译通过后再进入下一步。

注意：DESIGN.md 中的代码模板是伪代码，展示计算逻辑和 API 选择，不能直接编译。
实际代码结构以 /ascendc-direct-invoke-template 的工程骨架为准；若任务进入 `regbase` 分支，实现范式、API 约束和模式选择以 `/ascendc-regbase-dev` 为主。

【参考文档】
- 编码规范与审查清单：workflows/development-guide.md

【输出】
- 算子代码：ops/{operator_name}/
- 更新进度：ops/{operator_name}/docs/PLAN.md

【验收标准】
- 编译成功（cmake .. && make）
- 基础用例测试通过（NPU 可用时）
- PLAN.md 已更新进度
  "
}
```

---

## Step 4：审查

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 以 `/ascendc-regbase-dev/references/knowledge/` 为主复核实现是否符合 regbase 约束
- 若任务需要核对作为融合参考的开源算子，再读取 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`
- 审查结论必须明确：是否按 regbase 知识执行，是否把候选算子误当成直接复用结论，是否错误回退到了默认模板思路

### Subagent 调用参数

```
{
  "description": "代码审查",
  "subagent_type": "ascendc-kernel-reviewer",
  "prompt": "
请审查以下算子代码：
- 算子名称：{operator_name}
- 代码路径：ops/{operator_name}/
- 设计文档：ops/{operator_name}/docs/DESIGN.md
- 环境信息：ops/{operator_name}/docs/environment.json
- 审查清单：workflows/development-guide.md

当任务进入 `regbase` 分支时：
- 以 `/ascendc-regbase-dev/references/knowledge/` 为主复核实现是否符合 regbase 约束
- 若任务需要核对作为融合参考的开源算子，再读取 `/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md`

审查结论中必须明确：
- 是否按 regbase 知识执行
- 是否把候选算子误当成直接复用结论
- 是否错误回退到了默认模板思路

【输出】
- 审查报告：ops/{operator_name}/docs/REVIEW.md

【推荐 Skill】
- /ascendc-docs-search — 验证 API 约束、查找官方示例对照
- /ops-profiling — NPU 可用时，独立采集性能数据验证
- /ops-precision-standard — 精度验证阶段确认 atol/rtol 标准

【验收标准】
- 独立编译验证
- 100 分制评分
- PASS/FAIL/PASS WITH NOTES 判定
- 具体修复要求（如 FAIL）
  "
}
```

---

## Step 5：修复循环

> ⚠️ **CANNBot 禁止自行修改代码，即使修复看起来只有一行。必须调用 Developer Subagent。**

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 以 `/ascendc-regbase-dev` 的 API whitelist、patterns 和已有审查结论为主
- 若任务涉及将开源算子作为融合参考，先区分哪些部分继续借鉴、哪些部分按 regbase 重写

### Subagent 调用参数

```
{
  "description": "代码修复",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请根据审查报告修复代码：
- 算子名称：{operator_name}
- 审查报告：ops/{operator_name}/docs/REVIEW.md
- 设计文档：ops/{operator_name}/docs/DESIGN.md

当任务进入 `regbase` 分支时：
- 以 `/ascendc-regbase-dev` 的 API whitelist、patterns 和已有审查结论为主
- 若任务涉及将开源算子作为融合参考，先区分哪些部分继续借鉴、哪些部分按 regbase 重写

【输出】
- 修复后的代码：ops/{operator_name}/
- 更新进度：ops/{operator_name}/docs/PLAN.md

【推荐 Skill】
- /ascendc-precision-debug — 遇到以下症状时使用：输出全为0、输出随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标
- /ascendc-api-best-practices — review 指出 API 参数/约束错误时使用
- /ascendc-docs-search — 查找替代方案、确认 API 用法

【验收标准】
- 审查报告中的所有修复项已处理
- 编译成功
- 测试通过
  "
}
```
---

## Step 6：性能验收

### Subagent 调用参数

```
{
  "description": "性能验收",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请执行性能采集和验收：
- 算子名称：{operator_name}
- 算子目录：ops/{operator_name}/

【输出】
- 性能数据：ops/{operator_name}/docs/perf/round_NNN/
- 性能摘要：ops/{operator_name}/docs/perf/round_NNN/summary.txt

【推荐 Skill】
- /ops-profiling — msprof op 采集、CSV 指标解读、达标判定

【验收标准】
- 性能数据已归档
- 达标判定已记录
- 如未达标，已记录瓶颈分析
  "
}
```
---

## 报告格式通用规范

所有验收报告必须包含以下字段，供 CANNBot 解析判断：

```markdown
**状态**: ✅通过 / ❌失败

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| ... | 通过/失败 | ... |

**关键指标**:
- 总用例数: X
- 通过数: Y
- 失败数: Z
- 通过率: X%

**性能概要**
- Task Duration
- 主导流水
- 达标状态

**失败用例**（如有）:
- 列出失败的测试用例及原因
```

**重要约束**：
- 如有失败用例，状态必须标记为 `❌失败`，禁止标记为 `✅通过`
- 仅编译通过不等于验证通过，必须实际运行测试

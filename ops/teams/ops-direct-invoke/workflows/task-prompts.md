# Subagent 调用参数详情

本文档是 CANNBot 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

---

## Step 2：设计

### Subagent 调用参数

```
{
  "description": "方案设计",
  "subagent_type": "ascendc-kernel-designer",
  "prompt": "
请为以下算子设计方案：
- 算子名称：{operator_name}
- 需求描述：{用户需求}
- 环境信息：ops/{operator_name}/docs/environment.json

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
- 禁止：直接修改 DESIGN.md（修改由 Designer 在回应模式中完成）
- 必须：每个问题标注严重程度
- 必须：API 可行性问题需附上实际查阅的文档依据
- 鼓励：对每个问题提出建议方案，帮助 Designer 快速回应
  "
}
```

### 2.5c — Designer 串讲回应

```
{
  "description": "串讲回应",
  "subagent_type": "ascendc-kernel-designer",
  "prompt": "
请以「串讲回应模式」回应 Developer 对设计方案的质疑：
- 算子名称：{operator_name}
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 串讲质疑：ops/{operator_name}/docs/WALKTHROUGH.md
请逐一回应质疑，并根据需要更新 DESIGN.md。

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

3. 在 WALKTHROUGH.md 中追加「### Designer 回应」子章节
4. 返回概要：接受/拒绝/部分修改的问题数量、DESIGN.md 是否有更新

【回应输出格式】
在 WALKTHROUGH.md 中追加：

### Designer 回应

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

## Step 2.8：测试用例设计

### 2.8a — TestDesigner 可测试性串讲

```
{
  "description": "可测试性串讲",
  "subagent_type": "ascendc-test-designer",
  "prompt": "
请以「可测试性串讲模式」审查以下算子的设计方案：
- 算子名称：{operator_name}
- 技术设计：ops/{operator_name}/docs/DESIGN.md

【审查维度（可测试性反模式清单）】
逐项检查以下 5 项，每项必须给出结论（命中/未命中）：

| ID | 反模式 | 检查方法 |
|----|--------|---------|
| TA-001 | 分支场景不完整 | DESIGN.md 中的分支（tail/对齐/单核/空tensor）是否都有明确的输入条件和预期行为，能否直接转化为测试用例 |
| TA-002 | 边界条件模糊 | shape=1、shape=0、非对齐长度等边界是否有明确定义，还是仅笼统提及「处理边界」 |
| TA-003 | 精度策略不可验证 | 混合精度/数值稳定性处理是否有可量化的验收指标（dtype→threshold 映射是否完整） |
| TA-004 | 中间结果不可观测 | 多步计算流程中，精度出问题时是否有可验证的中间状态用于定位 |
| TA-005 | 异常路径缺失 | 除零、溢出、NaN/Inf 输入等异常场景是否在设计中体现 |

【输出】
- 请将可测试性质疑清单追加到 ops/{operator_name}/docs/WALKTHROUGH.md。

【推荐 Skill】
- /ops-precision-standard — 验证精度策略是否有量化标准

【验收标准】
- 5 项反模式逐项给出结论（命中/未命中）
- 命中的项按严重性分级（🔴 阻塞 / 🟡 需讨论 / 🟢 建议）
- 每个命中项包含：问题描述、对测试设计的影响、建议方案

【WALKTHROUGH.md 输出格式】
追加到 ops/{operator_name}/docs/WALKTHROUGH.md，使用以下结构：

## 可测试性串讲

### 审查结论
- [ ] 设计可测试性充分（无阻塞问题）
- [ ] 设计需补充可测试性信息（有阻塞/讨论问题）

### 反模式检查

#### TA-001：分支场景不完整
- **结论**：命中 / 未命中
- **严重程度**：阻塞 / 需讨论 / 建议（仅命中时）
- **问题描述**：...
- **对测试设计的影响**：无法为哪些场景设计测试用例
- **建议方案**：（如有）

...（TA-002 ~ TA-005 同格式）

【串讲模式约束】
- 禁止：编写测试代码或 reference 实现
- 禁止：直接修改 DESIGN.md
- 必须：5 项反模式全部检查，不可跳过
- 必须：命中的项标注严重程度
  "
}
```

### 2.8a-respond — Designer 回应可测试性质疑

```
{
  "description": "可测试性串讲回应",
  "subagent_type": "ascendc-kernel-designer",
  "prompt": "
请以「串讲回应模式」回应 TestDesigner 对设计方案可测试性的质疑：
- 算子名称：{operator_name}
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 可测试性质疑：ops/{operator_name}/docs/WALKTHROUGH.md ## 可测试性串讲
请逐一回应质疑，并根据需要更新 DESIGN.md。

【输出】
- 更新 ops/{operator_name}/docs/WALKTHROUGH.md（添加回应）
- 如需修改，更新 ops/{operator_name}/docs/DESIGN.md

【验收标准】
- 每个阻塞/需讨论问题都有回应（接受 / 保留原设计 + 理由）

【回应执行步骤】
1. 读取 ops/{operator_name}/docs/WALKTHROUGH.md ## 可测试性串讲
2. 逐一评估命中的反模式项，判定回应类别：

| 回应类别 | 含义 | 操作 |
|---------|------|------|
| 接受 | TestDesigner 的质疑合理 | 更新 DESIGN.md 补充缺失信息 |
| 保留原设计 | 原设计已充分，给出理由 | 不修改 DESIGN.md，给出依据 |
| 部分修改 | 部分采纳 | 更新 DESIGN.md 中受影响的部分 |

3. 在 WALKTHROUGH.md 的 ## 可测试性串讲 下追加「### Designer 回应」子章节
4. 返回概要：接受/保留/部分修改的数量、DESIGN.md 是否有更新

【回应输出格式】
在 WALKTHROUGH.md ## 可测试性串讲 下追加：

### Designer 回应

#### TA-XXX：[简述]
- **回应**：已修改 / 保留原设计 / 部分修改
- **理由**：...
- **DESIGN.md 变更**：（描述修改内容，或"无变更"）

### 回应统计
- 接受 X 项，保留 Y 项，部分修改 Z 项

【回应约束】
- 必须：对每个阻塞问题给出明确回应，不可跳过
- 必须：保留原设计时附上具体依据
- 必须：接受时同步更新 DESIGN.md 对应章节
  "
}
```

### 2.8b — TestDesigner 测试用例设计

### Subagent 调用参数

```
{
  "description": "测试用例设计",
  "subagent_type": "ascendc-test-designer",
  "prompt": "
请为以下算子设计测试用例：
- 算子名称：{operator_name}
- 设计文档：ops/{operator_name}/docs/DESIGN.md
- 环境信息：ops/{operator_name}/docs/environment.json

【输出】
- 测试用例计划：ops/{operator_name}/docs/TEST_PLAN.md
- Reference 实现（可选）：ops/{operator_name}/reference.py

【验收标准】
- TEST_PLAN.md 已创建
- 包含 Random、Boundary、Extreme 三类测试用例
- 每类用例至少 2 组，标注输入 shape、dtype、预期输出
- 精度标准标注（MERE/MARE Threshold 来源）

【推荐 Skill】
- /ops-precision-standard — 获取精度阈值标准
- /cann-reference-and-test — 参考测试用例设计方法

【TEST_PLAN.md 输出格式】

## 测试用例计划

### 精度标准
- 标准：community（ops-precision-standard/reference/float_compute_community.md）
- FP16: Threshold = 2^-10 ≈ 0.000977, MARE Threshold = 10 * Threshold
- FP32: Threshold = 2^-13 ≈ 0.000122, MARE Threshold = 10 * Threshold
- BF16: Threshold = 2^-7 ≈ 0.00781, MARE Threshold = 10 * Threshold

### 测试用例

#### Random 测试
| 用例ID | Shape | Dtype | 值域 | 预期 |
|--------|-------|-------|------|------|
| R001 | [8, 128] | float16 | [-1, 1] | MERE < Threshold |

#### Boundary 测试
| 用例ID | Shape | Dtype | 说明 | 预期 |
|--------|-------|-------|------|------|
| B001 | [1] | float16 | 单元素 | 精确匹配 |
| B002 | [1, 1, 1] | float16 | 最小shape | MERE < Threshold |

#### Extreme 测试
| 用例ID | Shape | Dtype | 说明 | 预期 |
|--------|-------|-------|------|------|
| E001 | [4, 4] | float16 | 全零 | 精确匹配 |
| E002 | [4, 4] | float16 | 全相同值 | MERE < Threshold |
  "
}
```

---

## Step 3：开发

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
实际代码结构以 /ascendc-direct-invoke-template 的工程模板为准。

【参考文档】
- 编码规范与审查清单：workflows/development-guide.md
- 测试用例计划：ops/{operator_name}/docs/TEST_PLAN.md

【输出】
- 算子代码：ops/{operator_name}/
- 更新进度：ops/{operator_name}/docs/PLAN.md

【验收标准】
- 编译成功（cmake .. && make）
- 按 TEST_PLAN.md 执行测试验证
- 测试结果记录到 ops/{operator_name}/docs/test_results.md
- PLAN.md 已更新进度

【测试验证要求】
开发完成后必须按 TEST_PLAN.md 执行验证：

1. **执行所有测试用例**：Random、Boundary、Extreme
2. **精度验证**：使用 MERE/MARE 指标对拍（Threshold 来自 TEST_PLAN.md）
3. **记录结果**：输出到 test_results.md

【test_results.md 输出格式】
```markdown
## 测试验证报告

| 用例ID | 类型 | Shape | Dtype | MERE | MARE | Threshold | 达标状态 |
|--------|------|-------|-------|------|------|-----------|---------|
| R001 | Random | [8, 128] | float16 | ... | ... | 0.000977 | ✅ |
| B001 | Boundary | [1] | float16 | 0 | 0 | 0.000977 | ✅ |
| E001 | Extreme | [4, 4] | float16 | 0 | 0 | 0.000977 | ✅ |

**通过率**: X/Y (Z%)
**精度标准来源**: TEST_PLAN.md
```

【推荐 Skill】
- /ops-precision-standard — 查询精度阈值标准
- /cann-reference-and-test — 参考对拍逻辑实现
  "
}
```

---

## Step 4：审查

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

【输出】
- 审查报告：ops/{operator_name}/docs/REVIEW.md

【推荐 Skill】
- /ascendc-docs-search — 验证 API 约束、查找官方示例对照
- /ops-profiling — NPU 可用时，独立采集性能数据验证
- /ops-precision-standard — 精度验证阶段确认 atol/rtol 标准
- /cann-reference-and-test — 参考对拍逻辑验证

【验收标准】
- 独立编译验证
- 100 分制评分
- PASS/FAIL/PASS WITH NOTES 判定
- 具体修复要求（如 FAIL）

【测试结果检查】
审查时必须检查 docs/test_results.md 和 TEST_PLAN.md：

| 检查项 | 标准 | 不达标处理 |
|--------|------|-----------|
| TEST_PLAN.md 存在 | 测试用例已提前设计 | FAIL — 要求补充设计 |
| test_results.md 存在 | 测试已执行 | FAIL — 要求执行测试 |
| 用例执行完整 | 所有 TEST_PLAN.md 中的用例都已执行 | PASS WITH NOTES — 建议补充 |
| 精度指标 | 使用 MERE/MARE（非 rtol/atol） | FAIL — 要求重新对拍 |
| 达标状态 | MERE < Threshold 且 MARE < 10*Threshold | FAIL — 要求修复 |

测试验证缺失或不通过时，REVIEW.md 判定为 FAIL。
  "
}
```

---

## Step 5：修复循环

> ⚠️ **CANNBot 禁止自行修改代码，即使修复看起来只有一行。必须调用 Developer Subagent。**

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

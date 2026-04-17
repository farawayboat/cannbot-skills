# Task 调用参数详情

本文档包含主Agent调用的所有Subagent详细参数。

## 任务恢复映射表

| 中断阶段 | Subagent | 恢复说明 |
|---------|----------|---------|
| 1.1 开发准备 | `general` | 读取日志继续 |
| 1.2 需求分析 | `ascendc-ops-architect` | 读取日志继续 |
| 1.3 方案设计 | `ascendc-ops-architect` (scene: design) | 读取日志继续 |
| 1.4 测试设计 | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代一-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-A1-P | `ascendc-ops-developer` | **独立恢复**：读取 `probe/PROBE_SUMMARY.md`，未完成的重启 |
| 2-迭代一-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代二-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-A1-P | `ascendc-ops-developer` | **独立恢复**：读取 `probe/PROBE_SUMMARY.md`，未完成的重启 |
| 2-迭代二-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代三-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代三-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代三-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-汇合验证 | `ascendc-ops-developer` | 读取日志继续 |
| 2-测试工程师验收 | `ascendc-ops-tester` | 读取日志继续 |
| 3.1 精度验收 | `ascendc-ops-tester` | 读取日志继续 |
| 3.2 性能验收 | `ascendc-ops-developer` | 读取日志继续 |
| 4.1 文档与示例 | `general` | 读取日志继续 |
| 4.2 代码检视 | `ascendc-ops-reviewer` | 读取日志继续 |
| 4.3 开发总结 | `general` | 读取日志继续 |

## 开发日志记录原则

所有 Subagent 更新 LOG.md 时遵循：
- **只记结论**：状态变化、关键决策用 1-2 行摘要
- **问题另存**：满足以下任一条件时，**必须**创建 `./issues/issue_{YYYYMMDD}_{关键词}_序号.md`（如 `issue_20260403_opbuild-dt-float16_01.md`）：
  - 排查过程超过 2 轮尝试
  - 涉及底层 API 行为与文档不符
  - 可能复现或需要后续跟进

- **简单问题无需创建 issue**：
  - 命令拼写错误、文档查看遗漏
  - 1 次尝试即解决的环境配置问题
  - 明显的代码笔误
- **日志只放链接**：LOG.md 中只记录问题摘要 + issue 链接
- **不放代码**：代码片段放 commit 或设计文档
- **不放结果**：测试结果放 `./tests/reports/` 目录

## Subagent 日志摘要输出要求

每个 Subagent 任务完成后，必须在输出末尾追加【日志摘要】段落，格式如下：

```markdown
---
## 日志摘要（供主 Agent 写入 LOG.md）
- **状态**: ✅完成 / ❌失败
- **关键结论**: 1 行摘要
- **新增文件**: 相对路径列表
- **问题**:
  - 简单问题（1 行可描述）：直接写解决方案
  - 复杂问题：必须已创建 `./issues/issue_{YYYYMMDD}_{关键词}_序号.md`（如 `issue_20260403_opbuild-dt-float16_01.md`），此处只放链接
```

**⚠️ A1-P 穿刺任务额外字段**：穿刺任务日志摘要必须包含 `**运行环境**` 字段：

```markdown
- **运行环境**: NPU / Mock  （必须如实标注，主 Agent 将校验此字段）
```

**注意**：Subagent 不直接修改 LOG.md，由主 Agent 汇总后按模板结构更新。
**强制**：如有复杂问题但 issue 文件不存在，主 Agent 必须拒绝该日志摘要并要求 Subagent 创建。

**拒绝恢复流程**：
1. 主 Agent 检查 Subagent 【日志摘要】中的问题链接
2. 如 issue 文件不存在，通知 Subagent 创建
3. Subagent 创建 issue 文件后重新输出日志摘要
4. 主 Agent 确认 issue 文件存在后写入 LOG.md
5. 最多重试 2 次，超过后主 Agent 使用 **Write 工具直接创建** issue 文件（基于日志摘要内容，调用 `general` subagent）

## 报告格式通用规范

所有验收报告必须包含以下字段，供主 Agent 解析判断：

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

**失败用例**（如有）:
- 列出失败的测试用例及原因
```

**⚠️ 重要约束**：
- 如有失败用例，状态必须标记为 `❌失败`，禁止标记为 `✅通过`
- 仅编译通过不等于验证通过，必须实际运行测试

---

## 1.1 开发准备

```
Task 调用参数：
{
  "description": "开发准备",
  "subagent_type": "general",
  "prompt": "
执行开发准备任务。

【输入】
- 用户原始需求：{用户输入}
- 算子名称：{operator_name} (snake_case风格，如add_custom、matmul_v2)
- 环境检查指南：使用 ascendc-env-check skill

【输出】
- 开发日志：ops/{operator_name}/docs/LOG.md
- 问题目录：ops/{operator_name}/issues/

【验收标准】
- 开发日志文件已创建
- 问题目录已创建
- 用户原始需求已完整记录
- 环境检查已执行（使用 ascendc-env-check skill，芯片号、CANN包版本、路径、NPU设备信息等已记录）
  "
}
```

## 1.2 需求分析

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 先读取 `/ascendc-regbase-best-practice/references/knowledge/regbase_development_guide.md`
- 再按需读取 `/ascendc-regbase-best-practice/references/knowledge/index.md`
- 输出中必须明确记录：目标平台、为什么进入 regbase 分支、是否需要参考已有 regbase 实现

```
Task 调用参数：
{
  "description": "需求分析",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: requirement-analysis

执行需求分析任务。

【输入】
- 用户原始需求：从开发日志 ops/{operator_name}/docs/LOG.md 读取
- 算子名称：{operator_name}

当任务进入 `regbase` 分支时，请先读取：
- `/ascendc-regbase-best-practice/references/knowledge/regbase_development_guide.md`
- `/ascendc-regbase-best-practice/references/knowledge/index.md`

【输出】
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md
- aclnnAPI 接口文档：ops/{operator_name}/docs/aclnn{OperatorName}.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 需求文档包含：算子功能描述、数学公式、输入输出规格、支持数据类型、精度要求、芯片类型、可行性评估
- aclnnAPI 接口文档包含：产品支持情况、功能说明、函数原型、参数说明、返回值、约束说明（调用示例占位）
- 当按 `regbase` 分支分析时，REQUIREMENTS.md 中必须明确记录目标平台、进入 regbase 分支原因、是否需要参考已有 regbase 实现
- 日志摘要已输出
  "
}
```

## 1.3 方案设计

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 先读取 `/ascendc-regbase-best-practice/references/index.md`
- 再读取 `/ascendc-regbase-best-practice/references/knowledge/index.md`
- 再按当前子问题选择对应子目录的 `index.md`
- 如需参考已有 regbase 写法，再读取 `/ascendc-regbase-best-practice/references/reference-ops/open_source_operator_table.md`
- 输出中必须明确记录：目标平台、为什么走 regbase、参考实现选择、复用边界

```
Task 调用参数：
{
  "description": "方案设计",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: design

执行方案设计任务。

【输入】
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md
- 算子目录：ops/{operator_name}/

当任务进入 `regbase` 分支时，请先读取：
- `/ascendc-regbase-best-practice/references/index.md`
- `/ascendc-regbase-best-practice/references/knowledge/index.md`
- 再按当前子问题选择对应子目录的 `index.md`
- 如需参考已有 regbase 写法，再读取 `/ascendc-regbase-best-practice/references/reference-ops/open_source_operator_table.md`

【输出】
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md
- 迭代执行计划：ops/{operator_name}/docs/PLAN.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
1. 详细设计文档包含：Tiling策略规划、Kernel模板选择、数据类型支持方案、API映射方案、数据流设计、内存管理策略
2. 迭代执行计划包含：迭代一穿刺列表、迭代二整合目标、迭代三全覆盖目标、穿刺结果判定规则
3. 当按 `regbase` 分支设计时，DESIGN.md 和 PLAN.md 中必须明确记录目标平台、为什么走 regbase、参考实现选择、复用边界
4. 日志摘要已输出
  "
}
```

## 1.4 测试设计

```
Task 调用参数：
{
  "description": "测试设计",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-design

执行测试设计任务。

【输入】
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md
- 算子文档：{operator_name}.md

【输出】
- 测试设计文档：ops/{operator_name}/docs/TEST.md
- 测试用例：ops/{operator_name}/tests/st/testcases/
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求")

【验收标准】
- 测试场景覆盖正常/边界
- 用例分级完成（L0门槛/L1功能）
- 精度标准已定义（从需求文档读取，默认社区标准）
- 日志摘要已输出
  "
}
```

## 新算子开发

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 以 `/ascendc-regbase-best-practice` 的 `regbase_development_guide`、`api/`、`patterns/`、`pitfalls/`、`dev-experience/` 为主
- 开始编码前，必须先通过 `/ascendc-regbase-best-practice/references/reference-ops/open_source_operator_table.md` 选择至少一个已有 regbase 实现作为参考
- 若任务涉及 regbase 融合算子开发，先记录哪些部分借鉴参考实现，哪些部分必须按当前设计重写

```
Task 调用参数：
{
  "description": "迭代 {N} 新算子开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 新算子开发任务。

【输入】
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md
- 算子目录：ops/{operator_name}/

当任务进入 `regbase` 分支时，请先读取：
- `/ascendc-regbase-best-practice/references/knowledge/regbase_development_guide.md`
- `/ascendc-regbase-best-practice/references/knowledge/index.md`
- `/ascendc-regbase-best-practice/references/reference-ops/open_source_operator_table.md`

【输出】
- 算子代码：ops/{operator_name}/（Kernel、Tiling、aclnn、op_graph）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 自定义算子包编译通过
- Kernel二进制成功生成
- 当按 `regbase` 分支开发时，必须能说明所参考的已有 regbase 实现，以及哪些部分是借鉴、哪些部分是重写
- op_graph/{operator_name}_proto.h 已生成且包含 REG_OP 定义（参考模板：ascendc-registry-invoke-template/references/add_example/op_graph/add_example_proto.h）
- 日志摘要已输出
  "
}
```

## 模板穿刺-迭代一

> ⚠️ **强制并行** - 所有穿刺Task + 主线Task 必须在同一次响应中同时发起

**📌 参数来源**：直接从 `PLAN.md` 的「迭代一穿刺列表」复制，主Agent无需自行判断或修改

```
Task 调用参数（⚠️ 单次响应必须同时发起所有Task）：

{
  "description": "模板穿刺 {TilingKey}",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行模板穿刺任务。

【任务信息】
- Task Name: {task_name}
- TilingKey: {tiling_key}
- Dtype: {dtype}
- Memory Strategy: {memory_strategy}
- 算子名称: {operator_name}

【输入】
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md
- 迭代执行计划：ops/{operator_name}/docs/PLAN.md

【输出】
- 输出目录：ops/{operator_name}/probe/{task_name}/
- 验证结果：ops/{operator_name}/probe/{task_name}/RESULT.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
1. 编译通过
2. NPU 运行结果比对通过（精度要求从需求分析文档获取）
3. RESULT.md 已生成，包含状态和验证摘要
4. 日志摘要已输出

⚠️ **仅完成编译不算通过，必须在 NPU 上实际运行并验证**
  "
}
```

## 模板穿刺-迭代二

> ⚠️ **强制并行** - 迭代二主线Task + 所有穿刺Task 必须在同一次响应中同时发起

**📌 参数来源**：从 `PLAN.md` 的「迭代三任务」中提取相关任务

```
Task 调用参数（⚠️ 单次响应必须同时发起所有Task）：

{
  "description": "模板穿刺 {任务名称}",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行模板穿刺任务（验证迭代三任务）。

【任务信息】
- Task Name: {task_name}
- TilingKey: {tiling_key}
- Dtype: {dtype}
- Memory Strategy: {memory_strategy}
- 算子名称: {operator_name}

【输入】
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md
- 迭代二主线代码：ops/{operator_name}/op_kernel/（已编译通过）
- 迭代执行计划：ops/{operator_name}/docs/PLAN.md

【输出】
- 输出目录：ops/{operator_name}/probe/{task_name}/
- 验证结果：ops/{operator_name}/probe/{task_name}/RESULT.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
1. 编译通过
2. NPU 运行结果比对通过（精度要求从需求分析文档获取）
3. RESULT.md 已生成，包含状态和验证摘要
4. 日志摘要已输出

⚠️ **仅完成编译不算通过，必须在 NPU 上实际运行并验证**
  "
}
```

## A2-UT开发

```
Task 调用参数：
{
  "description": "迭代 {N} UT开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
UT开发

执行 迭代 {N} UT开发任务。

【输入】
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md
- 算子目录：ops/{operator_name}/（已编译通过）

【输出】
- UT用例：ops/{operator_name}/tests/ut/
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 迭代一：核心路径UT通过
- 迭代二：Tiling分支UT覆盖达标
- 迭代三：UT全覆盖且无回归
- 日志摘要已输出
  "
}
```

## B-ST测试工程开发

```
Task 调用参数：
{
  "description": "迭代 {N} C++ ST测试工程开发",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-development

执行 迭代 {N} C++ ST测试工程开发任务。

【输入】
- 需求文档（含ACLNN接口定义）：ops/{operator_name}/docs/REQUIREMENTS.md
- 测试设计文档：ops/{operator_name}/docs/TEST.md
- 测试用例：ops/{operator_name}/tests/st/testcases/（L0_test_cases.csv、L1_test_cases.csv）
- 算子目录：ops/{operator_name}/

【输出】
- C++ ST测试工程：ops/{operator_name}/tests/st/
  - test_aclnn_${op_name}.cpp
  - CMakeLists.txt
  - run.sh
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 迭代一：L0标准用例（基础shape + 单dtype）已实现，Mock编译+CPU Golden自测通过
- 迭代二：多shape用例已添加，Mock编译+CPU Golden自测通过
- 迭代三：全dtype + 边界 + 广播用例已添加，Mock编译+CPU Golden自测通过（全量）
- 日志摘要已输出

⚠️ **注意**：本任务只开发 C++ 测试。PyTorch 测试由独立 C 任务一次性完成（L0+L1全量），在最终验收前执行。
  "
}
```

## 算子迭代

```
Task 调用参数：
{
  "description": "迭代二 算子迭代",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行算子迭代任务（基于穿刺结果）。

【输入】
- 骨架代码：ops/{operator_name}/op_kernel/（迭代一主线）
- 穿刺目录：ops/{operator_name}/probe/
- 穿刺汇总：ops/{operator_name}/probe/PROBE_SUMMARY.md
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md

【整合策略】
1. ✅ 成功的穿刺任务（状态=成功）：
   - 复用 .asc 文件中的 Kernel 实现逻辑
   - 适配主线工程结构（Tiling参数、Kernel类命名）
   
2. ⚠️ 部分成功的穿刺任务：
   - 参考实现逻辑，修正边界处理
   - 补充缺失的测试case

3. ❌ 失败的穿刺任务：
   - 基于设计文档重新实现
   - 记录失败原因作为参考

【输出】
- 整合后的算子代码：ops/{operator_name}/（op_kernel、op_graph）
- 整合报告：ops/{operator_name}/docs/INTEGRATION_REPORT.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 自定义算子包编译通过
- 多TilingKey代码整合完成
- 无命名冲突
- 日志摘要已输出
  "
}
```

## 联调验证

```
Task 调用参数：
{
  "description": "迭代 {N} 联调验证",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 联调验证任务。

【输入】
- 算子目录：ops/{operator_name}/
- 迭代编号：{N}

【输出】
- 联调验证报告：ops/{operator_name}/tests/reports/iter{N}-integration-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT验证 | 通过/失败 | 通过率: X% |
| ST验证 | 通过/失败 | 通过率: X% |
| 前序回归 | 通过/失败/不适用 | - |

**关键指标**:
- UT 总用例数: X, 通过: Y, 失败: Z
- ST 总用例数: X, 通过: Y, 失败: Z
- ST 通过率: X%
```

【验收标准】
1. UT验证和ST验证通过（NPU结果与golden数据比对）
2. 当前迭代用例通过（迭代1/2：增量用例；迭代3：全量）
3. 前序迭代用例无回归（仅迭代2/3需要）
4. 日志摘要已输出

⚠️ **仅编译通过不等于验证通过，必须实际运行测试并确认通过率 = 100%**
  "
}
```

## 测试工程师验收

```
Task 调用参数：
{
  "description": "迭代 {N} 测试工程师验收",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-execution

执行 迭代 {N} 测试工程师验收任务。

【测试方式】使用 **C++ 原生测试**（快速验证）
- 执行命令：cd ops/{operator_name}/tests/st && bash run.sh

【输入】
- 算子目录：ops/{operator_name}/
- 迭代编号：{N}
- 汇合验证结果：ops/{operator_name}/tests/reports/iter{N}-integration-report.md
- 测试设计文档：ops/{operator_name}/docs/TEST.md

【输出】
- 迭代验收报告：ops/{operator_name}/tests/reports/iter{N}-acceptance-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**验收摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 用例覆盖 | 通过/失败 | 覆盖率: X% |
| ST通过率 | 通过/失败 | 通过率: X% (Y/Z) |
| 回归测试 | 通过/失败/不适用 | 通过率: X% |

**关键指标**:
- 总用例数: X
- 通过数: Y
- 失败数: Z
- 通过率: X%
```

【验收标准】
- 迭代一：L0用例覆盖完整，ST通过率 = 100%
- 迭代二：多shape用例通过，TilingKey分支覆盖达标，累计通过率 = 100%
- 迭代三：全dtype + 边界 + 广播用例通过，累计通过率 = 100%（无回归）
- 日志摘要已输出
  "
}
```

---

## PyTorch ST 测试开发（独立任务）

```
Task 调用参数：
{
  "description": "PyTorch ST测试开发",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-development

执行 PyTorch ST 测试工程开发任务。

【任务说明】
本任务独立于 C++ ST 测试开发（B任务），一次性完成 PyTorch 适配层开发和 L0+L1 全量测试用例实现。
建议在迭代三验收后、最终精度验收前执行（此时算子功能已完整，可直接开发全量用例）。

【输入】
- 需求文档（含ACLNN接口定义）：ops/{operator_name}/docs/REQUIREMENTS.md
- 测试设计文档：ops/{operator_name}/docs/TEST.md
- C++ ST测试工程：ops/{operator_name}/tests/st/（参考 CPU golden 实现）
- 算子目录：ops/{operator_name}/

【输出】
- PyTorch ST测试工程：ops/{operator_name}/tests/st/torch/
  - CMakeLists.txt          # PyTorch 适配层构建配置
  - test.py                 # 测试入口（用例定义 + 调度）
  - golden.py               # CPU golden 计算
  - compare.py              # 精度比对逻辑
  - torch_adapter.cpp       # PyTorch 算子注册 + ACLNN 两段式封装
  - build/libtorch_adapter.so  # 编译产物
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【技术参考】
- 完整样例：skills/ascendc-registry-invoke-template/references/add_example/tests/st/torch/
- 开发指南：skills/ascendc-registry-invoke-template/references/st-test-guide.md → 第4章

【验收标准】
- [ ] torch/ 目录结构完整
- [ ] golden.py 实现正确（CPU golden 自测通过）
- [ ] compare.py 精度比对逻辑正确（使用 MERE/MARE 社区标准）
- [ ] test.py L0+L1 全量用例已实现（对应 C++ 全量用例覆盖）
- [ ] torch_adapter.cpp 开发完成（含 ACLNN 两段式封装）
- [ ] CMakeLists.txt 配置正确
- [ ] 编译通过（生成 libtorch_adapter.so）
- [ ] CPU Golden 自测通过（python3 test.py --lib ./build/libtorch_adapter.so）
- 日志摘要已输出

⚠️ **重要**：本任务在最终精度验收前一次性完成，不分迭代。完成后方可执行最终精度验收。
  "
}
```

---

## 3.1 最终精度验收

```
Task 调用参数：
{
  "description": "最终精度验收",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-execution

执行最终精度验收任务。

【测试方式】使用 **PyTorch 接入测试**（L0+L1批量全面验证）
- 执行命令：cd ops/{operator_name}/tests/st && bash run.sh --torch

【输入】
- 算子目录：ops/{operator_name}/

【输出】
- 最终精度验收报告：ops/{operator_name}/docs/precision-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**验收摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| NPU精度验证 | 通过/失败 | 通过率: X% |
| dtype覆盖 | 通过/失败 | fp16/fp32/bf16/int/uint |

**关键指标**:
- 总用例数: X
- 通过数: Y
- 失败数: Z
- 通过率: X%
```

【验收标准】
- 使用PyTorch测试执行完整L0+L1用例批量验收
- PytTorch NPU结果比对通过（真实NPU）
- 通过率 = 100%
- 日志摘要已输出
  "
}
```

## 3.2 性能达标验收

```
Task 调用参数：
{
  "description": "性能达标验收",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行性能达标验收任务。

【输入】
- 算子目录：ops/{operator_name}/
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md

【输出】
- 最终性能验收报告：ops/{operator_name}/docs/performance-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**性能摘要**:
| 指标 | 目标值 | 实际值 | 达标 |
|------|-------|-------|------|
| 吞吐量 | X GFLOPS | Y GFLOPS | 是/否 |
| 延迟 | X ms | Y ms | 是/否 |

**性能分析**:
- 理论算力利用率: X%
- 内存带宽利用率: X%
```

【验收标准】
- 性能符合预期或达到对标水平
- 日志摘要已输出
  "
}
```

## 4.1 文档与示例

```
Task 调用参数：
{
  "description": "文档与示例生成",
  "subagent_type": "general",
  "prompt": "
执行文档与示例生成任务。

【输入】
- 算子目录：ops/{operator_name}/
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENTS.md
- 详细设计文档：ops/{operator_name}/docs/DESIGN.md
- aclnnAPI 接口文档：ops/{operator_name}/docs/aclnn{OperatorName}.md

【输出】
- 算子 README：ops/{operator_name}/README.md
- 调用示例代码：ops/{operator_name}/examples/test_aclnn_{operator_name}.cpp
- 调用示例代码：ops/{operator_name}/examples/test_geir_{operator_name}.cpp
- 调用示例编译配置：ops/{operator_name}/examples/CMakeLists.txt
- 调用示例执行脚本：ops/{operator_name}/examples/run.sh
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
**1. 文档生成**：
- [ ] README.md 已生成，包含：产品支持情况、功能说明、参数说明、约束说明、调用说明
- [ ] README.md 中的调用说明正确链接到 examples/ 目录

**2. 示例代码文件完整性**：
- [ ] examples/test_aclnn_{operator_name}.cpp 存在且包含完整调用示例（数据创建、算子调用、结果验证）
- [ ] examples/test_geir_{operator_name}.cpp 存在且包含完整调用示例（图构建、算子注册、结果验证）
- [ ] examples/CMakeLists.txt 配置正确（包含 aclnn 和 geir 两个编译目标）
- [ ] examples/run.sh 支持 --eager 和 --graph 选项

**3. 编译验证**：
- [ ] aclnn 示例编译通过（生成 examples/build-eager/ 目录和可执行文件）
- [ ] geir 示例编译通过（生成 examples/build-geir/ 目录和可执行文件，依赖 op_graph/{operator}_proto.h）

**4. 运行验证（需要 NPU 环境）**：
- [ ] aclnn 示例运行通过（bash run.sh --eager，验证输出正确性）
- [ ] geir 示例运行通过（bash run.sh --graph，验证输出正确性）

**5. 日志摘要已输出**
  "
}
```

## 4.2 代码检视

### Regbase 条件补充

当任务进入 `regbase` 分支时：

- 先读取 `/ascendc-regbase-best-practice/references/index.md`
- 再读取 `/ascendc-regbase-best-practice/references/knowledge/index.md`
- 再按当前子问题选择对应子目录的 `index.md`
- 代码检视需确认实现是否遵循 regbase 路径，而不是回退到默认模板心智
- 若任务开发前选择了参考实现，需确认最终实现是否正确处理了复用边界

```
Task 调用参数：
{
  "description": "代码检视",
  "subagent_type": "ascendc-ops-reviewer",
  "prompt": "
执行代码检视任务。

【输入】
- 算子目录：ops/{operator_name}/
- 设计文档：ops/{operator_name}/docs/

当任务进入 `regbase` 分支时，请先读取：
- `/ascendc-regbase-best-practice/references/index.md`
- `/ascendc-regbase-best-practice/references/knowledge/index.md`
- 再按当前子问题选择对应子目录的 `index.md`
- 如需核对参考实现选择，再读取 `/ascendc-regbase-best-practice/references/reference-ops/open_source_operator_table.md`

【输出】
- 代码检视报告：ops/{operator_name}/docs/review-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 检查代码规范、与设计文档一致性、潜在问题和风险点
- 当按 `regbase` 分支检视时，需明确判断实现是否沿用了 regbase 路径、是否正确处理参考实现的复用边界
- 日志摘要已输出
  "
}
```

## 4.3 开发总结

```
Task 调用参数：
{
  "description": "开发总结",
  "subagent_type": "general",
  "prompt": "
执行开发总结任务。

【输入】
- 算子目录：ops/{operator_name}/

【输出】
- 更新后的 LOG.md
- 更新后的 aclnnAPI 接口文档（补充调用示例代码）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 开发日志刷新完整
- aclnnAPI 接口文档中的调用示例已补充完整
- 日志摘要已输出
  "
}
```

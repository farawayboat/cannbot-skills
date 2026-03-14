# Task 调用参数详情

本文档包含主Agent调用的所有Subagent详细参数。

## 任务恢复映射表

| 中断阶段 | Subagent |
|---------|----------|
| 1.1 开发准备 | `general` |
| 1.2 需求分析 | `ascendc-ops-architect` |
| 1.3 方案设计 | `ascendc-ops-architect` (scene: design) |
| 1.4 测试设计 | `ascendc-ops-tester` |
| 2-轨道A1 代码开发 | `ascendc-ops-developer` |
| 2-轨道A2 UT开发 | `ascendc-ops-developer` |
| 2-轨道B ST用例 | `ascendc-ops-tester` |
| 2-汇合验证 | `ascendc-ops-developer` |
| 2-测试工程师验收 | `ascendc-ops-tester` |
| 3.1 精度验收 | `ascendc-ops-tester` |
| 3.2 性能验收 | `ascendc-ops-developer` |
| 4.1 代码检视 | `ascendc-ops-reviewer` |
| 4.2 开发总结 | `general` |

## 开发日志记录原则

所有 Subagent 更新 DEVELOPMENT_LOG.md 时遵循：
- **只记结论**：状态变化、关键决策用 1-2 行摘要
- **问题另存**：复杂问题解决过程写入 `./issues/issue_{YYYYMMDD}_{关键词}.md`，日志只放链接
- **不放代码**：代码片段放 commit 或设计文档
- **不放结果**：测试结果放 `./reports/` 目录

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
- 开发日志：ops/{operator_name}/docs/DEVELOPMENT_LOG.md

【验收标准】
- 开发日志文件已创建
- 用户原始需求已完整记录
- 环境检查已执行，使用 ascendc-env-check skill
- 芯片号、CANN包版本、路径、NPU设备信息等已记录到开发日志
- 基本信息已填写完整
  "
}
```

## 1.2 需求分析

```
Task 调用参数：
{
  "description": "需求分析",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: requirement-analysis

执行需求分析任务。

【输入】
- 用户原始需求：从开发日志 ops/{operator_name}/docs/DEVELOPMENT_LOG.md 读取
- 算子名称：{operator_name}

【输出】
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENT_ANALYSIS.md

【验收标准】
文档包含：算子功能描述、数学公式、输入输出规格、支持数据类型、精度要求、芯片类型、可行性评估
  "
}
```

## 1.3 方案设计

```
Task 调用参数：
{
  "description": "方案设计",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: design

执行方案设计任务。

【输入】
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENT_ANALYSIS.md
- 算子目录：ops/{operator_name}/

【输出】
- 详细设计文档：ops/{operator_name}/docs/DETAILED_DESIGN.md

【验收标准】
文档包含：Tiling策略规划、Kernel模板选择、数据类型支持方案、API映射方案、数据流设计、内存管理策略、迭代规划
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
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENT_ANALYSIS.md
- 详细设计文档：ops/{operator_name}/docs/DETAILED_DESIGN.md
- 算子文档：{operator_name}.md

【输出】
- 测试设计文档：ops/{operator_name}/docs/{operator_name}_TEST_DESIGN.md
- 测试用例（L0）：ops/{operator_name}/tests/st/testcases/L0_test_cases.csv
- 测试用例（L1）：ops/{operator_name}/tests/st/testcases/L1_test_cases.csv
- 覆盖度报告：ops/{operator_name}/tests/st/testcases/L0_coverage_report.yaml, L1_coverage_report.yaml

【验收标准】
- 测试场景覆盖正常/边界
- 用例分级完成（L0门槛/L1功能）
- 精度标准已定义
  "
}
```

## 轨道A1：代码开发

```
Task 调用参数：
{
  "description": "迭代 {N} 代码开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 代码开发任务。

【输入】
- 详细设计文档：ops/{operator_name}/docs/{operator_name}_DETAILED_DESIGN.md
- 算子目录：ops/{operator_name}/

【输出】
- 算子代码：ops/{operator_name}/（Kernel、Tiling、aclnn等）

【验收标准】
- 自定义算子包编译通过
- Kernel二进制成功生成
  "
}
```

## 轨道A2：UT开发

```
Task 调用参数：
{
  "description": "迭代 {N} UT开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} UT开发任务。

【输入】
- 详细设计文档：ops/{operator_name}/docs/{operator_name}_DETAILED_DESIGN.md
- 算子目录：ops/{operator_name}/（已编译通过）

【输出】
- UT用例：ops/{operator_name}/tests/ut/

【验收标准】
- 迭代一：UT通过
- 迭代二：UT覆盖率达标
- 迭代三：UT保持通过（无回归）
  "
}
```

## 轨道B：ST测试工程开发

```
Task 调用参数：
{
  "description": "迭代 {N} ST测试工程开发",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-development

执行 迭代 {N} ST测试工程开发任务。

【输入】
- 需求文档（含ACLNN接口定义）：ops/{operator_name}/docs/{operator_name}_REQUIREMENT_ANALYSIS.md
- 测试设计文档：ops/{operator_name}/docs/{operator_name}_TEST_DESIGN.md
- 测试用例CSV：ops/{operator_name}/tests/st/testcases/L{N-1}_test_cases.csv
- 算子目录：ops/{operator_name}/

【输出】
- ST测试工程：ops/{operator_name}/tests/st/（用例硬编码到cpp文件）

【验收标准】（按迭代区分）
迭代一：
1. ST测试工程文件已生成（test_aclnn_xxx.cpp, CMakeLists.txt, run.sh）
2. Mock编译+CPU Golden自测通过
3. 开发日志已记录L0用例数

迭代二：
1. 迭代二增量用例已添加
2. Mock编译+CPU Golden自测通过
3. 开发日志已记录L1用例数

迭代三：
1. Mock编译+CPU Golden自测通过（L0+L1全量）
2. 开发日志确认：L0+L1用例无回归
  "
}
```

## 汇合验证

```
Task 调用参数：
{
  "description": "迭代 {N} 汇合验证",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 汇合验证（联合调试）任务。

【输入】
- 算子目录：ops/{operator_name}/
- 迭代编号：{N}

【输出】
- 验证报告：记录UT和ST验证结果

【验收标准】
1. UT验证和ST验证通过（NPU结果与golden数据比对）
2. 迭代N用例通过（迭代1/2：增量用例；迭代3：L0+L1全量）
3. 迭代1~N-1用例无回归（仅迭代2/3需要）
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

【输入】
- 算子目录：ops/{operator_name}/
- 迭代编号：{N}
- 汇合验证结果：从 DEVELOPMENT_LOG.md 读取
- 测试设计文档：ops/{operator_name}/docs/{operator_name}_TEST_DESIGN.md

【输出】
- 验收报告：记录验收结果和问题（如有）

【验收标准】（按迭代区分）
迭代一：
1. L0用例覆盖完整（基础shape + 核心dtype）
2. ST通过率 = 100%
3. 累计用例数 = 本次通过数

迭代二：
1. L1用例覆盖完整（边界 + 广播 + 完整dtype）
2. 本次通过率 = 100%
3. 累计通过率 = 100%（无L0回归）
4. 累计用例数 = L0 + L1

迭代三：
1. L0+L1用例通过率 = 100%（无回归）
2. 性能达标（如有要求）
  "
}
```

## 3.1 最终精度验收

```
Task 调用参数：
{
  "description": "最终精度验收",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-execution

执行最终精度验收任务。

【输入】
- 算子目录：ops/{operator_name}/

【输出】
- 精度验收报告

【验收标准】
使用完整ST测试用例执行精度验收，NPU结果比对通过（真实NPU）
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
- 需求分析文档：ops/{operator_name}/docs/{operator_name}_REQUIREMENT_ANALYSIS.md

【输出】
- 性能验收报告

【验收标准】
性能符合预期或达到对标水平
  "
}
```

## 4.1 代码检视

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

【输出】
- 代码检视报告

【验收标准】
检查代码规范、与设计文档一致性、潜在问题和风险点
  "
}
```

## 4.2 开发总结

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
- 更新后的 DEVELOPMENT_LOG.md
- README.md

【验收标准】
开发日志刷新完整，README.md 编写完成
  "
}
```

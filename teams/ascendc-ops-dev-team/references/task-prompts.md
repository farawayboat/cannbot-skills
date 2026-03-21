# Task 调用参数详情

本文档包含主Agent调用的所有Subagent详细参数。

## 任务恢复映射表

| 中断阶段 | Subagent | 恢复说明 |
|---------|----------|---------|
| 1.1 开发准备 | `general` | 读取日志继续 |
| 1.2 需求分析 | `ascendc-ops-architect` | 读取日志继续 |
| 1.3 方案设计 | `ascendc-ops-architect` (scene: design) | 读取日志继续 |
| 1.4 测试设计 | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代一-轨道A1主线 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-轨道A1穿刺 | `general` | **独立恢复**：读取 `probe/PROBE_SUMMARY.md`，未完成的重启 |
| 2-迭代一-轨道A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-轨道B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代二-轨道A1主线 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-轨道A1穿刺 | `general` | **独立恢复**：读取 `probe/PROBE_SUMMARY.md`，未完成的重启 |
| 2-迭代二-轨道A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-轨道B | `ascendc-ops-tester` | 读取日志继续 |
| 2-汇合验证 | `ascendc-ops-developer` | 读取日志继续 |
| 2-测试工程师验收 | `ascendc-ops-tester` | 读取日志继续 |
| 3.1 精度验收 | `ascendc-ops-tester` | 读取日志继续 |
| 3.2 性能验收 | `ascendc-ops-developer` | 读取日志继续 |
| 4.1 代码检视 | `ascendc-ops-reviewer` | 读取日志继续 |
| 4.2 开发总结 | `general` | 读取日志继续 |

**穿刺任务恢复机制**：

当开发中断后恢复，主 Agent 执行：
1. 读取 `probe/PROBE_SUMMARY.md`（如存在）
2. 检查各穿刺任务状态（`probe/{task_name}/RESULT.md` 中的状态字段）
3. 仅重新启动状态为"未完成"的穿刺任务
4. 已完成的穿刺跳过，复用结果

## 开发日志记录原则

所有 Subagent 更新 DEVELOPMENT_LOG.md 时遵循：
- **只记结论**：状态变化、关键决策用 1-2 行摘要
- **问题另存**：复杂问题解决过程写入 `./issues/issue_{YYYYMMDD}_{关键词}.md`，日志只放链接
- **不放代码**：代码片段放 commit 或设计文档
- **不放结果**：测试结果放 `./tests/reports/` 目录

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
- 详细设计文档：ops/{operator_name}/docs/{operator_name}_DETAILED_DESIGN.md
- 迭代执行计划：ops/{operator_name}/docs/{operator_name}_ITERATION_PLAN.md

【验收标准】
1. 详细设计文档包含：Tiling策略规划、Kernel模板选择、数据类型支持方案、API映射方案、数据流设计、内存管理策略

2. 迭代执行计划必须包含：
   - 迭代一穿刺列表（主线 + 穿刺任务）
     - 每个任务必须包含：TilingKey、Dtype、Buffer Mode
     - 穿刺任务数 ≥ 2个
   - 迭代二整合目标
   - **迭代二穿刺列表（迭代三任务）**
     - 从迭代三任务中提取可穿刺验证的任务
   - 迭代三全覆盖目标
   - 穿刺结果判定规则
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

## 轨道A1主线：代码开发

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

## 轨道A1穿刺任务（迭代一专用，⚠️ 强制并行）

**⚠️ 核心约束**：所有穿刺Task + 主线Task 必须在同一次响应中同时发起

**📌 参数来源**：直接从 `{operator_name}_ITERATION_PLAN.md` 的「迭代一穿刺列表」复制，主Agent无需自行判断或修改

```
Task 调用参数（⚠️ 单次响应必须同时发起所有Task）：

{
  "description": "穿刺验证 {TilingKey}",
  "subagent_type": "general",
  "prompt": "
执行 Kernel 直调穿刺验证任务（使用 ascendc-kernel-launch skill）。

【任务信息】
- TilingKey: {tiling_key}
- Dtype: {dtype}
- Buffer Mode: {buffer_mode}
- 算子名称: {operator_name}

【输入】
- 详细设计文档：ops/{operator_name}/docs/{operator_name}_DETAILED_DESIGN.md
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENT_ANALYSIS.md（含精度要求定义）
- Kernel 直调 Skill：ascendc-kernel-launch

【输出目录】
ops/{operator_name}/probe/{task_name}/
├── {task_name}.asc        # Ascend C 算子实现 + Host 调用代码
├── data_utils.h           # 数据读写工具
├── CMakeLists.txt
├── build/
├── input/
├── output/
├── scripts/
│   ├── gen_data.py
│   └── verify_result.py
└── RESULT.md              # 穿刺结果报告

【实现要求】
1. 使用 ascendc-kernel-launch skill 创建完整 Kernel 直调工程
2. 实现核心计算逻辑（可简化边界处理）
3. 生成测试数据并验证结果

【验收标准】
1. 编译通过
2. NPU 运行结果比对通过（精度要求从需求分析文档获取）

⚠️ 仅完成编译不算通过，必须在 NPU 上实际运行并验证

【RESULT.md 格式】
## NPU 验证结果

**状态**: ✅ 成功 / ⚠️ 部分成功 / ❌ 失败

**验证摘要**:
- 编译: 通过 / 失败
- NPU 运行: 通过 / 失败
- 结果比对: 通过 / 失败
- 测试用例数: X/Y 通过

## 关键发现
- （实现要点、问题、建议）

## 复用建议
- （整合时可复用的代码片段/逻辑）
  "
}
```

**⚠️ 并行调用示例**：从 ITERATION_PLAN.md 读取参数后同时发起

```
# 步骤1：读取 ops/{operator_name}/docs/{operator_name}_ITERATION_PLAN.md
# 步骤2：复制「迭代一穿刺列表」中的参数值到下方 Task
# 步骤3：同一次响应发起所有 Task

Task 1 (主线):
{
  "description": "主线开发 TilingKey=0",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "... (主线开发任务，不使用 ascendc-kernel-launch) ..."
}

Task 2 (穿刺1):
{
  "description": "穿刺验证 TilingKey=1",
  "subagent_type": "general",
  "prompt": "... TilingKey: 1, Dtype: float16, Buffer Mode: Single ..."  // 直接复制自 ITERATION_PLAN.md
}

Task 3 (穿刺2):
{
  "description": "穿刺验证 TilingKey=2", 
  "subagent_type": "general",
  "prompt": "... TilingKey: 2, Dtype: float16, Buffer Mode: Double ..."  // 直接复制自 ITERATION_PLAN.md
}

Task 4 (穿刺3):
{
  "description": "穿刺验证 TilingKey=3",
  "subagent_type": "general", 
  "prompt": "... TilingKey: 3, Dtype: float32, Buffer Mode: Double ..."  // 直接复制自 ITERATION_PLAN.md
}
```

## 轨道A1穿刺任务（迭代二专用，⚠️ 强制并行）

**⚠️ 核心约束**：迭代二主线Task + 所有穿刺Task 必须在同一次响应中同时发起

**📌 参数来源**：从 `{operator_name}_ITERATION_PLAN.md` 的「迭代三任务」中提取相关任务

```
Task 调用参数（⚠️ 单次响应必须同时发起所有Task）：

{
  "description": "迭代二穿刺验证 {任务名称}",
  "subagent_type": "general",
  "prompt": "
执行 Kernel 直调穿刺验证任务（使用 ascendc-kernel-launch skill）。

【任务信息】
- 任务名称: {task_name}
- TilingKey: {tiling_key}
- Dtype: {dtype}
- Buffer Mode: {buffer_mode}
- 算子名称: {operator_name}

【输入】
- 详细设计文档：ops/{operator_name}/docs/{operator_name}_DETAILED_DESIGN.md
- 需求分析文档：ops/{operator_name}/docs/REQUIREMENT_ANALYSIS.md（含精度要求定义）
- 迭代二主线代码：ops/{operator_name}/op_kernel/（已编译通过）
- Kernel 直调 Skill：ascendc-kernel-launch

【输出目录】
ops/{operator_name}/probe/{task_name}/
├── {task_name}.asc        # Ascend C 算子实现 + Host 调用代码
├── data_utils.h           # 数据读写工具
├── CMakeLists.txt
├── build/
├── input/
├── output/
├── scripts/
│   ├── gen_data.py
│   └── verify_result.py
└── RESULT.md              # 穿刺结果报告

【实现要求】
1. 使用 ascendc-kernel-launch skill 创建完整 Kernel 直调工程
2. 实现核心计算逻辑
3. 生成测试数据并验证结果

【验收标准】
1. 编译通过
2. NPU 运行结果比对通过（精度要求从需求分析文档获取）

⚠️ 仅完成编译不算通过，必须在 NPU 上实际运行并验证

【RESULT.md 格式】
## NPU 验证结果

**状态**: ✅ 成功 / ⚠️ 部分成功 / ❌ 失败

**验证摘要**:
- 编译: 通过 / 失败
- NPU 运行: 通过 / 失败
- 结果比对: 通过 / 失败
- 测试用例数: X/Y 通过

## 关键发现
- （实现要点、问题、建议）

## 复用建议
- （整合时可复用的代码片段/逻辑）
  "
}
```

**⚠️ 并行调用示例**：从 ITERATION_PLAN.md 读取迭代三任务后同时发起

```
# 步骤1：读取 ops/{operator_name}/docs/{operator_name}_ITERATION_PLAN.md
# 步骤2：提取「迭代三详细计划」中的相关任务参数
# 步骤3：同一次响应发起所有 Task

Task 1 (迭代二主线):
{
  "description": "迭代二代码整合",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "... (迭代二整合任务) ..."
}

Task 2 (穿刺1):
{
  "description": "迭代二穿刺验证 任务A",
  "subagent_type": "general",
  "prompt": "... (从ITERATION_PLAN.md复制参数) ..."
}

Task 3 (穿刺2):
{
  "description": "迭代二穿刺验证 任务B",
  "subagent_type": "general",
  "prompt": "... (从ITERATION_PLAN.md复制参数) ..."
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
- 迭代一：核心路径UT通过
- 迭代二：Tiling分支UT覆盖达标
- 迭代三：UT全覆盖且无回归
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
3. L0标准用例（基础shape + 单dtype）已实现

迭代二：
1. 多shape用例已添加（单dtype下验证多TilingKey）
2. Mock编译+CPU Golden自测通过

迭代三：
1. 全dtype + 边界 + 广播用例已添加
2. Mock编译+CPU Golden自测通过（全量）
  "
}
```

## 迭代二：代码整合

```
Task 调用参数：
{
  "description": "迭代二 代码整合",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行迭代二代码整合任务（基于穿刺结果）。

【输入】
- 骨架代码：ops/{operator_name}/op_kernel/（迭代一主线）
- 穿刺目录：ops/{operator_name}/probe/
- 穿刺汇总：ops/{operator_name}/probe/PROBE_SUMMARY.md
- 详细设计文档：ops/{operator_name}/docs/{operator_name}_DETAILED_DESIGN.md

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
- 整合后的算子代码：ops/{operator_name}/op_kernel/
- 整合报告：ops/{operator_name}/docs/INTEGRATION_REPORT.md

【验收标准】
- 自定义算子包编译通过
- 多TilingKey代码整合完成
- 无命名冲突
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
- 汇合验证报告：ops/{operator_name}/tests/reports/iter{N}_integration_report.md

【报告格式要求】（必须严格遵循，主 Agent 依赖此格式判断通过/失败）
## 汇合验证结果

**状态**: ✅通过 / ❌失败

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT验证 | 通过/失败 | 通过率: X% |
| ST验证 | 通过/失败 | 通过率: X% |
| 前序回归 | 通过/失败/不适用 | - |

**失败用例**（如有）:
- 列出失败的测试用例及原因

**关键指标**:
- UT 总用例数: X, 通过: Y, 失败: Z
- ST 总用例数: X, 通过: Y, 失败: Z
- ST 通过率: X%

【验收标准】
1. UT验证和ST验证通过（NPU结果与golden数据比对）
2. 当前迭代用例通过（迭代1/2：增量用例；迭代3：全量）
3. 前序迭代用例无回归（仅迭代2/3需要）

⚠️ 仅编译通过不等于验证通过，必须实际运行测试并确认通过率 = 100%
⚠️ 如有失败用例，报告状态必须标记为 ❌失败，禁止标记为 ✅通过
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
- 汇合验证结果：ops/{operator_name}/tests/reports/iter{N}_integration_report.md
- 测试设计文档：ops/{operator_name}/docs/{operator_name}_TEST_DESIGN.md

【输出】
- 迭代验收报告：ops/{operator_name}/tests/reports/iter{N}_acceptance_report.md

【报告格式要求】（必须严格遵循，主 Agent 依赖此格式判断通过/失败）
## 迭代验收结果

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

**失败用例**（如有）:
- 列出失败的测试用例及原因

【验收标准】（按迭代区分）
迭代一：
1. L0用例覆盖完整（基础shape + 单dtype）
2. ST通过率 = 100%
3. 累计用例数 = 本次通过数

迭代二：
1. 多shape用例通过
2. TilingKey分支覆盖达标
3. 累计通过率 = 100%

迭代三：
1. 全dtype + 边界 + 广播用例通过
2. 累计通过率 = 100%（无回归）

⚠️ 如有失败用例，报告状态必须标记为 ❌失败，禁止标记为 ✅通过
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
- 最终精度验收报告：ops/{operator_name}/docs/final_precision_report.md

【报告格式要求】（必须严格遵循，主 Agent 依赖此格式判断通过/失败）
## 最终精度验收结果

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

**失败用例**（如有）:
- 列出失败的测试用例及原因

【验收标准】
使用完整ST测试用例执行精度验收，NPU结果比对通过（真实NPU）

⚠️ 如有失败用例，报告状态必须标记为 ❌失败，禁止标记为 ✅通过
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
- 最终性能验收报告：ops/{operator_name}/docs/final_performance_report.md

【报告格式要求】（必须严格遵循）
## 最终性能验收结果

**状态**: ✅通过 / ❌失败

**性能摘要**:
| 指标 | 目标值 | 实际值 | 达标 |
|------|-------|-------|------|
| 吞吐量 | X GFLOPS | Y GFLOPS | 是/否 |
| 延迟 | X ms | Y ms | 是/否 |

**性能分析**:
- 理论算力利用率: X%
- 内存带宽利用率: X%

**优化建议**（如有）:
- 列出可优化的方向

【验收标准】
性能符合预期或达到对标水平

⚠️ 如未达到性能指标，报告状态必须标记为 ❌失败，禁止标记为 ✅通过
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
- 代码检视报告：ops/{operator_name}/docs/final_code_review_report.md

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

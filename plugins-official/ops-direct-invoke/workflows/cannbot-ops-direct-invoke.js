// ----------------------------------------------------------------------------------------------------------
// Copyright (c) 2026 Huawei Technologies Co., Ltd.
// This program is free software, you can redistribute it and/or modify it under the terms and conditions of
// CANN Open Software License Agreement Version 2.0 (the "License").
// Please refer to the License for details. You may not use this file except in compliance with the License.
// THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
// INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
// See LICENSE in the root of the software repository for the full text of the License.
// ----------------------------------------------------------------------------------------------------------

// CANNBot · Ascend C Kernel 直调算子全流程开发 Workflow（Claude Code 动态工作流）
// ----------------------------------------------------------------------------
// 把 CLAUDE.md / AGENTS.md 中散文式的 Step 1-7 编排，改写为一段确定性 JS 状态机：
//   - 用 agent() 调度三个【已注册的真实 Subagent】（agentType），自带各自 skills；
//   - 用 schema 让每个 worker「干完活直接返回结构化结果」，作为门禁判据（取代脆弱的文本解析）；
//   - 用普通 JS 控制流驱动门禁 / 循环（设计重试、串讲分支、开发回退、修复循环）。
//
// 功能等价于 task-prompts.md 的 Step 1-7；各 TASK 段 prompt 取自 task-prompts.md 原文，
// 仅替换占位符（{operator_name} / {用户需求}）并把文内 `workflows/` 路径改写到本工程实际位置。
//
// 调用：Workflow({ scriptPath: 'ops-direct-invoke/workflows/cannbot-ops-direct-invoke.js',
//                   args: { operator_name: 'abs_custom', requirement: '...' } })
// 详见同目录 WORKFLOW.md。

export const meta = {
  name: 'cannbot-ops-direct-invoke',
  description: 'CANNBot Ascend C Kernel 直调算子全流程开发：环境检查→设计→串讲→开发→审查→修复→性能验收→汇报（确定性编排）',
  phases: [
    { title: '环境检查', detail: '初始化项目、环境 + NPU 检查、verify_environment 生成 environment.json' },
    { title: '架构设计', detail: 'ascendc-kernel-architect 需求分析与方案设计，输出 DESIGN.md + PLAN.md' },
    { title: '设计串讲', detail: 'developer 串讲质疑 → architect 回应 →（如有分歧）仲裁' },
    { title: '算子开发', detail: 'ascendc-kernel-developer 渐进式实现，发现设计问题则回退重设计' },
    { title: '代码审查', detail: 'ascendc-kernel-reviewer 独立构建 + 7 维度评分，输出 REVIEW.md' },
    { title: '修复循环', detail: '最多 3 轮：developer 修复 + reviewer 复审' },
    { title: '性能验收', detail: 'developer 用 msprof 采集性能数据并归档' },
    { title: '完成汇报', detail: '用累积结构化结果拼装最终判定 / 总分 / 性能概要' },
  ],
}

// ============================================================================
// 常量
// ============================================================================

const ARCHITECT = 'ascendc-kernel-architect'
const DEVELOPER = 'ascendc-kernel-developer'
const REVIEWER = 'ascendc-kernel-reviewer'

const MAX_DESIGN_RETRIES = 2 // 设计双文件未拆分时的重试上限
const MAX_REDESIGN = 2       // 开发阶段发现设计问题、回退重设计的上限
const MAX_FIX_ROUNDS = 3     // 修复循环上限（CLAUDE.md 收敛控制）

// 路径基准（相对会话 cwd = 项目根；可经 args 覆盖以适配其他安装位置）
const a0 = (typeof args === 'string' ? safeParse(args) : args) || {}
const WF = a0.workflows_dir || 'ops-direct-invoke/workflows'
const OPS = a0.operators_dir || 'operators'

// ============================================================================
// TASK 段 prompt 常量（取自 ops-direct-invoke/workflows/task-prompts.md 原文）
// 角色约束由真实 Subagent（agentType）承载，这里只放「任务指令」段。
// 占位符与 `workflows/` 路径在 buildTask() 中统一处理。
// ============================================================================

const TASK_DESIGN = `请为以下算子设计方案：
- 算子名称：{operator_name}
- 需求描述：{用户需求}
- 环境信息：operators/{operator_name}/docs/environment.json

【输出】
- 技术设计：operators/{operator_name}/docs/DESIGN.md，参考\`workflows/templates/design-template.md\`
- 开发计划：operators/{operator_name}/docs/PLAN.md，参考\`workflows/templates/plan-template.md\`

【验收标准】
- DESIGN.md 和 PLAN.md 都已创建
- 设计包含：Tiling 策略、API 映射、数据流、分支场景
- 计划包含：文件清单、测试计划、PyTorch 接入`

const TASK_WALKTHROUGH = `请以「设计串讲模式」审查以下算子的设计方案：
- 算子名称：{operator_name}
- 技术设计：operators/{operator_name}/docs/DESIGN.md
- 开发计划：operators/{operator_name}/docs/PLAN.md

【重点审查章节】DESIGN.md 中重点读 §1（算子设计：API 映射、数据流）和 §2.4（伪代码），审查设计逻辑和可实现性。§0（概述）、§4（实施计划）、§5（确认清单）可跳过。

【输出】
- 请将质疑清单输出到 operators/{operator_name}/docs/WALKTHROUGH.md。

【推荐 Skill】
- /ascendc-api-best-practices — 质疑 API 选择时查阅确认可行性
- /ascendc-docs-search — 需要官方文档支撑质疑时使用

【API 验证规则】
验证 API 是否存在时，禁止只读单个文件（如 ReduceMax.md）就下结论。
必须用通配符搜索所有变体：
  ls "$ASC_DEVKIT_DIR"/docs/api/context/ | grep -i "^{APIName}"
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
输出到 operators/{operator_name}/docs/WALKTHROUGH.md，使用以下结构：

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
- 鼓励：对每个问题提出建议方案，帮助 Architect 快速回应`

const TASK_RESPONSE = `请以「串讲回应模式」回应 Developer 对设计方案的质疑：
- 算子名称：{operator_name}
- 技术设计：operators/{operator_name}/docs/DESIGN.md
- 串讲质疑：operators/{operator_name}/docs/WALKTHROUGH.md
请逐一回应质疑，并根据需要更新 DESIGN.md。

【输出】
- 更新 operators/{operator_name}/docs/WALKTHROUGH.md（添加回应）
- 如需修改，更新 operators/{operator_name}/docs/DESIGN.md

【验收标准】
- 每个质疑都有回应（采纳 / 保留原设计 + 理由）

【回应执行步骤】
1. 读取 operators/{operator_name}/docs/WALKTHROUGH.md ## 质疑清单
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
- 鼓励：对建议类问题也给出简短回应`

const TASK_DEVELOP = `请先阅读以下文件：
- operators/{operator_name}/docs/DESIGN.md — 技术设计（重点读 §1.2 API 映射、§1.5 Buffer 规划、§2.4 伪代码）
- operators/{operator_name}/docs/PLAN.md — 开发计划（请在开发中持续更新）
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

【输出】
- 算子代码：operators/{operator_name}/
- 更新进度：operators/{operator_name}/docs/PLAN.md

【验收标准】
- 编译成功（cmake .. && make）
- 基础用例 可执行文件、PyTorch接入通路 测试通过
- PLAN.md 已更新进度`

const TASK_REVIEW = `请审查以下算子代码：
- 算子名称：{operator_name}
- 代码路径：operators/{operator_name}/
- 设计文档：operators/{operator_name}/docs/DESIGN.md
- 环境信息：operators/{operator_name}/docs/environment.json
- 审查清单：workflows/development-guide.md

【输出】
- 审查报告：operators/{operator_name}/docs/REVIEW.md

【推荐 Skill】
- /ascendc-docs-search — 验证 API 约束、查找官方示例对照
- /ops-profiling — 独立采集性能数据验证
- /ops-precision-standard — 精度验证阶段确认 atol/rtol 标准

【验收标准】
- 独立编译验证
- 100 分制评分
- PASS/FAIL/PASS WITH NOTES 判定
- 具体修复要求（如 FAIL）`

const TASK_FIX = `请根据审查报告修复代码：
- 算子名称：{operator_name}
- 审查报告：operators/{operator_name}/docs/REVIEW.md
- 设计文档：operators/{operator_name}/docs/DESIGN.md

【输出】
- 修复后的代码：operators/{operator_name}/
- 更新进度：operators/{operator_name}/docs/PLAN.md

【推荐 Skill】
- /ascendc-precision-debug — 遇到以下症状时使用：输出全为0、输出随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标
- /ascendc-api-best-practices — review 指出 API 参数/约束错误时使用
- /ascendc-docs-search — 查找替代方案、确认 API 用法

【验收标准】
- 审查报告中的所有修复项已处理
- 编译成功
- 测试通过`

const TASK_PERF = `请执行性能采集和验收：
- 算子名称：{operator_name}
- 算子目录：operators/{operator_name}/

【输出】
- 性能数据：operators/{operator_name}/docs/perf/round_NNN/
- 性能摘要：operators/{operator_name}/docs/perf/round_NNN/summary.txt

【推荐 Skill】
- /ops-profiling — msprof op 采集、CSV 指标解读、达标判定

【验收标准】
- 性能数据已归档
- 达标判定已记录
- 如未达标，已记录瓶颈分析`

// ============================================================================
// Schema 定义（worker 干完活直接返回结构化结果，作为门禁判据）
// ============================================================================

const ENV_SCHEMA = {
  type: 'object',
  properties: {
    allPassed: { type: 'boolean', description: 'environment.json 的 validation.all_passed 是否为 true' },
    npuAvailable: { type: 'boolean', description: 'NPU 设备是否可用；以 npu-smi 的 Health=OK 为准，忽略 Memory 0/0 误判' },
    cannVersion: { type: 'string' },
    archDir: { type: 'string' },
    ascDevkitPath: { type: 'string' },
    bishengPath: { type: 'string' },
    ascendHomePath: { type: 'string' },
    detail: { type: 'string', description: '失败原因或关键信息摘要' },
  },
  required: ['allPassed', 'npuAvailable', 'detail'],
}

const DESIGN_SCHEMA = {
  type: 'object',
  properties: {
    designExists: { type: 'boolean', description: 'operators/<op>/docs/DESIGN.md 是否已创建且非空' },
    planExists: { type: 'boolean', description: 'operators/<op>/docs/PLAN.md 是否已创建且非空' },
    operatorType: { type: 'string', description: '算子类别：Reduction/Elementwise/Broadcast/Conversion/MatMul/...' },
    route: { type: 'string', description: '技术路线：SIMD/MemBase 或 RegBase 等' },
    summary: { type: 'string' },
  },
  required: ['designExists', 'planExists', 'summary'],
}

const WALKTHROUGH_SCHEMA = {
  type: 'object',
  properties: {
    blockerCount: { type: 'integer', description: '🔴 阻塞级问题数' },
    discussionCount: { type: 'integer', description: '🟡 需讨论级问题数' },
    suggestionCount: { type: 'integer', description: '🟢 建议级问题数' },
    conclusion: { type: 'string', description: '审查结论（可直接开发 / 需修改后开发 / 严重问题无法开发）' },
  },
  required: ['blockerCount', 'discussionCount', 'suggestionCount'],
}

const RESPONSE_SCHEMA = {
  type: 'object',
  properties: {
    accepted: { type: 'integer', description: '接受的质疑数' },
    retained: { type: 'integer', description: '保留原设计的质疑数' },
    partial: { type: 'integer', description: '部分修改的质疑数' },
    designUpdated: { type: 'boolean', description: 'DESIGN.md 是否有更新' },
    unresolvedDisputes: {
      type: 'array',
      description: 'Architect 回应后仍未解决的分歧（如保留原设计但依据不足、或双方立场矛盾）',
      items: {
        type: 'object',
        properties: {
          issue: { type: 'string' },
          developerPosition: { type: 'string' },
          architectPosition: { type: 'string' },
        },
        required: ['issue'],
      },
    },
  },
  required: ['accepted', 'retained', 'partial', 'unresolvedDisputes'],
}

const ARBITRATION_SCHEMA = {
  type: 'object',
  properties: {
    resolved: { type: 'boolean', description: '所有分歧是否已裁决完毕' },
    rulings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          issue: { type: 'string' },
          ruling: { type: 'string', description: '采纳 Developer / 保留 Architect / 折中' },
          basis: { type: 'string', description: '文档或示例依据' },
        },
        required: ['issue', 'ruling'],
      },
    },
  },
  required: ['resolved'],
}

const DEV_SCHEMA = {
  type: 'object',
  properties: {
    codeFilesExist: { type: 'boolean', description: 'operators/<op>/ 下是否产出 .asc 等算子代码文件' },
    compiled: { type: 'boolean', description: 'cmake .. && make 是否编译成功' },
    testsPassed: { type: 'boolean', description: '基础用例 / PyTorch 接入测试是否通过' },
    hasDesignIssue: { type: 'boolean', description: '实现中是否发现设计层面阻塞问题、需回退重设计' },
    designIssueDetail: { type: 'string', description: '设计问题详情（hasDesignIssue=true 时填写）' },
    summary: { type: 'string' },
  },
  required: ['codeFilesExist', 'hasDesignIssue', 'summary'],
}

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'FAIL', 'PASS WITH NOTES'], description: 'REVIEW.md 的审查判定' },
    totalScore: { type: 'integer', description: '100 分制总分' },
    mustFixCount: { type: 'integer', description: '必须修复问题数' },
    keyIssues: { type: 'array', items: { type: 'string' }, description: '关键问题列表' },
    detail: { type: 'string' },
  },
  required: ['verdict', 'totalScore'],
}

const FIX_SCHEMA = {
  type: 'object',
  properties: {
    allFixed: { type: 'boolean', description: 'REVIEW.md 中所有修复项是否已处理' },
    compiled: { type: 'boolean' },
    testsPassed: { type: 'boolean' },
    summary: { type: 'string' },
  },
  required: ['allFixed', 'summary'],
}

const PERF_SCHEMA = {
  type: 'object',
  properties: {
    perfDataArchived: { type: 'boolean', description: '性能数据是否已归档到 docs/perf/round_NNN/' },
    taskDuration: { type: 'string', description: 'Task Duration' },
    dominantPipeline: { type: 'string', description: '主导流水' },
    meetsTarget: { type: 'boolean', description: '是否达标' },
    summary: { type: 'string' },
  },
  required: ['perfDataArchived', 'summary'],
}

// ============================================================================
// 辅助函数
// ============================================================================

function safeParse(s) {
  try { return JSON.parse(s) } catch (e) { return null }
}

function get(obj, key, def) {
  return obj && obj[key] !== undefined && obj[key] !== null ? obj[key] : def
}

// 把 TASK 段原文渲染为可下发的 prompt：替换占位符 + 改写 workflows/、operators/ 路径
function buildTask(template, op, req) {
  return template
    .split('{operator_name}').join(op)
    .split('{用户需求}').join(req || '（用户未提供额外描述，按算子名与已有设计/环境推断）')
    .split('{user_requirement}').join(req || '')
    .split('workflows/').join(WF + '/')
    .split('operators/').join(OPS + '/')
}

// ============================================================================
// 主流程（确定性状态机）
// ============================================================================

const op = a0.operator_name
const req = a0.requirement || a0.user_requirement || ''

if (!op) {
  log('❌ 缺少必填参数 operator_name。请通过 args 传入 { "operator_name": "...", "requirement": "..." }')
  return { status: 'bad_args', detail: '缺少 operator_name' }
}

log(`▶ CANNBot 算子直调开发工作流启动：${op}${req ? '（需求：' + req + '）' : ''}`)

// ---------- Phase 1：环境检查（门禁）----------
phase('环境检查')

const env = await agent(
  `你负责 CANNBot 工作流的环境检查门禁（对应 CLAUDE.md Step 1）。请在项目根目录依次执行，前一步失败则停止并如实回报：

1. 项目初始化（若 ${OPS}/${op}/ 已存在则脚本会自动跳过）：
   bash ${WF}/scripts/init_operator_project.sh ${op}

2. 环境 + NPU 设备检查（加载 /ascendc-env-check skill 指引；脚本位于 .claude/skills/ascendc-env-check/scripts/）：
   bash .claude/skills/ascendc-env-check/scripts/npu_info.sh
   bash .claude/skills/ascendc-env-check/scripts/check_env.sh
   注意：npu_info.sh 可能把 Memory-Usage 0/0 误判为「不可用」。请交叉核对 npu-smi info 的 Health 列：
   若 Health=OK（即便 AICore 利用率=0%），NPU 视为可用（npuAvailable=true）。

3. 开发环境验证（生成 environment.json）：
   bash ${WF}/scripts/verify_environment.sh ${op}

4. 读取 ${OPS}/${op}/docs/environment.json，据其 validation.all_passed 与上面的 NPU 判定填写返回值。

要求：allPassed 取自 environment.json 的 validation.all_passed；npuAvailable 按上面的 Health 规则判定；
cannVersion/archDir/ascDevkitPath/bishengPath/ascendHomePath 取自 environment.json 的 environment 字段；
detail 给出失败原因或一句话摘要。`,
  { label: `env-check:${op}`, schema: ENV_SCHEMA }
)

if (!env) {
  log('❌ 环境检查 agent 被跳过/无返回，工作流终止')
  return { operator: op, status: 'env_skipped' }
}
if (!get(env, 'allPassed', false)) {
  log(`❌ 环境检查未通过：${get(env, 'detail', '未知原因')}。禁止进入设计阶段，工作流终止。`)
  return { operator: op, status: 'env_failed', detail: get(env, 'detail', '') }
}
if (!get(env, 'npuAvailable', false)) {
  log('⛔ NPU 设备不可用，无法进行算子开发。如需继续请联系 lead 决策是否跳过。工作流暂停。')
  return { operator: op, status: 'npu_unavailable', detail: get(env, 'detail', '') }
}
log(`✅ 环境检查通过（CANN ${get(env, 'cannVersion', '?')}, arch=${get(env, 'archDir', '?')}, NPU 可用）`)

// ---------- Phase 2：架构设计 ----------
phase('架构设计')

let design = null
for (let attempt = 1; attempt <= MAX_DESIGN_RETRIES; attempt++) {
  let prompt = buildTask(TASK_DESIGN, op, req)
  if (attempt > 1) {
    prompt += '\n\n【重要提醒】上一次只输出了单文件。必须输出两个独立文件 DESIGN.md 与 PLAN.md，禁止合并（强制规则 C8）。'
  }
  design = await agent(prompt, { agentType: ARCHITECT, label: `architect:design${attempt > 1 ? ':retry' + attempt : ''}:${op}`, schema: DESIGN_SCHEMA })
  if (design && get(design, 'designExists', false) && get(design, 'planExists', false)) {
    log(`✅ 设计完成：DESIGN.md + PLAN.md 已生成（类型=${get(design, 'operatorType', '?')}，路线=${get(design, 'route', '?')}）`)
    break
  }
  if (attempt < MAX_DESIGN_RETRIES) {
    log('⚠️ 设计文档未拆为双文件，重新调用 Architect 要求拆分')
  } else {
    log('❌ 设计文档仍未完整（DESIGN.md / PLAN.md 缺失），工作流终止')
    return { operator: op, status: 'design_failed', detail: get(design, 'summary', '') }
  }
}

// ---------- Phase 3：设计串讲（Architect ↔ Developer 质量关卡，严格 1 轮）----------
phase('设计串讲')

const walk = await agent(buildTask(TASK_WALKTHROUGH, op, req), { agentType: DEVELOPER, label: `developer:walkthrough:${op}`, schema: WALKTHROUGH_SCHEMA })
const blockers = get(walk, 'blockerCount', 0)
const discussions = get(walk, 'discussionCount', 0)
let walkResolved = true

if (blockers === 0 && discussions === 0) {
  log(`✅ 串讲无阻塞/讨论级问题（建议 ${get(walk, 'suggestionCount', 0)} 项），跳过回应与仲裁`)
} else {
  log(`串讲发现 🔴${blockers} 阻塞 / 🟡${discussions} 讨论 / 🟢${get(walk, 'suggestionCount', 0)} 建议，调用 Architect 回应`)
  const resp = await agent(buildTask(TASK_RESPONSE, op, req), { agentType: ARCHITECT, label: `architect:response:${op}`, schema: RESPONSE_SCHEMA })
  const disputes = get(resp, 'unresolvedDisputes', [])
  log(`Architect 回应：接受 ${get(resp, 'accepted', 0)} / 保留 ${get(resp, 'retained', 0)} / 部分修改 ${get(resp, 'partial', 0)}；遗留分歧 ${disputes.length} 项`)

  if (disputes.length > 0) {
    // 仲裁：CANNBot 主控职责——中立地查官方文档/示例后裁决，写入 WALKTHROUGH.md
    walkResolved = false
    const arb = await agent(
      `你是 CANNBot 仲裁者（中立，不偏袒 Architect 或 Developer），对应 CLAUDE.md「设计串讲仲裁」。
请针对以下设计串讲遗留分歧，查阅官方文档 asc-devkit/docs/api/context/ 与示例 asc-devkit/examples/ 后逐条裁决，
并把裁决写入 ${OPS}/${op}/docs/WALKTHROUGH.md 末尾的 "## 设计串讲仲裁" 章节。

遗留分歧：
${JSON.stringify(disputes, null, 2)}

裁决原则（优先级从高到低）：
1. 官方文档和示例
2. 精度问题参考 /ascendc-precision-debug
3. 性能争议参考 /ops-profiling（以独立采集数据为准）
4. 实际可行性

每条裁决格式：
#### 仲裁：[问题简述]
- **裁决**：采纳 Developer / 保留 Architect / 折中
- **依据**：（引用文档路径或示例路径）
- **DESIGN.md 变更**：（如需变更，请同步更新 DESIGN.md 并在此描述；否则填"无变更"）`,
      { label: `arbitration:${op}`, schema: ARBITRATION_SCHEMA }
    )
    walkResolved = get(arb, 'resolved', true)
    log(`✅ 串讲仲裁完成（${get(arb, 'rulings', []).length} 条裁决）`)
  }
}

// ---------- Phase 4：算子开发（发现设计问题则回退重设计）----------
phase('算子开发')

let dev = null
for (let redo = 0; redo <= MAX_REDESIGN; redo++) {
  dev = await agent(buildTask(TASK_DEVELOP, op, req), { agentType: DEVELOPER, label: `developer:develop${redo > 0 ? ':after-redesign' + redo : ''}:${op}`, schema: DEV_SCHEMA })

  if (dev && get(dev, 'hasDesignIssue', false)) {
    if (redo >= MAX_REDESIGN) {
      log(`❌ 开发阶段反复报告设计问题（已回退 ${MAX_REDESIGN} 次），工作流终止上报用户`)
      return { operator: op, status: 'design_issue_unresolved', detail: get(dev, 'designIssueDetail', '') }
    }
    const detail = get(dev, 'designIssueDetail', '未提供详情')
    log(`⚠️ Developer 报告设计问题，回退设计阶段（第 ${redo + 1} 次）：${detail}`)
    // 回退 Step 2：Architect 针对问题重设计
    await agent(
      buildTask(TASK_DESIGN, op, req) + `\n\n【重要】Developer 在实现中发现设计问题：${detail}\n请针对此问题修订 DESIGN.md / PLAN.md。`,
      { agentType: ARCHITECT, label: `architect:redesign${redo + 1}:${op}`, schema: DESIGN_SCHEMA }
    )
    // 回退 Step 2.5：快速串讲复核（仅 Developer 审查，不强制再走回应/仲裁）
    await agent(buildTask(TASK_WALKTHROUGH, op, req), { agentType: DEVELOPER, label: `developer:walkthrough:redo${redo + 1}:${op}`, schema: WALKTHROUGH_SCHEMA })
    continue
  }

  if (dev && get(dev, 'codeFilesExist', false)) {
    log(`✅ 开发完成（编译=${get(dev, 'compiled', '?')}，测试=${get(dev, 'testsPassed', '?')}）`)
    break
  }

  log('❌ 开发阶段未产出代码文件，工作流终止')
  return { operator: op, status: 'dev_failed', detail: get(dev, 'summary', '') }
}

// ---------- Phase 5：代码审查 ----------
phase('代码审查')

let review = await agent(buildTask(TASK_REVIEW, op, req), { agentType: REVIEWER, label: `reviewer:review:${op}`, schema: REVIEW_SCHEMA })
let verdict = get(review, 'verdict', 'FAIL')
let score = get(review, 'totalScore', 0)
log(`审查结果：${verdict}（${score}/100，必须修复 ${get(review, 'mustFixCount', 0)} 项）`)

// ---------- Phase 6：修复循环（仅 FAIL，最多 3 轮）----------
if (verdict === 'FAIL') {
  phase('修复循环')
  for (let round = 1; round <= MAX_FIX_ROUNDS && verdict === 'FAIL'; round++) {
    log(`🔧 修复循环第 ${round}/${MAX_FIX_ROUNDS} 轮`)
    const fix = await agent(buildTask(TASK_FIX, op, req), { agentType: DEVELOPER, label: `developer:fix:r${round}:${op}`, schema: FIX_SCHEMA })
    log(`  Developer 修复：${get(fix, 'allFixed', false) ? '全部处理' : '部分处理'}（编译=${get(fix, 'compiled', '?')}）`)

    review = await agent(buildTask(TASK_REVIEW, op, req), { agentType: REVIEWER, label: `reviewer:re-review:r${round}:${op}`, schema: REVIEW_SCHEMA })
    verdict = get(review, 'verdict', 'FAIL')
    score = get(review, 'totalScore', 0)
    log(`  第 ${round} 轮复审：${verdict}（${score}/100）`)
  }
  if (verdict === 'FAIL') {
    log(`⚠️ 修复循环 ${MAX_FIX_ROUNDS} 轮后仍 FAIL，暂停并上报用户（仍归档当前结果）`)
  }
} else {
  log('✅ 审查通过，跳过修复循环')
}

// ---------- Phase 7：性能验收 ----------
phase('性能验收')

const perf = await agent(buildTask(TASK_PERF, op, req), { agentType: DEVELOPER, label: `developer:profiling:${op}`, schema: PERF_SCHEMA })
if (perf && get(perf, 'perfDataArchived', false)) {
  log(`✅ 性能验收完成（Task Duration=${get(perf, 'taskDuration', 'N/A')}，达标=${get(perf, 'meetsTarget', '?')}）`)
} else {
  log('⚠️ 性能数据未归档，请手动检查')
}

// ---------- Phase 8：完成汇报（用累积结构化结果拼装，无需额外 agent）----------
phase('完成汇报')

const passed = verdict === 'PASS' || verdict === 'PASS WITH NOTES'
const result = {
  operator: op,
  requirement: req || null,
  status: passed ? 'completed' : 'review_not_passed',
  verdict,
  totalScore: score,
  codePath: `${OPS}/${op}/`,
  walkthrough: { blockers, discussions, suggestions: get(walk, 'suggestionCount', 0), resolved: walkResolved },
  perf: {
    archived: get(perf, 'perfDataArchived', false),
    taskDuration: get(perf, 'taskDuration', 'N/A'),
    dominantPipeline: get(perf, 'dominantPipeline', 'N/A'),
    meetsTarget: get(perf, 'meetsTarget', false),
  },
  keyIssues: get(review, 'keyIssues', []),
}

log(`
====== CANNBot 开发完成 ======
算子        : ${op}
最终判定    : ${verdict}${passed ? '' : '（未通过，已暂停上报）'}
总分        : ${score}/100
代码路径    : ${result.codePath}
设计串讲    : 🔴${blockers} / 🟡${discussions} / 🟢${result.walkthrough.suggestions}${walkResolved ? '' : '（有遗留分歧已仲裁）'}
性能概要    : Task Duration=${result.perf.taskDuration}，主导流水=${result.perf.dominantPipeline}，达标=${result.perf.meetsTarget}
关键问题    : ${result.keyIssues.length ? result.keyIssues.join('；') : '无'}
==============================`)

return result

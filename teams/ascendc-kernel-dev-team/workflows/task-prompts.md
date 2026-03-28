# Subagent 调用参数详情

本文档是 CANNBot 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

---

## Step 2：设计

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

【参考文档】
- 设计文档模板：workflows/templates/design-template.md

【输出】
- 技术设计：ops/{operator_name}/docs/design.md
- 开发计划：ops/{operator_name}/docs/plan.md

【推荐 Skill】
- /ascendc-tiling-design — 设计 Tiling 方案时必用（多核切分、UB 切分、Buffer 规划）
- /ascendc-npu-arch — 确定目标芯片特性、架构条件编译时使用
- /ascendc-api-best-practices — 验证 API 映射方案、确认 API 参数约束时使用
- /ascendc-precision-standard — 确定精度策略、识别精度敏感操作时使用
- /ascendc-docs-search — 本地 API 文档不足时兜底检索

【验收标准】
- design.md 和 plan.md 都已创建
- 设计包含：Tiling 策略、API 映射、数据流、分支场景
- 计划包含：文件清单、测试计划、风险评估
  "
}
```

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-tiling-design` | Tiling 策略设计（多核切分、UB 切分、Buffer 规划） | 设计 Tiling 方案时必用 |
| `/ascendc-npu-arch` | NPU 架构知识（芯片特性、arch35 优化） | 确定目标芯片特性、架构条件编译时 |
| `/ascendc-api-best-practices` | API 使用最佳实践 | 验证 API 映射方案、确认 API 参数约束时 |
| `/ascendc-precision-standard` | 精度标准（atol/rtol） | 确定精度策略、识别精度敏感操作时 |
| `/ascendc-docs-search` | 文档资源索引（本地+在线） | 本地 API 文档不足时兜底检索 |

### 完成验证

CANNBot 检查：
- `ops/{operator_name}/docs/design.md` 和 `ops/{operator_name}/docs/plan.md` 都存在
- 如果只输出了单文件，重新调用 architect 要求拆分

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
- 技术设计：ops/{operator_name}/docs/design.md
- 开发计划：ops/{operator_name}/docs/plan.md
请将质疑清单输出到 ops/{operator_name}/docs/walkthrough.md。

【输出】
- ops/{operator_name}/docs/walkthrough.md

【推荐 Skill】
- /ascendc-api-best-practices — 质疑 API 选择时查阅确认可行性
- /ascendc-docs-search — 需要官方文档支撑质疑时使用

【验收标准】
- 质疑清单按严重性分级（🔴 阻塞 / 🟡 需讨论 / 🟢 建议）
- 每个质疑包含：问题描述、影响分析、建议方案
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
- 技术设计：ops/{operator_name}/docs/design.md
- 串讲质疑：ops/{operator_name}/docs/walkthrough.md
请逐一回应质疑，并根据需要更新 design.md。

【输出】
- 更新 ops/{operator_name}/docs/walkthrough.md（添加回应）
- 如需修改，更新 ops/{operator_name}/docs/design.md

【推荐 Skill】
- /ascendc-api-best-practices — 回应 API 可行性质疑时查阅
- /ascendc-docs-search — 需要官方文档支撑回应时使用

【验收标准】
- 每个质疑都有回应（✅ 采纳 / ❌ 保留原设计 + 理由）
  "
}
```

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-api-best-practices` | API 可行性验证 | Developer 质疑 API 选择时查阅确认 |
| `/ascendc-docs-search` | 文档依据查找 | 需要官方文档支撑质疑或回应时 |

### 决策逻辑（CANNBot 执行）

- **2.5b** — 评估严重性：全部 🟢 → 直接进入 Step 3；存在 🔴/🟡 → 执行 2.5c
- **2.5d** — 仲裁遗留分歧：查阅官方文档，做出裁决，写入 `walkthrough.md ## 设计串讲仲裁`
- **收敛控制**：严格 1 轮串讲，不做多轮往返

---

## Step 3：实现

### Subagent 调用参数

```
{
  "description": "算子实现",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请先阅读以下文件：
- ops/{operator_name}/docs/design.md — 技术设计（核心参考）
- ops/{operator_name}/docs/plan.md — 开发计划（请在开发中持续更新）
然后开始实现。

【参考文档】
- CMake 模板：workflows/templates/CMakeLists-template.md
- 公共头文件模板：workflows/templates/common-header-template.md
- 编码规范与审查清单：workflows/development-guide.md

【输出】
- 算子代码：ops/{operator_name}/
- 更新进度：ops/{operator_name}/docs/plan.md

【推荐 Skill】
- /ascendc-api-best-practices — 使用任何 AscendC API 前必查
- /ascendc-docs-search — 查找 API 文档、示例代码
- /ascendc-kernel-launch-template — 搭建项目结构时参考
- /ascendc-precision-debug — 测试阶段遇到以下症状时使用：输出全为0、输出随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标

【验收标准】
- 编译成功（cmake .. && make）
- 基础用例测试通过（NPU 可用时）
- plan.md 已更新进度
  "
}
```

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-api-best-practices` | API 使用最佳实践 | **使用任何 AscendC API 前必查** |
| `/ascendc-docs-search` | 文档资源索引 | 查找 API 文档、示例代码 |
| `/ascendc-kernel-launch-template` | Kernel 直调工程模板 | 搭建项目结构时参考 |
| `/ascendc-precision-debug` | 数据异常与精度调试 | 输出全为0、随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标 |

### 完成验证

CANNBot 确认：
- Developer 返回实现概要（完成状态、代码路径、测试结果）
- 代码文件存在于 `ops/{operator_name}/`

### 约束提醒

- ⚠️ prompt 中**只给文件路径引用**，禁止内联设计内容
- ⚠️ 禁止在 prompt 中指定具体实现方式，Developer 自主决策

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
- 设计文档：ops/{operator_name}/docs/design.md
- 环境信息：ops/{operator_name}/docs/environment.json
- 审查清单：workflows/development-guide.md

【输出】
- 审查报告：ops/{operator_name}/docs/review.md

【推荐 Skill】
- /ascendc-docs-search — 验证 API 约束、查找官方示例对照
- /cann-profiling-onboard — NPU 可用时，独立采集性能数据验证
- /ascendc-precision-standard — 精度验证阶段确认 atol/rtol 标准

【验收标准】
- 独立编译验证
- 100 分制评分
- PASS/FAIL/PASS WITH NOTES 判定
- 具体修复要求（如 FAIL）
  "
}
```

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-docs-search` | 文档资源索引 | 验证 API 约束、查找官方示例对照 |
| `/cann-profiling-onboard` | 上板性能独立采集 | NPU 可用时，独立采集性能数据验证 |
| `/ascendc-precision-standard` | 精度标准参考 | 精度验证阶段确认 atol/rtol 标准 |

### 完成验证

CANNBot 读取 `ops/{operator_name}/docs/review.md`，获取：
- 审查结论：PASS / FAIL / PASS WITH NOTES
- 总分
- 关键问题列表（如 FAIL）

---

## Step 5：修复循环

> ⚠️ **CANNBot 禁止自行修改代码，即使修复看起来只有一行。必须调用 Developer Subagent。**
> ⚠️ **只传 review.md 路径，Developer 自行从中提取修复项。**

### Subagent 调用参数

```
{
  "description": "代码修复",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请根据审查报告修复代码：
- 算子名称：{operator_name}
- 审查报告：ops/{operator_name}/docs/review.md
- 设计文档：ops/{operator_name}/docs/design.md

【输出】
- 修复后的代码：ops/{operator_name}/
- 更新进度：ops/{operator_name}/docs/plan.md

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

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-precision-debug` | 数据异常与精度调试 | 输出全为0、随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标 |
| `/ascendc-api-best-practices` | API 使用最佳实践 | review 指出 API 参数/约束错误时使用 |
| `/ascendc-docs-search` | 文档资源索引 | 查找替代方案、确认 API 用法 |

### 修复循环流程

```
1. CANNBot 读取 review.md，确认判定为 FAIL
2. 调用 Developer Subagent（传 review.md 路径）
3. Developer 自行读取 review.md 提取修复项，根据问题类型选用 Skill
4. Developer 完成修复，返回结果
5. 调用 Reviewer Subagent re-review（参数同 Step 4）
6. 读取新 review.md，判定：
   - PASS / PASS WITH NOTES → 退出循环，进入 Step 6
   - FAIL → 回到步骤 2（轮次 +1）
   - 达到 3 轮上限 → 暂停，上报用户
   - review 指出设计层面问题 → 回退 Step 2，调用 Architect
```

### 收敛控制

- **最多 3 轮**修复循环
- 仍未 PASS → 暂停，向用户汇报当前状态和遗留问题
- review 中出现设计层面问题（API 不存在、架构冲突等）→ 回退 Step 2 调用 Architect 修改设计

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
- /cann-profiling-onboard — msprof op 采集、CSV 指标解读、达标判定

【验收标准】
- 性能数据已归档
- 达标判定已记录
- 如未达标，已记录瓶颈分析
  "
}
```

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/cann-profiling-onboard` | 上板性能采集与调优 | msprof op 采集、CSV 指标解读、达标判定 |

### 完成验证

CANNBot 检查：
- `ops/{operator_name}/docs/perf/round_NNN/` 至少存在一轮性能数据
- `summary.txt` 中有达标判定
- 性能结论已记录在 `plan.md` 中
- 如 Developer 未做性能采集或数据缺失 → 调用 Developer Subagent 补充执行
- 如性能数据存在争议 → 独立调用 `/cann-profiling-onboard` 采集数据进行仲裁

### NPU 不可用时

跳过性能验收，在最终汇报中标注「性能验收因 NPU 不可用而跳过」，直接进入 Step 7。

---

## Step 7：完成汇报

审查通过且性能验收完成后，CANNBot 汇报结果给用户：
- 最终判定（PASS / PASS WITH NOTES）
- 总分
- 代码路径
- 性能概要（Task Duration、主导流水、达标状态）
- 关键问题列表（如有）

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

**失败用例**（如有）:
- 列出失败的测试用例及原因
```

**重要约束**：
- 如有失败用例，状态必须标记为 `❌失败`，禁止标记为 `✅通过`
- 仅编译通过不等于验证通过，必须实际运行测试

# Subagent 调用参数详情

本文档是 CANNBot 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

> 本文档**算子无关**：所有算子族特定的规则（主循环结构、关键点编号、API 名称等）请查阅对应族的 methodology（路径见 development-guide.md §8）。

---

## Step 2：设计

### Subagent 调用参数

```
{
  "description": "方案设计",
  "subagent_type": "ops-direct-invoke:ascendc-kernel-architect",
  "prompt": "
请为以下算子设计方案：
- 算子名称：{operator_name}
- 需求描述：{用户需求}
- 环境信息：operators/{operator_name}/docs/environment.json

【输出】
- 技术设计：operators/{operator_name}/docs/DESIGN.md，参考`workflows/templates/design-template.md`
- 开发计划：operators/{operator_name}/docs/PLAN.md，参考`workflows/templates/plan-template.md`

【验收标准】
- DESIGN.md 和 PLAN.md 都已创建
- 设计包含：Tiling 策略、API 映射、数据流、分支场景
- 计划包含：文件清单、测试计划、PyTorch 接入

【Architect 质量强约束（算子无关通用规则）】

R1 — 主循环伪代码必须遵循对应算子族 methodology 的结构约定：
- 加载 /ascendc-tiling-design 找到本算子所属族，按该族 methodology 中规定的主循环结构（如有）撰写 §2.4 主循环伪代码
- 伪代码前后必须引用对应族 methodology 的主循环模板作为参考
- 禁止以「仅示意，实现时再改」为由跳过结构约定

R2 — API 引用必须附证据：
- 每处写进 DESIGN.md 的 API 调用必须附官方文档相对路径 + 关键字段值
- 同一 API 可能存在多个变体（如 XXX.md / XXX-25.md / XXX-91.md），必须用通配符列出全部变体后确认所选版本
- 禁止只写 API 名而不附出处、不附参数约束

R3 — 用户原始需求 pinned 到 DESIGN.md 顶部：
- DESIGN.md §0.1 必须把用户需求原文逐字段列出（dtype / shape / layout / 可选特性 / 性能目标 / ...）
- 每个字段后紧跟「Phase X 已覆盖」或「Phase X 待覆盖」标签
- 禁止把需求字段隐含到「后续扩展」而不显式标记 Phase 标签

R4 — 维度参数上限必须显式：
- DESIGN.md §约束 必须枚举所有维度参数的取值上限（不只下限/对齐要求）
- Buffer slot 大小按上限计算并锁定为编译期常量
- Host Tiling 入口必须对每个维度做上限校验，越界 std::exit(1)

R5 — Buffer 容量必须做具体数值验算（禁止留公式不代值）：
- DESIGN.md 必须按对应算子族 methodology 中规定的 Buffer 清单逐项列出每个 Buffer 的字节数，代入 dtype 元素大小 + 关键维度上限 + 硬件容量上限
- 硬件容量上限通过 `PlatformAscendC` 运行时查询，按目标芯片实际容量取值，不假设具体数值
- 若数值验算不通过 → 必须按 methodology 给出的降级方向（如缩减分块大小、降低 PRELOAD 槽数）调整，并在 DESIGN.md 标注降级路径
- 禁止留下公式不代值（例如「buffer ≤ 容量 / 元素大小」式表述无法验证是否超限）

【Architect 自检清单（完成 DESIGN.md 前必须打勾）】
- [ ] §0.1 用户需求 pinned，每字段带 Phase 标签（R3）
- [ ] §2.4 伪代码符合对应算子族 methodology 的主循环结构约定（R1）
- [ ] 每个 API 调用附 `asc-devkit/docs/api/context/{name}.md` 路径 + 关键字段值（R2）
- [ ] §约束 枚举所有维度参数上限（R4）
- [ ] 按对应算子族 methodology 的 Buffer 清单做逐项数值验算，每端口总和 ≤ 硬件容量（R5）
- [ ] 对应算子族 methodology 中所有适用关键点逐点说明「本设计如何实现」
  "
}
```

---

## Step 2.5：设计串讲

### 2.5a — Developer 串讲审查
``` 
{
  "description": "设计串讲",
  "subagent_type": "ops-direct-invoke:ascendc-kernel-developer",
  "prompt": "
请以「设计串讲模式」审查以下算子的设计方案：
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
验证 API 是否存在时，禁止只读单个文件就下结论。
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
| 4 | 伪代码可实现性 | 设计中的计算流程能否直接翻译为 Ascend C 代码？是否有遗漏步骤？是否符合算子族 methodology 的主循环结构约定？ |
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
- 鼓励：对每个问题提出建议方案，帮助 Architect 快速回应
  "
}
```

### 2.5c — Architect 串讲回应

```
{
  "description": "串讲回应",
  "subagent_type": "ops-direct-invoke:ascendc-kernel-architect",
  "prompt": "
请以「串讲回应模式」回应 Developer 对设计方案的质疑：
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
- 鼓励：对建议类问题也给出简短回应
  "
}
```

---

## Step 3：开发

### Subagent 调用参数

```
{
  "description": "算子开发",
  "subagent_type": "ops-direct-invoke:ascendc-kernel-developer",
  "prompt": "
请先阅读以下文件：
- operators/{operator_name}/docs/DESIGN.md — 技术设计（重点读 §1.2 API 映射、§1.5 Buffer 规划、§2.4 伪代码）
- operators/{operator_name}/docs/PLAN.md — 开发计划（请在开发中持续更新）
然后开始开发。

【第一步：基于模板搭建工程骨架】
加载 /ascendc-direct-invoke-template，基于验证过的工程模板创建项目文件（CMakeLists.txt、.asc 文件、头文件）。
对于有专属 methodology 的算子族（见 /ascendc-tiling-design 路由表），按该 methodology「开发起点」/「模板」章节起步，工程骨架仍从 /ascendc-direct-invoke-template 获取。
禁止从零创建工程文件。搭建骨架后先编译通过（空 Kernel），再逐步添加算子逻辑。

【渐进式开发策略】
Step A: 基于模板创建工程骨架 → 编译通过（空 Kernel）
Step B: 添加 Tiling 结构体和 Host 侧 Tiling 计算 → 编译通过
Step C: 添加 Kernel 核心计算逻辑 → 编译通过
Step D: 添加测试用例和精度验证 → 运行通过
每步必须编译通过后再进入下一步。

【调试前强制门禁】遇到输出全零、精度不达标、或核心异常时，**必须先加载 `/ascendc-precision-debug` skill**，按决策树走完前三步（查同步→查对齐→查搬运→诊断中间值），诊断完成前禁止修改 API 或重写代码。对应算子族 methodology 若有调试纪律章节，需额外遵循。

注意：DESIGN.md 中的代码模板是伪代码，展示计算逻辑和 API 选择，不能直接编译。
实际代码结构以 /ascendc-direct-invoke-template 的工程模板为准。

【参考文档】
- 编码规范与审查清单：workflows/development-guide.md（特别注意 §9.3 dtype 相关编译错误反模式速查 — 编译错优先查 API 文档 dtype 矩阵，不要归因为 'builtin 不支持')
- 算子族特定方法论：见 development-guide.md §8 表格中本算子所属族的 methodology

【输出】
- 算子代码：operators/{operator_name}/
- 更新进度：operators/{operator_name}/docs/PLAN.md

【验收标准】
- 编译成功（cmake .. && make）
- 基础用例可执行文件、PyTorch 接入通路测试通过（NPU 可用时）
- PLAN.md 已更新进度

【Developer 实施纪律（算子无关通用规则）】

D1 — 「已修复」必附 run 日志证据：
- 每个声称「已修复」的问题，报告中必须附 `bash run.sh 2>&1 | tail -30` 的实际输出（或等价的上板日志片段），证明改动在运行期生效
- 禁止「编译通过即报告已修复」；编译通过不等于运行正确

D2 — 偏离 methodology 模板必须解释：
- 如果实施偏离了对应算子族 methodology 模板（如自造工具函数替代官方 API、自写实现替换库函数），必须在报告中说明：偏离了哪一段、为什么、有没有等价精度/性能验证
- 禁止悄悄替换骨架实现而不说明

D3 — 状态报告必须含量化字段：
- 所有状态/完成/通过/失败报告必须含以下量化字段，禁止「已完成 / 基本通过」模糊措辞：
  * `max_diff`: 本轮精度最大 abs error
  * `Task Duration`: ms，含 baseline 对比
  * `pass/total`: 测试用例通过数/总数
  * `run_log_tail`: 末 30 行运行日志片段

D4 — 完整用例矩阵在本阶段就要全量跑：
- Developer 提交时必须按 PLAN.md §测试用例 的完整用例矩阵（按用户需求中所有 dtype/branch 组合）全量跑通
- 禁止「最小集先过，Reviewer 补充」
- 如对应算子族 methodology 目录下 `scripts/regression_test.sh` 存在，复制到 `operators/{operator_name}/scripts/` 使用，BIN_PREFIX 与本算子 CMakeLists 中 `add_executable` 命名前缀一致即可

D5 — 按用户需求的所有 dtype/branch 组合编译完整二进制集：
- 当算子需要支持多种条件性功能（多 dtype、可选特性 on/off）时，CMakeLists.txt 必须按完整组合定义独立 target
- 判断标准见 development-guide.md §6.2

D6 — MVP 先行门禁（禁止一步到位全量实现）：
- **必须先交付单核 MVP**（最小 dtype + 最小分支 + blockNum=1 + 最小维度参数），编译 + 运行 + 精度全部通过后，再逐维度扩展
- 对应算子族 methodology 若给出了具体 MVP 定义（限定的 dtype / shape / 分支 / 维度参数）、扩展顺序、UB 预算上限，**以 methodology 为准**
- MVP 阶段必须按 methodology 列出的硬性约束（Buffer 预算、端口冲突、关键 API 配置）逐项验证；任何一项不通过即为阻塞项，不得进入扩展阶段
- 禁止「先搭全量架构再调试」—— 全量架构中的 UB 溢出、端口错误等结构性缺陷在 MVP 阶段就能暴露

D7 — 算子族架构基本盘自检：
- 开发完成提交 Reviewer 前，必须按对应算子族 methodology 的「架构基本盘」/「关键配置」清单逐项自检，全部满足才算「架构基本盘正确」
- 任何一项不满足必须在 PR 报告中显式说明并给出补救计划，禁止隐式带过

D8 — 参考实现先行（禁止从零摸索）：
- 对于 methodology 指定了具体 kernel 类型（如 `__mix__` / `__vector__` / `__cube__`）和编程模型（如 TPipe / 静态 Tensor）的算子族，**必须**先编译并运行 asc-devkit 中至少一个同 kernel 类型的参考示例，确认基础模式在当前 CANN 版本下可用
- 参考示例运行通过后，**以其代码结构为骨架**逐步添加算子逻辑，禁止从零搭建 kernel 结构
- 各算子族 methodology 的「开发起点」章节应列出本族对应的推荐参考示例
- **反模式**：参考示例跑不通就换 kernel 架构（换 kernel 类型、换编程模型、拆分 kernel），而不先排查环境/ACL/API 版本等根因

D9 — 架构变更必须合流审批（禁止单方面重写 kernel 模式）：
- **禁止** Developer 在 Step 3 自行改变 DESIGN.md 中确定的 kernel 架构（kernel 类型、编程模型、流水线结构、kernel 数量）
- 如遇到阻塞性证据（API 文档声明不支持、同类型所有参考示例均失败）证明当前架构不可行，Developer **必须**在报告中明确说明并退回 Step 2，由 CANNBot 重新调用 Architect 评估替代架构
- **反模式**：因 kernel 运行时错误（查找失败、hang、输出全零）就自行判定架构不兼容并重写。这类症状的根因绝大多数是 ACL 初始化、同步原语参数、API 版本差异，而非架构本身的问题

【Developer 报告模板（强制套用）】

```markdown
## 本轮状态报告

**量化字段**：
- max_diff: 1.2e-3 (atol=2e-3, PASS)
- Task Duration: 38.2 ms (baseline 42.1 ms, -9.3%)
- pass/total: 6/6

**run 日志末 30 行**：
\`\`\`
[paste last 30 lines of `bash run.sh` output]
\`\`\`

**偏离 methodology 模板的地方**：
- 无  / 或列出偏离项 + 理由
```
  "
}
```

---

## Step 4：审查

### Subagent 调用参数

```
{
  "description": "代码审查",
  "subagent_type": "ops-direct-invoke:ascendc-kernel-reviewer",
  "prompt": "
请审查以下算子代码：
- 算子名称：{operator_name}
- 代码路径：operators/{operator_name}/
- 设计文档：operators/{operator_name}/docs/DESIGN.md
- 环境信息：operators/{operator_name}/docs/environment.json
- 审查清单：workflows/development-guide.md
- 算子族方法论：见 development-guide.md §8 表格

【输出】
- 审查报告：operators/{operator_name}/docs/REVIEW.md

【推荐 Skill】
- /ascendc-docs-search — 验证 API 约束、查找官方示例对照
- /ops-profiling — NPU 可用时，独立采集性能数据验证
- /ops-precision-standard — 精度验证阶段确认 atol/rtol 标准

【验收标准】
- 独立编译验证
- 100 分制评分
- PASS/FAIL/PASS WITH NOTES 判定
- 具体修复要求（如 FAIL）

【Reviewer 输出规范（算子无关通用规则）】

V1 — 必须先写 REVIEW.md 再口头报告：
- 审查结束后先 Write `operators/{operator_name}/docs/REVIEW.md`（含 PASS/FAIL/PASS WITH NOTES 判定、100 分制评分、每条扣分项、仲裁记录占位），再做口头总结汇报
- 禁止只口头报告「通过」而不落文件

V2 — 完整用例矩阵不是 Reviewer 阶段才补：
- 完整用例矩阵应在 Step 3 Developer 开发阶段就已落到 PLAN.md §测试用例（Developer 已按完整矩阵跑通）
- 如 Reviewer 在此阶段发现 PLAN.md 用例矩阵不完整（漏某个 dtype/branch），必须在 REVIEW.md 中明确标记「用例矩阵前移缺失」作为扣分项，不允许 Reviewer 自己补用例替代

【REVIEW.md 必含字段】
- 独立编译结果（clean build 是否成功）
- 全场景回归结果（引用 Developer 提交的 `docs/perf/round_NNN/summary.txt`；Reviewer 独立复跑至少抽样 1-2 个关键场景）
- 100 分制评分 + 每条扣分项
- 量化字段对照：Reviewer 复跑的 max_diff / Task Duration / pass/total
- 判定：PASS / FAIL / PASS WITH NOTES
- 具体修复要求（如 FAIL）
- 仲裁记录（预留空章节 `## 仲裁记录`，供 CANNBot 裁决时写入）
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
  "subagent_type": "ops-direct-invoke:ascendc-kernel-developer",
  "prompt": "
请根据审查报告修复代码：
- 算子名称：{operator_name}
- 审查报告：operators/{operator_name}/docs/REVIEW.md
- 设计文档：operators/{operator_name}/docs/DESIGN.md
- 算子族方法论：见 development-guide.md §8 表格

【输出】
- 修复后的代码：operators/{operator_name}/
- 更新进度：operators/{operator_name}/docs/PLAN.md

【修复前强制门禁】**必须先加载 `/ascendc-precision-debug` skill**，按决策树诊断根因后再动手修复。禁止不诊断直接改代码。对应算子族 methodology 若有调试纪律章节，需额外遵循（典型纪律：逐维度隔离 — 回退 MVP 确认共享组件完好后，再排查维度特定代码）。

【推荐 Skill】
- /ascendc-precision-debug — 遇到以下症状时使用：输出全为0、输出随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标
- /ascendc-api-best-practices — review 指出 API 参数/约束错误时使用
- /ascendc-docs-search — 查找替代方案、确认 API 用法

【验收标准】
- 审查报告中的所有修复项已处理
- 编译成功
- 测试通过

【修复循环根因重评估（算子无关通用规则）】

> 教训形态：修复循环 Round 1→2→3 都在打补丁（改一个字段 / 加一个 Event Flag / 调一个 stride），每轮都 FAIL。根因往往不是单点 bug 而是结构性错误（主循环结构、UB 布局、跨核同步范式等），需要重写而非补丁。

Round 1 行动：按 REVIEW.md 指向的问题直接修复。

Round 2 行动前必须回答：
- 这个问题是不是 Round 1 修复的「同一个」问题？如果是，说明在治标 → 升级到根因分析，不要直接动手打下一个补丁
- 本报告首段必须写明：「本次是治本 / 治标」，如选治标需说明为什么仍选治标

Round 3 FAIL 后破例门禁（在 CANNBot 仲裁写入 REVIEW.md ## 仲裁记录 前）：
- (a) 是否该重写主结构而非继续打补丁？参考对应算子族 methodology 的主循环结构约定（结构性错误无法靠补丁修复）；如是 → 允许破例
- (b) 是否有根因性的约束（对应算子族 methodology 的关键点）未被识别？如是 → 允许破例

如 (a) 或 (b) 为是：
- 允许「破例重写」（不算新的修复循环轮次），但必须以「重写主循环 / 重写 UB 布局 / 重写 Service 类」为单独任务 commit
- 修复报告必须说明：识别到的根因（引用对应族 methodology 的关键点编号）、重写范围、重写后是否符合该族 methodology 的结构约定

如 (a)(b) 均为否：
- 正常 3 轮门禁生效，上报用户
  "
}
```
---

## Step 6：性能验收

### Subagent 调用参数

```
{
  "description": "性能验收",
  "subagent_type": "ops-direct-invoke:ascendc-kernel-developer",
  "prompt": "
请执行性能采集和验收：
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

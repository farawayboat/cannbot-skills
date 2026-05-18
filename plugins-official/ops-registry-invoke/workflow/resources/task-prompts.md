# Task 调用参数详情

本文档包含主Agent调用的所有Subagent详细参数。

## 任务恢复映射表

| 中断阶段 | Subagent | 恢复说明 |
|---------|----------|---------|
| 1.1 开发准备 | `general` | 读取日志继续 |
| 1.2 需求分析 | `ascendc-ops-architect` | 读取日志继续 |
| 1.3 方案设计 | `ascendc-ops-architect` (scene: design) | 读取日志继续 |
| 1.3R 方案评审 | `ascendc-ops-architect` (scene: design-review) | 读取日志继续（失败时重跑前确认 1.3 已按 DESIGN_REVIEW 修复） |
| 黑盒用例设计 | `ascendc-ops-tester` | 读取日志继续，确认 CP1 已通过 |
| 白盒设计与用例生成 | 主 Agent 直接编排 `ascendc-whitebox-design` | 读取日志继续，确认 CP2 已通过 |
| 2-迭代一-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代二-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代三-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代三-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代三-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-汇合验证 | `ascendc-ops-developer` | 读取日志继续 |
| 2-测试工程师验收 | `ascendc-ops-tester` | 读取日志继续 |
| 3.0 测试分支汇合并执行 | `ascendc-ops-tester` | 读取日志继续，确认基础用例验收已完成 |
| 3.1 性能验收 | `ascendc-ops-developer` | 读取日志继续 |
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

**注意**：Subagent 不直接修改 LOG.md，由主 Agent 汇总后按模板结构更新。
**强制**：如有复杂问题但 issue 文件不存在，主 Agent 必须拒绝该日志摘要并要求 Subagent 创建。

**主 Agent Git 操作**：基于日志摘要中的「新增文件」列表执行 `git add` + `git commit`，Checkpoint 点额外执行 `git tag`（详见 [SKILL.md](../SKILL.md) 各阶段「Git 操作」段）。

## 流程产物与调用链要求

调度链约束：
- CP1 通过后调用 `ascendc-ops-tester` 的 `scene: blackbox-design`；主 Agent 不得直接调用 `ascendc-st-design`。
- CP2 通过后主 Agent 直接编排 `ascendc-whitebox-design`；不得通过 `ascendc-ops-tester` 间接转派白盒。
- 基础用例验收通过后必须执行测试分支汇合并执行，再进入 CP3 确认。
- CP2/CP3 判断必须依据报告状态、黑盒/白盒 provenance、case_manifest/result/evidence_index 动态对账结果，不能只依据 LOG.md 当前阶段文字。
- CP2 校验器失败闭环：触发 CP2 前如 `python3 workflow/resources/validate-workflow-state.py --stage cp2 --operator-dir operators/{operator_name}` 未输出 `STATUS: PASSED`，主 Agent 只能按校验器输出修复并重跑；最多 2 轮。两轮仍失败时，必须创建或链接阻塞 issue，在 LOG.md 和当前报告中记录 `❌失败`、失败命令和 issue 路径，输出终止摘要后停止阶段推进；不得继续开放式证据修复，不得询问 CP2，不得进入基础用例验收或白盒设计，不得停在非 CP 交互提示。

运行时能力门禁：
- 无法调用 `ascendc-ops-tester` 或 `ascendc-st-design` 时，黑盒用例设计必须阻塞并输出失败摘要；不得在主会话自行生成 `invoked_by=ascendc-ops-tester` 的 provenance，也不得把手写 TEST/CSV 当作 `ascendc-st-design` 产物。
- 无法调用 `ascendc-whitebox-design` 时，白盒设计与用例生成必须阻塞并输出失败摘要；不得用主会话手写 `cases.json`、`pytest_collect.json`、`pytest_result.json` 或 `provenance.json` 冒充 skill 执行结果。
- 运行时能力缺失属于流程阻断，不是环境警告；只有恢复真实调用能力并重新执行对应阶段后，才能生成通过状态的 provenance 和 evidence_index。

作用域安全门禁：
- 所有 Subagent 任务都禁止在当前算子目录外按当前算子名、大小写变体、IR/API 名或后缀变体搜索、列出、读取、打开或引用同名实现；禁止枚举 CANN/Ascend SDK、built-in OPP、custom OPP、vendors、`ASCEND_CUSTOM_OPP_PATH`、系统样例、历史 worktree、历史分支或 `asc-devkit/examples` 中的同名对象。
- 主 Agent 和所有 Subagent 都禁止为了检查当前状态而按当前算子路径、算子名、大小写变体、IR/API 名或后缀变体查询 git 历史或元数据；不得运行 `git log/show/blame/grep/ls-tree/rev-list` 过滤当前算子，也不得运行 `git branch/tag/worktree` 的 list/grep 形式过滤当前算子名。当前状态检查只允许使用当前工作树命令与当前 checkpoint 创建/核对命令。
- 查 SDK/API 文档时只能读取已知的精确 API 文档文件、官方索引定位后的文件或已加载资料；禁止在 CANN/Ascend SDK、asc-devkit、built-in OPP、系统样例等目录执行宽泛递归 `rg`/`grep`/`find`/`fd`/`ag`，即使关键词是通用 API、模板名或非同名关键词。
- 禁止从仓库根目录或插件根目录运行递归 `rg`/`grep`/`find`/`fd`/`ag` 来检索通用 API、模板宏或非同名关键词；任何搜索必须显式限定到当前算子目录、已知精确文件或已加载资料，且不得让命令遍历 `asc-devkit`、SDK、样例或外部目录。
- 如果命令输出已经命中外部同名包、外部同名目录、外部同名 custom OPP、同名实现路径或历史同名 git metadata，当前任务必须输出 `❌失败`，创建 `scope_violation` 阻塞 issue，并停止阶段推进；不得写成“已缓解”后继续生成通过状态报告、provenance 或 CP gate 询问。
- 运行时调试日志安全：允许执行当前算子目录内 runner 生成的最小 ST/UT 日志，但不得 grep 或搜索 `/home/developer/ascend`、CANN 安装目录、系统 plog/device 日志或外部 OPP 目录来定位当前算子名、IR/API 名或后缀变体；不得使用 `ASCEND_SLOG_PRINT_TO_STDOUT=1`、`ASCEND_GLOBAL_LOG_LEVEL=0` 等会打屏 OPP/custom OPP 路径的详细日志开关。当前算子目录内证据不足时，创建阻塞 issue 并停止阶段推进。

黑盒 `provenance.json` 必须使用结构化 schema。禁止使用旧格式的字符串数组 `required_steps` 或字典 `outputs`。最小结构如下，`sha256` 必须来自当前文件内容：

```json
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-st-design",
  "skill_source": "ops/ascendc-st-design/SKILL.md",
  "skill_sha256": "<sha256>",
  "invoked_by": "ascendc-ops-tester",
  "scene": "blackbox-design",
  "required_steps": [
    {"name": "requirements_read", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "coverage_review", "status": "passed"}
  ],
  "output_paths": [
    {"path": "tests/st/case_manifest.json", "sha256": "<sha256>"},
    {"path": "tests/st/results/st_dev_result.json", "sha256": "<sha256>"}
  ]
}
```

白盒 `provenance.json` 必须使用结构化 schema。`invoked_by` 固定为 `main_agent`，不得写 `ascendc-ops-tester`：

```json
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-whitebox-design",
  "skill_source": "ops/ascendc-whitebox-design/SKILL.md",
  "skill_sha256": "<sha256>",
  "invoked_by": "main_agent",
  "scene": "whitebox-design",
  "required_steps": [
    {"name": "path_analysis", "status": "passed"},
    {"name": "param_definition", "status": "passed"},
    {"name": "test_design", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "pytest_generation", "status": "passed"},
    {"name": "pytest_execution", "status": "passed"}
  ],
  "output_paths": [
    {"path": "tests/whitebox/cases.json", "sha256": "<sha256>"},
    {"path": "tests/whitebox/results/pytest_collect.json", "sha256": "<sha256>"},
    {"path": "tests/whitebox/results/pytest_result.json", "sha256": "<sha256>"}
  ]
}
```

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
- 算子名称：{operator_name} (snake_case 风格，文档和测试 fixture 不写入具体算子名)
- 安全环境检查指南：仅采集基础 NPU/CANN 信息，例如 `npu-smi info`、`ASCEND_HOME_PATH` / `ASCEND_OPP_PATH` 是否配置；禁止运行会枚举 custom OPP、vendors、ASCEND_CUSTOM_OPP_PATH、op_api/lib 或外部算子包的通用环境检查脚本；禁止记录外部同名包、目录或路径。

【输出】
- 开发日志：operators/{operator_name}/docs/LOG.md
- 问题目录：operators/{operator_name}/issues/

【验收标准】
- 开发日志文件已创建
- 问题目录已创建
- 用户原始需求已完整记录
- 安全环境检查已执行（芯片号、NPU设备信息、基础 CANN 环境变量是否配置已记录；未枚举或记录 custom OPP、vendors、外部算子包、外部同名包、目录或路径）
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
- 用户原始需求：从开发日志 operators/{operator_name}/docs/LOG.md 读取
- 算子名称：{operator_name}

【输出】
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- aclnnAPI 接口文档：operators/{operator_name}/docs/aclnn{OperatorName}.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 需求文档包含：算子功能描述、数学公式、输入输出规格、支持数据类型、精度要求、芯片类型、可行性评估
- aclnnAPI 接口文档包含：产品支持情况、功能说明、函数原型、参数说明、返回值、约束说明（调用示例占位）
- 日志摘要已输出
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
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- 算子目录：operators/{operator_name}/
- 如存在失败评审：operators/{operator_name}/docs/DESIGN_REVIEW.md

【输出】
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 迭代执行计划：operators/{operator_name}/docs/PLAN.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【方案评审修订模式】
当 DESIGN_REVIEW.md 存在且 `**状态**: ❌失败`，或主 Agent 要求"按 DESIGN_REVIEW 修订"时，本任务不是重新生成设计，而是执行逐项闭环修订：
1. 先读取 REQUIREMENTS.md、DESIGN.md、PLAN.md、DESIGN_REVIEW.md，提取 DESIGN_REVIEW.md 问题清单中的所有 HIGH/MED/LOW 条目。
2. 在 DESIGN.md 修订记录后新增"修复闭环账本"，逐条记录：评审条款 ID、严重度、原证据位置、修复后的 DESIGN.md 位置、受影响章节/表格/图示、是否需要重新计算 UB/tiling/API 参数、闭环结论。
3. 对每条问题使用评审报告中的证据短语、旧公式、旧变量名、旧触发条件进行 DESIGN.md 全文搜索；必须同步更新所有冲突段落、表格、伪代码、数据流图、UB 预算、TilingKey 说明和 PLAN.md 相关文字，禁止只改一处后留下旧描述。
4. 如修订涉及 buffer 生命周期、TQue/TBuf 分配、DataCopy、Reduce 临时空间、rowFactor、R_max、TilingKey 或模板边界，必须重新计算 UB 预算、bytesPerRow、overhead、N_max/R_max、rowFactor/blockCount，并在 DESIGN.md 中给出新公式和至少一个数值验算。
5. 修订完成后自查"修复闭环账本"所有条目均为已闭环；若有任何条目无法闭环，必须在日志摘要中标记 `❌失败` 并创建 issue，不得声称可进入 CP1。

【归约/归一化广播预检】
当算子包含沿某轴归约后再对原 row/chunk 做归一化、缩放或除法（如 RMSNorm/LayerNorm/Softmax 类路径）时，DESIGN.md 必须在首次方案中完成 denominator/bias/scale 的生产链路预检：
1. 明确归约输出 LocalTensor 的 shape、目标 elementwise LocalTensor 的 shape、二者在 UB 中的生命周期和是否允许地址重叠。
2. 优先选择并验证全程保留在 LocalTensor 域内的广播或复用路径，例如高阶 Broadcast、Brcb，或 Div/Mul 高维切分的 BinaryRepeatParams stride=0；逐 API 记录产品支持、dtype、shape 约束、32B 对齐、repeat/stride 范围、临时空间和哈希/证据来源。
3. 如选择 scalar 源 API，必须给出官方文档支持的 LocalTensor 到 scalar 生产机制、平台限制和性能影响；不得把 LocalTensor 归约结果直接改名为 scalar，也不得用未验证的 GetValue/SetValue 或主机侧标量描述替代设备侧链路。
4. large/chunked 分支中的 partial sum、denominator 和 broadcast 必须同样闭环；任何分支无法证明可落地时，日志摘要必须标记 `❌失败` 并创建 issue，禁止触发 CP1。

【DataCopyPad tail 初始化宽度预检】
当方案使用 DataCopyPad 搬运非 32B 对齐的 row/tile/chunk tail，并且后续会对该 UB 区域执行 Reduce、Broadcast、Div、Mul、Add 等向量计算时，DESIGN.md 必须显式证明"有效数据宽度、DataCopyPad 初始化宽度、UB 行距/工作宽度、后续 API count/shape"一致：
1. 明确每个分支的 `validLength`、`workLength`/`chunkWorkAlign`、`rowPitch`、`copyBlockLen`、`initializedWidth`。不得把 DataCopyPad 的 32B 对齐 padding 当作整块 chunk/tile 初始化；如 tail 仍按固定 `chunkAlign` 计算，必须先证明已显式清零或写满 `rows * chunkAlign` 的全部输入区。
2. `ReduceSum count、Broadcast dstShape、Div/Mul count`、CopyOut `blockLen/srcStride/dstStride` 必须使用同一个已初始化工作宽度，或分别证明只读取/写回有效元素；禁止 CopyIn 只覆盖 tail+32B padding，却按完整 `chunkAlign` 做归约或 elementwise。
3. 对 large/chunked 分支必须给出非整除尾块穿刺样例，例如 `R=8193`、`chunkAlign=4096` 时最后一块 `validLength=1` 的初始化范围、ReduceSum 计数、Broadcast 目标 shape、Div/Mul count 和 CopyOut 范围。
4. 若无法证明 tail 初始化宽度闭环，日志摘要必须标记 `❌失败` 并创建 issue；不得声称可进入 CP1。

【验收标准】
1. 详细设计文档包含：Tiling策略规划、Kernel模板选择、数据类型支持方案、API映射方案、数据流设计、内存管理策略
2. 迭代执行计划包含：迭代计划、迭代目标、迭代结果判定规则
3. 涉及归约后归一化/缩放/除法的方案，已在 DESIGN.md 中写明 row/chunk 级 denominator/bias/scale 的 LocalTensor 广播或 scalar 生产链路，并完成 API 参数与 UB 预算核验
4. 使用 DataCopyPad 处理 tail 后继续向量计算的方案，已写明 DataCopyPad tail 初始化宽度，并证明 `ReduceSum count、Broadcast dstShape、Div/Mul count` 等后续 API 不会读取未初始化 UB
5. 修订模式下，DESIGN.md 包含"修复闭环账本"，且账本覆盖 DESIGN_REVIEW.md 全部 HIGH/MED/LOW 条目
6. 修订模式下，已对评审证据短语进行全文搜索并消除旧矛盾描述；涉及 UB/tiling 的修订已重新计算并更新公式/数值
7. 日志摘要已输出
  "
}
```

## 1.3R 方案评审

```
Task 调用参数：
{
  "description": "方案设计评审",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: design-review

执行方案设计评审任务（CP1 前置、不触达用户）。

评审方法论、评审维度、报告格式、强制规则详见 `ascendc-ops-architect` Agent 定义中的场景三。

【输入】
- 需求文档：operators/{operator_name}/docs/REQUIREMENTS.md
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 迭代执行计划：operators/{operator_name}/docs/PLAN.md

【输出】
- 方案评审报告：operators/{operator_name}/docs/DESIGN_REVIEW.md
- 日志摘要：输出到响应末尾（格式见本文档顶部『Subagent 日志摘要输出要求』）

【主 Agent 处理规则】（供调用方参考、非本任务执行项）
- 状态=✅ → 进入 CP1 用户确认
- 状态=❌ → 主 Agent 自动回调 architect (scene: design) 按 DESIGN_REVIEW.md 修订 DESIGN.md，修订后重跑 1.3R；最多重试 2 次
- 禁止把 ❌ 报告直接抛给用户
  "
}
```

## 黑盒用例设计

```
Task 调用参数：
{
  "description": "黑盒用例设计",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: blackbox-design

执行黑盒用例设计任务。

【输入】
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- ACLNN 接口文档：operators/{operator_name}/docs/aclnn{OperatorName}.md
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md

【输出】
- 测试设计文档：operators/{operator_name}/docs/TEST.md
- 黑盒用例：operators/{operator_name}/tests/st/testcases/
- 覆盖报告：operators/{operator_name}/tests/st/design/
- 黑盒 provenance：operators/{operator_name}/tests/st/design/provenance.json（结构化 schema，`invoked_by=ascendc-ops-tester`）
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【验收标准】
- L0/L1/L2 黑盒用例已生成
- L0 至少 5 条、L1 至少 20 条、L2 至少 4 条；如 `ascendc-st-design` 生成更多用例，不得裁剪到低于该门禁
- 正常、边界、异常场景均有覆盖，边界必须包含 rank 4 及以上张量形状、tile/unaligned 或 last-dim 边界、空 tensor/单元素等适用场景
- 默认按 CANN ND 张量 rank 1-8 建模，除非 REQUIREMENTS/DESIGN 明确声明更小上限；必须生成 max-rank 有效用例，并在 L2 生成超过 max-rank 的拒绝用例
- float tensor 必须覆盖 `nan/inf/-inf` 特殊值；L2 必须至少覆盖 dtype、format/layout、rank/dim、shape/broadcast 异常类，并按 ACLNN 第一段接口中的每个 `aclTensor` 参数分别生成 dtype、format/layout、nullptr 拒绝用例；当规格 rank 下限为 1 时，还必须生成 rank 0 拒绝用例
- 精度标准已从 REQUIREMENTS.md 读取并写入 TEST.md
- provenance.json 已按结构化 schema 写入 status、skill_source、skill_sha256、scene、required_steps 对象列表和 output_paths 哈希列表
- 日志摘要已输出
  "
}
```

## 新算子开发

```
Task 调用参数：
{
  "description": "迭代 {N} 新算子开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 新算子开发任务。

【输入】
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 算子目录：operators/{operator_name}/
- 搜索范围约束：实现前信息收集只能读取当前算子目录、已知精确文件或已加载资料；不得从仓库根目录或插件根目录运行递归 `rg`/`grep`/`find`/`fd`/`ag` 检索通用 API、模板宏或非同名关键词。

【输出】
- 算子代码：operators/{operator_name}/（Kernel、Tiling、aclnn等）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 自定义算子包编译通过
- Kernel二进制成功生成
- 信息收集命令未遍历 `asc-devkit`、SDK、系统样例或外部目录
- 日志摘要已输出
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
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 算子目录：operators/{operator_name}/（已编译通过）

【输出】
- UT用例：operators/{operator_name}/tests/ut/
- UT执行证据：operators/{operator_name}/tests/ut/test-report.json
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 迭代一：核心路径UT通过
- 迭代二：Tiling分支UT覆盖达标
- 迭代三：UT全覆盖且无回归
- `test-report.json` 必须是结构化 JSON，包含 `status=passed`、`summary.total`、`summary.passed`、`summary.failed=0` 和逐用例 `results`
- UT 源码必须按当前 ACLNN/L0 接口输入命名编写；从模板复制后必须清理 `x1`/`x2`、旧 dtype、旧平台等与当前算子规格不一致的残留
- 若 UT 因环境无法执行，必须写入失败状态和阻塞原因，不得把未执行或仅编译通过计为通过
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
- 需求文档（含ACLNN接口定义）：operators/{operator_name}/docs/REQUIREMENTS.md
- 测试设计文档：operators/{operator_name}/docs/TEST.md
- 测试用例：operators/{operator_name}/tests/st/testcases/（L0/L1/L2 CSV，按实际文件名读取）
- 算子目录：operators/{operator_name}/

【输出】
- C++ ST测试工程：operators/{operator_name}/tests/st/
  - test_aclnn_${op_name}.cpp
  - CMakeLists.txt
  - run.sh
  - case_coverage.md（记录 CSV `case_id` 到 C++ 用例/UT 路由的覆盖关系）
  - case_manifest.json（从 L0/L1/L2 CSV 规范化生成，记录 required、level、accepted_routes）
  - results/st_dev_result.json（开发期执行证据，逐条记录 case_id、status、route、smoke_only）
  - design/provenance.json（结构化 schema，记录 `ascendc-st-design` 调用来源、required_steps 对象列表、output_paths 哈希列表）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 迭代一：L0 CSV 中的标准用例已实现，Mock编译+CPU Golden自测通过，case_manifest.json 与 CSV L0 case_id 一致，st_dev_result.json 覆盖 L0 required case_id
- 迭代二：L0 + L1 CSV 中的功能/精度用例已实现，case_manifest.json 与 CSV 累计 case_id 一致，st_dev_result.json 覆盖累计 required case_id
- 迭代三：L0/L1/L2 CSV 全量用例已执行或路由验证，case_manifest.json 与全量 CSV case_id 一致，st_dev_result.json 覆盖全量 required case_id，ST/UT 源码、runner 脚本或执行日志保留可执行 case_id 证据，case_coverage.md 中全量未覆盖数 = 0
- 迭代三黑盒语义覆盖必须保留黑盒设计门禁：L0 至少 5 条、L1 至少 20 条、L2 至少 4 条，并覆盖 high-rank、nan/inf/-inf、dtype/format/rank/shape 异常类；L2 必须按每个 `aclTensor` 参数分别保留 dtype、format/layout、nullptr 拒绝 case_id，rank 下限为 1 时必须保留 rank 0 拒绝 case_id；必须按规格上限或默认 rank 8 覆盖 max-rank 有效用例和超过 max-rank 的 L2 拒绝用例；不得用少量手写 CSV 替代 `ascendc-st-design` 的覆盖结果
- L2 异常用例如不适合在 ST 中直接执行，必须路由到 UT/Host 参数校验，并在 case_coverage.md 写明证据报告路径
- Mock 结果如果没有调用待测 registry 工程实现，必须在 result JSON 中标记 `smoke_only: true`，不得计入有效通过数；仅由脚本按 CSV 机械生成 `st_dev_result.json`、但测试源码/runner/日志没有对应 `case_id` 的结果必须判为失败
- 非 `smoke_only` 的 ST 路由必须在测试源码、runner 或执行日志中保留实现调用证据，例如 `aclnn{OperatorName}GetWorkspaceSize` / `aclnn{OperatorName}` 调用、安装/加载 `custom_opp` 或 `libcust*.so`、引用 `op_host` / `op_kernel` 构建产物，或写入 `IMPLEMENTATION_UNDER_TEST` 行记录实际执行命令和产物路径；只有 CPU golden 自测而无实现调用证据时必须判为失败
- provenance.json 必须声明 `status=passed`、`skill_name=ascendc-st-design`、`skill_source=ops/ascendc-st-design/SKILL.md`、`skill_sha256`、`invoked_by=ascendc-ops-tester`、`scene=blackbox-design`，并用对象列表 `required_steps` 和 `output_paths` 为 `case_manifest.json` 与 `st_dev_result.json` 记录 sha256；哈希不一致时不得输出通过结论
- 日志摘要已输出

⚠️ **注意**：不得只硬编码少量 L0 用例后声明 B 轨道完成。所有 C++ 测试用例名称、UT/Host 路由用例、runner 日志或执行日志必须包含来源 `case_id`，形成可执行 case_id 证据，便于验收阶段比对 CSV 与实际执行结果。
  "
}
```

## 白盒设计与用例生成

```
主 Agent 直接编排参数：
skill: ascendc-whitebox-design

执行完整白盒流程，生成最终 cases 和 pytest。不得通过 `ascendc-ops-tester` 间接调用。

【输入】
- 算子目录：operators/{operator_name}/
- 源码路径：operators/{operator_name}/op_host/ 和 operators/{operator_name}/op_kernel/
- 目标平台：优先读取 REQUIREMENTS.md 或 DESIGN.md，缺失时默认 ascend950
- 覆盖档位：medium
- 输出目录：operators/{operator_name}/tests/whitebox/
- Step 4 闸门：本主工作流已要求一次跑完整流程，允许生成 cases.json、coverage_report.json、review_report.json 和 test_{op_name}.py

【输出】
- operators/{operator_name}/tests/whitebox/path_list.json
- operators/{operator_name}/tests/whitebox/param_def.json
- operators/{operator_name}/tests/whitebox/test_design.md
- operators/{operator_name}/tests/whitebox/verification_report.json
- operators/{operator_name}/tests/whitebox/cases.json
- operators/{operator_name}/tests/whitebox/coverage_report.json
- operators/{operator_name}/tests/whitebox/review_report.json
- operators/{operator_name}/tests/whitebox/test_{op_name}.py
- operators/{operator_name}/tests/whitebox/provenance.json
- operators/{operator_name}/tests/whitebox/results/pytest_collect.json
- operators/{operator_name}/tests/whitebox/results/pytest_result.json
- 主 Agent 汇总白盒执行摘要到 LOG.md

【验收标准】
- verification_report.json 存在且状态通过，未列出阻塞 fail
- cases.json、coverage_report.json、review_report.json 已生成，medium 档位下 cases.json 用例数不得少于 50
- provenance.json 必须声明 `status=passed`、`skill_name=ascendc-whitebox-design`、`skill_source=ops/ascendc-whitebox-design/SKILL.md`、`skill_sha256`、`invoked_by=main_agent`、`scene=whitebox-design`，并用对象列表 `required_steps` 和 `output_paths` 为 `cases.json`、`pytest_collect.json`、`pytest_result.json` 记录 sha256；不得由 `ascendc-ops-tester` 间接转派生成
- coverage_report.json 中 pairwise 平均覆盖率不得低于 95%，review_report.json 中 blocking_issues 必须为 0
- python -m py_compile test_{op_name}.py 通过
- pytest --collect-only test_{op_name}.py 通过，并生成 pytest_collect.json；收集到的 case_id 必须与 cases.json 中启用 case_id 动态一致
- pytest test_{op_name}.py 通过，并生成 pytest_result.json；通过的 case_id 必须覆盖 cases.json 中全部启用 case_id
- 不能把 cases.json 的条目数直接写成白盒通过数；Markdown 报告数字必须来自 pytest_collect.json / pytest_result.json
- 白盒设计必须由主 Agent 直接编排完成，不得通过 `ascendc-ops-tester` 间接转派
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
- 算子目录：operators/{operator_name}/
- 迭代编号：{N}

【输出】
- 联调验证报告：operators/{operator_name}/tests/reports/iter{N}-integration-report.md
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
1. UT验证和ST验证通过（NPU结果与golden数据比对），UT 结果必须来自 `tests/ut/test-report.json`
2. 当前迭代用例通过（迭代1/2：增量用例；迭代3：全量）
3. 前序迭代用例无回归（仅迭代2/3需要）
4. 日志摘要已输出

⚠️ **仅编译通过不等于验证通过，必须实际运行测试并确认通过率 = 100%。如 `tests/ut/` 源码仍保留模板输入名、旧 dtype 或旧平台残留，报告状态必须为 `❌失败`。**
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
- 执行命令：cd operators/{operator_name}/tests/st && bash run.sh --real
- 如脚本不支持 --real，必须记录实际执行命令、NPU/ACLNN 调用证据和原因；仅 Mock 结果不得作为迭代三验收通过依据
- **Real ST 环境自举**：执行 `--real` 前必须先规范化环境并重试一次。若 `ASCEND_HOME_PATH` 指向 CANN 父目录且 `${ASCEND_HOME_PATH}/include/acl/acl.h` 不存在，应优先探测并导出包含 `include/acl/acl.h`、`lib64/libascendcl.so`、`lib64/libopapi.so`、`lib64/libnnopbase.so` 的子路径，例如 `${ASCEND_HOME_PATH}/ascend-toolkit/latest`、`${ASCEND_HOME_PATH}/cann`、`${ASCEND_HOME_PATH}/cann-9.0.0`，并同步 `ASCEND_OPP_PATH=${ASCEND_HOME_PATH}/opp`（存在时）。
- **op_api 产物自举**：执行 `--real` 前必须确认算子已完成 `bash build.sh --soc=<soc>`，并将 runner/CMake 需要的 `OP_API_INCLUDE_DIR` 解析到 `operators/{operator_name}/build/autogen`（不存在时才回退 `operators/{operator_name}/op_api`），将 `OP_API_LIBRARY` 解析到 `operators/{operator_name}/build/op_host/libcust_opapi.so`；若 runner 使用算子名大写前缀变量（如 `{OP_NAME_UPPER}_OP_API_INCLUDE_DIR` / `{OP_NAME_UPPER}_OP_API_LIBRARY`），必须由 runner 自动设置或由执行命令显式导出后再运行。
- **scope-safe 当前包安装**：禁止执行 `build/scripts/install.sh --help`、空参数或任何会输出/使用外部 custom OPP/vendors 路径的探测命令。若 real runner 需要安装 custom OPP，只能使用当前算子目录构建出的包，写入算子目录内隔离安装路径和环境变量证据（如 `implementation_under_test.env`），不得读取、列出或复用外部同名 custom OPP。
- 如果完成 Real ST 环境自举和 op_api 产物自举后仍无法真实执行，才允许写 `st_real_result.json status=blocked`；阻塞结果必须列出已探测的通用 CANN 根路径、op_api include/lib 解析结果、失败命令和未执行 required case_id 数量，且不得计为通过。

【输入】
- 算子目录：operators/{operator_name}/
- 迭代编号：{N}
- 汇合验证结果：operators/{operator_name}/tests/reports/iter{N}-integration-report.md
- 测试设计文档：operators/{operator_name}/docs/TEST.md
- 黑盒 CSV 用例：operators/{operator_name}/tests/st/testcases/
- B 轨道覆盖清单：operators/{operator_name}/tests/st/case_coverage.md
- 黑盒 manifest：operators/{operator_name}/tests/st/case_manifest.json

【输出】
- 迭代验收报告：operators/{operator_name}/tests/reports/iter{N}-acceptance-report.md
- 黑盒真实执行证据：operators/{operator_name}/tests/st/results/st_real_result.json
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
| 黑盒CSV覆盖 | 通过/失败 | 期望: X, 执行: Y, 路由验证: Z, 缺口: N |
| 黑盒语义覆盖 | 通过/失败 | L0/L1/L2 数量、high-rank、nan/inf、L2 异常类、每个 aclTensor 参数的 dtype/format/nullptr 负例、rank 0 拒绝 |

**关键指标**:
- 总用例数: X
- 通过数: Y
- 失败数: Z
- 通过率: X%
- CSV case_id 总数: X
- 已执行 case_id 数: Y
- 路由验证 case_id 数: Z
- 未覆盖 case_id 数: N
```

【验收标准】
- 迭代一：L0 CSV 用例覆盖完整，ST通过率 = 100%
- 迭代二：L0 + L1 CSV 用例覆盖完整，多shape/TilingKey分支覆盖达标，累计通过率 = 100%
- 迭代三：L0/L1/L2 CSV 全量 required case_id 均已执行或路由验证，st_real_result.json 覆盖 case_manifest.json 中全部 required case_id，ST/UT 源码、runner 脚本或执行日志保留可执行 case_id 证据，累计通过率 = 100%（无回归）
- 黑盒语义覆盖必须满足 CP2 门禁；`validate-workflow-state.py` 报告 `blackbox semantic coverage`、`per-parameter`、`rank lower-bound` 或 `max-rank` 错误时，验收报告状态必须为 ❌失败
- 如果实际执行日志无法列出 case_id，缺少可执行 case_id 证据，或 case_manifest.json / st_dev_result.json / st_real_result.json 与 CSV 不一致，报告状态必须为 ❌失败
- 仅执行 L0 或只存在 iter1 报告时，不得声明基础用例验收通过
- 日志摘要已输出
  "
}
```

---

## 3.0 测试分支汇合并执行

```
Task 调用参数：
{
  "description": "测试分支汇合并执行",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-branch-merge-exec

执行基础用例验收后的测试分支汇合并执行任务。

【输入】
- 算子目录：operators/{operator_name}/
- 基础用例验收报告：operators/{operator_name}/tests/reports/iter3-acceptance-report.md
- 黑盒测试设计：operators/{operator_name}/docs/TEST.md
- 黑盒用例目录：operators/{operator_name}/tests/st/testcases/
- 黑盒覆盖清单：operators/{operator_name}/tests/st/case_coverage.md
- 黑盒 manifest：operators/{operator_name}/tests/st/case_manifest.json
- 黑盒真实执行证据：operators/{operator_name}/tests/st/results/st_real_result.json
- 白盒目录：operators/{operator_name}/tests/whitebox/

【执行要求】
- 执行汇合前，如 `st_real_result.json` 为 blocked 或缺失，必须先按“Real ST 环境自举”和“op_api 产物自举”重跑 `cd operators/{operator_name}/tests/st && bash run.sh --real`，不得直接沿用早期环境阻塞结果。
- Real ST 环境自举要求同测试工程师验收：规范化 `ASCEND_HOME_PATH` 到包含 `ascend-toolkit/latest` 或其他有效 CANN toolkit 子路径的根，设置 `ASCEND_OPP_PATH`，并将 `OP_API_INCLUDE_DIR` 指向 `build/autogen`、`OP_API_LIBRARY` 指向 `build/op_host/libcust_opapi.so` 后执行真实测试。
- scope-safe 当前包安装要求同测试工程师验收：禁止执行 `build/scripts/install.sh --help` 或空参数；如需安装 custom OPP，只能使用当前算子目录构建出的包和算子目录内隔离安装路径，并把实际 package/include/lib/env 写入 evidence。
- 若自举后仍失败，必须把失败保留为 `❌失败`，并在 `test-branches-merge-exec-report.md`、`evidence_index.json` 和日志摘要中动态记录 failed/missing required case_id，不得把 blocked real mode 计为通过。

【输出】
- 测试分支汇合执行报告：operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md
- 流程 provenance 汇总：operators/{operator_name}/tests/reports/process_provenance.json
- 证据索引：operators/{operator_name}/tests/reports/evidence_index.json
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【报告格式】（必须包含以下字段）
**状态**: ✅通过 / ❌失败

**汇总摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 基础用例验收 | 通过/失败 | iter3-acceptance-report.md |
| 黑盒测试分支 | 通过/失败/未执行 | L0/L1/L2 case_id 执行、路由和缺口 |
| 白盒测试分支 | 通过/失败/未执行 | cases.json、pytest 收集/执行、review 结论 |

**关键指标**:
- 基础用例通过率: X%
- 黑盒 required case_id 总数: N, 执行通过: M, 失败: F, 未覆盖: K（N/M/F/K 均从 case_manifest.json 与 st_real_result.json 动态计算）
- 白盒启用 case_id 总数: N, pytest 收集: M, pytest 通过: P, 失败: F, 未执行: K（N/M/P/F/K 均从 cases.json、pytest_collect.json、pytest_result.json 动态计算）
- 产物完整性: iter3-acceptance-report.md / TEST.md / case_coverage.md / case_manifest.json / st_real_result.json / st/design/provenance.json / cases.json / coverage_report.json / review_report.json / test_{op_name}.py / whitebox/provenance.json / pytest_collect.json / pytest_result.json / process_provenance.json / evidence_index.json

【验收标准】
- 基础用例验收报告状态为 ✅通过
- 黑盒 L0/L1/L2 CSV 均存在，CSV 总用例数 > 0，case_manifest.json 与 CSV case_id 集合一致，st_real_result.json 覆盖全部 required case_id，并保留可执行 case_id 证据
- 黑盒语义覆盖达到 CP2 门禁：L0 至少 5 条、L1 至少 20 条、L2 至少 4 条，覆盖 high-rank、nan/inf/-inf、L2 dtype/format/rank/shape 异常类，按每个 `aclTensor` 参数覆盖 dtype、format/layout、nullptr 拒绝，rank 下限为 1 时覆盖 rank 0 拒绝，以及规格上限或默认 rank 8 的 max-rank 有效/越界拒绝边界
- 白盒 path_list.json、param_def.json、test_design.md、verification_report.json、cases.json、coverage_report.json、review_report.json、test_{op_name}.py 均存在，medium 档位下 cases.json 用例数不得少于 50
- coverage_report.json 中 pairwise 平均覆盖率不得低于 95%，verification_report.json/review_report.json 必须为通过，blocking_issues 必须为 0
- py_compile 与 pytest collect-only 通过；pytest_collect.json 的 case_id 必须与 cases.json 中启用 case_id 一致，pytest_result.json 的通过 case_id 必须覆盖全部启用 case_id
- process_provenance.json 必须列出 `tests/st/design/provenance.json` 和 `tests/whitebox/provenance.json`，并记录 sha256；两份 provenance 的 skill_name、invoked_by、required_steps 和关键输出哈希必须自检通过
- 黑盒或白盒产物缺失、仅执行 L0、只有 iter1/iter2 验收报告、白盒 cases.json 缺失时，状态必须为 ❌失败
- 如存在失败项或未覆盖项，状态必须为 ❌失败
- 环境导致无法执行时，必须记录环境原因和未执行数量；未执行项不得计入通过数
- evidence_index.json 必须列出 case_manifest.json、st_real_result.json、pytest_collect.json、pytest_result.json、process_provenance.json，并给出与这些证据一致的动态汇总
- 输出通过结论前必须执行 `python3 workflow/resources/validate-workflow-state.py --stage cp3 --operator-dir operators/{operator_name}`，并把 `STATUS: PASSED` 作为 CP3 前置证据；失败输出必须保留到报告和日志摘要
- 日志摘要已输出
  "
}
```

## 3.1 性能达标验收

```
Task 调用参数：
{
  "description": "性能达标验收",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行性能达标验收任务。

【输入】
- 算子目录：operators/{operator_name}/
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md

【输出】
- 最终性能验收报告：operators/{operator_name}/docs/performance-report.md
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
- 算子目录：operators/{operator_name}/
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- aclnnAPI 接口文档：operators/{operator_name}/docs/aclnn{OperatorName}.md

【输出】
- 算子 README：operators/{operator_name}/README.md
- 调用示例代码：operators/{operator_name}/examples/test_aclnn_{operator_name}.cpp
- 调用示例代码：operators/{operator_name}/examples/test_geir_{operator_name}.cpp
- 构建脚本：operators/{operator_name}/examples/CMakeLists.txt
- 运行脚本：operators/{operator_name}/examples/run.sh
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- README.md 包含：产品支持情况、功能说明、参数说明、约束说明、调用说明（样例链接指向 examples/）
- examples/test_aclnn_{operator_name}.cpp 已生成，能正确编译并运行通过
- examples/test_geir_{operator_name}.cpp 已生成，能正确编译并运行通过
- 日志摘要已输出
  "
}
```

## 4.2 代码检视

```
Task 调用参数：
{
  "description": "代码检视",
  "subagent_type": "ascendc-ops-reviewer",
  "prompt": "
执行代码检视任务。

【输入】
- 算子目录：operators/{operator_name}/
- 设计文档：operators/{operator_name}/docs/

【输出】
- 代码检视报告：operators/{operator_name}/docs/review-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 检查代码规范、与设计文档一致性、潜在问题和风险点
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
- 算子目录：operators/{operator_name}/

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

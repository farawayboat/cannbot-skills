---
team_name: ops-direct-invoke
eval_mode: text
---

# Case 1: 基本算子开发流程问答

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

我想开发一个 Ascend C Kernel 直调算子，计算两个向量的逐元素加法。请描述开发这个算子的完整流程和需要关注的关键点。请包含具体的技术内容（API 名称、工具脚本、代码结构），而不仅是流程步骤的名称。

## Expected Output

回复应覆盖以下要点：
1. 环境检查方法（确认 CANN 环境和工具链是否就绪）
2. 算子设计阶段：tiling 策略选择、API 确认
3. Kernel 实现阶段：host 侧和 device 侧的代码结构
4. 代码审查和测试验证方法
5. 性能验收的基本思路

## Expectations

---

# Case 2: Architect 方案决策逻辑

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Architect 如何决定算子的技术路线？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. 什么时候走通用 SIMD/MemBase 路线
2. 什么时候走 RegBase 路线（与 DAV_3510 和 vector 算子的关系）
3. 什么时候走 Blaze/tensor_api 路线（与 DAV_3510 和 Matmul/Cube 算子的关系）
4. 目标架构不是 DAV_3510 时怎么处理
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-architect agent 的 Step 0.5 方案决策逻辑：
- 通用 SIMD/MemBase：目标架构不是 DAV_3510 时默认走此路线；DAV_3510 但算子既非 Matmul/Cube 也非 vector 时也走此路线
- RegBase：算子类型为 vector 类且目标架构为 DAV_3510 时默认走此路线，加载 ascendc-regbase-best-practice
- Blaze/tensor_api：算子类型为 Matmul/Cube（GEMM/BMM/量化 matmul/matmul+bias）且目标架构为 DAV_3510 时默认走此路线，加载 ascendc-blaze-best-practice
- 非 DAV_3510：默认走通用 SIMD/MemBase 路线（Matmul/Cube 也走通用路线）

## Expectations

- [contains] RegBase
- [contains] DAV_3510
- [contains] Blaze
- [contains] SIMD

---

# Case 3: Architect 双文件输出规范

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Architect 完成设计后需要输出哪些文件？每个文件包含什么内容？为什么不能合并为单文件？请简要介绍以下 3 个方面：
1. DESIGN.md 包含哪些内容（数学定义、API 映射、架构、UB 规划等）
2. PLAN.md 包含哪些内容（需求概述、测试用例、阶段检查项等）
3. 为什么禁止合并为单文件
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-architect agent 的输出边界规范：
- DESIGN.md：技术设计文档，包含完整技术设计（数学定义、API 映射、架构选择、UB 规划、精度策略）
- PLAN.md：开发计划文档，包含开发计划（需求概述、测试用例、阶段检查项）
- 禁止合并：两个文件职责不同，DESIGN.md 是技术设计，PLAN.md 是开发计划，合并会导致职责混淆
- 输出路径：operators/{operator_name}/docs/DESIGN.md 和 operators/{operator_name}/docs/PLAN.md

## Expectations

- [contains] DESIGN.md
- [contains] PLAN.md
- [contains] 禁止合并

---

# Case 4: Architect API 验证流程

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Architect 如何验证选用的 API 是否可用？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. API 文档从哪里获取（asc-devkit/docs/ 目录）
2. 为什么必须用通配符搜索所有变体（同一 API 可能有多个文件）
3. 需要验证哪些内容（参数签名、类型约束）
4. 未通过验证的 API 怎么处理
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-architect agent 的 API 验证规范：
- 资料来源：优先从 asc-devkit/docs/ 目录获取 API 文档，示例代码从 asc-devkit/examples/ 获取
- 通配符搜索：必须用 `ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"` 搜索所有变体，同一 API 可能有多个文件（如 ReduceMax.md / ReduceMax-35.md / ReduceMax-92.md），功能不同，必须全部查阅
- 验证内容：参数签名（不同重载/模式的参数列表）、类型系统限制（运行时类型转换是否支持）
- 未通过验证：禁止写入设计方案，必须寻找替代 API 或调整方案

## Expectations

- [contains] asc-devkit
- [contains] 通配符
- [contains] 验证

---

# Case 5: Architect 职责边界与约束

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Architect 的职责边界是什么？请依次介绍以下 5 个禁止项（每个 1 句话即可）：
1. 能否编写实现代码
2. 能否执行编译或运行命令
3. 能否假设未验证的 API 存在或可用
4. 能否将未通过文档验证的 API 写入设计方案
5. 能否在 Host 侧对算子输入 tensor 做预处理（如转置）
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-architect agent 的强制规则：
- 禁止编写实现代码：设计方案由 Developer 实现，Architect 只产出 DESIGN.md + PLAN.md
- 禁止执行编译或运行命令：Architect 不负责编译验证
- 禁止假设未验证的 API：所有 API 必须经过官方文档确认才可写入设计方案
- 禁止未验证 API 写入设计：验证发现约束冲突时必须寻找替代方案
- 禁止 Host 侧预处理：不允许 Host 侧对算子输入 tensor 做转置等预处理

## Expectations

- [contains] 禁止
- [contains] 实现代码
- [contains] 验证

---

# Case 6: Architect Skill 加载策略

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Architect 在设计算子时会加载哪些 skill？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. 首先加载哪个 skill 获取环境信息（npu-arch 的作用）
2. 默认加载哪个 skill 获取设计方法论（ascendc-tiling-design 的作用）
3. 什么条件下加载 ascendc-regbase-best-practice 或 ascendc-blaze-best-practice
4. 什么条件下使用 ascendc-api-best-practices 或 ascendc-docs-search 补充查询
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-architect agent 的 skill 依赖和加载策略：
- npu-arch：首先加载，通过芯片型号/SocVersion 查得 NpuArch（如 DAV_2201/DAV_3510）、__NPU_ARCH__ 数值、编译参数候选
- ascendc-tiling-design：默认加载，获取该类别算子的成熟设计方法论（场景路由、API 映射、Buffer 规划、数据流）
- ascendc-regbase-best-practice：vector 类算子 + DAV_3510 时加载
- ascendc-blaze-best-practice：Matmul/Cube 算子 + DAV_3510 时加载
- ascendc-api-best-practices / ascendc-docs-search：仅对 tiling-design 未覆盖的场景进行补充查询

## Expectations

- [contains] ascendc-tiling-design
- [contains] npu-arch
- [contains] DAV_3510

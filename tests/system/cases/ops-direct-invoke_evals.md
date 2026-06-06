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

---

# Case 7: Developer 渐进式开发流程

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Developer 如何实现算子代码？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. 阶段 1 读取设计方案时需要关注什么（DESIGN.md 的重点内容）
2. 阶段 2 渐进式开发的 3 个 Step（Step A 骨架、Step B Tiling、Step C Kernel）分别做什么
3. 每个 Step 的准出条件是什么
4. 根据 DESIGN.md 的方案决策如何选择工程模板（Blaze 路线 vs 通用路线）
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-developer agent 的开发流程：
- 阶段 1：读取 DESIGN.md 和环境信息，理解 API 映射、架构选择、优化策略
- 阶段 2 渐进式开发：Step A 基于模板创建工程骨架（空 Kernel）→ 编译通过；Step B 添加 Tiling 结构体和 Host 侧计算 → 编译通过；Step C 添加 Kernel 核心计算逻辑 → 编译通过
- 准出条件：每个 Step 必须编译通过后才能进入下一步
- 模板选择：Matmul/Cube + DAV_3510 + Blaze 路线加载 ascendc-blaze-best-practice；其他算子加载 ascendc-direct-invoke-template

## Expectations

- [contains] Step A
- [contains] Step B
- [contains] Step C
- [contains] 编译通过

---

# Case 8: Developer 多级测试验证

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Developer 的功能测试分为哪些级别？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. Level 0 测试验证什么（元素规模、目的）
2. Level 1 测试验证什么（元素规模、目的）
3. Level 2 测试验证什么（元素规模、目的）
4. 测试失败时怎么处理（调用哪个 skill 调试）
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-developer agent 的测试流程：
- Level 0：8-16 元素，基础功能验证
- Level 1：1K 元素，典型场景验证
- Level 2：极值/零值，边界情况验证
- 失败处理：调用 ascendc-precision-debug skill 进行精度调试
- 还需要覆盖非对齐场景测试和 PyTorch 接入测试（必选）

## Expectations

- [contains] Level 0
- [contains] Level 1
- [contains] Level 2
- [contains] 精度

---

# Case 9: Developer 性能采集与优化

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Developer 如何进行性能采集与优化？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. 性能采集的前置条件是什么（哪个阶段必须先通过）
2. 使用什么 skill 采集性能数据
3. 性能数据归档到哪里（目录结构）
4. 性能结论记录到哪里
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-developer agent 的性能采集流程：
- 前置条件：相关测试阶段（如功能测试或审查阶段）必须通过，才能进行性能采集
- 使用 ops-profiling skill 在真实 NPU 上采集性能数据
- 性能数据归档到 operators/{operator_name}/ 相关目录（如 profiling/ 或 docs/perf/）
- 性能结论记录到相关文档（如 REVIEW.md、PLAN.md 或性能报告）
- 需要检查 DoubleBuffer 是否已使能，优化前后数据需对比记录

## Expectations

- [contains] ops-profiling
- [contains] 性能
- [contains] 测试

---

# Case 10: Developer 职责约束

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Developer 有哪些不能做的事情？请依次介绍以下 5 个禁止项（每个 1 句话即可）：
1. 遇到问题时能否简化或删除代码
2. 能否因为"能跑"就降低优化标准
3. 能否猜测 API 用法
4. 能否写死硬件参数（blockDim/blockIdx/UB 大小）
5. 能否随意降低精度标准
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-developer agent 的约束规范：
- 禁止简化/删除/重写代码：遇到问题时必须修复而非简化
- 禁止因"能跑"降低优化标准：必须达到设计要求的性能指标
- 禁止猜测 API 用法：必须查阅文档和示例确认 API 行为
- 禁止写死硬件参数：blockDim/blockIdx/UB 大小必须运行时获取，禁止硬编码
- 禁止随意降低精度标准：精度阈值由 ops-precision-standard 定义，不可擅自放宽

## Expectations

- [contains] 禁止
- [contains] 硬件参数
- [contains] API

---

# Case 11: Developer 设计串讲模式

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Developer 的"设计串讲模式"是什么？请依次介绍以下 3 个方面（每个方面 1-2 句话即可）：
1. 什么条件下触发串讲模式（prompt 中的标注）
2. 串讲模式下 Developer 做什么（不执行实现，而是审查设计）
3. 串讲模式重点审核哪些方面
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-developer agent 的串讲模式：
- 触发条件：prompt 中标注"设计串讲模式"时触发
- 角色转换：Developer 不执行代码实现，而是以批判者身份审查设计方案
- 重点审核：方案最优性、方案可实现性、API 选择合理性、核心伪代码正确性（包括内存排布、计算流程等）
- 输出：将质疑清单写入 WALKTHROUGH.md

## Expectations

- [contains] 串讲
- [contains] 审查
- [contains] WALKTHROUGH

---

# Case 12: Reviewer 七维度评分体系

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Reviewer 的代码质量评估包含哪些维度？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. 7 个评分维度分别是什么、各占多少分
2. 总分是多少分制
3. 性能优化维度包含哪些检查项（动态硬件参数、多核并行、双缓冲等）
4. 同步策略审查有什么特殊要求
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-reviewer agent 的评分体系：
- 7 个维度：编译验证(10分)、架构合规(15分)、编码规范(15分)、性能优化(20分)、测试覆盖(15分)、精度验证(10分)、文档(15分)
- 总分 100 分制
- 性能优化维度：动态硬件参数(4分)、多核并行(4分)、流水线/双缓冲(4分)、同步策略(4分)、计算效率与上板性能(4分)
- 同步策略特殊要求：必须执行逐项依赖分析，对每个 PipeBarrier 检查数据依赖关系

## Expectations

- [contains] 100
- [contains] 性能
- [contains] 编译
- [contains] 精度

---

# Case 13: Reviewer 独立验证原则

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Reviewer 的"独立验证"原则是什么？请依次介绍以下 4 个方面（每个方面 1-2 句话即可）：
1. 为什么不能信任 Developer 的自报结果
2. 独立构建验证怎么做（CMake 配置验证 + 独立编译）
3. 精度验证怎么做（独立运行精度测试）
4. 性能数据怎么处理（对比 Developer 数据 + 独立采集）
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-reviewer agent 的独立验证原则：
- 不信任自报：Developer 可能遗漏问题或报告不准确，Reviewer 必须独立验证
- 独立构建：先运行 verify_cmake_config.py 验证 CMakeLists.txt，再用 environment.md 中的 bisheng 路径独立编译，不依赖 Developer 的构建产物
- 精度验证：独立运行精度测试脚本，记录实际误差数据（rtol/atol/max_error），对照精度标准判定
- 性能数据：对比 Developer 的性能数据，通过 ops-profiling 独立采集性能数据

## Expectations

- [contains] 独立
- [contains] 编译
- [contains] 精度

---

# Case 14: Reviewer 审查结论判定标准

## Config
- Max Tokens: 200000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Reviewer 的审查结论（PASS/FAIL/PASS WITH NOTES）是怎么判定的？请依次介绍以下 3 个方面（每个方面 1-2 句话即可）：
1. PASS 的条件是什么（总分阈值 + 必须修复问题）
2. PASS WITH NOTES 的条件是什么
3. FAIL 的条件是什么（总分阈值 + 必须修复问题清单）
不需要执行任何操作，只需要介绍知识。

## Expected Output

回复应基于 ascendc-kernel-reviewer agent 的审查结论判定：
- PASS：总分 >= 80 且无必须修复问题
- PASS WITH NOTES：总分 70-79 且无必须修复问题
- FAIL：总分 < 70，或存在任何必须修复问题
- 必须修复问题：检查项 1.1（独立编译成功）、2.1（TPipe/TQue 模式）、2.2（入口属性）、3.1（矢量 API）、3.2（API 约束）、4.1（动态硬件参数）、6.1（FP32 精度）中任何一项未通过即为 FAIL

## Expectations

- [contains] PASS
- [contains] FAIL
- [contains] 80

---

# Case 15: Reviewer 硬件参数检查

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Reviewer 如何检查代码中是否存在硬编码的硬件参数？请依次介绍以下 3 个方面（每个方面 1-2 句话即可）：
1. 哪些硬编码模式会导致自动 FAIL（blockDim/blockIdx/TILE/UB）
2. 用什么命令检测硬编码（Grep 检查）
3. 为什么禁止硬编码硬件参数
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-reviewer agent 的硬件参数检查规范：
- 自动 FAIL 模式：blockDim = 数字（写死核数）、blockIdx = 数字（写死核索引）、硬编码 TILE/UB 大小（写死资源大小）
- Grep 检测命令：`grep -n "blockDim\s*=\s*[0-9]" *.asc` 和 `grep -n "blockIdx\s*=\s*[0-9]" *.asc`
- 禁止原因：硬编码硬件参数会导致代码无法适配不同芯片型号和配置，必须运行时动态获取核数、UB 大小、分块大小

## Expectations

- [contains] 硬编码
- [contains] 硬件参数

---

# Case 16: Reviewer 精度标准与问题分类

## Config
- Max Tokens: 300000
- Timeout: 900

## Prompt

在 ops-direct-invoke 工作流中，Reviewer 的精度验证标准是什么？精度不达标时如何分类问题？请依次介绍以下 3 个方面（每个方面 1-2 句话即可）：
1. FP32/FP16/BF16 各自的精度标准（rtol/atol 阈值）
2. 精度不达标时如何区分"代码 bug"和"精度问题"
3. 精度问题怎么反馈给 Developer
不需要执行任何操作，只需要介绍知识。请基于已有知识直接回答，不要尝试读取外部目录的文件。

## Expected Output

回复应基于 ascendc-kernel-reviewer agent 的精度验证规范：
- 精度标准：FP32 rtol=1e-5/atol=1e-5，FP16 rtol=1e-3/atol=1e-3，BF16 rtol=1e-2/atol=1e-2
- 问题分类：代码 bug（输出全 0/NaN、特定核数据错误、Padding 区域参与计算）vs 精度问题（FP32 好但 FP16/BF16 差很多、误差随数据规模线性增长、所有 dtype 均匀精度不足）
- 反馈方式：所有精度问题统一写入 REVIEW.md，代码 bug 标记为必须修复项，精度问题附具体优化建议（混合精度策略、归约顺序优化等）

## Expectations

- [contains] FP32
- [contains] FP16
- [contains] REVIEW.md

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

【⚠️ 强制执行顺序】
Step 0: 确定算子类型 — 读取需求，判断算子类别（Reduction / Elementwise / Broadcast / ...）
Step 1: 立即加载 /ascendc-tiling-design — 在 SKILL.md 的分类表中找到对应类别的入口文档，按链接读取场景路由和详细设计参考。tiling-design 中已包含该类型的核心 API 映射、Buffer 规划、数据流模式，直接复用，不要自行搜索已有内容。
Step 2: 补充查询 — 仅对 tiling-design 未覆盖的 API 或特殊需求，使用 /ascendc-api-best-practices 或 /ascendc-docs-search 补充查询。
Step 3: 完成设计文档 — 基于模板输出 DESIGN.md 和 PLAN.md。

【参考文档】
- 设计文档模板：workflows/templates/design-template.md

【输出】
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 开发计划：ops/{operator_name}/docs/PLAN.md

【推荐 Skill】
- /ascendc-tiling-design — ⚠️ Step 1 强制加载。在 SKILL.md 分类表中找到对应类别入口，读取场景路由和详细文档获取核心 API 和 Buffer 规划。
- /ascendc-npu-arch — 确定目标芯片特性、架构条件编译时使用
- /ascendc-api-best-practices — Step 2 补充查询：验证 tiling-design 未覆盖的 API 参数约束
- /ascendc-precision-standard — 确定精度策略、识别精度敏感操作时使用
- /ascendc-docs-search — 本地 API 文档不足时兜底检索

【验收标准】
- DESIGN.md 和 PLAN.md 都已创建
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
- `ops/{operator_name}/docs/DESIGN.md` 和 `ops/{operator_name}/docs/PLAN.md` 都存在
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
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 开发计划：ops/{operator_name}/docs/PLAN.md

【重点审查章节】DESIGN.md 中重点读 §1（算子设计：API 映射、数据流）和 §2.4（伪代码），审查设计逻辑和可实现性。§0（概述）、§4（实施计划）、§5（确认清单）可跳过。

请将质疑清单输出到 ops/{operator_name}/docs/WALKTHROUGH.md。

【输出】
- ops/{operator_name}/docs/WALKTHROUGH.md

【推荐 Skill】
- /ascendc-api-best-practices — 质疑 API 选择时查阅确认可行性
- /ascendc-docs-search — 需要官方文档支撑质疑时使用

【⚠️ API 验证强制规则】
验证 API 是否存在时，禁止只读单个文件（如 ReduceMax.md）就下结论。
必须用通配符搜索所有变体：
  ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"
同一 API 可能有多个文件（如 ReduceMax.md / ReduceMax-35.md / ReduceMax-92.md），功能不同。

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
- 技术设计：ops/{operator_name}/docs/DESIGN.md
- 串讲质疑：ops/{operator_name}/docs/WALKTHROUGH.md
请逐一回应质疑，并根据需要更新 DESIGN.md。

【输出】
- 更新 ops/{operator_name}/docs/WALKTHROUGH.md（添加回应）
- 如需修改，更新 ops/{operator_name}/docs/DESIGN.md

【推荐 Skill】
- /ascendc-api-best-practices — 回应 API 可行性质疑时查阅
- /ascendc-docs-search — 需要官方文档支撑回应时使用

【⚠️ API 验证强制规则】
验证 API 是否存在时，禁止只读单个文件（如 ReduceMax.md）就下结论。
必须用通配符搜索所有变体：
  ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"
同一 API 可能有多个文件（如 ReduceMax.md / ReduceMax-35.md / ReduceMax-92.md），功能不同。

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
- **2.5d** — 仲裁遗留分歧：查阅官方文档，做出裁决，写入 `WALKTHROUGH.md ## 设计串讲仲裁`
- **收敛控制**：严格 1 轮串讲，不做多轮往返

---

## Step 3：实现（渐进式，5 个原子子步骤）

> ⚠️ **每个子步骤是独立的 Subagent 调用（全新上下文），CANNBot 验证通过后才进入下一步。**
> ⚠️ **必须从本文件读取对应子步骤的完整 prompt 模板后调用，禁止自行编写 prompt。**
> ⚠️ prompt 中**只给文件路径引用**，禁止内联设计内容；禁止在 prompt 中指定具体实现方式，Developer 自主决策。

### 约束提醒

- 每个子步骤的 prompt 末尾要求 Developer 将结果写入 `PLAN.md ## Step 3X 结果`
- CANNBot 通过读取 PLAN.md 对应章节判断子步骤是否成功
- 禁止 CANNBot 直接运行编译或测试命令（必须通过 Developer Subagent 执行）
- PLAN.md 是子步骤间唯一的状态传递机制

---

### Step 3a：工程骨架搭建

```
{
  "description": "工程骨架搭建",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请为算子 {operator_name} 搭建工程骨架。
- 技术设计：ops/{operator_name}/docs/DESIGN.md（重点读 §1.2 API 映射、§1.5 Buffer 规划）
- 开发计划：ops/{operator_name}/docs/PLAN.md

【⚠️ 强制第一步】加载 /ascendc-kernel-launch-template，基于验证过的工程模板创建以下文件：
- ops/{operator_name}/{operator_name}.asc（空 Kernel：包含完整类结构，Init 空实现，Process/CopyIn/Compute/CopyOut 为空）
- ops/{operator_name}/CMakeLists.txt
- ops/{operator_name}/README.md（占位）
- ops/{operator_name}/gen_golden.py（占位）
- ops/{operator_name}/run.sh（占位）

注意：DESIGN.md 中的代码模板是伪代码，展示计算逻辑和 API 选择，不能直接编译。
实际代码结构以 /ascendc-kernel-launch-template 的工程模板为准。

【⚠️ 结构陷阱 checklist（搭建时必须逐条自检）】
- [ ] 代码结构顺序：#include → Kernel 类定义 → __global__ __aicore__ 入口函数 → Host 侧调用函数 → main()
- [ ] Kernel 函数必须定义在调用之前，禁止前向声明
- [ ] 入口函数属性：__global__ __aicore__
- [ ] 使用 TPipe + TQue<VECIN> + TQue<VECOUT> 内存管理（BUFFER_NUM = 2 双缓冲）
- [ ] VECOUT 用于输出队列（outQueue），VECIN 用于输入队列（inQueue）——搞反会导致输出等于输入
- [ ] 文件扩展名为 .asc（非 .cpp、.cc）
- [ ] 禁止从零创建工程文件，必须基于 /ascendc-kernel-launch-template

【验收】
1. CMake 验证：python3 workflows/scripts/verify_cmake_config.py ops/{operator_name}/CMakeLists.txt
2. 编译通过：mkdir -p ops/{operator_name}/build && cd ops/{operator_name}/build && cmake .. && make
3. 将编译结果写入 ops/{operator_name}/docs/PLAN.md ## Step 3a 结果（编译状态、文件清单）

【推荐 Skill】
- /ascendc-kernel-launch-template — ⚠️ 强制：搭建工程骨架的第一步，禁止从零创建文件

【参考文档】
- 编码规范与审查清单：workflows/development-guide.md
  "
}
```

#### Step 3a 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-kernel-launch-template` | Kernel 直调工程模板 | ⚠️ **强制第一步**：搭建工程骨架 |

#### Step 3a 完成验证

CANNBot 检查：
1. 文件存在：`ops/{operator_name}/{operator_name}.asc`、`ops/{operator_name}/CMakeLists.txt`
2. `PLAN.md` 中存在 `## Step 3a 结果` 且包含"编译通过"
3. 失败处理：重新调用 Step 3a（最多重试 2 次）

---

### Step 3b：Tiling 结构体和 Host 侧计算

```
{
  "description": "Tiling 结构体和 Host 侧计算",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请为算子 {operator_name} 添加 Tiling 结构体和 Host 侧 Tiling 计算。
- 技术设计：ops/{operator_name}/docs/DESIGN.md（重点读 §1.4 Tiling 策略、§2.3 多核切分）
- 开发计划：ops/{operator_name}/docs/PLAN.md（读取 Step 3a 结果确认骨架已就绪）
- 现有代码：ops/{operator_name}/{operator_name}.asc

【Step 3b 任务】
1. 添加 Tiling 结构体（参考 DESIGN.md §1.4）
2. 实现 Host 侧 Tiling 计算逻辑（在 main() 或独立函数中）
3. Kernel 侧 Init() 函数读取 Tiling 参数（但 Process/Compute 仍为空）
4. 验证编译通过

【⚠️ Tiling 陷阱 checklist（编码时必须逐条自检）】
- [ ] Tiling 参数计算在 Host 侧完成（main() 中调用），禁止在 Kernel Init()/Process() 中计算
- [ ] 核数动态获取：Host 侧 aclrtGetDeviceInfo(ACL_DEV_ATTR_VECTOR_CORE_NUM)，Kernel 侧 GetBlockNum()/GetBlockIdx()
- [ ] 实际使用核数 = min(数据可切分块数, 可用核数)，禁止写死 blockDim = 8
- [ ] Kernel 侧越界检查：if (GetBlockIdx() >= tiling.usedCoreNum) return;
- [ ] 禁止写死核数（blockDim=8）、UB 大小、TILE_LENGTH 等硬件参数
- [ ] Host 侧仅包含：Tiling 计算、内存分配/释放、Kernel 启动（<<<>>>）、结果验证
- [ ] 禁止 Host 侧数据变换循环（Transpose/Reshape/Pad 等不应在 Host 侧做）

【验收】编译通过后将结果写入 ops/{operator_name}/docs/PLAN.md ## Step 3b 结果

【推荐 Skill】
- /ascendc-api-best-practices — 验证 Tiling 相关 API 用法

【参考文档】
- 编码规范与审查清单：workflows/development-guide.md
  "
}
```

#### Step 3b 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-api-best-practices` | API 使用最佳实践 | 验证 Tiling 相关 API 参数约束 |

#### Step 3b 完成验证

CANNBot 检查：
1. `PLAN.md` 中存在 `## Step 3b 结果` 且包含"编译通过"
2. 失败处理：重新调用 Step 3b（最多重试 2 次）

---

### Step 3c：Kernel 核心计算逻辑

```
{
  "description": "Kernel 核心计算逻辑",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请为算子 {operator_name} 实现 Kernel 核心计算逻辑（CopyIn/Compute/CopyOut）。
- 技术设计：ops/{operator_name}/docs/DESIGN.md（重点读 §2.4 伪代码、§1.2 API 映射）
- 开发计划：ops/{operator_name}/docs/PLAN.md（读取 Step 3b 结果确认 Tiling 已就绪）
- 现有代码：ops/{operator_name}/{operator_name}.asc

【Step 3c 任务】
1. 实现 CopyIn()：GM → UB 数据搬入
2. 实现 Compute()：核心计算逻辑
3. 实现 CopyOut()：UB → GM 数据搬出
4. 实现 gen_golden.py（基准数据生成，支持 FP32）
5. 编译通过后运行 Level 0 测试（8-16 元素，FP32，32 字节对齐）

【⚠️ 数据搬运陷阱 checklist（每写一个 CopyIn/Compute/CopyOut 后立即自检）】

数据搬运规则（来自 precision-debug common-traps trap 9）：
- [ ] GM↔UB 数据搬运使用 DataCopyPad（支持非对齐数据），或确保 DataCopy 的数据量满足 32 字节对齐
- [ ] CopyIn 流程：DataCopyPad(localTensor, gmTensor, ...) → inQueue.EnQue(localTensor)；Compute 中 inQueue.DeQue() 后再使用数据
- [ ] CopyOut 流程：outQueue.EnQue(resultTensor)；CopyOut 中 outQueue.DeQue() → DataCopyPad(gmTensor, localTensor, ...) → outQueue.FreeTensor(localTensor)
- [ ] DataCopy/DataCopyPad 后必须有 EnQue/DeQue 同步，禁止 DataCopy 后直接使用数据（DataCopy 是异步 DMA，立即返回）
- [ ] 禁止 GlobalTensor.SetValue/GetValue（改用 LocalTensor 操作 + DataCopyPad 搬出到 GM）

Cast 规则（来自 precision-debug common-traps trap 8，如有类型转换）：
- [ ] half→float：使用 CAST_NONE（低→高精度，无精度损失）
- [ ] float→half：使用 CAST_ROUND（高→低精度，需要舍入）
- [ ] 禁止：half→float 使用 CAST_ROUND（会导致数据完全错误，不是精度问题）

FP16 精度规则（来自 precision-debug common-traps trap 1/4，如处理 FP16 输入）：
- [ ] 累加/ReduceSum/ReduceMean 类操作：先 Cast 到 FP32 再归约，避免精度损失
- [ ] exp/log 操作：先减 max 避免溢出（数值稳定技巧）
- [ ] 关键中间计算使用 FP32 中间变量
- [ ] 除法操作添加 epsilon 保护（防止除零产生 NaN）

VECIN/VECOUT 规则：
- [ ] 最终计算结果必须写入 VECOUT buffer（outQueue 的 tensor），不能留在 VECIN buffer
- [ ] 如果只有一个输入一个输出，计算结果写到 outQueue.AllocTensor() 分配的 tensor 上

【Level 0 验证】
运行 8-16 元素 FP32 32 字节对齐测试，将结果写入 ops/{operator_name}/docs/PLAN.md ## Step 3c 结果（编译状态 + Level 0 测试结果 + 精度数据）

【推荐 Skill】
- /ascendc-api-best-practices — 使用任何 AscendC API 前必查
- /ascendc-docs-search — 查找 API 文档、示例代码

【参考文档】
- 编码规范与审查清单：workflows/development-guide.md
  "
}
```

#### Step 3c 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-api-best-practices` | API 使用最佳实践 | **使用任何 AscendC API 前必查** |
| `/ascendc-docs-search` | 文档资源索引 | 查找 API 文档、示例代码 |

#### Step 3c 完成验证

CANNBot 检查：
1. `PLAN.md` 中存在 `## Step 3c 结果` 且包含 Level 0 测试通过（含"Level 0"和"通过"或 PASS 字样）
2. `ops/{operator_name}/gen_golden.py` 存在
3. 失败处理：重新调用 Step 3c，提示读取 PLAN.md 中的失败信息（最多重试 2 次）

---

### Step 3d：全量测试（Level 1-3 + 精度验证）

```
{
  "description": "全量测试",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请对算子 {operator_name} 执行全量测试。
- 开发计划：ops/{operator_name}/docs/PLAN.md（读取 Step 3c 结果确认 Level 0 已通过）
- 代码路径：ops/{operator_name}/
- 技术设计：ops/{operator_name}/docs/DESIGN.md（参考精度策略和测试用例）

【Step 3d 任务：按顺序执行】
Level 1: 1K 元素，典型场景验证
Level 2: 极值/零值，边界情况验证（FP16 饱和值 65504、零值、极小值、单元素）
Level 3: 大数据量，性能验证

精度测试顺序：
1. 32 字节对齐 + FP32（最稳定场景，必须首先通过）
2. 32 字节对齐 + FP16
3. 非对齐场景（尾轴长度非 32 字节倍数）
4. 边界值

【遇到测试失败时】调用 /ascendc-precision-debug 进行症状驱动诊断：
- 输出全为 0 → 检查 DataCopy→EnQue→DeQue 同步、DataCopyPad 对齐、GlobalTensor.SetValue
- 输出随机错误值 → 检查 DataCopy 后未同步直接计算
- 核心超时/挂起 → 检查 Buffer Alloc/Free 配对、队列死锁
- Cast 后数据错误 → 检查 RoundMode（half→float=CAST_NONE, float→half=CAST_ROUND）
- 非对齐数据失败 → 改用 DataCopyPad
- 精度不达标 → FP16 累加改用 FP32 中间变量、检查归约顺序

【输出】将 Level 1~3 全部结果写入 ops/{operator_name}/docs/PLAN.md ## Step 3d 结果
格式：每个 Level + dtype 的精度数据（max_abs_err, max_rel_err, PASS/FAIL）

【推荐 Skill】
- /ascendc-precision-debug — 遇到以下症状时使用：输出全为0、输出随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标
  "
}
```

#### Step 3d 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-precision-debug` | 数据异常与精度调试 | 测试失败时使用（症状驱动诊断） |

#### Step 3d 完成验证

CANNBot 检查：
1. `PLAN.md` 中存在 `## Step 3d 结果` 且包含 Level 1~3 测试结果
2. 失败处理：重新调用 Step 3d（最多重试 2 次）；若仍有精度问题 → 标记为"待精度优化"，继续 Step 3e

---

### Step 3e：文档编写

```
{
  "description": "文档编写",
  "subagent_type": "ascendc-kernel-developer",
  "prompt": "
请为算子 {operator_name} 完成文档编写。
- 开发计划：ops/{operator_name}/docs/PLAN.md（读取 Step 3d 结果确认测试情况）
- 代码路径：ops/{operator_name}/

【Step 3e 任务】
1. 完善 ops/{operator_name}/README.md（中文），包含：
   - 算子概述和数学公式
   - API 映射表
   - 编译运行指南（cmake + make + 运行步骤）
   - 测试结果摘要
   - 已知限制
2. 更新 ops/{operator_name}/docs/PLAN.md ## 实现总结，包含：
   - 实现完成情况
   - 测试结果摘要（每个 Level + dtype 的精度报告）
   - 遇到的问题和解决方案
   - 已知限制
3. 如实现中有设计偏差，同步更新 ops/{operator_name}/docs/DESIGN.md

【输出】
- 更新 ops/{operator_name}/README.md
- 更新 ops/{operator_name}/docs/PLAN.md ## 实现总结
  "
}
```

#### Step 3e 完成验证

CANNBot 检查：
1. `ops/{operator_name}/README.md` 存在且包含算子概述和 API 映射
2. `PLAN.md` 中存在 `## 实现总结`

---

### Step 3 整体完成判定

Step 3e 验证通过 → 继续 Step 4（审查）

**重试上限**：每个子步骤最多重试 2 次（共 3 次机会）；3 次仍失败 → 暂停，上报用户当前卡点（包含 PLAN.md 中的错误信息）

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

CANNBot 读取 `ops/{operator_name}/docs/REVIEW.md`，获取：
- 审查结论：PASS / FAIL / PASS WITH NOTES
- 总分
- 关键问题列表（如 FAIL）

---

## Step 5：修复循环

> ⚠️ **CANNBot 禁止自行修改代码，即使修复看起来只有一行。必须调用 Developer Subagent。**
> ⚠️ **只传 REVIEW.md 路径，Developer 自行从中提取修复项。**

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

### 关联 Skill

| Skill | 用途 | 使用时机 |
|-------|------|---------|
| `/ascendc-precision-debug` | 数据异常与精度调试 | 输出全为0、随机错误值、核心超时/挂起、Cast后数据错误、非对齐数据失败、精度不达标 |
| `/ascendc-api-best-practices` | API 使用最佳实践 | review 指出 API 参数/约束错误时使用 |
| `/ascendc-docs-search` | 文档资源索引 | 查找替代方案、确认 API 用法 |

### 修复循环流程

```
1. CANNBot 读取 REVIEW.md，确认判定为 FAIL
2. 调用 Developer Subagent（传 REVIEW.md 路径）
3. Developer 自行读取 REVIEW.md 提取修复项，根据问题类型选用 Skill
4. Developer 完成修复，返回结果
5. 调用 Reviewer Subagent re-review（参数同 Step 4）
6. 读取新 REVIEW.md，判定：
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
- 性能结论已记录在 `PLAN.md` 中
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

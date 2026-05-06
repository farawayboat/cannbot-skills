# CANNBot 自执行指令手册

本文档是 CANNBot 执行各阶段任务的**唯一执行手册**。每个 Step 包含：角色要求、执行指令、关联参考、验收标准。

---

## Step 2：设计（Architect 角色）

### 角色切换
先读取 `agents/ascendc-kernel-architect.md`，以 Architect 身份工作。Architect **不编写实现代码**，只产出 DESIGN.md + PLAN.md。

### 输入
- 算子名称：`{operator_name}`
- 需求描述：`{用户需求}`
- 环境信息：`operators/{operator_name}/docs/environment.json`

### 设计流程

#### 前置：获取环境信息
读取 `operators/{operator_name}/docs/environment.json`，获取：
- `cann.version` → 确定可用 API 集合和版本兼容性
- `npu.available` / `npu.soc_version` → 决定目标芯片架构和优化策略

#### Step 0：确定算子类型
根据算子特征确定类型（Reduction / Elementwise / Broadcast / Conversion / MatMul / ...）。

#### Step 1：查询成熟方案（优先）
使用 `/ascendc-tiling-design` Skill，查询该类别算子是否已有成熟设计方案。
- **已有成熟方案** → 无条件采纳，跳过 Step 2。
- **未覆盖** → 进入 Step 2 补充查询。

#### Step 2：补充查询（仅 Step 1 未覆盖时）
可选 Skill：`/ascendc-api-best-practices`、`/ascendc-docs-search`

API 文档验证：**必须**查阅官方 API 文档验证每个选用的 API：
- 用通配符搜索所有变体：`ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"`
- 检查：参数签名、类型系统限制、版本兼容性
- **未通过验证的 API 禁止写入设计方案**

#### Step 3：输出设计文档
参考模板 `workflows/templates/design-template.md` 和 `workflows/templates/plan-template.md`。

### 输出
- `operators/{operator_name}/docs/DESIGN.md` — 技术设计文档（参考 `workflows/templates/design-template.md`）
- `operators/{operator_name}/docs/PLAN.md` — 开发计划文档（参考 `workflows/templates/plan-template.md`）

### 验收标准
- DESIGN.md 和 PLAN.md 都已创建（**必须双文件，禁止合并**）
- 设计包含：Tiling 策略、API 映射、数据流、分支场景
- 计划包含：文件清单、测试计划、PyTorch 接入
- 所有 API 已验证通过

### 设计约束（来自 Architect 角色）
- **禁止**编写实现代码
- **禁止**执行编译或运行命令
- **禁止**将未通过文档验证的 API 写入设计方案
- **禁止**Host 侧对算子输入 tensor 做预处理（如转置等）
- 需求中已指定 dtype 时不需要额外考虑其他 dtype 场景

---

## Step 2.5：设计串讲（Developer → Architect 角色自审）

### 2.5a — Developer 串讲审查

**角色切换**：读取 `agents/ascendc-kernel-developer.md`，以 Developer 的批判视角审查设计方案。**在此模式下不执行实现**。

**输入**：
- `operators/{operator_name}/docs/DESIGN.md` — 技术设计
- `operators/{operator_name}/docs/PLAN.md` — 开发计划

**重点审查章节**：DESIGN.md 中重点读 §1（算子设计：API 映射、数据流）和 §2.4（伪代码），审查设计逻辑和可实现性。§0（概述）、§4（实施计划）、§5（确认清单）可跳过。

**审查重点（5 项）**：

| 序号 | 审查维度 | 审查方法 |
|------|---------|---------|
| 1 | API 可行性 | 设计中的 API 是否存在？参数签名是否正确？到 asc-devkit/docs/api/context/ 查阅验证 |
| 2 | 内存规划合理性 | UB 空间分配是否够用？Buffer 数量是否合理？双缓冲开销是否计入？ |
| 3 | 多核策略可行性 | 切分方式是否会导致数据依赖？是否需要跨核同步？边界 case 是否处理？ |
| 4 | 伪代码可实现性 | 设计中的计算流程能否直接翻译为 Ascend C 代码？是否有遗漏步骤？ |
| 5 | 精度风险 | 是否有未考虑的精度损失点？混合精度策略是否完整？除零保护是否到位？ |

**推荐 Skill**：
- `/ascendc-api-best-practices` — 质疑 API 选择时查阅确认可行性
- `/ascendc-docs-search` — 需要官方文档支撑质疑时使用

**API 验证规则**：验证 API 是否存在时，禁止只读单个文件。必须用通配符搜索所有变体：
```bash
ls "$ASC_DEVKIT_DIR"/docs/api/context/ | grep -i "^{APIName}"
```

**输出到** `operators/{operator_name}/docs/WALKTHROUGH.md`：

```
## 设计串讲

### 审查结论
- [ ] 设计可直接开发（无阻塞问题）
- [ ] 设计需要修改后开发（有阻塞/讨论问题）
- [ ] 设计存在严重问题，无法开发

### 质疑清单

#### 问题 N：[简述]
- **类别**：API 可行性 / 内存规划 / 多核策略 / 伪代码可实现性 / 精度风险
- **严重程度**：🔴 阻塞 / 🟡 需讨论 / 🟢 建议
- **设计文档位置**：DESIGN.md 第 X 节
- **问题描述**：...
- **Developer 视角**：为什么从开发者角度认为这是问题
- **建议方案**：（如有）
```

**约束**：
- 禁止在串讲模式下编写开发代码
- 禁止直接修改 DESIGN.md（修改由后续 Architect 回应中完成）
- 必须每个问题标注严重程度
- 必须 API 可行性问题需附上实际查阅的文档依据
- 鼓励对每个问题提出建议方案

### 2.5b — 严重程度检查

检查 WALKTHROUGH.md 中所有问题的严重程度：
- 全部"🟢 建议"级 → 跳到 Step 3（开发）
- 存在"🔴 阻塞"或"🟡 需讨论"级 → 继续 2.5c

### 2.5c — Architect 串讲回应

**角色切换**：读取 `agents/ascendc-kernel-architect.md`，以 Architect 身份回应质疑。

**输入**：
- `operators/{operator_name}/docs/WALKTHROUGH.md` — 质疑清单

**回应执行步骤**：
1. 读取 WALKTHROUGH.md 中的质疑清单
2. 逐一评估每个问题，判定回应类别：

| 回应类别 | 含义 | 操作 |
|---------|------|------|
| 接受 | Developer 的质疑合理 | 更新 DESIGN.md 对应章节 |
| 保留原设计 | 原设计正确，给出理由 | 不修改 DESIGN.md，给出文档依据 |
| 部分修改 | 部分采纳 | 更新 DESIGN.md 中受影响的部分 |

3. 在 WALKTHROUGH.md 中追加 `### Architect 回应` 子章节
4. 追加 `### 回应统计`：接受 X 项，保留 Y 项，部分修改 Z 项

**回应格式**：

```
### Architect 回应

#### 问题 N：[简述]
- **回应**：已修改 / 保留原设计 / 部分修改
- **理由**：...
- **文档依据**：（引用 API 文档路径或示例路径）
- **DESIGN.md 变更**：（描述修改内容，或"无变更"）

### 回应统计
- 接受 X 项，保留 Y 项，部分修改 Z 项
```

**约束**：
- 必须对每个阻塞问题给出明确回应，不可跳过
- 必须保留原设计时附上具体的文档依据或示例引用
- 必须接受时同步更新 DESIGN.md 对应章节

### 2.5d — 仲裁遗留分歧

如果 WALKTHROUGH.md 中仍有未解决的 🔴阻塞 或 🟡需讨论 级问题：
- 查阅官方文档（`asc-devkit/docs/api/context/`）作为最高依据
- 做出裁决，写入 WALKTHROUGH.md `## 设计串讲仲裁`
- 然后跳到 Step 3

**收敛控制**：严格 1 轮串讲，不做多轮往返。

---

## Step 3：开发（Developer 角色）

### 角色切换
读取 `agents/ascendc-kernel-developer.md`，以 Developer 身份工作。

### 前置读取
- `operators/{operator_name}/docs/DESIGN.md` — 技术设计（重点读 §1.2 API 映射、§1.5 Buffer 规划、§2.4 伪代码）
- `operators/{operator_name}/docs/PLAN.md` — 开发计划（开发中持续更新）
- `operators/{operator_name}/docs/WALKTHROUGH.md` — 如有，关注最终仲裁结论

### 渐进式开发策略

#### Step A：基于模板搭建工程骨架 → 编译通过（空 Kernel）
- 加载 `/ascendc-direct-invoke-template` Skill，基于验证过的工程模板创建项目文件
- 禁止从零创建工程文件
- 准出条件：空 Kernel 骨架编译通过（`cmake .. && make`）

#### Step B：添加 Tiling 结构体和 Host 侧 Tiling 计算 → 编译通过
- 根据 DESIGN.md 中的 Tiling 策略，实现 Tiling 结构体
- 准出条件：编译通过

#### Step C：添加 Kernel 核心计算逻辑 → 编译通过
- 实现 Kernel 类（Init、Process、CopyIn、Compute、CopyOut）
- 实现入口函数和 Host 侧调用函数
- 准出条件：编译通过

#### Step D：添加测试用例和精度验证 → 运行通过
- 完善 gen_data.py、run.sh
- Level 0: 8-16 元素 → 基础功能验证
- Level 1: 1K 元素 → 典型场景验证
- Level 2: 极值/零值 → 边界情况验证
- PyTorch 接入测试（必选）：加载 `/torch-ascendc-op-extension`

**编码规范**：严格遵循 `workflows/development-guide.md`

### 输出
- 算子代码：`operators/{operator_name}/`
- PyTorch 接入代码
- 更新进度：`operators/{operator_name}/docs/PLAN.md`

### 验收标准
- 编译成功（`cmake .. && make`）
- 可执行文件通路测试通过
- PyTorch 接入通路测试通过（NPU 可用时）
- PLAN.md 已更新进度
- 所有硬件参数动态获取，无硬编码

### 失败处理方法
- 精度问题 → 调用 `/ascendc-precision-debug` Skill
- 运行时错误 → 调用 `/ascendc-runtime-debug` Skill

---

## Step 4：审查（Reviewer 角色）

### 角色切换
读取 `agents/ascendc-kernel-reviewer.md`，以 Reviewer 身份工作。

### 审查流程

#### Step 0：读取环境信息
读取 `operators/{operator_name}/docs/environment.json`，获取编译器路径、NPU 可用性等。

#### Step 1：独立构建验证
1. CMake 配置验证：`python3 workflows/scripts/verify_cmake_config.py operators/{operator_name}/CMakeLists.txt`
2. 独立编译（使用 environment.json 中的编译器路径）

#### Step 2：代码质量评估（7 维度，100 分制）
读取 `workflows/references/review-checklist.md`，按以下维度逐项检查：

1. **编译验证（10 分）**
2. **架构合规（15 分）**：TPipe/TQue 模式、入口属性、定义顺序、内存管理、数据流
3. **编码规范（15 分）**：矢量 API、API 约束、数据对齐、命名规范
4. **性能优化（20 分）**：硬件参数动态获取、多核并行、流水线/双缓冲、同步策略、计算效率
5. **测试覆盖（15 分）**
6. **精度验证（10 分）**
7. **文档（15 分）**

#### Step 3：设计合规检查
对照 DESIGN.md 验证实现一致性。

#### Step 4：测试覆盖评估
Level 0-3 覆盖检查。

#### Step 5：精度验证
NPU 可用时独立运行精度测试。精度标准：

| 数据类型 | rtol | atol |
|---------|------|------|
| FP32 | 1e-5 | 1e-5 |
| FP16 | 1e-3 | 1e-3 |
| BF16 | 1e-2 | 1e-2 |

#### Step 6：最终轮附加检查（总分 >= 70 且无必须修复项时）
读取 `workflows/references/review-final-round.md`，执行交付件检查和代码清洁检查。

### 审查结论判定

| 结论 | 条件 |
|------|----------|
| **PASS** | 总分 >= 80 且无必须修复问题 |
| **PASS WITH NOTES** | 总分 70-79 且无必须修复问题 |
| **FAIL** | 总分 < 70，或存在任何必须修复问题 |

**必须修复问题**：检查项 1.1、2.1、2.2、3.1、3.2、4.1、6.1 中任何一项未通过。

### 输出
- `operators/{operator_name}/docs/REVIEW.md` — 审查报告（含评分、判定、问题列表、修复建议）

### 验收标准
- 独立编译验证
- 100 分制评分
- PASS/FAIL/PASS WITH NOTES 判定
- 具体修复要求（如 FAIL）

### 推荐 Skill
- `/ascendc-docs-search` — 验证 API 约束、查找官方示例对照
- `/ops-profiling` — NPU 可用时，独立采集性能数据验证
- `/ops-precision-standard` — 精度验证阶段确认 atol/rtol 标准
- `/ascendc-code-review` — 基于假设检验的代码检视

---

## Step 5：修复循环（Developer ↔ Reviewer，最多 3 轮）

### 5a — Developer 修复（Developer 角色）

**角色切换**：读取 `agents/ascendc-kernel-developer.md`。

**输入**：
- `operators/{operator_name}/docs/REVIEW.md` — 审查报告（问题列表）
- `operators/{operator_name}/docs/DESIGN.md` — 设计文档

**执行**：
1. 逐项处理 REVIEW.md 中的问题
2. 修复代码
3. 重新编译和测试
4. 更新 PLAN.md

**推荐 Skill**：
- `/ascendc-precision-debug` — 遇到输出全0、随机错误、核心超时、Cast后数据错误时
- `/ascendc-api-best-practices` — review 指出 API 参数/约束错误时
- `/ascendc-docs-search` — 查找替代方案、确认 API 用法

**验收标准**：
- 审查报告中的所有修复项已处理
- 编译成功
- 测试通过

### 5b — Reviewer 复审（Reviewer 角色）

**角色切换**：读取 `agents/ascendc-kernel-reviewer.md`。

重新执行 Step 4 的完整审查流程，更新 REVIEW.md。

**判定**：
- PASS / PASS WITH NOTES → 跳到 Step 6
- FAIL + 轮次 < 3 → 重复 5a
- FAIL + 轮次 >= 3 → 暂停，上报用户

---

## Step 6：性能验收（Developer 角色）

### 角色切换
读取 `agents/ascendc-kernel-developer.md`。

### 输入
- `operators/{operator_name}` — 算子目录

### 执行
使用 `/ops-profiling` Skill 执行 msprof op 采集：
1. 编译算子
2. 运行 msprof 采集
3. 分析 CSV 指标（Task Duration、主导流水等）
4. 达标判定

### 输出
- 性能数据：`operators/{operator_name}/docs/perf/round_NNN/`
- 性能摘要：`operators/{operator_name}/docs/perf/round_NNN/summary.txt`

### 验收标准
- 性能数据已归档
- 达标判定已记录
- 如未达标，已记录瓶颈分析

### NPU 不可用时
跳过性能验收，在 PLAN.md 中记录「性能采集因 NPU 不可用而跳过」。

---

## 报告格式通用规范

所有验收报告必须包含以下字段：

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

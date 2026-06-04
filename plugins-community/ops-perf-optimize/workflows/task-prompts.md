# Subagent 调用参数详情

本文档是 PerformanceOptimizationAgent 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

---

## Step 1：性能数据采集与分析

### Subagent 调用参数

```
{
  "description": "性能数据采集与分析",
  "subagent_type": "ascendc-perf-analysis-expert",
  "prompt": "
请对以下待调优的 demo 代码进行性能数据采集与分析，按 **运行 demo 采集数据 → 性能分析 → 输出调优方案** 三阶段顺序执行：

- 源码目录：{code_dir}

---

### 阶段一：运行 demo 并采集性能数据

1. 编译运行 `{code_dir}` 中的 demo 代码，确保可正常执行
2. 使用 `/ops-profiling` 采集上板性能数据
3. 从 profiling 数据中获取 aicore 耗时：
   - **aicore 时间 ≤ 20us**：额外使用 `/ops-simulator` 采集流水图数据（trace_core*.json），用于流水线级分析
   - **aicore 时间 > 20us**：**不使用** `/ops-simulator`，仅以 profiling 数据为准
4. 记录数据来源（profiling / profiling + 仿真），供后续分析使用

【输出：阶段一】
- 性能数据采集产物（profiling 目录 / 仿真 trace 文件）
- 采集失败时停止，不进入阶段二

---

### 阶段二：性能分析

1. 加载 `/ascendc-perf-optimize`，进行建模和流水分析，形成多个性能调优方案

【输出：阶段二】
- 多个性能调优方案
- 分析失败时停止，不进入阶段三

---

### 阶段三：输出《性能调优方案》

> ⚠️ 以阶段二分析结论为输入；**禁止**重做分析或建模。

1. **输出《性能调优方案》报告**：
   - **可能包含多个性能调优方案**（不同的优化路径组合）
   - 每个方案包含：优化目标、调优后的 Tiling 参数、调优策略、参考的 skill 路径


【输出：阶段三】
- 《性能调优方案》：方案概览 + 具体措施 + skill 路径引用
- 自由发挥处显式标注「知识库暂未收录」

---

【验收标准】
- 三阶段按序完成，不跳步、不倒序
- aicore > 20us 时未使用 ops-simulator
- 《性能调优方案》可含多个可行方案，显式标注覆盖维度
- 各阶段阈值与判据以当次打开的 skill 文件为准
- 禁止修改算子源码
  "
}
```

---

## Step 2：方案实施

### Subagent 调用参数

```
{
  "description": "方案实施",
  "subagent_type": "ascendc-perf-impl-expert",
  "prompt": "
请根据《性能调优方案》报告实施优化：

- 算子源码目录：{code_dir}
- 《性能调优方案》：{tuning_plan}

【任务】
按 **方案实施专家** `ascendc-perf-impl-expert.md` 的执行流程实施；货架细节**以 skill 内 `*_design.md` 为准**。

1. **理解方案**：阅读《性能调优方案》报告，列出所有待实施的调优方案清单，标注每个方案引用的 skill 路径
2. **加载货架**：优先加载 `/ascendc-performance-best-practices`，在 skill 内查找与方案对应的 `*_design.md`
   - 有 design.md → 按文档的关键参数、改造点、边界约束实施
   - 无 design.md → 按方案描述实施，参考 [cann-samples](https://gitcode.com/cann/cann-samples) 案例，标注「无货架参考」
3. **查询 API**：实施修改前，对方案中涉及的算子 API 使用 `/ascendc-docs-search` 查询，确保 API 用法正确；必要时从 [asc-devkit](https://gitcode.com/cann/asc-devkit) 获取补充信息
4. **多方案并行实施**：《性能调优方案》中的每个方案**分别**复制目录、实现、编译、验证
   - 目录命名：`{code_dir}_optimized_<方案标识>/`
   - 各方案独立实施，互不依赖
5. **设计方案符合性检查**：逐项核对每个方案的实施代码是否与方案描述和 design.md 一致
   - 核对项：每个优化项是否已落地、关键参数是否与 design.md 一致、结构改造是否到位
   - 符合 → 进入步骤 6
   - 不符合 → 列出缺失/不一致项，回到步骤 4 继续实施
6. **编译运行**：编译通过后，使用 `/ops-profiling` 采集每个方案的性能数据
7. **精度验证**：必须通过；不通过则回到步骤 4 修正
8. **生成《性能调优报告》**：各方案相对统一基线的优化前后性能指标对比、方案对照表（并列对比改进幅度）、标注采集方式与数据路径

【输出】
- 优化代码目录：`{code_dir}_optimized_<方案标识>/`（每个方案独立目录，**禁止**写回原目录）
- 《性能调优报告》（注明采集方式与数据路径；含方案对照表）

【验收标准】
- 满足专家 **「完成标准」** 与约束 **C1–C10**（以 `ascendc-perf-impl-expert.md` 当前版本为准）
- 编译通过、精度验证通过、《性能调优报告》已生成
- **已实施项与货架一致**：凡方案或设计文档要求的关键参数、改造点、边界条件，须在实施摘要中**逐条对应到所打开的 `*_design.md` 章节**；无货架项须显式标注
- API 查询使用了 `/ascendc-docs-search`
- **禁止**在未实施某类优化时，套用其他算子类别的检查清单做虚假验收
  "
}
```

---

## 报告格式通用规范

所有报告必须包含以下字段，供 PerformanceOptimizationAgent 解析判断：

```markdown
**状态**: ✅完成 / ❌失败 / ⏭️跳过

**阶段**: 性能数据采集与分析 / 方案实施

**摘要**: 一句话描述本阶段结论

**详细内容**: （各阶段特定内容）
```

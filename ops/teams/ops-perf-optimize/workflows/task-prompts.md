# Subagent 调用参数详情

本文档是 PerformanceOptimizationAgent 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

---

## Step 2：理论建模

### Subagent 调用参数

```
{
  "description": "理论建模",
  "subagent_type": "ascendc-perf-modeling-expert",
  "prompt": "
请对以下算子进行理论建模：
- 算子名称：{operator_name}
- 算子输入参数：{operator_params}
- 用户计算流程/TilingData（如有）：{user_tiling_info}

【任务】
1. 加载 workflows/computation-stream-modeling 知识库，查找该算子的建模方法
2. 根据算子类型匹配已有的建模算法
3. 生成该 Shape 下的理论计算流程与参考 TilingData
4. 如用户提供了计算流程或 TilingData，与理论结果进行对比分析

【输出】
- 理论计算流程（含各阶段与 tiling 字段的对应关系）
- 参考 TilingData（逐字段含义与数值）
- **stepK 等关键字段的推导因果链**：须说明 depth 搜索结果 → stepK 推导过程（如 `depth_init=4 → stepK=4//DB_SIZE=2`），并说明 depth 倍增搜索机制决定了 stepK 只能取 2 的幂（1, 2, 4）
- 策略适用性说明
- 与用户 Tiling 的对比结论（如适用）

【验收标准】
- 理论建模结果完整（或明确标注「该算子建模暂未支持」）
- 如有对比，差异说明清晰
- stepK 推导因果链已包含（非仅给数值）
  "
}
```

---

## Step 3：性能分析

### Subagent 调用参数

```
{
  "description": "性能分析",
  "subagent_type": "ascendc-perf-analysis-expert",
  "prompt": "
请对以下算子进行性能分析：
- 算子名称：{operator_name}
- 算子输入参数：{operator_params}

【性能数据】
- 流水图数据路径：{trace_file_path}（如有）
- profiling 数据路径：{profiling_data_path}（如有）

【任务】
1. 如有流水图数据（trace_core*.json），加载 /ops-simulator skill 获取流水图分析脚本并运行
2. 如有 profiling 数据，分析 profiling 数据（当前待实现，标注即可）
3. 统计各流水线的指令时间、气泡、头开销
4. 根据统计数据和 agent 内置的 bound 判定规则，自行推导 bound 类型

【输出】
- 《性能分析报告》，包含：
  - 各流水线统计（busy 时间、气泡时间、占比）
  - Case 执行总时间
  - 头开销时间
  - Bound 判定结论
  - 性能瓶颈说明

【验收标准】
- 分析报告包含 bound 类型判定
- 各流水线统计数据完整
  "
}
```

---

## Step 4：策略制订

### Subagent 调用参数

```
{
  "description": "策略制订",
  "subagent_type": "ascendc-perf-strategy-expert",
  "prompt": "
请根据性能分析报告制订优化方案：
- 算子名称：{operator_name}
- 算子源码目录：{code_dir}（如有）
- 性能分析报告：{performance_report}

【任务】
1. 阅读《性能分析报告》，确认 bound 类型
2. 根据 bound 类型加载对应的优化知识：
   - 无 bound → 加载 /ascendc-performance-optimization（no-bound 分析）
   - SCALAR BOUND → 加载 /ascendc-performance-optimization（scalar-bound 分析）
   - MTE2 BOUND → 待实现
   - CUBE BOUND → 待实现
   - 其他 bound → 待实现
3. 结合源码分析，制订具体优化方案

【输出】
- 《性能优化方案》，包含：
  - bound 类型确认
  - 优化策略说明
  - 具体优化措施
  - 预期收益

【验收标准】
- 优化方案与 bound 类型匹配
- 优化措施具体可执行
  "
}
```

---

## Step 5：方案实施

### Subagent 调用参数

```
{
  "description": "方案实施",
  "subagent_type": "ascendc-perf-impl-expert",
  "prompt": "
请根据性能优化方案实施优化：
- 算子名称：{operator_name}
- 算子源码目录：{code_dir}
- 性能优化方案：{optimization_plan}

【任务】
1. 加载 /ascendc-performance-best-practices skill，查询该算子的优化货架知识。**必须**读取 `reference/{operator_name}/` 下的设计文档（如 `pingpong_design.md`），获取参考实现的架构设计、L1/L0 内存布局、事件同步模型、关键参数（如 `L1_BUFFER_NUM`、`PINGPONG_NUM`、`kL1`）及常见问题与解决方案
2. 阅读《性能优化方案》和货架知识中的参考实现
3. 按照 performance-tuning-impl 的实施流程执行：
   - 总结代码实施方案（**须引用货架知识中的具体参数值和设计要点**）
   - 复制代码并实施修改
   - 编译仿真
   - 生成性能对比报告

【货架知识路径】
- /ascendc-performance-best-practices skill 根目录下 `reference/{operator_name}/` 包含该算子的优化设计文档
- 对于 matmul_mxfp4 pingpong 优化：`reference/matmul_mxfp4/pingpong_design.md`

【输出】
- 优化后的代码（在原目录同级的 _optimized 目录中）
- 性能对比报告（优化前后仿真结果对比）

【验收标准】
- 优化代码编译通过
- 精度验证通过
- 性能对比报告已生成
- **代码实施方案中已引用货架知识的关键参数**（如 `L1_BUFFER_NUM`、`kL1`、事件同步模式等）
  "
}
```

---

## 报告格式通用规范

所有报告必须包含以下字段，供 PerformanceOptimizationAgent 解析判断：

```markdown
**状态**: ✅完成 / ❌失败 / ⏭️跳过

**阶段**: 理论建模 / 性能分析 / 策略制订 / 方案实施

**摘要**: 一句话描述本阶段结论

**详细内容**: （各阶段特定内容）
```

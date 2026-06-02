# externel_refs 索引（给 Claude Code 快速检索）

本目录用于放置**外部参考资料**，优先服务以下场景：
- 查 Ascend 官方算子 API 用法（调用方式、参数、约束）
- 查开发/调试流程（编译、运行、调试、性能分析）
- 查硬件差异（Ascend 各型号 vs CUDA A100）
- 查历史优化案例（IdeaPool 的 diff 分析和专家经验）

---

## 1) 最快入口（API 用法优先）

### 1.1 通用“先看这里”
- 官方资料总目录：
  - `official_operator_api_introduction/`
- 各子仓库入口 README：
  - `official_operator_api_introduction/ops-math-master-docs/ops-math-master-docs/docs/README.md`
  - `official_operator_api_introduction/ops-nn-master-docs/docs/README.md`
  - `official_operator_api_introduction/ops-transformer-master-docs/docs/README.md`

### 1.2 快速查“某个算子怎么调”
优先顺序：
1. `**/docs/zh/op_api_list.md`（API 索引）
2. `**/docs/zh/op_list.md`（算子列表）
3. `**/docs/zh/invocation/quick_op_invocation.md`（快速调用）
4. `**/docs/zh/invocation/op_invocation.md`（完整调用说明）

常见路径示例：
- `official_operator_api_introduction/ops-nn-master-docs/docs/zh/op_api_list.md`
- `official_operator_api_introduction/ops-transformer-master-docs/docs/zh/invocation/op_invocation.md`

---

## 2) 场景化导航

### 2.1 我要查“参数/数据格式/类型约束”
看 `docs/zh/context/` 下文档，常用：
- `数据格式.md`
- `数据类型.md`
- `数据结构.md`
- `非连续的Tensor.md`
- `TensorScalar互推导关系.md`
- `aclnn返回码.md`

### 2.2 我要查“开发与调试流程”
看：
- `docs/zh/develop/aicore_develop_guide.md`
- `docs/zh/develop/aicpu_develop_guide.md`
- `docs/zh/develop/graph_develop_guide.md`
- `docs/zh/debug/op_debug_prof.md`
- `docs/zh/debug/cann_sim.md` 或 `cann_simulator.md`
- `docs/zh/context/编译与运行样例.md`

### 2.3 我要查“硬件能力与差异”
看：
- `hardware/Ascend310P3.md`
- `hardware/Ascend910B1.md`
- `hardware/Ascend910B2.md`
- `hardware/Ascend910B3.md`
- `hardware/Ascend910B4.md`
- `hardware/CUDA_A100.md`

### 2.4 我要查“已有优化经验和对比分析”
看：
- `IdeaPool/IdeaPool/<op_name>/diff_analysis.md`
- `IdeaPool/IdeaPool/<op_name>/expert_ideas.md`

---

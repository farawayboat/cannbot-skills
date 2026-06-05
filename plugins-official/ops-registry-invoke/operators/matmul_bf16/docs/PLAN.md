# matmul_bf16 迭代执行计划

## 迭代一穿刺列表

> 单 dtype (bfloat16)，仅支持 transA=false, transB=true，NO_FULL_LOAD_MODE

| 任务类型 | TilingKey | Dtype | Memory Strategy | 说明 |
|---------|-----------|-------|-----------------|------|
| 主线 | 单一模板（无 TilingKey 分支） | bfloat16 | NO_FULL_LOAD_MODE（SWAT 流式） | 验证 bf16 matmul 在 DAV_3510 上的基本功能；shape=256×256×256 |

**穿刺列表**：

| 穿刺编号 | 验证目标 | Shape | 说明 |
|---------|---------|-------|------|
| 穿刺1 | 基本功能验证：bf16 matmul 精度比对通过 | M=256, K=256, N=256 | 标准对齐 shape，验证 MMAD + Fixpipe fp32→bf16 流水跑通；MERE < 0.00781 |
| 穿刺2 | 多 tile 验证：大 shape 多核并行 | M=1024, K=1024, N=1024 | 多 tile per core，验证 L1 ping-pong + L0 ping-pong + L0C 半区 + Serpentine 调度 |
| 穿刺3 | 非 16 对齐尾块验证 | M=100, K=100, N=100 | 验证 Tiling 引擎尾块切分 + Slice 自动夹断 + 非对齐 shape 精度 |

**并行要求**：主线 + 穿刺1 + 穿刺2 + 穿刺3 必须同一次响应发起

## 迭代二整合目标

> 当前版本仅支持单一 dtype (bfloat16) + 单一转置组合 (transA=false, transB=true)，无额外策略整合需求。迭代二跳过。

无

## 迭代二穿刺列表

> 不需要（仅单一 dtype + 单一转置组合）

无

## 迭代三全覆盖目标

> 整合迭代一穿刺结果 → 全功能覆盖验证

| 覆盖维度 | 内容 | 说明 |
|---------|------|------|
| 边界 case | K 维不匹配 → ACLNN_ERR_PARAM_INVALID; transA=true → 报错; transB=false → 报错; 非 bf16 dtype → 报错 | 对应 spec.yaml boundary_conditions |
| 极端 case | 含 NaN 输入 → 输出 NaN; 全零输入 → 输出零; 大 K (K=4096) + 小值 bf16 累加精度 | 对应 spec.yaml extreme_inputs |
| 非对齐 shape | M=17, K=33, N=49; M=1, K=1, N=1; M=4096, K=1, N=8192 | 验证 Tiling 尾块处理 + 极端 shape |
| 精度双门 | MERE < 0.00781 (逐元素) + MARE < 0.0781 (聚合) | 对应 spec.yaml numerical_tolerance |
| 确定性验证 | 相同输入 → 相同输出 | 对应 spec.yaml determinism.required=true |
| 零传播验证 | A=0 或 B=0 → C=0 | 对应 spec.yaml invariants.zero_propagation |

## 穿刺结果判定

| 状态 | 处理 |
|------|------|
| ✅ 成功 | 精度比对通过（MERE < 0.00781），复用代码 |
| ⚠️ 部分成功 | MERE 达标但 MARE 未达标，参考逻辑并调整 golden 或容差 |
| ❌ 失败 | MERE > 0.00781，下一迭代排查 MMAD/L0C/Fixpipe 流水问题 |

---

*迭代执行计划版本: v1.0 | 生成时间: 2026-06-05 | 执行者: Architect Agent (scene: design)*
# matmul_bf16 spec.yaml 自审报告

**状态**: ✅通过

**spec.yaml 路径**: operators/matmul_bf16/docs/spec.yaml
**REQUIREMENTS.md 路径**: operators/matmul_bf16/docs/REQUIREMENTS.md

---

## 13 条 SPEC-* 条款评审

| 条款 ID | 状态 | spec 字段值 | REQUIREMENTS 来源 | 证据 / 备注 |
|---------|------|-------------|------------------|------------|
| **SPEC-CHIP-1** | ✓ | `supported_chips: [Ascend950PR, Ascend950DT]` | §2 "芯片号: Ascend950PR / Ascend950DT" | 字段值与需求完全一致；两芯片均在 chip_registry.yaml 中注册且 DAV_3510/bfloat16 兼容 |
| **SPEC-DAV-1** | ⚠ | v1 暂缓 | §2 "编译宏架构: DAV_3510" | `dav_macros` 字段尚未纳入 op-spec.json schema（顶层 `additionalProperties: false`），DAV_3510 宏由 REQUIREMENTS §2 及后续 DESIGN.md 承载 |
| **SPEC-DTYPE-1** | ✓ | `supported_combinations: {a: bfloat16, b: bfloat16} → {c: bfloat16}` | §4.3 仅 bfloat16 被勾选（✓），其余 dtype 均未勾选 | 输入 dtype 集合 `{bfloat16}` 与 REQUIREMENTS §4.3 支持类型集相等；集合对比无差 |
| **SPEC-DTYPE-2** | ✓ | `inputs[0].dtype_set=[bfloat16]`, `inputs[1].dtype_set=[bfloat16]` | §4.3 A dtype=bfloat16, B dtype=bfloat16 | 两个输入的 dtype_set 均完整覆盖 REQUIREMENTS 所列 bfloat16 |
| **SPEC-IO-1** | ✓ | inputs: a, b (2); attributes: transA, transB (2); outputs: c (1) | §5 ACLNN 参数: A, B, transA, transB, C (5) | 数量 2+2+1=5 对齐；名称小写 (a/b/c) 为 spec.yaml 约定，ACLNN 大写 (A/B/C) 为接口约定，语义一一对应；属性名 transA/transB 完全一致 |
| **SPEC-ARG-1** | ⚠ | v1 暂缓 | §5 ACLNN 参数顺序 | `interface_binding.arg_order` 尚未纳入 op-spec.json schema，待 schema 扩展后启用 |
| **SPEC-ERROR-1** | ✓ | `error_codes: [shape_mismatch, dtype_not_supported, attribute_value_out_of_range]` | §5.3 错误码 ACLNN_ERR_PARAM_INVALID (161002) + shape mismatch + dtype mismatch | `attribute_value_out_of_range` 覆盖 transA=true/transB=false 非法值场景；`shape_mismatch` 覆盖 K 维不匹配及 K=0；`dtype_not_supported` 覆盖非 bf16 dtype；spec 语义类别 ⊇ REQUIREMENTS 所列全部错误场景 |
| **SPEC-PERF-1** | ⚠ | v1 暂缓 | §7 利用率 >80%、带宽 >70% | `performance_baseline` 尚未纳入 op-spec.json schema，待扩展后启用 |
| **SPEC-RES-1** | ⚠ | v1 暂缓 | §8.2 workspace/CubeCore/L1 约束 | `performance_budget` 尚未纳入 op-spec.json schema，待扩展后启用 |
| **SPEC-FORMULA-1** | ✓ | `formula: b_transposed = np.swapaxes(b, -1, -2); c = np.matmul(a, b_transposed)` | §4.1 "C[m,n] = Σ_k A[m,k] · B[n,k]" | 公式引用所有 input name（a, b）；swapaxes(b, -1, -2) 等价于 B^T，与 REQUIREMENTS transB=true 语义一致 |
| **SPEC-PARADIGM-1** | ✓ | `paradigms: [Contraction]`, `category: contraction` | §4.1 "算子类别: Cube/MatMul"、"算子范式: AIC（纯 Cube 计算）" | Contraction 是 MatMul/Cube 的数学范式；AIC 是执行模式修饰（纯 Cube 计算），非独立数学范式，由 DESIGN.md 承载 |
| **SPEC-LIFECYCLE-1** | ✓ | `lifecycle: experimental` | §4 限定版（仅 transA=false/transB=true） | experimental 匹配当前版本的限定范围（仅一种转置组合），后续扩展其他组合时需升级为 stable |
| **SPEC-INTERFACE-1** | ⚠ | v1 暂缓 | §5 ACLNN 接口 + §6 GE IR 定义 | `interface_binding.*` 尚未纳入 op-spec.json schema，待扩展后启用 |

---

## 补充观测（非阻塞，供 DESIGN 阶段参考）

### 1. broadcast 字段语义

```yaml
broadcast:
  kind: explicit
  rules:
    - {scope: trailing, count: 2,  policy: no_broadcast}
    - {scope: leading,  count: -1, policy: numpy}
```

- trailing 规则 (count: 2, no_broadcast) 正确反映了 REQUIREMENTS §5.3 "不支持广播，A 和 B 必须为严格 2 维矩阵"
- leading 规则 (count: -1, policy: numpy) 因 `rank_range: [2, 2]` 严格限定 2D 而永远不适用，技术上无害但语义上略显误导（暗示支持 batch matmul 扩展）
- **建议**: DESIGN.md 阐明当前版本仅 2D，leading 规则为预留扩展位，不影响实现

### 2. accumulation_order 值语义

```yaml
determinism:
  accumulation_order: tree
  partition_constraint: "Cube MAC阵列累加顺序固定；K切分后用固定顺序累加"
```

- `accumulation_order: tree` 通常暗示并行树状归约（pairwise summation），但 Cube MAC 阵列实际为固定顺序累加
- `partition_constraint` 字段已明确描述了真实行为（"固定顺序累加"），可弥补 accumulation_order 的语义偏差
- `bitwise_reproducible: false` 正确反映了浮点非结合性
- **建议**: 若 schema 允许 `accumulation_order: sequential_fixed` 或类似值，后续版本可更精确表达；当前不影响实现正确性

### 3. numerical_tolerance atol 与 REQUIREMENTS MARE

```yaml
numerical_tolerance:
  per_dtype:
    bfloat16: {rtol: 7.81e-03, atol: 7.81e-03, metric: max_relative}
```

- `rtol: 7.81e-03` 匹配 REQUIREMENTS §4.4 MERE < 2⁻⁷ ≈ 0.00781 ✓
- `atol: 7.81e-03` 为近零值绝对容差，REQUIREMENTS 未显式规定 atol，当前值采用 MERE threshold 作为 atol 是合理初始值
- REQUIREMENTS §4.4 MARE < 0.0781 (10×Threshold) 为聚合指标，spec `per_dtype` 格式仅支持逐元素比较阈值（rtol/atol），MARE 需在 ST 测试中单独校验
- tolerance_defaults.yaml 中 bf16 默认 rtol=4.0e-3，spec 使用 7.81e-3（更宽松但符合 bf16 7-bit mantissa 的社区标准）是合理的
- **建议**: DESIGN.md 精度验证章节需同时覆盖 MERE 和 MARE 两个指标；ST 测试实现需分别校验逐元素 rtol 和聚合 MARE

### 4. anti_pattern_id AP-007 验证

```yaml
numerical_stability:
  techniques:
    - name: fp32_accumulator
      anti_pattern_id: AP-007
```

- AP-007 在 anti_pattern_registry.yaml 中已注册：**"fp16/bf16/int 累加未拓宽到 fp32"**，触发条件 "Contraction 范式且 accumulator_dtype < fp32"
- 本算子为 Contraction 范式，bf16 输入 + fp32 accumulator_dtype，technique `fp32_accumulator` 正是对抗 AP-007 的措施 ✓
- 引用有效，语义正确

### 5. chip_registry dtype 兼容性

- Ascend950PR/Ascend950DT 均注册在 chip_registry.yaml，DAV_3510 架构，supported_dtypes 包含 bfloat16 ✓
- spec `supported_chips` 与 chip_registry 对齐 ✓

---

## 问题清单（无 ❌ 项，本表为空）

| 条款 | 严重度 | 问题描述 | 修复建议 |
|------|--------|---------|---------|
| — | — | 无 ❌ 级问题 | — |

---

## 审核结论

- **8 条 ✓ 通过**：SPEC-CHIP-1 / SPEC-DTYPE-1 / SPEC-DTYPE-2 / SPEC-IO-1 / SPEC-ERROR-1 / SPEC-FORMULA-1 / SPEC-PARADIGM-1 / SPEC-LIFECYCLE-1
- **5 条 ⚠ 暂缓**：SPEC-DAV-1 / SPEC-ARG-1 / SPEC-PERF-1 / SPEC-RES-1 / SPEC-INTERFACE-1（均为 v1 schema 未纳入字段，不影响通过判定）
- **0 条 ❌ 失败**：无
- **整体状态**: ✅通过 — 可自动进入 1.3 方案设计 + 1.4 测试设计，无需人工确认

---

*自审执行时间: 2026-06-05 | 执行者: Architect Agent (scene: spec-review)*
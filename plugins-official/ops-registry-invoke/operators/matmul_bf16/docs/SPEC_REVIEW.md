**状态**: ✅通过

**spec.yaml 路径**: operators/matmul_bf16/docs/spec.yaml
**REQUIREMENTS.md 路径**: operators/matmul_bf16/docs/REQUIREMENTS.md

## 13 条 SPEC-* 条款评审

| 条款 ID | 状态 | spec 字段值 | REQUIREMENTS 来源 | 证据 / 备注 |
|---------|------|-------------|------------------|------------|
| SPEC-CHIP-1 | ✓ | supported_chips: [Ascend950PR, Ascend950DT] | §2 芯片号: Ascend950PR / Ascend950DT | 集合完全相等；两个型号均在 chip_registry.yaml 中以 DAV_3510 注册 |
| SPEC-DAV-1 | ⚠ | v1 暂缓 — spec 无 dav_macros 字段 | §2 编译宏: DAV_3510 | DAV 宏尚未纳入 spec schema（顶层 additionalProperties: false），由 REQUIREMENTS/DESIGN 承载；chip_registry.yaml 反向索引 DAV_3510 → [Ascend950PR, Ascend950DT] 与 spec supported_chips 一致 |
| SPEC-DTYPE-1 | ✓ | supported_combinations: {x1: bfloat16, x2: bfloat16} → {y: bfloat16} | §4.3 仅 bfloat16 [x] 已勾选 | 输入 dtype 集 {bfloat16} = REQUIREMENTS §4.3 dtype 集 {bfloat16}；集合相等 |
| SPEC-DTYPE-2 | ✓ | inputs[0].dtype_set: [bfloat16]; inputs[1].dtype_set: [bfloat16] | §4.3 输入 A/B 均为 bfloat16 | dtype_set 覆盖 REQUIREMENTS §4.3 所有数据类型；chip_registry.yaml Ascend950PR/DT supported_dtypes 包含 bfloat16 ✓ |
| SPEC-IO-1 | ✓ | inputs: [x1, x2]; outputs: [y]; attributes: [transpose_a, transpose_b] | §5 ACLNN: x1, x2 (输入), y (输出) | 输入输出数量和名称完全对齐（2 输入 + 1 输出）；attributes 出自 §6 IR 定义而非 §5 ACLNN 显式参数，属正常设计差异 |
| SPEC-ARG-1 | ⚠ | v1 暂缓 — interface_binding.arg_order 尚未纳入 schema | §5 ACLNN 参数顺序 + §6 IR 属性 | schema 顶层 additionalProperties: false，arg_order 字段不存在；待 schema 扩展后启用；当前 attributes 命名 (transpose_a/transpose_b) 与 §6 IR 命名 (transA/transB) 不一致，需在 DESIGN 中统一 |
| SPEC-ERROR-1 | ⚠ | error_codes: [null_input, shape_mismatch] | §8 无显式错误码枚举 | §8 仅为约束描述，无正式错误码集合；spec 已覆盖主要约束（K 维不匹配→shape_mismatch, 空输入→null_input）；⚠: §5.3 "非连续 tensor: 不支持" 未映射到 error_code，建议后续补充 boundary case 或 error_type |
| SPEC-PERF-1 | ⚠ | v1 暂缓 — performance_baseline 尚未纳入 schema | §7 利用率>80%/带宽>70%/延迟/对标基线 | schema 顶层无 performance_baseline 字段；由 REQUIREMENTS 承载，待 schema 扩展后启用 |
| SPEC-RES-1 | ⚠ | v1 暂缓 — performance_budget 尚未纳入 schema | §8.2 L1≤512KB/L0A/B≤64KB/核数动态获取 | schema 顶层无 performance_budget 字段；资源约束由 REQUIREMENTS 承载，待 schema 扩展后启用 |
| SPEC-FORMULA-1 | ✓ | formula: "y = np.matmul(x1, x2)" | §1 公式 C = A × B; §4.1 数学公式 | formula 引用全部 input name (x1, x2)；与 REQUIREMENTS 数学语义一致 |
| SPEC-PARADIGM-1 | ✓ | paradigms: [Contraction]; category: contraction | §4.1 算子类别=Matmul; 算子范式=Cube(AIC纯Cube) | category contraction ↔ paradigm Contraction 为 category_paradigm_map 必含映射；REQUIREMENTS "Cube" 为实现路径术语，spec "Contraction" 为范式注册表标准术语，语义对齐 |
| SPEC-LIFECYCLE-1 | ✓ | lifecycle: experimental | §9.2 ops-tensor 为 beta 版本(CANN 9.0.0-beta.2) | experimental 与 beta/开发阶段状态匹配；架构限定 DAV_3510 且依赖 beta API，experimental 评级合理 |
| SPEC-INTERFACE-1 | ⚠ | v1 暂缓 — interface_binding.* 尚未纳入 schema | §5 ACLNN 接口 + §6 IR 定义 | schema 顶层无 interface_binding 字段；待 schema 扩展后启用；当前 ACLNN 接口不含 transpose 属性参数，属性通过 TilingData 在实现层控制 |

## 附加观察（非 SPEC-* 条款覆盖范围，供 DESIGN 阶段参考）

| # | 观察 | 严重度 | 说明 |
|---|------|--------|------|
| OBS-1 | rank_range [2, 8] vs REQUIREMENTS §4.2 仅描述 2D/3D | LOW | spec rank_range 更宽泛，但 no_broadcast + shape 约束使实际行为与 §4.2 一致；建议在 DESIGN 中明确当前仅支持 2D/3D |
| OBS-2 | 属性命名不一致: transpose_a/transpose_b vs transA/transB | LOW | spec 用 snake_case，REQUIREMENTS §6 用 PascalCase；DESIGN 阶段需统一映射 |
| OBS-3 | 非连续 tensor 约束未进入 spec boundary/error_code | MED | §5.3 明确 "非连续 tensor: 不支持"，但 spec 无对应 error_code 或 boundary case；建议在 spec 下次修订中补充 |
| OBS-4 | null_input error_code 缺 boundary case | LOW | spec 声明 null_input error_code 但无对应 boundary_condition；ACLNN 框架层可能自动处理，但 spec 完备性建议补充 |
| OBS-5 | tolerance rtol=2.0e-2 vs 默认 4.0e-3 | LOW | spec bf16 容差比 tolerance_defaults.yaml 默认值宽松 5×，但仍在社区标准 MARE < 0.0781 内；Blaze 实测 ≈ 0.002，2% 为合理安全裕量 |

## 问题清单（仅状态=❌时必填）

无 ❌ 级问题。

---

**评审结论**: 13 条 SPEC-* 条款中 6 条 ✓ 通过、7 条 ⚠（其中 5 条为 v1 暂缓条款、2 条为软性建议），0 条 ❌ 硬性失败。按 R4 规则（全 ✓ 或 ⚠ → ✅通过），自审通过，可进入方案设计 + 测试设计阶段。
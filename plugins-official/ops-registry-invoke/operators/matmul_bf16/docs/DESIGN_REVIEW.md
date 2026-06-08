**状态**: ✅通过

**条款总数**: 12 | 通过: 12 | 发现问题(HIGH): 0 | 需关注(MED): 0 | 需关注(LOW): 1

**API 演练记录**:
| API | 文档路径 | 已读配图 | 关键参数推导 | 结论 |
|-----|----------|----------|--------------|------|
| CopyGM2L1 (A: NDExt→NZ) | tensor_api_user_guide.md §3.1 Routing 表 | 无配图（纯 Markdown 表格） | dst=NZ, src=NDExt → CopyGmToCbufMultiND2Nz; bf16 C0=16 ✓ | ✅ 正确 |
| CopyGM2L1 (B: DNExt→ZN) | tensor_api_user_guide.md §3.1 Routing 表 | 同上 | dst=ZN, src=DNExt → CopyGmToCbufMultiDN2Zn; transB=true 默认路径 ✓ | ✅ 正确 |
| CopyGM2L1 (B: NDExt→ZN) | tensor_api_user_guide.md §3.1 Routing 表 | 同上 | dst=ZN, src=NDExt → CopyGmToCbufMultiND2Zn; transB=false 路径 ✓ | ✅ 正确 |
| CopyL12L0A (NZ→NZ) | tensor_api_user_guide.md §3.2 Routing 表 + matmul_block_mmad.h L228-236 | 同上 | dst=NZ, src=NZ, LoadDataTrait{transposed=false} → NORMAL → LoadDataL12L0ANZ2NZ3510; 模板代码使用默认 trait（无 .with()），与 DESIGN §3.3.4 描述语义等效 | ✅ 正确（注：DESIGN 描述显式 .with()，模板代码用默认值，等效但风格不一致——LOW） |
| CopyL12L0B (ZN→ZN, transB=true) | tensor_api_user_guide.md §3.2 + matmul_block_mmad.h L228-244 | 同上 | DESIGN v1.1 §3.3.4 修正后：默认 trait（transposed=false），无 .with() — B L1 恒为 ZN → ZN→ZN NORMAL → LoadDataL12L0BZN2ZN3510；GM→L1 DNExt→ZN 路由已完成列主序→ZN 格式转换，L1→L0B 层无需额外 transpose | ✅ **原 HIGH 问题已修复** |
| CopyL12L0B (ZN→ZN, transB=false) | tensor_api_user_guide.md §3.1/§3.2 + matmul_block_mmad.h L228-244 | 同上 | DESIGN v1.1 §3.4.4 修正后：B L1 恒为 ZN → ZN→ZN NORMAL（默认 trait，无 .with()）→ LoadDataL12L0BZN2ZN3510；GM→L1 NDExt→ZN (CopyGmToCbufMultiND2Zn) 已处理行主序→ZN 转换。原 "NZ→ZN(TRANS)" 描述已删除 | ✅ **原 MED 问题已修复** |
| Mmad (bf16×bf16→fp32 L0C) | tensor_api_user_guide.md §2.5/§3.4 | 同上 | MmadParams{curM, curN, baseK, unitFlag, cmatrixInitVal}; dst=L0C, fm=L0A, filter=L0B, bias=INVALID → Mmad3510 不带 bias ✓ | ✅ 正确 |
| CopyL0C2GM (Fixpipe) | tensor_api_user_guide.md §2.4/§3.3 | 同上 | Copy(MakeCopy(CopyL0C2GM{}), gmC, tensorL0C, FixpipeParams{FINAL_ACCUMULATION}); fp32→bf16 cast 随路 ✓ | ✅ 正确 |
| MakeMemPtr | tensor_api_user_guide.md §2.1 | 同上 | offset 为字节偏移；PITFALL 已标记 ✓ | ✅ 正确 |
| MakeFrameLayout | tensor_api_user_guide.md §2.2 + §1.4 | 同上 | C0 速查表 bf16=16 ✓; BLOCK_CUBE_L0C 恒为 16 ✓; NZ/ZN/NDExt/DNExt Pattern 在 DAV_3510 合法 ✓ | ✅ 正确 |

**问题清单**:
| 条款 ID | 严重度 | 证据(DESIGN位置) | 文档依据 | 修复建议 |
|---------|--------|------------------|----------|----------|
| DESIGN-API-2-STYLE | LOW | §3.3.4 CopyL12L0A 条目：声称 `.with(LoadDataTrait{transposed=false})`，但 §3.3.4 CopyL12L0B 条目已修正为"默认 trait，无 .with()" | matmul_block_mmad.h L228-229：CopyL12L0A/B 均使用 `MakeCopy(CopyL12L0A/B{})` 无 .with()，默认 transposed=false | 统一描述风格：建议 CopyL12L0A 也改为"默认 trait（transposed=false），无 .with()"，与 CopyL12L0B 修正后风格一致。二者语义等效，不影响实现正确性 |

---

## 修复验证摘要

| 原评审条款 | 原严重度 | 修复内容 | DESIGN v1.1 验证结果 |
|-----------|---------|---------|---------------------|
| DESIGN-API-2 | HIGH | CopyL12L0B 修正为 ZN→ZN NORMAL + 默认 trait（transposed=false） | ✅ §3.3.4 CopyL12L0B 条目正确描述 ZN→ZN NORMAL, Routing: LoadDataL12L0BZN2ZN3510；与 tensor_api §3.2 Routing 表和模板代码一致 |
| DESIGN-API-3 | MED | 删除 "NZ→ZN(TRANS)" 描述 | ✅ §3.4.4 全部为 ZN→ZN NORMAL，无 NZ→ZN(TRANS) 描述 |
| DESIGN-SPEC-1a | MED | reference_oracle 映射修正到 §1.2+PLAN | ✅ §8 映射修正为"§1.2 算子功能 + PLAN.md 迭代三精度验证" |
| DESIGN-ALGO-2 | MED | 新增 §5.4 边界条件逐条承接 | ✅ §5.4 含 boundary_conditions[0-5] 和 extreme_inputs[0-2] 逐条表格，每条含 host侧处理/kernel侧行为/ST验证 |
| DESIGN-API-1 | MED | B L1 恒为 ZN 统一描述 | ✅ §3.3.4 和 §3.4.4 统一描述"B L1 恒为 ZN"，§3.4.4 含详细机制说明 |
| DESIGN-TIL-3 | LOW | l0cDB 分支纳入模板划分表 | ✅ §3.1 "运行时分支参数"表含 l0cDB=1/2 说明 |
| DESIGN-BRANCH-1 | LOW | 2D vs 3D 分支显式文档化 | ✅ §3.1 "运行时分支参数"表含 problemShape.b=1/B≥1 说明 |
| DESIGN-SPEC-1b | LOW | numerical_tolerance 度量说明补充 | ✅ §5.4 "精度容差说明"表含逐元素 rtol/atol 与整体 MARE/MERE 层级差异说明；§8 映射含兼容性论证 |

---

## 逐条款评审详情（v1.1 重审）

### DESIGN-ALGO-1: 数学公式语义一致性

**状态**: ✓ 通过

- DESIGN §1.3 公式 `C = A × B` 与 spec `y = np.matmul(x1, x2)` 语义一致 ✓
- L0C 累加类型 fp32 与 spec `dtype_policy.accumulator_dtype = float32` 一致 ✓
- 无 bias 与 spec attributes 无 bias 参数一致 ✓
- transA=false/transB=true 默认配置与 spec attributes 默认值一致 ✓
- formula 引用所有 input name（x1→A, x2→B） ✓

### DESIGN-ALGO-2: 边界条件显式承接

**状态**: ✓ 通过（原 ⚠ MED，已修复）

DESIGN v1.1 §5.4「边界条件与极端输入处理策略」新增逐条承接表格：

| spec case | §5.4 host 侧处理 | §5.4 kernel 侧行为 | §5.4 ST 验证 | 修复确认 |
|-----------|------------------|-------------------|-------------|---------|
| boundary[0]: K维不匹配→报错 | aclnn校验 x1.shape[-1]==x2.shape[-2] → ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec raises_error | ✓ |
| boundary[1]: K=0→报错 | aclnn校验 M/N/K≥16 → ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec raises_error | ✓ |
| boundary[2]: rank=2 GEMM | 默认路径 | problemShape.b=1 | spec matches_oracle | ✓ |
| boundary[3]: rank=3 BMM | aclnn校验 x1.shape[0]==x2.shape[0] | problemShape.b=B | spec matches_oracle | ✓ |
| boundary[4]: batch维不匹配→报错 | aclnn校验 → ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec raises_error | ✓ |
| boundary[5]: M/N<16→报错 | aclnn校验 → ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec raises_error | ✓ |
| extreme[0]: NaN→produces_nan | host不拦截 | 硬件MMAD NaN自然传播 | spec produces_nan | ✓ |
| extreme[1]: 全零→zero_propagation | host不拦截 | 硬件保证 MMAD累加=0 | spec matches_invariant | ✓ |
| extreme[2]: 大K→fp32 accumulator | host不拦截 | L0C fp32累加保证精度 | spec matches_oracle | ✓ |

**附注**：§5.4 host 侧使用 "ACLNN_ERROR_SHAPE_MISMATCH" 对应 spec error_code "shape_mismatch" ✓。spec error_codes 还含 "null_input"（null pointer 输入），该错误由 ACLNN 框架层统一处理（operator-specific 代码不涉及），§5.4 未显式列出但不构成设计缺陷。

### DESIGN-TIL-1: 多核切分均衡

**状态**: ✓ 通过

- M×N 二维 Serpentine 遍历 ✓
- 核数通过 `tilingData.usedCoreNum` 动态获取（对应 `GetBlockDim()`） ✓
- `mCoreNum_ = min(WINDOW_LEN=4, mCnt_)` ✓
- BLOCK_TABLE 均衡调整 ✓

### DESIGN-TIL-2: 内存预算验证

**状态**: ✓ 通过（附注）

- 纯 AIC `__cube__` 算子不使用 UB，DESIGN §3.3.8 显式说明 ✓
- Cube 内存验证表覆盖 L1/L0A/L0B/L0C ✓
- L1 半区容量公式 `(baseM+baseN)×kL1×sizeof(bf16)×L1_BUFFER_NUM ≤ L1_SIZE/2` ✓
- SWAT Tiling 引擎自动保证 L1/L0 预算 ✓
- L0C 预算 `baseM×baseN×sizeof(float)×l0cDB ≤ 256KB` ✓

**附注**：本算子为纯 Cube 算子（AIV 直接 return），UB 容量验证不适用。Cube 内存层次（L1/L0A/L0B/L0C）预算表已提供，等效于传统 Vector 算子的 UB 预算表角色。

### DESIGN-TIL-3: TilingKey 与分支覆盖

**状态**: ✓ 通过（原 ⚠ LOW，已修复）

- Blaze/tensor_api 算子不使用 TilingKey 多实例化模式，仅有 1 个 Kernel 入口 ✓
- transB 分支通过 host 侧 `if (transB)` 选择 LayoutB 实例化 ✓
- **v1.1 新增**：§3.1 "运行时分支参数"表含 l0cDB=1/2 分支说明 ✓
  - l0cDB=1 → FINAL_ACCUMULATION unitFlag + 硬件串行
  - l0cDB=2 → M_FIX/FIX_M 三段显式握手
  - 两套机制不能混用（§4.2 已显式说明）
- **v1.1 新增**：§3.1 "运行时分支参数"表含 2D/3D batch 分支 ✓
  - problemShape.b=1 → 2D GEMM
  - problemShape.b≥2 → 3D BMM
  - 共用同一 Kernel 入口，scheduler 按 batch 维区分

### DESIGN-API-1: CopyGM2L1 参数验证

**状态**: ✓ 通过（原 ✓ 附修正建议，修正已落地）

逐参数演练（对照 tensor_api_user_guide §3.1 + §2.4 + matmul_block_mmad.h）：

| CopyGM2L1 路径 | dst Pattern | src Pattern | Routing 实现 | DESIGN v1.1 描述 | 验证结果 |
|---------------|-------------|-------------|-------------|-----------------|---------|
| A: NDExt→NZ | NZ | NDExt | CopyGmToCbufMultiND2Nz | §3.3.4 ✓ | ✅ |
| B (transB=true): DNExt→ZN | ZN | DNExt | CopyGmToCbufMultiDN2Zn | §3.3.4 ✓ | ✅ |
| B (transB=false): NDExt→ZN | ZN | NDExt | CopyGmToCbufMultiND2Zn | §3.3.4 + §3.4.4 ✓（B L1 恒为 ZN 统一描述已落地） | ✅ |

关键参数：
- `Copy(atom, dst, src)`：dst 在前 ✓
- dst/src Pattern 决定 Routing 派发 ✓
- bf16 C0=16 ✓

### DESIGN-API-2: CopyL12L0A/L0B 参数验证

**状态**: ✓ 通过（原 ❌ HIGH，已修复）

**逐参数演练推导（v1.1 修正后）**：

1. **CopyL12L0A (transA=false)**：
   - DESIGN v1.1 §3.3.4：`.with(LoadDataTrait{transposed=false})` → NZ→NZ NORMAL → LoadDataL12L0ANZ2NZ3510
   - tensor_api §3.2 Routing：NZ→NZ, NORMAL, transposed=false → LoadDataL12L0ANZ2NZ3510 ✓
   - 模板代码 (matmul_block_mmad.h L228)：`MakeCopy(CopyL12L0A{})` 无 .with()，使用默认 transposed=false ✓
   - **结论**：DESIGN 描述语义正确，与 Routing 表和模板代码一致
   - **风格小差异**：DESIGN 描述显式 `.with()`，但模板代码使用默认值（无 .with()）；与已修正的 CopyL12L0B 描述风格（"默认 trait，无 .with()"）不一致 → LOW 观察项，不影响正确性

2. **CopyL12L0B (transB=true)** — **✅ 修复确认**：
   - DESIGN v1.1 §3.3.4：默认 trait（transposed=false），无 .with() — B L1 恒为 ZN → ZN→ZN NORMAL → Routing: LoadDataL12L0BZN2ZN3510；GM→L1 路由（DNExt→ZN / NDExt→ZN）已完成格式转换，L1→L0B 层无需额外 transpose
   - tensor_api §3.2 Routing 表验证：ZN→ZN 仅支持 NORMAL (transposed=false) → LoadDataL12L0BZN2ZN3510 ✓
   - 模板代码 (matmul_block_mmad.h L229)：`MakeCopy(CopyL12L0B{})` 无 .with() ✓
   - B L1 恒为 ZN (L114-115: `MakeLayoutBL1 = FrameLayoutFormat<ZNLayoutPtn, Int<BLOCK_CUBE>>`) ✓
   - **结论**：DESIGN v1.1 描述与 Routing 表和模板代码完全一致 ✓

3. **CopyL12L0B (transB=false)** — **✅ 修复确认**：
   - DESIGN v1.1 §3.4.4：B L1 恒为 ZN → ZN→ZN NORMAL（默认 trait，无 .with()）→ Routing: LoadDataL12L0BZN2ZN3510
   - 原 "NZ→ZN(TRANS)" 描述已删除 ✓
   - §3.4.4 含完整机制说明："GM→L1 路由已完成格式转换，L1→L0B 层无需额外 transpose" ✓
   - GM→L1 NDExt→ZN (CopyGmToCbufMultiND2Zn) 已处理行主序→ZN 转换 ✓
   - **结论**：DESIGN v1.1 描述正确 ✓

### DESIGN-API-3: Mmad / CopyL0C2GM 参数验证

**状态**: ✓ 通过

逐参数演练：

1. **Mmad**：
   - DESIGN 声称：MmadParams{curM, curN, baseK, unitFlag, cmatrixInitVal} ✓
   - tensor_api §2.5 签名：MmadParams{m, n, k, unitFlag, cmatrixInitVal} ✓
   - cmatrixInitVal 时序：首拍 `(iter0==0 && iter1==0)` → true ✓
   - unitFlag：末次 K 迭代 → FINAL_ACCUMULATION=3 ✓
   - 不带 bias：dst=L0C, fm=L0A, filter=L0B, bias=INVALID → Mmad3510 ✓

2. **CopyL0C2GM (Fixpipe)**：
   - DESIGN 声称：Copy(MakeCopy(CopyL0C2GM{}), gmC, tensorL0C, FixpipeParams{FINAL_ACCUMULATION}) ✓
   - tensor_api §2.4 签名：Copy(atom, dst, src, fixpipeParams) ✓
   - fp32→bf16 cast 随路完成 ✓
   - BLOCK_CUBE_L0C=16 恒硬编码 ✓（PITFALL 已标记）

### DESIGN-BRANCH-1: 分支场景覆盖表

**状态**: ✓ 通过（原 ⚠ LOW，已修复）

- §3.1 模板划分表覆盖 transB=true (DNExt) / transB=false (NDExt) ✓
- transA=true 显式标注为不支持（launcher throw） ✓
- **v1.1 新增**：§3.1 "运行时分支参数"表含 l0cDB=1/2 分支 ✓
- **v1.1 新增**：§3.1 "运行时分支参数"表含 2D/3D (problemShape.b) 分支 ✓

### DESIGN-REQ-1: 需求承接核查

**状态**: ✓ 通过

REQUIREMENTS §4 每条规格的承接路径：

| REQUIREMENTS §4 规格 | DESIGN 承接位置 | 状态 |
|---------------------|----------------|------|
| §4.1 算子名称 matmul_bf16 | §1.1 基本信息 | ✓ |
| §4.1 数学公式 C=A×B | §1.3 数学公式 | ✓ |
| §4.2 输入 x1 (M,K)/(B,M,K) BF16 ND | §1.3 + §3.3.4 API | ✓ |
| §4.2 输入 x2 (K,N)/(B,K,N) BF16 DN | §1.3 + §3.3.4 API | ✓ |
| §4.2 输出 y (M,N)/(B,M,N) BF16 ND | §1.3 + §2.3 运行视图 | ✓ |
| §4.3 bfloat16 only | §1.1 支持数据类型 | ✓ |
| §4.4 bf16 精度 (MERE<0.00781) | §5.4 精度容差 + §8 spec 映射 + PLAN 精度验证 | ✓ |

**附注**：DESIGN §9 需求追溯表覆盖 REQUIREMENTS 全部章节 ✓

### DESIGN-SPEC-1: spec.yaml 一致性映射

**状态**: ✓ 通过（原 ⚠ MED，已修复）

DESIGN v1.1 §8 包含「spec.yaml 一致性映射」章节 ✓。逐项核对：

| spec 字段 | DESIGN v1.1 映射 | 一致性 | 修复确认 |
|-----------|-----------------|--------|---------|
| op.category=contraction | §1.1 算子类别=Contraction | ✓ | — |
| op.paradigms=[Contraction] | §1.1 算子范式=Cube | ✓ | Cube 为实现术语，Contraction 为范式标准术语 |
| supported_chips=[Ascend950PR,Ascend950DT] | §1.1 目标芯片 | ✓ | — |
| inputs[0].x1 dtype=[bf16] | §1.3 + §3.3.3 AType=bfloat16_t | ✓ | — |
| inputs[1].x2 dtype=[bf16] | §1.3 + §3.3.3 BType=bfloat16_t | ✓ | — |
| attributes transpose_a=false | §3.1 transA=false 锁定 | ✓ | — |
| attributes transpose_b=true | §3.1 transB=true 默认 DNExt | ✓ | — |
| outputs[0].y shape_rule/dtype_rule | §1.3 + §2.3 | ✓ | — |
| dtype_policy.supported_combinations | §1.1 + §3.3.3 | ✓ | — |
| dtype_policy.accumulator_dtype=float32 | §1.1 L0C累加=float32 | ✓ | — |
| broadcast=no_broadcast | §1.3 不支持广播 | ✓ | — |
| math_semantics.formula | §1.3 C=A×B | ✓ | — |
| **math_semantics.reference_oracle** | **§1.2 算子功能 + PLAN.md 迭代三精度验证** | **✓** | **原"§4.4"映射不存在章节，已修正** |
| math_semantics.invariants.zero_propagation | §5.4 extreme[1] 逐条承接 | ✓ | — |
| numerical_stability.fp32_accumulator | §1.1 + §3.3.7 | ✓ | — |
| **numerical_tolerance.bf16={rtol:2e-2,atol:2e-2}** | **§5.4 精度容差说明 + §8 映射含兼容性论证** | **✓** | **原度量差异未说明，已补充：spec rtol=2e-2 为逐元素最大相对容差(metric=max_relative)，MARE=0.0781 为 REQUIREMENTS 整体最大相对误差阈值；二者层级不同但兼容** |
| **boundary_conditions[0-5]** | **§5.4 边界条件逐条承接表格** | **✓** | **原泛指"ST覆盖"，已逐条显式承接** |
| **extreme_inputs[0-2]** | **§5.4 极端输入逐条承接表格** | **✓** | **原泛指"ST覆盖"，已逐条显式承接** |
| determinism.required=true | §1.1 + §4.1 | ✓ | — |

**5 个最易误用字段核查**：
1. `dtype_policy.supported_combinations` → ✓ 仅 bf16 单组合，显式枚举
2. `outputs[].shape_rule` → ✓ numpy_expr 与 DESIGN §1.3 一致
3. `numerical_tolerance.per_dtype` → ✓ §5.4 含完整度量说明（逐元素 rtol vs 整体 MARE 层级差异）
4. `boundary_conditions[]` → ✓ §5.4 逐条承接（6 case 含 host/kernel/ST 三列）
5. `extreme_inputs[]` → ✓ §5.4 逐条承接（3 case 含 host/kernel/ST 三列）

### DESIGN-PERF-1: 流水线与 DoubleBuffer 论证

**状态**: ✓ 通过

- 三级 ping-pong 流水设计完整 ✓：
  - L1: L1_BUFFER_NUM=2, MTE1↔MTE2 ✓
  - L0A/L0B: 隐式 ping-pong, M↔MTE1 ✓
  - L0C: l0cDB∈{1,2}, Fixpipe 内部 ✓
- DoubleBuffer 论证：L1 双缓冲提升 MTE2/CUBE overlap ✓
- L0C 两套同步机制不混用 ✓（§4.2 显式说明）
- PITFALL 标记完整 ✓：
  - MakeMemPtr<L1,T> offset 必须字节偏移 ✓
  - HALF_L0C_SIZE 不能除 sizeof(L0CType) ✓
  - BLOCK_CUBE_L0C 恒为 16 ✓
  - cmatrixInitVal 首拍=true ✓
- 未来优化方向合理 ✓（A_FULL_LOAD, L1 stage 4）

---

## 评审结论

DESIGN v1.1 已完整修复原评审全部 8 项问题（1 HIGH + 4 MED + 3 LOW）。核心 HIGH 问题（CopyL12L0B Routing 描述与 tensor_api Routing 表及模板代码不一致）已修正为正确描述（ZN→ZN NORMAL + 默认 trait + B L1 恒为 ZN），经文档（tensor_api §3.2 Routing 表）和代码（matmul_block_mmad.h L114-115, L228-229）双重验证确认一致。

新增 §5.4「边界条件与极端输入处理策略」逐条承接 spec.yaml 全部 6 个 boundary_condition 和 3 个 extreme_input，含 host 侧校验逻辑、kernel 侧行为、ST 验证三列，彻底解决了原评审 DESIGN-ALGO-2 和 DESIGN-SPEC-1 的泛指问题。

§3.1 新增「运行时分支参数」表覆盖 l0cDB 和 2D/3D 分支，解决了原评审 DESIGN-TIL-3 和 DESIGN-BRANCH-1 的缺失问题。

§8 spec.yaml 一致性映射中 reference_oracle、boundary_conditions、extreme_inputs、numerical_tolerance 四项映射均修正到位。

**唯一残留观察**（LOW，不阻塞）：§3.3.4 CopyL12L0A 条目描述风格（显式 `.with(LoadDataTrait{transposed=false})`）与已修正的 CopyL12L0B 条目风格（"默认 trait，无 .with()"）不一致，二者语义等效但描述风格不同。建议开发阶段统一为后者风格以保持一致性。

按强制规则 C3（必须输出状态字段），判定 **✅通过**。
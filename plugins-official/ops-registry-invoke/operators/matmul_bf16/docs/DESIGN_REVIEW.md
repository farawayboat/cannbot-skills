# matmul_bf16 方案评审报告

**状态**: ❌失败

**条款总数**: 12 | 通过: 11 | 发现问题(HIGH): 1 | 需关注(MED): 0

---

## API 演练记录

| API | 文档路径 | 已读配图 | 关键参数推导 | 结论 |
|-----|----------|----------|--------------|------|
| `CopyGM2L1` (A: NDExt→NZ) | `tensor_api_user_guide.md` §2.4 + §3.1 routing 表 | 无配图（纯文本文档） | dst=NZLayoutPtn, src=NDExtLayoutPtn → routing: `CopyGmToCbufMultiND2Nz`；A 行主序 GM→NZ 分形 L1，transA=false 场景 | ✅ 正确；routing 表 §3.1 确认该组合合法 |
| `CopyGM2L1` (B: DNExt→ZN) | `tensor_api_user_guide.md` §2.4 + §3.1 routing 表 | 无配图 | dst=ZNLayoutPtn, src=DNExtLayoutPtn → routing: `CopyGmToCbufMultiDN2Zn`；B 列主序 GM→ZN 分形 L1，**随路完成转置格式转换**（routing 表注释 "B 转置入口"） | ✅ 正确；转置在 GM→L1 层完成 |
| `CopyL12L0A` (A: NZ→NZ NORMAL) | `tensor_api_user_guide.md` §2.4 + §3.2 routing 表 | 无配图 | dst=NZ, src=NZ, CopyMode=NORMAL → `LoadDataL12L0ANZ2NZ3510`；transposed=false | ✅ 正确；A 不转置，L1→L0A 无需 trait |
| `CopyL12L0B` (B: ZN→ZN) | `tensor_api_user_guide.md` §2.4 + §3.2 routing 表 | 无配图 | **DESIGN 声称**: dst=ZN, src=ZN, transposed=true → routing TRANS 系；**实际 routing 表**: ZN→ZN 仅存在 NORMAL 模式（transposed=false），TRANS 模式要求 src=NZ（即 NZ→ZN 组合）；参考模板代码 `matmul_block_mmad.h` 使用 `MakeCopy(CopyL12L0B{})` **不带任何 LoadDataTrait**，routing 为 ZN→ZN NORMAL | ❌ DESIGN §3.5 的 routing 描述与官方 routing 表 + 参考模板代码不一致；正确实现应为不带 trait 的 ZN→ZN NORMAL |
| `Mmad` (不带 bias) | `tensor_api_user_guide.md` §2.5 + §3.4 routing 表 | 无配图 | dst=L0C, fm=L0A, filter=L0B, bias=INVALID → `Mmad3510`；cmatrixInitVal=(iter0==0 && iter1==0)；unitFlag 末次=FINAL_ACCUMULATION(3) | ✅ 正确；bf16 输入 + fp32 L0C 累加合法 |
| `CopyL0C2GM` (Fixpipe) | `tensor_api_user_guide.md` §2.4 + §3.3 | 无配图 | Fixpipe fp32→bf16 cast + ND 写回；FixpipeParams{FINAL_ACCUMULATION} 为末次写回标志；dst 在前 | ✅ 正确 |
| `MakeMemPtr` | `tensor_api_user_guide.md` §2.1 | 无配图 | offset 为字节偏移；HALF_L0C_SIZE = L0C_SIZE / 2（不能再除 sizeof(L0CType)） | ✅ 正确；DESIGN §3.8 严格遵循 |
| `MakeFrameLayout` | `tensor_api_user_guide.md` §2.2 | 无配图 | NDExt/DNExt/NZ/ZN LayoutPattern 在 DAV_3510 routing 表注册；bf16 C0=16 | ✅ 正确 |
| `MakeTensor` + Slice | `tensor_api_user_guide.md` §2.3 | 无配图 | Slice(coord, shape) 自动夹断，可安全切尾块 | ✅ 正确 |
| `DNExtLayoutPtn` | `tensor_api_user_guide.md` §1.3 + §5 | 无配图 | DNExt = "Extended/外层"，用于 GM 外部入口的"双层嵌套" shape；TagToTrans<DNExt>=true；GM shape 语义：host 视角 (N, K)，device 视角 (K, N) = B^T | ✅ 正确 |
| `TagToTrans` | `layout_utils.h` + `tensor_api_user_guide.md` §5 | 无配图 | NDExt→false, DNExt→true | ✅ 正确 |
| `BLOCK_CUBE` / `BLOCK_CUBE_L0C` | `matmul_pattern.md` §2 + `tensor_api_user_guide.md` §1.4 | 无配图 | bf16 BLOCK_CUBE=16；BLOCK_CUBE_L0C 恒硬编码 16（禁止用 32/sizeof(L0CType) 推导） | ✅ 正确；DESIGN §3.3 + §3.5 均硬编码 16 |
| `MatmulTilingSwat` | `matmul_basic.md` §1 + `matmul_custom.cpp` host 侧 | 无配图 | 输出 baseM/baseN/baseK/kL1/usedCoreNum/l0cDB 等；kL1 = baseK × stepK；(baseM+baseN)·kL1·sizeof(bf16)·2 ≤ L1_SIZE | ✅ 正确 |

---

## 条款级评审

### DESIGN-ALGO-1: 数学公式语义一致

**状态**: ✓ PASS

| 检查点 | 证据 |
|--------|------|
| 公式与 spec.yaml 一致 | DESIGN §1.3 `C[m,n] = Σ_k A[m,k] · B[n,k]` = spec.yaml `math_semantics.formula: C = A @ B^T` ✓ |
| L0C 累加语义明确 | DESIGN §1.3 "bf16 输入 → fp32 L0C 累加 → Fixpipe cast bf16 输出" = spec.yaml `dtype_policy.accumulator_dtype: float32` ✓ |
| 参考实现匹配 | DESIGN §1.3 golden `A.float() @ B.T.float()` = spec.yaml `reference_oracle: torch.matmul` ✓ |

### DESIGN-ALGO-2: 边界条件显式承接

**状态**: ✓ PASS

| spec boundary/extreme | DESIGN 承接 | 说明 |
|----------------------|-------------|------|
| K 维不匹配 → raises_error(shape_mismatch) | §5.2 精度风险 + §7 迭代三 | ACLNN 校验拦截 ✓ |
| K=0 → raises_error(shape_mismatch) | §7 迭代三 | 不支持空内积 ✓ |
| transA=true → raises_error(attribute_value_out_of_range) | §3.1 + §5.2 | ACLNN 校验返回 ACLNN_ERR_PARAM_INVALID ✓ |
| transB=false → raises_error(attribute_value_out_of_range) | §3.1 + §5.2 | ACLNN 校验返回 ACLNN_ERR_PARAM_INVALID ✓ |
| 标准 matmul → matches_oracle | §3.7 数据流 | K 循环累加 + Fixpipe 写回 ✓ |
| 非 bf16 dtype → raises_error(dtype_not_supported) | §3.3 dtype 映射 | ACLNN 校验 ✓ |
| 含 NaN → produces_nan | §7 迭代三 | ST 测试覆盖 ✓ |
| 全零 → matches_invariant(zero_propagation) | §7 迭代三 | ST 测试覆盖 ✓ |
| 大 K bf16 → matches_oracle | §7 迭代三 | fp32 L0C 累加验证 ✓ |
| 非连续 tensor | REQUIREMENTS §5.3 "支持（通过 stride 信息处理）" | DESIGN §2.1 Slice 切分天然支持 stride ✓ |

### DESIGN-TIL-1: 多核切分均衡

**状态**: ✓ PASS

| 检查点 | 证据 |
|--------|------|
| Serpentine 调度确保负载均衡 | DESIGN §4.1 "偶数行 N 正向，奇数行 N 反向，相邻行复用 B 侧 L1" ✓ |
| usedCoreNum 动态获取 | DESIGN §4.1 `usedCoreNum = min(aicNum, ceil(m/baseM) × ceil(n/baseN))` + "GetBlockDim() 动态获取，禁止硬编码" ✓ |
| MatmulTilingSwat 自动适配 | DESIGN §3.1 "SWAT 流式切分，自动适配不同 shape" ✓ |

### DESIGN-TIL-2: UB/L1/L0 预算 ≤ 可用容量且显式列表

**状态**: ✓ PASS (UB N/A)

> 纯 AIC 模板不使用 UB（DESIGN §3.8 "纯 AIC 模板不使用"），无需 UB 预算表。

| 内存区域 | 容量 | DESIGN 预算 | 验证 |
|---------|------|------------|------|
| L1 | 512 KB | `(baseM+baseN) × kL1 × 2 ≤ 262144`（每半区） | ✓ 典型 256×256×128: 131072 ≤ 262144 |
| L0A | 64 KB | `baseM × baseK × sizeof(bf16) × 2 ≤ 64KB`（隐式 ping-pong） | ✓ |
| L0B | 64 KB | `baseN × baseK × sizeof(bf16) × 2 ≤ 64KB`（隐式 ping-pong） | ✓ |
| L0C | 256 KB | `baseM × baseN × sizeof(fp32) × dbL0c ≤ 256KB` | ✓ 典型 256×256 单缓冲 = 256KB，dbL0c=1 |
| UB | 248 KB | 不使用（纯 AIC） | ✓ N/A |
| BT | 4 KB | 不使用（无 bias） | ✓ N/A |

**关键陷阱验证**:
- HALF_L0C_SIZE = L0C_SIZE / 2，不再除 sizeof(L0CType) ✓（DESIGN §3.8 显式标注）
- BLOCK_CUBE_L0C 恒硬编码 16 ✓（DESIGN §3.3 + §3.5 均标注）

### DESIGN-TIL-3: TilingKey 与分支一一对应

**状态**: ✓ PASS

| 检查点 | 证据 |
|--------|------|
| 当前版本仅单一组合 | DESIGN §3.1 "当前版本仅支持单一 (transA=false, transB=true) 组合，无需多 TilingKey 分支" ✓ |
| 无 dtype 分支 | 仅 bfloat16 一种 dtype ✓ |
| MatmulTilingSwat 自动适配所有 shape | DESIGN §3.1 + §3.2 ✓ |

### DESIGN-API-1: CopyGM2L1 参数演练

**状态**: ✓ PASS

| API | dst 在前 | 参数单位 | 取值范围 | 平台支持 |
|-----|---------|---------|---------|---------|
| `Copy(CopyGM2L1{}, tensorAL1, gmBlockA)` | ✓ dst=NZLayoutPtn L1 在前 | Layout shape 为元素数 | Slice 自动夹断 | DAV_3510 routing 表 `CopyGmToCbufMultiND2Nz` ✓ |
| `Copy(CopyGM2L1{}, tensorBL1, gmBlockB)` | ✓ dst=ZNLayoutPtn L1 在前 | Layout shape 为元素数 | Slice 自动夹断 | DAV_3510 routing 表 `CopyGmToCbufMultiDN2Zn` ✓ |

> **关键发现**: B 的 GM→L1 转换 `DNExt→ZN`（routing: `CopyGmToCbufMultiDN2Zn`）**随路完成列主序到 ZN 分形的格式转换，这即是 transB=true 的物理转置实现**。routing 表注释为 "B 转置入口"。后续 L1→L0B 不需要额外 transposition trait。

### DESIGN-API-2: CopyL12L0A/L0B 参数演练

**状态**: ❌ FAIL (HIGH)

**L1→L0A**:
| API | 参数 | routing | 结论 |
|-----|------|---------|------|
| `Copy(CopyL12L0A{}, tensorAL0, tensorBlockAL1)` | dst=NZ, src=NZ, 无 trait → NORMAL | `LoadDataL12L0ANZ2NZ3510` (transposed=false) | ✅ 正确；A 不转置 |

**L1→L0B** — **关键问题**:

| DESIGN 声称 | 官方 routing 表 | 参考模板代码 | 结论 |
|-------------|----------------|-------------|------|
| `Copy(CopyL12L0B{}).with(LoadDataTrait{transposed=true})`；dst=ZN, src=ZN, transposed=true → routing: TRANS 系 (`LoadDataL12L0BZN2ZN3510` trans 变体) | §3.2 routing 表：L0B 端 **ZN→ZN 仅存在 NORMAL 模式**（transposed=false）；**TRANS 模式要求 src=NZ**（即 NZ→ZN 组合，routing: `LoadDataL12L0BNZ2ZN3510`） | `matmul_block_mmad.h` line 229: `auto copyL12L0B = AscendC::Te::MakeCopy(AscendC::Te::CopyL12L0B{});` **不带任何 LoadDataTrait**；L1 B Layout=ZN, L0B Layout=ZN → routing ZN→ZN NORMAL | ❌ DESIGN §3.5 的 routing 描述 **与官方 routing 表 + 参考模板代码不一致** |

**根因分析**: transB=true 的物理转置已在 GM→L1 层由 `CopyGmToCbufMultiDN2Zn`（DNExt→ZN）完成。L1 中 B 数据已是 ZN 分形格式的转置数据，L1→L0B 只需 ZN→ZN NORMAL 拷贝，无需额外 `LoadDataTrait{transposed=true}`。若按 DESIGN 声称实现（ZN→ZN + transposed=true），routing 表查找将失败或派发到错误实现。

**影响**: 开发者若按 DESIGN §3.5 实现将导致编译期 routing static_assert 报错（`data format not supported`）或运行时数据错乱。

### DESIGN-API-3: Mmad / CopyL0C2GM 参数演练

**状态**: ✓ PASS

| API | 参数推导 | 结论 |
|-----|---------|------|
| `Mmad(MmadAtom<...>{}.with(params), tensorL0C, tensorAL0, tensorBL0)` | dst=L0C, fm=L0A, filter=L0B, bias=INVALID → `Mmad3510`（不带 bias）；cmatrixInitVal=(iter0==0&&iter1==0)；unitFlag 末次=FINAL_ACCUMULATION(3) | ✅ 正确 |
| `Copy(MakeCopy(CopyL0C2GM{}), gmC, tensorL0C, FixpipeParams{FINAL_ACCUMULATION})` | Fixpipe fp32→bf16 cast + ND 写回；dst 在前 | ✅ 正确 |

**关键常量验证**:
- BLOCK_CUBE = 16（bf16） ✓
- BLOCK_CUBE_L0C = 16（恒硬编码，禁止 32/sizeof 推导） ✓
- MmadParams 字段顺序: {m, n, k, unitFlag, cmatrixInitVal} ✓（与 `tensor_api_user_guide.md` §2.5 一致）

### DESIGN-BRANCH-1: 分支场景覆盖表完备

**状态**: ✓ PASS

| 检查点 | 证据 |
|--------|------|
| 单一模板覆盖所有当前场景 | DESIGN §3.1 "仅支持 (transA=false, transB=true)" ✓ |
| ACLNN 校验非法组合 | DESIGN §5.2 "ACLNN 接口层校验 transA/transB/dtype/shape" ✓ |
| 无 dtype 分支缺失 | 仅 bfloat16 ✓ |

### DESIGN-REQ-1: REQUIREMENTS §4 每条规格均被承接

**状态**: ✓ PASS

| REQUIREMENTS §4 规格 | DESIGN 承接位置 | 一致性 |
|----------------------|----------------|--------|
| bf16 输入/输出 | §3.3 dtype 映射 (AType/BType/CType=bfloat16_t) | ✓ |
| transA=false, transB=true 限定 | §3.1 模板划分 + §3.3 Layout (layoutA=NDExt, LayoutB=DNExt) | ✓ |
| A=[M,K], B=[N,K] shape | §3.2 TilingData + §3.7 数据流 | ✓ |
| C=[M,N] bf16 输出 | §1.2 算子功能 + §3.3 dtype 映射 | ✓ |
| 无 bias | §3.5 API 映射 (Mmad 无 bias 参数) | ✓ |
| L0C fp32 累加 | §3.3 (L0CType=float) + §3.5 (MMAD fp32 累加) | ✓ |
| MERE < 0.00781 / MARE < 0.0781 | §5.2 + §8 spec 一致性映射 | ✓ |

### DESIGN-SPEC-1: spec.yaml 一致性映射

**状态**: ✓ PASS

> DESIGN §8 包含「spec.yaml 一致性映射」章节，逐项列出 spec-owned 字段在 DESIGN 中的承接位置。

| 易误用 5 字段 | spec.yaml 值 | DESIGN 承接 | 一致性 |
|--------------|-------------|-------------|--------|
| `dtype_policy.supported_combinations` | {a:bf16, b:bf16} → {c:bf16} | §3.3 AType/BType/CType 全 bfloat16_t | ✓ |
| `outputs[].shape_rule` | c.shape=(a.shape[0], b.shape[0])=[M,N] | §1.2 "输出 C shape [M, N]" | ✓ |
| `numerical_tolerance.per_dtype` | bf16 {rtol:7.81e-3, atol:7.81e-3, metric:max_relative} | §5.2 "MERE < 0.00781 + MARE < 0.0781 双门" | ✓ rtol=MERE threshold；MARE 为 ST 聚合指标 |
| `boundary_conditions[]` | 6 case (K mismatch / K=0 / transA=true / transB=false / standard matmul / non-bf16) | §5.2 + §7 迭代三全覆盖 | ✓ |
| `extreme_inputs[]` | 3 case (NaN / 全零 / 大K) | §7 迭代三全覆盖 | ✓ |

**其余 spec-owned 字段**:
- `op.category: contraction` → §1.1 ✓
- `op.paradigms: [Contraction]` → §1.1 ✓
- `op.platform_constraints.supported_chips: [Ascend950PR, Ascend950DT]` → §1.1 ✓
- `math_semantics.formula` → §1.3 ✓
- `math_semantics.reference_oracle` → §1.3 ✓
- `numerical_stability.techniques: fp32_accumulator (AP-007)` → §3.3 + §3.5 ✓
- `determinism.required: true` → §4.1 ✓
- `broadcast.kind: explicit (no_broadcast)` → §1.2 ✓

### DESIGN-PERF-1: 流水线拆分与 DoubleBuffer 论证

**状态**: ✓ PASS

| 检查点 | 证据 |
|--------|------|
| L1 双缓冲 (L1_BUFFER_NUM=2) | DESIGN §3.4 三级 ping-pong 机制 + §4.2 流水线设计 ✓ |
| L0 隐式 ping-pong | DESIGN §3.4 "L0A/L0B 隐式 ping-pong (M↔MTE1)" ✓ |
| L0C 单/双缓冲可选 | DESIGN §3.4 "l0cDB ∈ {1, 2}" ✓ |
| 性能预留论证 | DESIGN §4.2 "L1 stage 可从 2 扩展到 4" + "A_FULL_LOAD_MODE 预留" ✓ |

---

## 问题清单

| 条款 ID | 严重度 | 证据(DESIGN位置) | 文档依据 | 修复建议 |
|---------|--------|------------------|----------|----------|
| DESIGN-API-2 | HIGH | §3.5 API 映射方案："L1→L0B 加载 B \| `Copy(CopyL12L0B{}).with(LoadDataTrait{transposed=true})` \| dst=ZN, src=ZN, transposed=true → routing: TRANS 系 (`LoadDataL12L0BZN2ZN3510` trans 变体)" | `tensor_api_user_guide.md` §3.2 routing 表：L0B 端 ZN→ZN 仅存在 NORMAL 模式（transposed=false）；TRANS 模式要求 src=NZ（NZ→ZN 组合）。`matmul_block_mmad.h` line 229 使用 `MakeCopy(CopyL12L0B{})` 不带 LoadDataTrait | **修复 §3.5 L1→L0B 行**：移除 `LoadDataTrait{transposed=true}`，改为 `Copy(CopyL12L0B{})`；routing 描述改为 "dst=ZN, src=ZN, transposed=false → routing: NORMAL (`LoadDataL12L0BZN2ZN3510`)"；补充说明 "transB=true 的物理转置由 GM→L1 层 DNExt→ZN 格式转换（`CopyGmToCbufMultiDN2Zn`）完成，L1→L0B 层无需额外 transposition trait"。同步修正 §3.3 Layout 说明中关于 B L1→L0B 转置的描述 |

---

## 补充说明

### 1. UB 预算表（规则 C4 判定）

纯 AIC 模板 (`__aicore__ __cube__`) 不使用 UB（AIV 端直接 return），DESIGN §3.8 显式标注 "UB | 248 KB | Vector 工作区 | 纯 AIC 模板不使用"。L1/L0A/L0B/L0C 预算已在 §3.8 显式列表并通过容量验证。**UB 预算表缺失不构成 ❌ 判定**。

### 2. GM B tensor shape 语义

DESIGN §3.3 称 "GM shape (N,K)，device 视图 (K,N) = B^T"。参考模板 `matmul_kernel.h` 中 GM B tensor 构造为 `MakeLayoutB{}(K, N)`，即 device 侧 tensor_api 逻辑 shape 为 (K, N)。host 文件存储 (N, K) 列主序数据，DNExtLayoutPtn 正确解释该存储顺序。描述语义正确，但建议开发阶段明确注释 "MakeFrameLayout<DNExtLayoutPtn>(K, N) 构造逻辑 shape，对应 host (N, K) 物理存储"。

### 3. cmatrixInitVal 与 unitFlag

DESIGN §3.4 + §3.7 严格遵循 `(iter0==0 && iter1==0)` → true / `FINAL_ACCUMULATION` 末次写回公式，与 `tensor_api_user_guide.md` §2.5 + `matmul_pattern.md` §4.1 一致。无问题。

### 4. B_FULL_LOAD_MODE 不可用

DESIGN §3.1 正确注明 "B_FULL_LOAD_MODE 不可用"，与 `matmul_pattern.md` §0 NOTE 一致。无问题。

---

*方案评审报告版本: v1.0 | 生成时间: 2026-06-05 | 执行者: Architect Agent (scene: design-review)*
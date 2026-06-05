# matmul_bf16 需求文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本：需求分析 | 2026-06-05 | Architect |

## 1. 需求背景

- **需求来源**: 基于 Ascend950 (DAV_3510) 的 BF16 Matmul 算子开发需求，利用 Blaze（tensor_api）路径实现高性能矩阵乘法，输入输出均为 bfloat16，无 bias
- **基线对齐**:
  - [x] 框架 API（PyTorch `torch.matmul`，版本: 2.x）
  - [ ] 论文公式
  - [ ] 用户给定公式

**基线对齐说明**: 本算子对标 PyTorch `torch.matmul` 的数学语义，即标准矩阵乘法 `C = A @ B`。在 Ascend C 实现中，采用 Blaze tensor_api 路径，L0C 累加精度为 fp32，最终通过 Fixpipe cast 到 bf16 输出。

## 2. 运行环境

- **服务器型号**: Atlas A5 推理系列 / Atlas A5 训练系列
- **芯片号**: Ascend950PR / Ascend950DT
- **编译宏架构**: DAV_3510 (`__NPU_ARCH__ = 3510`)
- **CANN 版本**: 9.0.0
- **ASCEND_HOME_PATH**: /home/y00949561/Ascend/cann-9.0.0
- **获取CANN环境命令**: `source /home/y00949561/Ascend/cann/set_env.sh`

**DAV_3510 关键硬件参数**:
| 参数 | 值 | 说明 |
|------|:---:|------|
| L1 | 512 KB | A/B 入口缓冲 |
| L0A / L0B | 64 KB | Cube 左/右矩阵操作数 |
| L0C | 256 KB | Cube 累加输出 |
| UB | 248 KB | Vector 工作区 |
| BT | 4 KB | Bias Table |
| Cube MAC 阵列 | 16×16×16 | 一周期完成 4096 MAC |
| 核心类型 | CubeCore + VectorCore | Cube:Vector = 1:2 |
| 稀疏 4:2 | 不支持 | DAV_3510 不支持 4:2 稀疏 |

> **重要**: 硬件参数需通过 `PlatformAscendC` 接口运行时获取，禁止硬编码。

## 3. 调用方式

| 调用方式 | 是否支持 |
|---------|---------|
| ACLNN 调用 | ✓ |
| GE IR 构图 | ✓ |
| torch_npu 单算子 | ✗ |
| torch.compile 入图 | ✗ |
| GE 图模式-静态 shape | ✗ |
| GE 图模式-动态 shape | ✗ |

## 4. 算子规格

### 4.1 基本信息

- **算子名称**: matmul_bf16
- **数学公式**: `C = A × B`（标准矩阵乘法，支持 transA/transB 转置标志）
  - 当 `transA=false, transB=false`: `C[m,n] = Σ_k A[m,k] · B[k,n]`
  - 当 `transA=true, transB=false`: `C[m,n] = Σ_k A[k,m] · B[k,n]`
  - 当 `transA=false, transB=true`: `C[m,n] = Σ_k A[m,k] · B[n,k]`
  - 当 `transA=true, transB=true`: `C[m,n] = Σ_k A[k,m] · B[n,k]`
- **仓规划**: Blaze（tensor_api）路径，纯 AIC 模板
- **算子类别**: Cube/MatMul
- **算子范式**: AIC（纯 Cube 计算）

### 4.2 输入输出规格

#### 输入

| 名称 | shape | dtype | 说明 |
|------|-------|-------|------|
| A | `[M, K]` 或 `[K, M]`（取决于 transA） | bfloat16 | 左矩阵，对应公式中的 A |
| B | `[K, N]` 或 `[N, K]`（取决于 transB） | bfloat16 | 右矩阵，对应公式中的 B |

#### 属性

| 名称 | 类型 | 默认值 | 说明 |
|------|------|-------|------|
| transA | bool | false | 是否对 A 进行转置 |
| transB | bool | false | 是否对 B 进行转置 |

#### 输出

| 名称 | shape | dtype | 说明 |
|------|-------|-------|------|
| C | `[M, N]` | bfloat16 | 输出矩阵，对应公式中的 C |

**shape 推导规则**:
- `M = A.shape[0]`（transA=false）或 `A.shape[1]`（transA=true）
- `K = A.shape[1]`（transA=false）或 `A.shape[0]`（transA=true）
- `N = B.shape[1]`（transB=false）或 `B.shape[0]`（transB=true）
- `C.shape = [M, N]`
- **约束**: A 和 B 的 K 维必须相等

### 4.3 数据类型支持

- [ ] fp16
- [ ] fp32
- [x] bfloat16
- [ ] int8
- [ ] fp8_e4m3
- [ ] fp8_e5m2

**dtype 推导规则**: 输入 A、B 的 dtype 必须同为 bfloat16，输出 C 的 dtype 为 bfloat16。L0C 累加精度为 float32。

### 4.4 精度要求

**精度标准**: 浮点计算类社区标准

| 输出 dtype | Threshold | MERE 要求 | MARE 要求 |
|-----------|-----------|----------|----------|
| bfloat16 | 2^-7 ≈ 0.00781 | MERE < 0.00781 | MARE < 0.0781 (10×Threshold) |

**精度说明**:
- L0C 累加精度为 fp32，最终通过 Fixpipe cast 到 bf16 输出
- 参考实现（golden）使用 `A.float() @ B.float()` 后 cast 到 bf16，匹配 fp32 L0C 累加语义
- bf16 精度受限（仅 7 bit mantissa），社区标准 Threshold = 2^-7 可覆盖正常误差范围

## 5. ACLNN API 接口定义

### 5.1 接口声明

```cpp
// GetWorkspaceSize
aclnnStatus aclnnMatmulBf16GetWorkspaceSize(
    const aclTensor  *A,
    const aclTensor  *B,
    const aclScalar  *transA,
    const aclScalar  *transB,
    aclTensor        *C,
    uint64_t         *workspaceSize,
    aclOpExecutor    **executor);

// 执行接口
aclnnStatus aclnnMatmulBf16(
    void           *workspace,
    uint64_t        workspaceSize,
    aclOpExecutor  *executor,
    aclrtStream     stream);
```

### 5.2 参数说明

| 参数名 | 类型 | 输入/输出 | 说明 |
|-------|------|---------|------|
| A | const aclTensor* | 输入 | 左矩阵，dtype=bfloat16，shape 为 `[M,K]`（transA=false）或 `[K,M]`（transA=true） |
| B | const aclTensor* | 输入 | 右矩阵，dtype=bfloat16，shape 为 `[K,N]`（transB=false）或 `[N,K]`（transB=true） |
| transA | const aclScalar* | 输入 | 是否对 A 转置，dtype=BOOL，默认 false |
| transB | const aclScalar* | 输入 | 是否对 B 转置，dtype=BOOL，默认 false |
| C | aclTensor* | 输出 | 输出矩阵，dtype=bfloat16，shape `[M,N]` |
| workspaceSize | uint64_t* | 输出 | 返回需要在 Device 侧申请的 workspace 大小 |
| executor | aclOpExecutor** | 输出 | 返回 op 执行器 |

### 5.3 约束与限制

**类型推导规则**:
- A 和 B 的 dtype 必须同为 BFLOAT16
- C 的 dtype 必须为 BFLOAT16
- transA/transB 的 dtype 必须为 BOOL

**shape 约束**:
- A 和 B 均为 2 维 tensor（维度范围: 2）
- A 和 B 的 K 维（A 的第 2 维或第 1 维，B 的第 1 维或第 2 维，取决于 transA/transB）必须相等
- M、N、K 均须为正整数
- M、N、K 建议 16 对齐（非对齐场景由 Tiling 引擎自动补齐，可能影响性能）

**广播规则**: 不支持广播，A 和 B 必须为严格 2 维矩阵

**边界情况处理**:
- 空 tensor: 不支持（M、N、K 必须 > 0）
- 0 元素: 不支持
- 非连续 tensor: 支持（通过 stride 信息处理）
- K=0: 不支持

**DAV_3510 特有约束**:
- M、N 的 baseM/baseN 是 16 的倍数（Tiling 自动兜底）
- K 的 kL1 必须是 baseK 的整数倍；baseK ≤ 256（L0A 容量限制）
- BLOCK_CUBE（C0 维度）: bf16 = 16
- BLOCK_CUBE_L0C: 恒为 16，禁止用 `32/sizeof(L0CType)` 推导

## 6. 图模式 IR 定义

- **IR 算子名称**: MatmulBf16
- **输入输出规格**: A(BF16, 2D), B(BF16, 2D) → C(BF16, 2D)
- **属性定义**: transA(bool, default=false), transB(bool, default=false)
- **动态 shape 支持**: 是

## 7. 性能要求

- **利用率**: 目标 AI Core（CubeCore）利用率 > 80%（通用 MatMul 场景）
- **带宽**: 目标内存带宽利用率 > 70%
- **性能基线**: 对标 PyTorch CPU 实现作为功能参考；NPU 性能以 Cube MAC 峰值算力为理论上限

**性能优化策略预留**:
- 默认采用 NO_FULL_LOAD_MODE（SWAT Tiling）
- 当满足 A 全载条件（`M·K·sizeof(bf16) ≤ ~256KB` 且 `N ≫ M`）时，可切换 A_FULL_LOAD_MODE 以提升 5%~15% 性能
- L1 stage 可从 2 扩展到 4 以提升 MTE2/CUBE overlap

## 8. 约束与要求

### 8.1 计算约束

- L0C 累加精度为 fp32，输出通过 Fixpipe cast 到 bf16
- `cmatrixInitVal` 仅在 `(iter0==0 && iter1==0)` 时置 true，其余为 false（累加模式）
- K 方向累加误差：bf16 累加误差随 K 增大可能累积，fp32 L0C 累加精度可有效缓解
- 大 K（>2K）场景可启用 `dbL0c=2`（L0C 双缓冲）以减少累加误差

### 8.2 资源约束

- **CubeCore 核数**: Ascend950PR PCIE 28核 / Ascend950PR Server 32核（运行时 `GetBlockDim` 获取，禁止硬编码）
- **L1 容量**: 512 KB（NO_FULL_LOAD_MODE 下 `(baseM+baseN)·kL1·sizeof(bf16)·2 ≤ 512KB`）
- **L0C 容量**: 256 KB
- **workspace**: 纯 AIC 模板不需要额外 workspace（L0C→GM 直接 Fixpipe 写回）
- **GM 地址对齐**: 1B 对齐即可
- **内存对齐**: baseM/baseN/baseK 需 16 对齐（Tiling 引擎自动处理）

### 8.3 确定性计算

**适用场景**: 含矩阵运算（MatMul）

- **默认支持**: 是
- **累加顺序**: 相同输入必须产生相同输出，Cube MAC 阵列累加顺序固定
- **数值精度**: 确定性计算不影响精度（fp32 L0C 累加已保证累加精度）
- **性能影响**: 无额外性能开销（Cube 硬件天然确定性）
- **实现策略**: bf16 输入 → fp32 L0C 累加 → Fixpipe cast bf16 输出

### 8.4 特殊约束

- **Blaze 路径限定**: 本算子必须使用 Blaze（tensor_api）路径实现，禁止使用传统 `Matmul` API
- **架构限定**: Blaze tensor_api 仅验证 DAV_3510 架构，其他架构 routing 表可能落到空实现
- **tensor_api 拉取**: 开发前必须拉取 `ops-tensor` 依赖到 `third_party/tensor_api/`
- **纯 AIC 模板**: 默认使用纯 AIC 模板（`__aicore__ __cube__`），AIV 端直接 `return`
- **B_FULL_LOAD_MODE 不可用**: 仓库中不存在 B 全载相关符号，仅 A_FULL_LOAD_MODE 已交付
- **L0C 半区偏移**: `HALF_L0C_SIZE = L0C_SIZE / 2`，不能再除 `sizeof(L0CType)`

> **注意**: 输入 shape、dtype、转置规则、边界情况等约束已在 ACLNN API 接口定义中说明，此处不重复

## 9. 可行性评估

### 9.1 技术可行性

| 评估项 | 结论 | 说明 |
|-------|------|------|
| Blaze tensor_api 可用性 | ✓ 可行 | DAV_3510 架构下 tensor_api routing 表已完备 |
| bf16 dtype 支持 | ✓ 可行 | bf16 Cube MMAD 已验证，BLOCK_CUBE=16, C0=16 |
| 无 bias 场景 | ✓ 可行 | 纯 AIC 模板默认无 bias，MMAD 3 参数即可 |
| transA/transB 支持 | ✓ 可行 | tensor_api LayoutPattern NDExt/DNExt + LoadDataTrait{transposed} 支持转置 |
| Fixpipe bf16 cast | ✓ 可行 | CopyL0C2GM Fixpipe 支持 fp32→bf16 cast |
| L0C fp32 累加 | ✓ 可行 | bf16/fp16 输入默认 fp32 L0C 累加 |

### 9.2 性能可行性

| 评估项 | 结论 | 说明 |
|-------|------|------|
| Cube MAC 算力 | ✓ 充足 | 16×16×16 MAC 阵列，bf16 峰值算力取决于频率和核数 |
| L1 容量 | ✓ 充足 | 512KB 可容纳典型 bf16 tile 的 A/B 双缓冲 |
| L0C 容量 | ✓ 充足 | 256KB fp32 累加区 |
| 多核并行 | ✓ 可行 | Serpentine 调度器支持 M/N 双向切分 |

### 9.3 风险评估

| 风险项 | 严重度 | 说明 | 缓解措施 |
|-------|--------|------|---------|
| tensor_api 依赖拉取失败 | MED | 需从 gitcode.com 拉取 ops-tensor | 提前拉取并本地缓存 |
| L0C 偏移计算错误 | HIGH | HALF_L0C_SIZE 计算易出错 | 严格遵守 L0C_SIZE/2 不除 sizeof |
| cmatrixInitVal 时序错误 | HIGH | 首拍未置 true 导致写回全 0 | 公式 `(iter0==0 && iter1==0)` |
| BLOCK_CUBE_L0C 误算 | HIGH | fp32 时 32/sizeof=8 导致 stride 减半 | 恒硬编码 16 |
| Layout 与 trans 标志不同步 | HIGH | 硬编码导致 ~100% mismatch | 用 conditional_t 同步 |

## 10. 需求追溯

| 需求项 | 需求文档位置 | 设计文档承接位置 |
|-------|------------|----------------|
| bf16 输入输出 | §4.2/4.3 | DESIGN §2.1 基本信息 + §3.2 dtype 映射 |
| transA/transB | §4.2 属性 | DESIGN §3.5 Layout 运行时选择 |
| 无 bias | §4.1 公式 | DESIGN §3.3 MMAD 3 参数调用 |
| DAV_3510 架构 | §2 运行环境 | DESIGN §2.1 基本信息 + §3 硬件参数 |
| bf16 精度标准 | §4.4 | DESIGN §4 精度验证策略 |
| Blaze 纯 AIC 模板 | §4.1 仓规划 | DESIGN §2 框架选择 + §3 模板选型 |
| NO_FULL_LOAD 默认 mode | §7 性能优化 | DESIGN §3.1 mode 选型决策 |
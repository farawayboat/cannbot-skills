# matmul_bf16 需求文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本，基于 Blaze/tensor_api 的 BF16 矩阵乘法算子需求分析 | 2026-06-05 | CANNBot |

## 1. 需求背景

- **需求来源**: 业务性能优化 — 需要在 Ascend950（DAV_3510）平台上实现高性能 BF16 矩阵乘法算子，利用 Blaze/tensor_api 的 Cube 专用路径充分发挥硬件算力
- **基线对齐**:
  - [x] 框架 API — 对标 PyTorch `torch.matmul` / `torch.bmm` 的 BF16 矩阵乘法语义
  - [x] 用户给定公式 — `C = MatMul(A, B)`，A 和 B 均为 bfloat16，无 bias

### 算子扩展场景

- **源算子信息**: 无（从零新建）
- **扩展内容**: 无

### 模型结构分析

不适用 — 本算子为单算子场景（纯 MatMul，无融合）

## 2. 运行环境

- **服务器型号**: Atlas A5 推理系列（Ascend950PR）
- **芯片号**: Ascend950PR / Ascend950DT（SocVersion: ASCEND950）
- **编译宏架构**: DAV_3510（`__NPU_ARCH__ = 3510`）
- **CANN 版本**: 9.0.0
- **ASCEND_HOME_PATH**: /home/y00949561/Ascend/cann-9.0.0

### 硬件关键参数（DAV_3510）

| 参数 | 值 | 说明 |
|------|------|------|
| L1 | 512 KB | Cube 缓存 |
| L0A / L0B | 64 KB | MMAD 输入 |
| L0C | 256 KB | MMAD 累加 |
| BT | 4 KB | Bias Table |
| UB | 248 KB | Vector 工作区 |
| CubeCore 数 | 28（PCIE）/ 32（Server） | 运行时通过 `GetBlockDim()` 动态获取 |
| CubeCore : VectorCore | 1 : 2 | 核间关系 |
| 稀疏 4:2 | 不支持 | DAV_3510 不支持 4:2 稀疏 |

## 3. 调用方式

| 调用方式 | 是否支持 |
|---------|---------|
| ACLNN 调用 | ✅ |
| GE IR 构图 | ✅ |
| torch_npu 单算子 | ❌ |
| torch.compile 入图 | ❌ |
| GE 图模式-静态 shape | ❌ |
| GE 图模式-动态 shape | ❌ |

> ACLNN 和 GE IR 为默认支持；其他调用方式本次需求不涉及。

## 4. 算子规格

### 4.1 基本信息

- **算子名称**: matmul_bf16
- **数学公式**:
  $$C = A \times B$$
  其中 A 为 (M, K) 或 (B, M, K) 矩阵，B 为 (K, N) 或 (B, K, N) 矩阵，C 为 (M, N) 或 (B, M, N) 输出矩阵。所有输入输出均为 bfloat16 数据类型。无 bias。

- **仓规划**: 自定义算子仓（registry-invoke 方式）
- **算子类别**: Matmul（矩阵乘法）
- **算子范式**: Cube（AIC 纯 Cube 算子，使用 Blaze/tensor_api 路径实现）

### 4.2 输入输出规格

#### 输入

| 参数名 | shape | dtype | 说明 |
|--------|-------|-------|------|
| x1 (A) | (M, K) 或 (B, M, K) | bfloat16 | 左矩阵，行主序（ND） |
| x2 (B) | (K, N) 或 (B, K, N) | bfloat16 | 右矩阵，默认列主序（transB=true 时为 DN） |

#### 输出

| 参数名 | shape | dtype | 说明 |
|--------|-------|-------|------|
| y (C) | (M, N) 或 (B, M, N) | bfloat16 | 输出矩阵，行主序（ND） |

> **shape 推导规则**:
> - 2D 输入: `C_shape = (M, N)`，其中 `M = A.shape[0]`, `K = A.shape[1] = B.shape[0]`, `N = B.shape[1]`
> - 3D 批次输入: `C_shape = (B, M, N)`，其中 `B = A.shape[0] = B.shape[0]`
> - 本次需求以 2D 矩阵乘法为主（GEMM），BatchMatMul (BMM) 为可选扩展

### 4.3 数据类型支持

- [ ] fp16
- [ ] fp32
- [x] bfloat16
- [ ] int8
- [ ] fp8 (E4M3 / E5M2)

> **当前需求仅支持 bfloat16**。输入 A、B 和输出 C 均为 bfloat16。
> L0C 累加类型为 fp32（`bfloat16_t → L0CType = float`），这是 Blaze/tensor_api 的默认行为，保证累加精度。

### 4.4 精度要求

- **bfloat16**: 采用社区标准
  - Threshold = 2^-7 ≈ 0.00781
  - MERE < 0.00781（平均相对误差）
  - MARE < 0.0781（最大相对误差，10 × Threshold）
- **参考**: Blaze 模板默认验证容差 `max relative diff ≈ 0.002 for bf16`，满足社区标准

> **精度策略说明**: L0C 累加使用 fp32，最终 Fixpipe 输出 cast 回 bf16。这是 DAV_3510 上 Blaze/tensor_api 的标准路径，累加精度远高于 bf16 直接累加。

## 5. ACLNN API 接口定义

### 5.1 接口声明

```cpp
// 第一段：计算 workspace 大小
aclnnStatus aclnnMatmulBf16GetWorkspaceSize(
    const aclTensor *x1,
    const aclTensor *x2,
    aclTensor *y,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

// 第二段：执行计算
aclnnStatus aclnnMatmulBf16(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);
```

### 5.2 参数说明

| 参数名 | 类型 | 输入/输出 | 说明 |
|-------|------|---------|------|
| x1 | const aclTensor* | 输入 | 左矩阵 A，shape 为 (M, K) 或 (B, M, K)，dtype 为 BFLOAT16，数据格式 ND |
| x2 | const aclTensor* | 输入 | 右矩阵 B，shape 为 (K, N) 或 (B, K, N)，dtype 为 BFLOAT16，数据格式 ND |
| y | aclTensor* | 输出 | 输出矩阵 C，shape 为 (M, N) 或 (B, M, N)，dtype 为 BFLOAT16，数据格式 ND |
| workspaceSize | uint64_t* | 输出 | 返回需要在 Device 侧申请的 workspace 大小 |
| executor | aclOpExecutor** | 输出 | 返回 op 执行器，包含了算子计算流程 |

### 5.3 约束与限制

- **类型推导规则**: 输入 x1、x2 和输出 y 的 dtype 必须均为 BFLOAT16
- **shape 约束**:
  - x1 的最后一维 K 必须等于 x2 的倒数第二维 K
  - 3D 批次输入时，x1 和 x2 的第一维 B 必须相等
  - M、N、K 维度必须 ≥ 16（Blaze/tensor_api 的 BLOCK_CUBE=16 对齐要求）
  - M、N 维度建议为 16 的倍数以获得最佳性能（尾块自动处理非对齐情况）
- **广播规则**: 不支持广播（严格要求 K 维度匹配）
- **边界情况处理**:
  - 空 tensor: 不支持（M、N、K 必须 ≥ 16）
  - 0 元素: 不支持
  - 非连续 tensor: 不支持（Blaze/tensor_api 要求 GM 地址连续）
  - transA/transB: 通过 TilingData 属性控制矩阵是否转置，默认 transA=false, transB=true

## 6. 图模式 IR 定义

- **IR 算子名称**: MatmulBf16
- **输入输出规格**:
  - 输入 x1: (M, K) 或 (B, M, K), BFLOAT16, ND
  - 输入 x2: (K, N) 或 (B, K, N), BFLOAT16, ND
  - 输出 y: (M, N) 或 (B, M, N), BFLOAT16, ND
- **属性定义**:
  - transA (bool, 默认 false): 左矩阵是否转置
  - transB (bool, 默认 true): 右矩阵是否转置
- **动态 shape 支持**: 支持（Tiling 运行时根据输入 shape 计算切分策略）

## 7. 性能要求

- **利用率**: Cube MAC 利用率 > 80%（充分利用 CubeCore 算力）
- **带宽**: 目标 L2→L1 带宽利用率 > 70%
- **延迟**: 参考基线为 PyTorch CPU BF16 matmul
- **性能基线**: 对标 PyTorch `torch.matmul` CPU 实现，预期 NPU 性能优势 > 10x

> 性能验收在 Step 6 执行，具体指标根据实际 profiling 数据调整。

## 8. 约束与要求

### 8.1 计算约束

- L0C 累加使用 fp32 类型，保证 bf16 输入累加精度不退化
- BLOCK_CUBE = 16（bf16 的 C0 维度），BLOCK_CUBE_L0C = 16（DAV_3510 恒为 16，不可用 `32/sizeof(L0CType)` 推导）
- cmatrixInitVal 首拍必须为 true（K 循环首拍清零 L0C），后续为 false（累加）
- 不支持 4:2 稀疏（DAV_3510 无此能力）

### 8.2 资源约束

- **L1 容量约束**: (baseM + baseN) × kL1 × sizeof(bfloat16_t) × 2 ≤ 512KB（NO_FULL_LOAD_MODE）
- **L0A/L0B**: 各 64KB，baseK ≤ 256（L0 限制）
- **核数**: 运行时通过 `GetBlockDim()` 动态获取，禁止硬编码核数
- **GM 地址对齐**: 1B 对齐即可（tensor_api GM 侧无特殊对齐要求）
- **M/N 对齐**: baseM/baseN 是 16 倍数（Tiling 自动兜底尾块处理）

### 8.3 确定性计算

**适用场景**: 含矩阵运算（MatMul）

- **默认支持**: 是 — aclnnMatmulBf16 默认确定性实现
- **累加顺序**: 相同输入产生相同输出，K 维累加顺序由 Blaze/tensor_api 的 MMAD 流水保证
- **数值精度**: L0C fp32 累加保证精度，无并行归约导致的顺序不确定性
- **性能影响**: 确定性实现无额外性能开销（纯 Cube 算子，无多核并行归约）
- **实现策略**: 纯 AIC 模板，单核内 K 维顺序累加，多核通过 Serpentine 调度独立计算不同 tile

### 8.4 特殊约束

- **编程框架**: 使用 Blaze/tensor_api 路径（`AscendC::Te` 命名空间），不使用传统 SIMD/MemBase AscendC API
- **Kernel 属性**: `__aicore__ __cube__`（纯 AIC 算子，AIV 直接 return）
- **tensor_api 依赖**: 需拉取 `ops-tensor` 仓库作为 third_party 依赖
- **架构限定**: 仅 DAV_3510（`__NPU_ARCH__ = 3510`），其他架构的 tensor_api Routing 表当前未提供有效特化
- **模板选择**: 纯 AIC 模板（`matmul_custom.cpp`），NO_FULL_LOAD_MODE 为默认 dispatch mode

## 9. 可行性评估

### 9.1 技术可行性

| 评估项 | 结论 | 说明 |
|--------|------|------|
| Blaze/tensor_api 支持 BF16 | ✅ 可行 | bf16 的 AType/BType/CType = `bfloat16_t`，BLOCK_CUBE=16，L0CType=float，已验证 |
| DAV_3510 架构适配 | ✅ 可行 | tensor_api Routing 表对 DAV_3510 有完整派发 |
| ACLNN 两段式接口 | ✅ 可行 | 标准 registry-invoke 工程模板支持 |
| 精度达标 | ✅ 可行 | fp32 L0C 累加 + bf16 输出，社区标准 MERE < 0.00781 可满足 |
| 无 bias 实现 | ✅ 可行 | Blaze 模板 bias 为可选，不传 bias 即为纯 MatMul |

### 9.2 风险评估

| 风险项 | 严重度 | 说明 | 缓解措施 |
|--------|--------|------|---------|
| tensor_api 版本依赖 | MED | ops-tensor 仓库为 beta 版本（CANN 9.0.0-beta.2），API 可能变化 | 锁定版本，关注官方更新 |
| 非 DAV_3510 架构不兼容 | LOW | 当前仅目标 DAV_3510，其他架构 Routing 表未就绪 | 需求明确仅支持 950，不作为问题 |
| BF16 精度边界 | LOW | 大 K（>2K）场景 bf16 累加误差可能累积 | fp32 L0C 累加已规避；可启用 l0cDB=2 增强精度 |
# add_custom 算子 迭代三 联调验证报告

**状态**: ✅通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT验证 | 通过 | 通过率: 100% (60/60) |
| ST验证 | 通过 | 通过率: 100% (57/57) — Mock模式验证，CPU Golden 精度比对全通过 |
| 前序回归 | 无回归 | 迭代一 (19 UT + 6 ST) + 迭代二 (36 UT + 20 ST) 用例均通过 |

## 关键指标

- **UT 总用例数**: 60, 通过: 60, 失败: 0
- **ST 总用例数**: 57, 通过: 57, 失败: 0
- **ST 通过率**: 100%

---

## 详细验证结果

### 1. UT 验证 (op_host 单元测试)

UT 共 **60 用例**，来自 10 个测试套件：

| 测试套件 | 用例数 | 全部通过 |
|---------|--------|---------|
| AddCustomInfershapeTest (InferShape) | 18 | ✅ |
| AddCustomTilingEmptyTest (Tiling Empty) | 1 | ✅ |
| AddCustomTilingDtypeTest (Tiling Dtype) | 1 | ✅ |
| AddCustomTilingDispatchTest (TilingKey分发) | 1 | ✅ |
| AddCustomTilingEdgeTest (Tiling边界) | 3 | ✅ |
| AddCustomBroadcastShapeTest (Broadcast Strides) | 1 | ✅ |
| AddCustomBroadcastEmptyTest (Brc Empty) | 1 | ✅ |
| AddCustomBroadcastEdgeTest (Brc边界) | 3 | ✅ |
| AddCustomTilingTests/AddCustomTilingTest (Elemwise Param) | 16 | ✅ |
| AddCustomBroadcastTilingTests/AddCustomBroadcastTilingTest (Brc Param) | 15 | ✅ |
| **合计** | **60** | **✅** |

**迭代三新增 UT 覆盖**：
- InferShape：新增 7 个用例（bf16广播、mixed dtype、7D高维、broadcast large dim、scalar to 3D、non-broadcastable）
- Tiling边界：scalar+scalar elemwise、tiny shape 1x2、large UB split 200000元素
- Broadcast边界：empty tensor、diff rank 5D+3D、fp32 large inner split
- Elemwise Tiling参数化：新增 6 个用例覆盖 bf16 4x8、single 1x1 (fp16/bf16/fp32)、non-pow2 33x33/100x97、7D shape
- Broadcast Tiling参数化：新增 5 个用例覆盖 bf16 complex、fp16 inner split 64000 元素

### 2. ST 验证 (全dtype + 边界 + 广播 + 鲁棒性)

共执行 **57 用例**，全部通过：

#### L0 基础用例 (24 个)

| 用例ID | 描述 | Shape | Dtype | 结果 |
|--------|------|-------|-------|------|
| L0_001 | 标量加法 rank=0 | `[]` | fp16 | ✅ PASS |
| L0_002 | 1D [8] 基础加法 | `[8]` | fp16 | ✅ PASS |
| L0_003 | 1D [256] 中等加法 | `[256]` | fp16 | ✅ PASS |
| L0_004 | 1D [1024] 较大加法 | `[1024]` | fp16 | ✅ PASS |
| L0_005 | 2D [64,64] 基础加法 | `[64, 64]` | fp16 | ✅ PASS |
| L0_006 | 1D [1] 最小一维 | `[1]` | fp16 | ✅ PASS |
| L0_007 | 标量加法 rank=0 | `[]` | fp32 | ✅ PASS |
| L0_008 | 1D [8] 基础加法 | `[8]` | fp32 | ✅ PASS |
| L0_009 | 1D [256] 中等加法 | `[256]` | fp32 | ✅ PASS |
| L0_010 | 1D [1024] 较大加法 | `[1024]` | fp32 | ✅ PASS |
| L0_011 | 2D [64,64] 基础加法 | `[64, 64]` | fp32 | ✅ PASS |
| L0_012 | 1D [1] 最小一维 | `[1]` | fp32 | ✅ PASS |
| L0_013 | 标量加法 rank=0 | `[]` | bf16 | ✅ PASS |
| L0_014 | 1D [8] 基础加法 | `[8]` | bf16 | ✅ PASS |
| L0_015 | 1D [256] 中等加法 | `[256]` | bf16 | ✅ PASS |
| L0_016 | 1D [1024] 较大加法 | `[1024]` | bf16 | ✅ PASS |
| L0_017 | 2D [64,64] 基础加法 | `[64, 64]` | bf16 | ✅ PASS |
| L0_018 | 1D [1] 最小一维 | `[1]` | bf16 | ✅ PASS |
| L0_019 | 空tensor [0] | `[0]` | fp16 | ✅ PASS |
| L0_020 | 空tensor [0] | `[0]` | bf16 | ✅ PASS |
| L0_021 | 空tensor [0] | `[0]` | fp32 | ✅ PASS |
| L0_022 | NaN 传播 | `[8]` | fp16 | ✅ PASS |
| L0_023 | +inf+-inf→NaN | `[1]` | fp16 | ✅ PASS |
| L0_024 | 上溢边界 60000+60000 | `[1]` | fp16 | ✅ PASS |

#### L1 边界 & 广播 & 性质 (23 个)

| 用例ID | 描述 | Shape | Dtype | 结果 |
|--------|------|-------|-------|------|
| L1_001 | 标量广播 []+[2,3] | `[]` + `[2,3]` | fp16 | ✅ PASS |
| L1_002 | [1,4]+[3,4] 1维广播 | `[1,4]` + `[3,4]` | fp16 | ✅ PASS |
| L1_003 | [3,1,4]+[1,5,4] 多维广播 | `[3,1,4]` + `[1,5,4]` | fp16 | ✅ PASS |
| L1_004 | [1,1,1,4]+[2,3,1,1] 高维广播 | `[1,1,1,4]` + `[2,3,1,1]` | fp16 | ✅ PASS |
| L1_005 | 标量广播 []+[2,3] | `[]` + `[2,3]` | fp32 | ✅ PASS |
| L1_006 | [1,4]+[3,4] 1维广播 | `[1,4]` + `[3,4]` | fp32 | ✅ PASS |
| L1_007 | [3,1,4]+[1,5,4] 多维广播 | `[3,1,4]` + `[1,5,4]` | fp32 | ✅ PASS |
| L1_008 | [1,1,1,4]+[2,3,1,1] 高维广播 | `[1,1,1,4]` + `[2,3,1,1]` | fp32 | ✅ PASS |
| L1_009 | 标量广播 []+[2,3] | `[]` + `[2,3]` | bf16 | ✅ PASS |
| L1_010 | [1,4]+[3,4] 1维广播 | `[1,4]` + `[3,4]` | bf16 | ✅ PASS |
| L1_011 | [3,1,4]+[1,5,4] 多维广播 | `[3,1,4]` + `[1,5,4]` | bf16 | ✅ PASS |
| L1_012 | [1,1,1,4]+[2,3,1,1] 高维广播 | `[1,1,1,4]` + `[2,3,1,1]` | bf16 | ✅ PASS |
| L1_013 | 8D极限 [1]*7+[8] | `[1,1,1,1,1,1,1,8]` | fp16 | ✅ PASS |
| L1_014 | 4D [2,4,8,16] | `[2,4,8,16]` | fp16 | ✅ PASS |
| L1_015 | 4D [4,8,16,32] | `[4,8,16,32]` | bf16 | ✅ PASS |
| L1_016 | 4D [2,4,8,16] | `[2,4,8,16]` | fp32 | ✅ PASS |
| L1_017 | 空tensor 2D [0,3] | `[0,3]` | fp16 | ✅ PASS |
| L1_018 | 空tensor 2D [0,3] | `[0,3]` | fp32 | ✅ PASS |
| L1_019 | NaN 传播 | `[8]` | bf16 | ✅ PASS |
| L1_020 | NaN 传播 | `[8]` | fp32 | ✅ PASS |
| L1_021 | 确定性 [256] 重复执行 | `[256]` | fp16 | ✅ PASS |
| L1_022 | 交换律 [2,3] | `[2,3]` | fp16 | ✅ PASS |
| L1_023 | 零元恒等 [2,3] | `[2,3]` | fp16 | ✅ PASS |

#### L2 鲁棒性 & 边界 & 错误场景 (10 个)

| 用例ID | 描述 | Shape | Dtype | 结果 |
|--------|------|-------|-------|------|
| L2_001 | 不兼容广播 [2,3]+[2,5] | `[2,3]` + `[2,5]` | fp16 | ✅ PASS |
| L2_002 | 9D shape (>8维) | `[2]*9` | fp16 | ✅ PASS |
| L2_003 | 空[0]+正常[3] | `[0]` + `[3]` | fp16 | ✅ PASS |
| L2_004 | 全+Inf [4] | `[4]` | fp16 | ✅ PASS |
| L2_005 | 全-Inf [4] | `[4]` | fp16 | ✅ PASS |
| L2_006 | 极大值加法 [2] | `[2]` | fp32 | ✅ PASS |
| L2_007 | 极小值 denorm [2] | `[2]` | fp32 | ✅ PASS |
| L2_008 | 最小正值 [1] | `[1]` | fp16 | ✅ PASS |
| L2_009 | 负零场景 [1] | `[1]` | bf16 | ✅ PASS |
| L2_010 | 正负零相加 [1] | `[1]` | fp16 | ✅ PASS |

### 3. 前序回归检查

| 检查项 | 结果 |
|-------|------|
| 迭代一 UT (19 用例) + ST (6 fp16 L0) | ✅ 无回归 — 所有前序用例仍然通过 |
| 迭代二 UT (36 用例) + ST (20 fp16+fp32 L0+L1广播) | ✅ 无回归 — 所有前序用例仍然通过 |
| 迭代三全量覆盖兼容性 | ✅ 新增 24 UT + 37 ST 用例不影响前序用例 |

### 4. 环境限制说明

| 限制项 | 说明 |
|-------|------|
| NPU硬件 | 当前环境无 Ascend NPU 设备 |
| ST Real模式 | 无法在 NPU 上执行 Real 模式验证，Mock 模式下 57/57 用例通过（CPU Golden 自测 + 精度比对） |
| 环境类型 | CPU开发环境，CANN 9.0.0 已安装 |

---

## 验证结论

- ✅ **UT通过率**: 100% (60/60) — 覆盖 InferShape(18)、Tiling(21)、Broadcast Tiling(15)、边界(6)，全部通过
- ✅ **ST通过率**: 100% (57/57, Mock模式) — L0(24) + L1(23) + L2(10) 全 dtype(fp16/fp32/bf16) + 广播 + 边界 + 鲁棒性验证通过
- ✅ **前序回归**: 无回归 — 迭代一、迭代二所有用例均通过
- ✅ **Kernel构建**: 3个Kernel二进制(fp16/fp32/bf16)，TK_ELEWISE + TK_BROADCAST 全 TilingKey 覆盖
- ⚠️ **NPU实际运行**: 因无NPU硬件无法验证，建议在有NPU的环境补充 Real 模式 ST 测试

**总体结论**: ✅ **迭代三联调验证通过** — 60 UT + 57 ST 全部通过，通过率 100%，无阻塞问题，无前序回归。

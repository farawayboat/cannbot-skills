# AddCustom 算子迭代三 UT 测试报告

**状态**: ✅通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT 编译 | ✅ 通过 | 无编译错误 |
| UT 执行 | ✅ 通过 | 60/60 测试通过 |
| 前序回归 | ✅ 通过 | 原有用例全部通过 |

## 测试覆盖统计

### 测试用例构成

| 测试套件 | 测试数 | 类型 |
|---------|-------|------|
| AddCustomInfershapeTest | 18 | InferShape 全覆盖 |
| AddCustomTilingTests | 16 | ELEWISE Tiling 参数化测试 |
| AddCustomTilingEmptyTest | 1 | 空 Tensor ELEWISE |
| AddCustomTilingDtypeTest | 1 | TilingKey dtype 区分 |
| AddCustomTilingDispatchTest | 1 | TilingKey 分发验证 |
| AddCustomTilingEdgeTest | 3 | ELEWISE 边界测试 |
| AddCustomBroadcastTilingTests | 15 | BROADCAST Tiling 参数化测试 |
| AddCustomBroadcastShapeTest | 1 | Broadcast stride 验证 |
| AddCustomBroadcastEmptyTest | 1 | Broadcast 空 Tensor |
| AddCustomBroadcastEdgeTest | 3 | Broadcast 边界测试 |
| **总计** | **60** | |

### 迭代三新增覆盖内容

#### op_host Tiling — ELEWISE 边界
- 单元素 [1,1] 全 dtype（fp16/bf16/fp32）
- 非 2 的幂 shape [33,33] fp16，[100,97] fp32
- 标量-标量 ELEWISE 路径（{} + {}）
- 极小 shape [2] fp16
- 高维 7D [2,3,4,5,6,7,8] fp16
- 大数据量 UB 分块 [1,1,200000] fp16

#### op_host Tiling — BROADCAST 边界
- 全广播轴 [1,1,1] + [5,3,6]
- 双广播轴 [1,4] + [3,1]
- 非 2 的幂 [1,7] + [3,7]
- bf16 复杂多维 [1,6,1] + [3,1,5]
- 内部分块 [1,32000] + [2,32000]（ubFormerBrc=31360 < innerProduct=32000）
- 一个输入含 0 维度 [0,4] + [1,4]
- 不同 rank 5D+3D 广播
- fp32 大 shape 内部分块 [1,64000] + [2,64000]

#### op_host InferShape 边界
- bf16 数据类型
- 混合 dtype（fp16+fp32 通过，InferShape 不做 dtype 校验）
- 7D 高维相同 shape
- 7D 高维 broadcast
- 大维度值 [1,100000] + [2,100000]
- 标量到 3D broadcast
- 不可 broadcast 1D [3] + [4]

### TilingKey 映射（实测）

| 数据类型 | ELEWISE | BROADCAST | 说明 |
|---------|---------|-----------|------|
| fp32 | 0 | 256 | DT_FLOAT=0 |
| fp16 | 1 | 257 | DT_FLOAT16=1 |
| bf16 | 1 | 257 | 映射到 fp16（DAV_2201 兼容） |

## 关键发现
- bf16 在 tiling 时映射到 fp16（DAV_2201 兼容性），因此与 fp16 共用 TilingKey
- InferShape 不做 dtype 匹配校验
- Tiling 层不做 broadcast 兼容性校验（由 InferShape 负责）

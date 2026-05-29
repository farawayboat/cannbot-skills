# AddCustom 模板穿刺汇总

## 汇总状态

| 任务名称 | TilingKey | Dtype | Shape | 状态 | 重试次数 | 运行环境 | RESULT.md 位置 |
|---------|-----------|-------|-------|------|---------|---------|---------------|
| probe_main | TK_ELEWISE | fp16 | [8] | ✅ 通过 | 0 | NPU? | probe_main/RESULT.md |
| probe_10000 | TK_ELEWISE | fp16 | [10000] | ✅ 通过 | 0 | NPU? | probe_10000/RESULT.md |
| **probe_ubloop_1M** | TK_ELEWISE | fp16 | [1000000] | ✅ 通过 | **1** | **CPU Mock** | probe_ubloop_1M/RESULT.md |
| probe_3d | TK_ELEWISE | fp16 | [4,128,256] | ✅ 通过 | 0 | NPU? | probe_3d/RESULT.md |
| **probe_fp32_large** | TK_ELEWISE | fp32 | [100000] | ✅ 通过 | 0 | **CPU Mock** | probe_fp32_large/RESULT.md |
| **probe_broadcast_scalar_scalar** | TK_BROADCAST (0x01) | fp32 | []+[] (双标量) | ✅ 通过 | 0 | **CPU Mock** | probe_broadcast_scalar_scalar/RESULT.md |

> **状态说明**:
> - ✅ 通过: 编译 + 运行验证全部通过
> - ⚠️ 部分完成: 编译通过但运行验证未完成
> - ❌ 失败: 编译或运行验证失败

## 各任务详情

### probe_ubloop_1M（A1-P-Retry，第1迭代第二波）

**参数**: [1000000] fp16, 24核, blockFormer=41984, ubFormer=31232, ubLoop=2

| 验证项 | 结果 | 说明 |
|-------|------|------|
| 编译 | ✅ 通过 | NPU kernel + CPU mock 均编译成功 |
| NPU运行 | ⏳ 不可用 | 环境无 NPU 硬件 |
| 模拟器 | ❌ 不可用 | cannsim 不支持 dav_2201 |
| CPU Mock | ✅ 通过 | 算法逻辑正确，100% 精度匹配 |
| 参数验证 | ✅ 通过 | 全部参数与 PLAN.md 一致 |

**重试摘要**: 原任务因无 NPU 硬件仅完成编译，本次重试创建 CPU Mock 验证程序完成算法逻辑验证，所有 1,000,000 个元素与 golden 数据完全一致。

### probe_broadcast_scalar_scalar（第2迭代穿刺2）

**参数**: TilingKey=TK_BROADCAST(0x01), float32, input1=[], input2=[] (双标量), OneDim Adds路径

| 验证项 | 结果 | 说明 |
|-------|------|------|
| 编译 | ✅ 通过 | NPU kernel + CPU mock 均编译成功 |
| NPU运行 | ⏳ 不可用 | 环境无 NPU 硬件 |
| CPU Mock | ✅ 通过 | OneDim Adds 路径正确，output=6.0, golden=6.0, max_diff=0 |
| 参数验证 | ✅ 通过 | 全部 Tiling 参数与 DESIGN.md 一致 |

**验证摘要**: 双标量广播场景（rank=0+rank=0）通过 CPU Mock 验证。Kernel 实现了 OneDim 子分支，通过 stride==0 检测标量输入，使用 Adds 接口完成标量加法。7 组额外标量组合（含零、正负、Inf、NaN）均验证正确。

## 迭代结论

### 迭代二（策略完善）

| 评估项 | 结果 | 说明 |
|-------|------|------|
| 分支覆盖 | ✅ 完整 | 5/5 个 TK_ELEWISE probe + 1/1 个 TK_BROADCAST OneDim probe 验证完成 |
| 精度 | ✅ 通过 | 所有 probe 精度验证通过（含双标量 Adds 路径） |
| 阻塞项 | 无 | 浮点运算路径无精度问题，Tiling 参数计算正确 |

### 已知问题
- 无 NPU 硬件导致所有 probe 无法在真实 NPU 上运行，使用 CPU Mock 替代验证

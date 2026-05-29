# Probe Result: probe_broadcast_1x64_8x64

**状态**: ✅通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅ 通过 | AscendC 编译器（dav-3510），Kernel 二进制生成 |
| 运行 | ✅ 通过 | CANN 模拟器 (cannsim) 运行成功，Kernel 正常执行 |
| 精度比对 | ✅ 通过 | fp16 atol=1e-3, rtol=1e-3, Max diff=0.0 (bit-identical) |

## 测试参数

| 参数 | 值 |
|------|-----|
| 算子 | add_custom |
| TilingKey | TK_BROADCAST (0x01) |
| 子分支 | MultiDim (shapeLen=2) |
| Dtype | float16 (half) |
| Shape | input1=[1,64], input2=[8,64] → output=[8,64] |
| 广播轴 | axis=-2 (dim0 from 1→8) |
| 核数 | 1 |
| 总元素数 | 512 (8×64) |
| UB 占用 | 384 bytes (0.38 KB) / 184 KB |
| 策略 | 行循环: output[i,:] = input1[0,:] + input2[i,:] |

## Tiling 参数验证

| 参数 | 预期值 | 实际值 | 状态 |
|------|--------|--------|------|
| totalLength | 512 | 512 | ✅ |
| coreNum | 1 | 1 | ✅ |
| shapeLen | 2 | 2 | ✅ |
| outputDims | {8, 64} | {8, 64} | ✅ |
| input0Strides | {0, 1} | {0, 1} | ✅ |
| input1Strides | {64, 1} | {64, 1} | ✅ |
| outputStrides | {64, 1} | {64, 1} | ✅ |
| ubSplitAxis | -1 (全量装入) | -1 | ✅ |
| ubFormerBrc | 512 | 512 | ✅ |
| ubOuter | 1 | 1 | ✅ |

## 关键发现

1. **MultiDim 广播正确**: axis=-2 广播路径验证通过，input1[1,64] 正确广播到 [8,64]
2. **行循环策略有效**: 8 行 × 64 列的行循环 Add 计算正确
3. **UB 容量满足**: 384 bytes ≪ 184 KB，单核原语处理
4. **精度**: 输出与 golden 数据 bit-identical (Max diff = 0.0)
5. **Kernel 性能**: 248 cycles (cannsim 仿真)
6. **运行环境**: CANN Simulator (cannsim, Ascend950PR_9599 dav-3510)

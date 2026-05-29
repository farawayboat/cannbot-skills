# Probe Result: probe_multicore_10000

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
| TilingKey | TK_ELEWISE (0x00) |
| Dtype | float16 (half) |
| Shape | [10000] |
| 核数 | 5 |
| blockFormer | 2048 (512对齐) |
| ubFormer | 31232 (256B对齐) |
| blockNum | 5 |
| 总元素数 | 10000 |
| 每核负载 | core0-3: 2048 elements, core4: 1808 elements |
| UB循环数 | 1 (blockFormer ≤ ubFormer) |

## Tiling 参数验证

| 参数 | 预期值 | 实际值 | 状态 |
|------|--------|--------|------|
| totalLength | 10000 | 10000 | ✅ |
| coreNum | 5 | 5 | ✅ |
| blockFormer | 2048 | 2048 | ✅ |
| blockNum | 5 | 5 | ✅ |
| ubFormer | 31232 | 31232 | ✅ |
| ubLoopOfFormerBlock | 1 | 1 | ✅ |
| ubTailOfFormerBlock | 2048 | 2048 | ✅ |
| ubLoopOfTailBlock | 1 | 1 | ✅ |
| ubTailOfTailBlock | 1808 | 1808 | ✅ |

## 关键发现

1. **多核切分正确**: 5核正确切分 10000 个元素，核0-3各处理 2048 个，核4处理 1808 个
2. **UB 缓冲区正确**: ubFormer=31232 满足 3×31232×2=187392 字节 ≤ UB 容量
3. **512 对齐**: blockFormer=2048 满足 512 对齐要求
4. **精度**: 输出与 golden 数据 bit-identical (Max diff = 0.0)
5. **运行环境**: CANN Simulator (cannsim, Ascend950PR_9589 dav-3510)

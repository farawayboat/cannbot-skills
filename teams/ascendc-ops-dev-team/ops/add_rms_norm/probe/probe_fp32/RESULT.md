# probe_fp32 验证结果

**状态**: PASSED

## 验证摘要

| 项目 | 结果 |
|------|------|
| Task Name | probe_fp32 |
| TilingKey | D_T_X=fp32, NEED_CHUNK=1 |
| Dtype | float32 |
| Memory Strategy | 分载（chunk 模式） |
| Test Shape | [2, 128, 256] |
| Chunk Config | chunkSize=128, chunkNum=2, tailChunkSize=128 |
| Block Dim | 4 (rowsPerCore=64) |
| 编译 | PASSED |
| NPU 运行 | PASSED |
| 精度验证 | PASSED (atol=0.0001, rtol=0.0001) |

## 精度结果

| 输出 | Max Diff | Mean Diff | 状态 |
|------|----------|-----------|------|
| y (normalized) | 1.91e-06 | 4.0e-08 | PASSED |
| x (residual sum) | 0.0 | 0.0 | PASSED |

## 关键发现

1. **fp32 无需 Cast**: 所有计算直接在 fp32 完成，无需 Cast 操作，代码路径比 fp16/bf16 更简单
2. **Reciprocal 精度陷阱**: AscendC `Reciprocal` API 使用 Newton-Raphson 近似，fp32 下相对误差约 1e-3，不满足 fp32 精度要求 (atol=0.0001)。解决方案：使用 `Sqrt` 后在 scalar 端计算 `1.0f / rms`，获得完整 fp32 精度
3. **Buffer 布局更简单**: fp32 路径无需 xFp32Buf、gammaFp32 等中间 Cast buffer，UB 占用更少
4. **Chunk 逻辑复用**: 两趟算法（Pass 1: Add + sum(x^2), Pass 2: normalize + scale）与 fp16_chunk 完全一致，仅去掉 Cast 步骤

## 复用建议

整合到主线代码时：
- fp32 模板分支 (`if constexpr (std::is_same_v<T, float>)`) 跳过所有 Cast 操作
- 使用 scalar `1.0f / rms` 替代 `Reciprocal` API（或在 fp16/bf16 路径也改用此方式以提升精度）
- Buffer 数量减少：不需要 xFp32Buf、gammaFp32、yBufHalf、xOutBufHalf

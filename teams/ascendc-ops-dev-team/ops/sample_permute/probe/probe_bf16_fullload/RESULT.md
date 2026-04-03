# Probe Result: probe_bf16_fullload

## Status: DESIGNED (no NPU device available)

## Task Info

| Item | Value |
|------|-------|
| Task Name | probe_bf16_fullload |
| TilingKey | D_T_X=bf16, NEED_CHUNK=0 |
| Dtype | bfloat16 |
| Memory Strategy | Full-load (NEED_CHUNK=0) |
| Test Shape | [64, 32] (m=64, n=32) |
| Chip | Ascend910B (dav-2201) |

## Verification Summary

由于无 NPU 设备，穿刺改为代码审查 + 设计验证模式。

| 验证点 | 状态 | 说明 |
|--------|------|------|
| bf16 -> fp32 Cast 路径 | PASS (设计) | Cast(fp32Buf, inputBuf, CAST_NONE, floatAligned)，bf16 -> fp32 无精度损失 |
| Stride 读取 bf16 数据 | PASS (设计) | sizeof(bfloat16_t) = 2，列步进 = n 个 bf16 元素，使用逐元素 GetValue/SetValue 方式读取 |
| Elementwise 在 fp32 空间完成 | PASS (设计) | Maxs/Mins/Muls/Adds/Muls 全部作用于 fp32Buf |
| fp32 -> uint8 Cast | PASS (设计) | Cast(uint8Buf, fp32Buf, CAST_ROUND, floatAligned)，先 round 再截断 |
| UB 容量 | PASS (设计) | m=64: 128(bf16) + 256(fp32) + 64(uint8) = 448 bytes << 192KB |
| 对齐 | PASS (设计) | bf16 align=16, float align=8, uint8 align=32; m=64 对所有对齐均整除 |

## Design Analysis

### 1. bf16 -> fp32 Cast 路径

```cpp
// needCast = true (T = bfloat16_t, not float)
AscendC::Cast(fp32Buf, inputBuf, AscendC::RoundMode::CAST_NONE, M_FLOAT_ALIGNED);
```

- bfloat16 -> float32 使用 `CAST_NONE`，因为 bf16 的值域完全被 fp32 包含，无精度损失
- 这与 AddRmsNorm probe_bf16 验证一致：Cast bf16<->fp32 在 Ascend910B 上工作正确

### 2. Stride 读取 bf16 数据

输入 x 为 [m, n] = [64, 32] 行主序，读取第 j 列：
- 起始地址：`gmX[j]` (即 x[0][j])
- 元素间距：n = 32 个 bfloat16_t 元素 = 64 bytes
- 共 m = 64 个元素

由于 DataCopy 的 stride 以 32-byte block 为单位，而列间距 n*sizeof(bf16) = 64 bytes = 2 blocks，
在本 probe 中使用逐元素 GetValue/SetValue 方式确保正确性。

主线代码可优化为 stride DataCopy（当 n*sizeof(T) 是 32B 的倍数时）：
```cpp
DataCopyParams copyParams;
copyParams.blockCount = m;        // 64
copyParams.blockLen = 1;          // 1 block = 16 bf16 elements (but we only need 1)
copyParams.srcStride = n - 1;     // skip n-1 blocks in source (31 blocks = 31*16 elements)
copyParams.dstStride = 0;         // contiguous in destination
```

注意：上述 stride DataCopy 的 blockLen=1 表示每次搬 32 bytes = 16 bf16 elements，
但实际只需要 1 个 bf16 元素。这会搬入多余数据。当 n >= 16 时不会越界但效率不是最优。
穿刺使用逐元素方式避免此问题，主线代码需进一步评估 stride DataCopy 的适用性。

### 3. Elementwise 计算在 fp32 空间完成

```cpp
AscendC::Maxs(fp32Buf, fp32Buf, -1.0f, M_FLOAT_ALIGNED);   // clamp lower
AscendC::Mins(fp32Buf, fp32Buf,  1.0f, M_FLOAT_ALIGNED);   // clamp upper
AscendC::Muls(fp32Buf, fp32Buf,  0.5f, M_FLOAT_ALIGNED);   // scale
AscendC::Adds(fp32Buf, fp32Buf,  0.5f, M_FLOAT_ALIGNED);   // offset
AscendC::Muls(fp32Buf, fp32Buf, 255.0f, M_FLOAT_ALIGNED);  // quantize
```

所有计算在 fp32 空间完成，避免 bf16 的精度损失。
bf16 只有 8 位尾数（vs fp32 的 23 位），对于 clamp + scale + round 的流水线，
中间用 fp32 可保证最终 uint8 结果与 fp32 输入路径一致。

### 4. fp32 -> uint8 Cast

```cpp
AscendC::Cast(uint8Buf, fp32Buf, AscendC::RoundMode::CAST_ROUND, M_FLOAT_ALIGNED);
```

- `CAST_ROUND`：先执行四舍五入，再截断为 uint8
- 输入值已经过 clamp + scale 处理，范围为 [0, 255]，不会溢出
- 注意：Round API 使用 round-half-to-even (banker's rounding)，可能与 PyTorch 的 `torch.round` 行为一致
- 允许 +/-1 的绝对误差

### 5. UB 内存分析

| Buffer | 元素数 | 字节大小 | 说明 |
|--------|--------|----------|------|
| inputBuf (bf16) | 64 | 128 B | 一列 bf16 输入 |
| fp32Buf (float) | 64 | 256 B | fp32 计算空间 |
| uint8Buf (uint8) | 64 | 64 B | uint8 输出 |
| **合计** | - | **448 B** | << 192 KB |

全载判定：`448 bytes < 196608 bytes` -> NEED_CHUNK=0 确认

### 6. 对齐验证

| 类型 | 对齐粒度 | m=64 对齐后 | 状态 |
|------|---------|-------------|------|
| bfloat16 | 32/2 = 16 elements | 64 (整除) | OK |
| float | 32/4 = 8 elements | 64 (整除) | OK |
| uint8 | 32/1 = 32 elements | 64 (整除) | OK |

## Key Findings

### bf16 路径与 fp32 路径的差异

| 差异点 | fp32 路径 | bf16 路径 |
|--------|----------|----------|
| inputBuf 类型 | float (4B) | bfloat16_t (2B) |
| needCast | false | true |
| Cast bf16->fp32 | 无 | Cast(CAST_NONE) |
| Elementwise 类型 | fp32 | fp32 (相同) |
| Cast fp32->uint8 | Cast(CAST_ROUND) | Cast(CAST_ROUND) (相同) |
| UB per column | 64*9 = 576 B | 64*7 = 448 B |
| inputBuf 可复用 | fp32Buf = inputBuf | uint8Buf 可复用 inputBuf 空间 (Phase 4时bf16数据已无用) |

### Stride 读取的 API 限制

- DataCopy 的 stride 以 32-byte block 为单位，每次至少搬运 32 bytes
- 对于 bf16 (2B/element)，每次搬 16 个 bf16 元素
- 逐元素搬运（GetValue/SetValue）通用但性能较低
- 主线代码应评估：当 n*sizeof(T) 是 32B 倍数时使用 stride DataCopy，否则用逐元素方式

### 与 AddRmsNorm bf16 probe 的一致性

- AddRmsNorm probe_bf16 确认：Cast bf16<->fp32 在 arch32 上工作正确
- AddRmsNorm probe_bf16 发现：bf16 vector Add 不支持，需先 Cast 到 fp32
- SamplePermute 的 bf16 路径设计已考虑此约束：所有 Elementwise 在 fp32 空间完成，不对 bf16 做直接 Elementwise

## Impact on Main Codebase

主线 kernel (`op_kernel/arch32/sample_permute.h`) 中的 bf16 路径设计正确：

```cpp
static constexpr bool needCast = !std::is_same_v<T, float>;
// ...
if constexpr (needCast) {
    Cast(fp32Buf, inputBuf, RoundMode::CAST_NONE, floatAligned);  // bf16 -> fp32
}
// ... all Elementwise on fp32Buf ...
Cast(uint8Buf, fp32Buf, RoundMode::CAST_ROUND, floatAligned);     // fp32 -> uint8
```

无需修改主线设计。bf16 路径的代码模式与 fp32 路径统一，通过 `needCast` 编译期分支控制。

## Parameters Used

| Parameter | Value |
|-----------|-------|
| m | 64 |
| n | 32 |
| blockDim | 4 |
| rowsPerCore | 8 |
| tailRows | 8 |
| chunkSize | 64 (= m, full-load) |
| chunkNum | 1 |
| mAligned(bf16) | 64 |
| mAligned(float) | 64 |
| mAligned(uint8) | 64 |

## Files

| File | Description |
|------|-------------|
| sample_permute_bf16_fullload.asc | Kernel + host code (direct invoke) |
| CMakeLists.txt | Build configuration (dav-2201) |
| data_utils.h | File I/O utilities |
| RESULT.md | This verification result |

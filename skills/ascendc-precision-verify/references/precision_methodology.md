# 精度验证方法论

本文档详述 AscendC 算子精度验证的核心方法，包括浮点格式模拟、量化算法 Python 实现，以及常见精度问题的诊断方法。

**适用范围**：ascend950（cannsim 仿真）和 ascend910b（真机执行）。

## 1. BF16 精度模拟

### 1.1 BF16 格式

BF16（Brain Float 16）使用 16 位：1 sign + 8 exponent + 7 mantissa。与 float32 共享相同的指数范围，但尾数精度降低到 7 位（float32 为 23 位）。

```
float32: [S][EEEEEEEE][MMMMMMMMMMMMMMMMMMMMMMM]  (1+8+23=32 bits)
bf16:    [S][EEEEEEEE][MMMMMMM]                    (1+8+7=16 bits)
```

### 1.2 硬件行为：Truncation vs Round-to-Nearest

Ascend C 的 `Cast<bfloat16_t, float, CAST_B32_TO_B16>` 使用 **truncation（截断）** 模式，直接丢弃 float32 的低 16 位，不进行舍入。

```python
# 正确的 BF16 模拟（truncation）
def float_to_bf16_truncate(value):
    bits = struct.unpack('>I', struct.pack('>f', value))[0]
    return (bits >> 16) & 0xFFFF

# 错误：numpy 的 bfloat16 使用 round-to-nearest-even
# np.float32(value).astype(ml_dtypes.bfloat16)  # ← 舍入行为不同！
```

**关键差异**：truncation 总是向零方向误差，round-to-nearest-even 可能向上或向下舍入。在验证时如果 golden 使用了 round 而硬件使用 truncation，会出现系统性 1 ULP 偏差。

### 1.3 BF16 精度影响

BF16 的 7 位尾数意味着约 2^-7 ≈ 0.78% 的相对精度。在多步计算中误差会累积：

| 操作 | 典型误差 |
|------|---------|
| 单步 Cast float32 → bf16 | ≤ 1 ULP |
| 加法（两个 bf16） | ≤ 2 ULP |
| 乘法（两个 bf16） | ≤ 2 ULP |
| 归约求和（N 个元素） | ≤ O(log N) ULP |
| RMS Norm 完整流程 | ≤ O(log N) ULP |

## 2. FP8 编码格式

### 2.1 FP8 E4M3

```
格式: [S][EEEE][MMM]  (1+4+3=8 bits)
Bias: 7
范围: ±448（正规数最大值）
最小正规数: 2^-6 = 0.015625
特殊值: 无 inf，NaN = S_1111_111 (0x7F/0xFF)
```

**量化特性**：
- 适合推理（范围足够覆盖激活值）
- E4M3 的最大正常值 = (1 + 6/8) × 2^8 = 448
- 超出范围时**饱和**到 ±448（不是 overflow 到 inf）

### 2.2 FP8 E5M2

```
格式: [S][EEEEE][MM]  (1+5+2=8 bits)
Bias: 15
范围: ±57344
最小正规数: 2^-14
特殊值: 有 inf 和 NaN（与 IEEE 754 一致）
```

**量化特性**：
- 范围更大但精度更低（2 位尾数 ≈ 25% 相对精度）
- 适合梯度表示（梯度动态范围大）

### 2.3 Python FP8 编解码验证

```python
# 验证 E4M3 编码正确性
assert fp8_e4m3_to_float(float_to_fp8_e4m3(1.0)) == 1.0
assert fp8_e4m3_to_float(float_to_fp8_e4m3(0.5)) == 0.5
assert fp8_e4m3_to_float(float_to_fp8_e4m3(448.0)) == 448.0  # max
assert fp8_e4m3_to_float(float_to_fp8_e4m3(500.0)) == 448.0  # saturate
assert fp8_e4m3_to_float(float_to_fp8_e4m3(-1.5)) == -1.5
```

## 3. MXFP8 三步量化 Python 实现

MXFP8（Microscaling FP8）是一种 block 量化方案，每 K 个元素共享一个 E8M0 指数（shared exponent），每个元素独立存储 FP8 值。

### 3.1 量化流程

```
输入: float32/bf16 数据 [N 个元素]
参数: block_size = K (通常 32)

Step 1: 分块
    将数据分成 ceil(N/K) 个 block，每个 block 有 K 个元素
    最后一个 block 不足 K 个时补零

Step 2: 计算共享指数 (E8M0)
    对每个 block:
        abs_max = max(|x_i|) for i in block
        shared_exp = floor(log2(abs_max)) + E8M0_BIAS
        e8m0_value = clamp(shared_exp, 0, 254)  # 255 = NaN

Step 3: 归一化 + FP8 量化
    对每个 block 的每个元素:
        scale = 2^(e8m0_value - E8M0_BIAS)  # 还原为 float
        normalized = x_i / scale
        fp8_value = float_to_fp8(normalized)  # E4M3 或 E5M2

输出:
    fp8_data: uint8[N]     — 量化后的 FP8 值
    e8m0_scales: uint8[ceil(N/K)] — 每个 block 的共享指数
```

### 3.2 Python 完整实现

```python
import numpy as np

def mxfp8_quantize(data, block_size=32, fp8_format="e4m3"):
    """MXFP8 量化完整实现。"""
    flat = data.flatten().astype(np.float32)
    n = len(flat)
    n_padded = ((n + block_size - 1) // block_size) * block_size
    padded = np.zeros(n_padded, dtype=np.float32)
    padded[:n] = flat

    num_blocks = n_padded // block_size
    fp8_out = np.zeros(n_padded, dtype=np.uint8)
    e8m0_out = np.zeros(num_blocks, dtype=np.uint8)

    for b in range(num_blocks):
        block = padded[b*block_size : (b+1)*block_size]
        abs_max = np.max(np.abs(block))

        if abs_max == 0:
            continue  # 全零 block

        # E8M0 共享指数
        log2_max = np.floor(np.log2(abs_max))
        e8m0_out[b] = int(log2_max) + 127
        e8m0_out[b] = max(0, min(254, e8m0_out[b]))

        scale = 2.0 ** (e8m0_out[b] - 127)

        # 逐元素 FP8 量化
        for i in range(block_size):
            normalized = block[i] / scale
            if fp8_format == "e4m3":
                fp8_out[b*block_size + i] = float_to_fp8_e4m3(normalized)
            else:
                fp8_out[b*block_size + i] = float_to_fp8_e5m2(normalized)

    return fp8_out[:n], e8m0_out


def mxfp8_dequantize(fp8_data, e8m0_scales, block_size=32, fp8_format="e4m3"):
    """MXFP8 反量化：FP8 + E8M0 → float32。"""
    n = len(fp8_data)
    result = np.zeros(n, dtype=np.float32)

    fp8_to_float = fp8_e4m3_to_float if fp8_format == "e4m3" else fp8_e5m2_to_float

    for b in range(len(e8m0_scales)):
        scale = 2.0 ** (int(e8m0_scales[b]) - 127)
        start = b * block_size
        end = min(start + block_size, n)
        for i in range(start, end):
            fp8_val = fp8_to_float(int(fp8_data[i]))
            result[i] = fp8_val * scale

    return result
```

### 3.3 关键实现细节

1. **block 边界处理**：最后一个 block 不足 block_size 时，补零参与 abs_max 计算不影响结果，但 golden 实现中必须与 kernel 行为一致
2. **E8M0 取整方向**：硬件使用 `floor(log2(abs_max))`，golden 必须一致
3. **FP8 舍入模式**：硬件可能使用 truncation 或 round-to-nearest，需确认后匹配
4. **Scale 计算精度**：`2^(e8m0 - 127)` 的计算是精确的（2 的整数幂在 float 中精确表示）

## 4. 常见精度问题诊断

### 4.1 输出全错（与 golden 无关联）

**症状**：actual 输出值看起来像随机数或全零，与 golden 完全不相关。

**诊断步骤**：
1. 检查是否触发了 Binary-Add 归约的零次迭代问题（common_pitfalls §4.4）
2. 检查 TilingKey 是否正确匹配（是否走了错误的分支）
3. 检查 tiling 参数是否传入 kernel（REGISTER_TILING_DEFAULT 是否存在）
4. 检查输入数据是否正确搬运到 UB

### 4.2 输出有系统性偏移

**症状**：每个元素都偏移了相同或相似的量。

**诊断步骤**：
1. 检查 Attribute 枚举值是否正确（如 dstType 硬编码错误）
2. 检查 scale/offset 参数传递是否正确
3. 检查 Cast 模式是否正确（truncation vs round）

### 4.3 尾部元素错误

**症状**：前面大部分正确，最后几个元素不对。

**诊断步骤**：
1. 检查最后一个 tile 的 mask 设置
2. 检查对齐补齐是否影响了有效元素
3. 检查 numColAlign 是否正确反映了实际列数

### 4.4 FP8 量化零星偏差

**症状**：大部分 FP8 值正确，少数偏差 1。

**诊断步骤**：
1. 确认 golden 的舍入模式与硬件一致（truncation vs round）
2. 检查次正规数处理是否一致
3. 检查边界值（恰好在两个 FP8 可表示值中间的数）

### 4.5 E8M0 共享指数偏差 1

**症状**：e8m0 值比 golden 大 1 或小 1。

**诊断步骤**：
1. 检查 abs_max 的计算是否包含了 block 边界外的元素
2. 检查 floor(log2) 的实现（整数溢出？）
3. 检查 block 内是否有 NaN/Inf 干扰了 abs_max

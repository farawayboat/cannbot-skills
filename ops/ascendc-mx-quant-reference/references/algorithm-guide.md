# MX 量化算法原理

## 一、MX（Microscaling）量化概述

MX 量化是一种分组动态量化方法，在给定轴上将数据按固定大小（blocksize）分组，每组共享一个缩放因子（mxscale），将高精度数据（FP16/BF16）转换为低精度表示（FP4/FP8）。

核心优势：
- 每组独立计算 scale，动态适应数据分布
- scale 使用 FLOAT8_E8M0（纯指数格式，0 mantissa bits），存储高效
- 输出按 2-interleave 格式存储 scale，便于硬件高效访问

## 二、支持的低精度数据类型

| 类型 | 总位数 | 符号位 | 指数位 | 尾数位 | emax | 最大值 | dstType 编码 |
|------|--------|--------|--------|--------|------|--------|-------------|
| FLOAT4_E2M1 | 4 | 1 | 2 | 1 | 2 | 6.0 | 40 |
| FLOAT4_E1M2 | 4 | 1 | 1 | 2 | 0 | 1.75 | 41 |
| FLOAT8_E4M3FN | 8 | 1 | 4 | 3 | 8 | 448.0 | 36 |
| FLOAT8_E5M2 | 8 | 1 | 5 | 2 | 15 | 57344.0 | 35 |
| FLOAT8_E8M0 | 8 | 0 | 8 | 0 | - | - | mxscale 专用 |

## 三、量化算法详解

### 场景 1：标准 MX 量化（scaleAlg = 0）

适用于所有目标类型。

**步骤**：
1. 将输入 x 在 axis 维度上按 blocksize 分组：{V_1, V_2, ..., V_k}
2. 计算共享指数：
   ```
   shared_exp = floor(log2(max_i(|V_i|))) - emax
   ```
3. 计算 mxscale：
   ```
   mxscale = 2^shared_exp
   ```
4. 量化每个元素：
   ```
   P_i = cast_to_dst_type(V_i / mxscale, round_mode)
   ```

**关键实现细节**：
- `shared_exp` 使用 floor(log2) 确保量化后不会超出目标类型范围
- mxscale 存储为 FLOAT8_E8M0，即纯 2 的幂次
- 当分组内全零时，mxscale = 0（FLOAT8_E8M0 的特殊值）

### 场景 2：cuBLAS 风格量化（scaleAlg = 1）

仅适用于 FP8 类型（E4M3FN / E5M2）。

**步骤**：
1. 找到块内最大绝对值：
   ```
   Amax = max(|d_i|) for i in block
   ```
2. 计算 FP32 scale：
   ```
   S_fp32 = Amax / Amax(DstType)
   ```
   其中 Amax(DstType) 是目标类型能表示的最大值（E4M3FN=448, E5M2=57344）

3. 转换为 E8M0 格式的 scale：
   - 提取指数 E_int 和尾数 M_fixp
   - 为防止溢出，指数向上取整：
     ```
     if (S_fp32 是正规数 && E_int < 254 && M_fixp > 0):
         E_int = E_int + 1
     elif (S_fp32 是非正规数 && M_fixp > 0.5):
         E_int = E_int + 1
     ```
   - 最终 scale：`S_ue8m0 = 2^E_int`

4. 量化：
   ```
   R_fp32 = 1 / fp32(S_ue8m0)
   d_out = DstType(d_fp32 * R_fp32)
   ```

**与场景 1 的关键差异**：
- 场景 1 用 `floor(log2(max))` 直接得到指数
- 场景 2 先计算精确的 FP32 scale 再转换为 E8M0，有指数上取整逻辑

### 场景 3：扩展 FP4 量化（scaleAlg = 2，V2 新增）

仅适用于 FLOAT4_E2M1，根据 dstTypeMax 分为两个子路径：

**子路径 A**（dstTypeMax = 0/6/7）：
类似场景 1，但 shared_exp 计算有条件分支：
```
if (尾数高位为 1 且尾数不全为 0):
    shared_exp = ceil(log2(max)) - emax   # 向上取整
else:
    shared_exp = floor(log2(max)) - emax  # 向下取整
```

**子路径 B**（dstTypeMax ∈ [6, 12] 且不等于 6/7）：
类似场景 2 的 cuBLAS 风格，但使用 dstTypeMax 替代默认的目标类型最大值：
```
S_fp32 = Amax / dstTypeMax
```

## 四、mxscale 的存储格式

### 2-Interleave 格式

mxscale 输出的最后一维固定为 2，采用交织存储：
```
mxscale.shape = [d0, d1, ..., ceil(ceil(x.shape[axis]/blocksize)/2), ..., dN, 2]
```

对于轴 axis 上的第 i 个 block 的 scale，存储位置：
- 第 i 个 scale 存放在 `mxscale[..., i//2, ..., i%2]`

当 axis 上的 block 数为奇数时，需要对最后一个位置补零，对应 tilingKey 个位为 1 的 scale post 路径。

### 非尾轴的 scale 交织

当 axis 不是尾轴时，需要额外的交织处理：每两行 scale 数据进行 interleave，确保 MatMul 等下游算子可以直接消费。

## 五、舍入模式

| 模式 | 编码 | 行为 | 适用场景 |
|------|------|------|---------|
| rint | 4 | 四舍六入五成双（Banker's rounding） | 默认，FP8 仅支持此模式 |
| round | 0 | 四舍五入（Round half away from zero） | FP4 可选 |
| floor | 1 | 向下取整（向负无穷） | FP4 可选 |

## 六、特殊值处理

### NaN 处理
- 输入中的 NaN 值使用自定义 NaN 表示：BF16 = 0x7f81, FP32 = 0x7f810000
- 量化时 NaN 需要正确传播到输出

### 负零处理
- FP4/FP8 需要保留负零语义
- Kernel 中通过 `NEG_ZERO = 0x80000000` 显式设置
- 在 CalcElement 中：先记录负数 mask，量化后对结果为 0 且原始为负的元素恢复负零

### Inf 处理
- 输入 Inf 会导致 `log2(|V|)` 溢出
- 通过 `MAX_EXP_FOR_BF16 = 0x7f80` 等常量做最大指数限制

## 七、blocksize 约束

- 必须是 32 的整数倍
- 范围：[32, 1024]
- 当 x.shape[axis] < blocksize 时，自动缩减 blocksize 为 x.shape[axis]
- scaleAlg=2 时强制 blocksize=32
- 非尾轴优化路径 blocksize 上限为 320

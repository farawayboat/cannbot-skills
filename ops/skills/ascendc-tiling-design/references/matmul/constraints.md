# MatMul Tiling 约束与硬件参数

## Tiling 核心参数

| 参数 | 含义 | 所在 Buffer |
|------|------|------------|
| baseM, baseK | L0A 上的矩阵切分 | L0A: (baseM, baseK) |
| baseK, baseN | L0B 上的矩阵切分 | L0B: (baseK, baseN) |
| baseM, baseN | L0C 上的矩阵切分 | L0C: (baseM, baseN) |
| mL1, kL1 | L1 上 A 矩阵切分 | L1: (mL1, kL1) |
| kL1, nL1 | L1 上 B 矩阵切分 | L1: (kL1, nL1) |
| m, k, n | 输入矩阵原始 shape | - |

## 硬件严格约束

### Buffer 容量公式

各级 buffer 切分大小不能超过所属 buffer 容量：

$$
usedBufferSize = shape \times dtypeSize \times cacheNum
$$

- `cacheNum`：L1/L0A/L0B 必须开启 double buffer（cacheNum = 2）；L0C 基于实际策略确认是否开启
- **L0C 特殊规则**：L0C 上始终存储 FP32（4 字节），与输入 dtype 无关。输入为 FP16/BF16/FP8 时，计算结果在 L0C 以 FP32 累加，搬出到 GM 时才转换为原始 dtype

$$
L0C_{used} = baseM \times baseN \times 4 \times cacheNum
$$

L0A/L0B/L1 的 buffer 占用按输入 dtype 字节大小计算。

### Shape 约束

- `baseM ≤ mAligned`，`baseN ≤ nAligned`，`baseK ≤ kAligned`（刚性约束，任何情况下不可违反）
- `mAligned/nAligned/kAligned` 为输入 shape 向上对齐到 16 的值（`ceil(x/16)*16`）
- `mL1 ≤ mAligned`，`kL1 ≤ kAligned`，`nL1 ≤ nAligned`
- `baseM` 是 `mL1` 的因子，`baseK` 是 `kL1` 的因子，`baseN` 是 `nL1` 的因子

### 芯片特性约束（Ascend950 / DAV-3510）

- `mL1`、`nL1` 是连续内轴时，需满足 128B 对齐（`mnAlignElems = 128B / dtypeSize`，fp16 下为 64）
- `kL1` 是连续内轴时，需满足 256B 对齐（`kAlignElems = 256B / dtypeSize`，fp16 下为 128）
- `(mL1, kL1)` 和 `(kL1, nL1)` 两个 L1 矩阵至少有一个 ≥ 48 KB（软约束，策略可因更优的计算访存系数或负载均衡率而放宽）

> 其他芯片版本须确认是否沿用 Ascend950 约束，如有差异需修改对应约束。

## 小 Shape 退化规则

当输入 shape 对齐 16 后的值小于对齐粒度的最小单元时，相应约束退化：

| 条件 | 退化行为 |
|------|---------|
| `mAligned < mnAlignElems` | baseM 遍历步长和起始值改为 mAligned，不再要求 128B 对齐 |
| `nAligned < mnAlignElems` | 同上，baseN 改为 nAligned |
| `kAligned < kAlignElems` | baseK 不再要求是 kAlignElems 的因子/倍数；kL1 步长退化为 baseK（放弃 256B 对齐）|
| mL1\*kL1 和 kL1\*nL1 理论最大值均 < 48 KB | 48 KB 约束自动放宽，取 L1 容量内的最大 kL1 |

这些退化是从根源约束（baseM/N/K 不超过 shape）自然推导出的行为，不是特殊分支。

## 硬件参数获取

### 强制规则

**芯片核数、版本号、buffer 大小等硬件参数必须通过平台接口获取，绝对不允许在代码中硬编码数值。**

```c++
#include "tiling/platform/platform_ascendc.h"

auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
platformInfo_.aicNum = ascendcPlatform->GetCoreNumAic();
platformInfo_.aivNum = ascendcPlatform->GetCoreNumAiv();
platformInfo_.socVersion = ascendcPlatform->GetSocVersion();
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::UB,   platformInfo_.ubSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L1,   platformInfo_.l1Size);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_A, platformInfo_.l0aSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, platformInfo_.l0bSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, platformInfo_.l0cSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L2,   platformInfo_.l2Size);
```

### 无 NPU 环境 Fallback

在没有 NPU 驱动的 host 环境中 `GetInstance()` 返回 nullptr，此时使用命名常量 `kAscend950Defaults` 赋值（仅用于策略验证）：

```c++
static const PlatformInfo kAscend950Defaults = {
    /* aicNum  */ 32,
    /* aivNum  */ 32,
    /* l1Size  */ 512 * 1024,   // 512 KB
    /* l0aSize */ 64 * 1024,    // 64 KB
    /* l0bSize */ 64 * 1024,    // 64 KB
    /* l0cSize */ 256 * 1024,   // 256 KB
    /* ubSize  */ 192 * 1024,   // 192 KB
    /* l2Size  */ 0,
    /* btSize  */ 0,
    /* socVersion */ 4,         // ASCEND950
};
```

### 可变性能参数（PerfParams）

以下参数有默认值，可通过 `SetPerfParams()` 在 `GetTilingData()` 前覆盖：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| HBM 带宽 | 1.6 TB/s | 使用约 20 核即可打满 |
| L2 带宽 | 5.2 TB/s | 需全部 aicNum 才可打满 |
| aic 频率 | 1.65 GHz | - |
| 算力 | 动态计算 | $16 \times 16 \times \frac{32}{sizeof(dtype)} \times 核数 \times 频率$ |

# MatMul Tiling 约束与硬件参数

## 命名常量

以下常量在约束和算法中反复使用，每个数字有明确的物理含义。代码中禁止使用裸数字。

| 常量名 | 值 | 含义 |
|--------|-----|------|
| CUBE_UNIT | 16 元素 | Cube 计算基本单元（M/N/K 的最小对齐粒度） |
| FP32_SIZE | 4 字节 | FP32 字节大小（L0C 始终以 FP32 累加存储） |
| ALIGN_128B | 128 字节 | 连续内轴对齐粒度 |
| ALIGN_256B | 256 字节 | K 轴对齐粒度 |
| BASEK_INIT_BYTES | 128 字节 | baseK 初始值的字节数（推导 maxBase 上界时使用） |
| L1_MIN_MATRIX_SIZE | 48 KB | L1 单侧矩阵最小有效大小（软约束，保证 L1 利用率） |
| ISSUE_QUEUE_DEPTH | 8 | 芯片 issue queue 深度（stepK 上限，芯片相关经验值） |
| DOUBLE_BUFFER | 2 | Double Buffer 倍数 |
| BALANCE_THRESHOLD | 0.9 | 负载均衡率跳过搜索阈值 |

> 不同芯片的常量值可能不同（如 ISSUE_QUEUE_DEPTH、L1_MIN_MATRIX_SIZE），需从芯片配置获取或按芯片版本区分。

## 对齐原则

Tiling 计算中涉及两类对齐，语义不同：

| 操作 | 适用场景 | 原因 |
|------|---------|------|
| **CeilAlign（向上对齐）** | shape 相关值（mAligned, nAligned, kAligned） | 避免丢失数据，确保覆盖全部输入元素 |
| **FloorAlign（向下对齐）** | buffer 相关值（maxBase, baseK, kL1 等） | 避免超出 buffer 容量 |

当两者取 min 时语义为「在不超 buffer 的前提下覆盖全部数据」：

```
result = min(CeilAlign(shapeValue, CUBE_UNIT), FloorAlign(bufferMax, alignUnit))
```

## Tiling 核心参数

| 参数 | 含义 | 所在 Buffer |
|------|------|------------|
| baseM, baseK | L0A 上的矩阵切分 | L0A: (baseM, baseK) |
| baseK, baseN | L0B 上的矩阵切分 | L0B: (baseK, baseN) |
| baseM, baseN | L0C 上的矩阵切分 | L0C: (baseM, baseN) |
| mL1, kL1 | L1 上 A 矩阵切分 | L1: (mL1, kL1) |
| kL1, nL1 | L1 上 B 矩阵切分 | L1: (kL1, nL1) |
| m, k, n | 输入矩阵原始 shape | - |
| tailMCnt, tailNCnt | 最后一轮每激活核处理的基本块数 | - |

## 硬件严格约束

### Buffer 容量公式

各级 buffer 切分大小不能超过所属 buffer 容量：

$$
usedBufferSize = shape \times dtypeSize \times cacheNum
$$

- `cacheNum`：L1/L0A/L0B 必须开启 double buffer（cacheNum = DOUBLE_BUFFER）；L0C 基于实际策略确认是否开启
- **L0C 特殊规则**：L0C 上始终存储 FP32，与输入 dtype 无关。输入为 FP16/BF16/FP8 时，计算结果在 L0C 以 FP32 累加，搬出到 GM 时才转换

$$
L0C_{used} = baseM \times baseN \times FP32\_SIZE \times cacheNum
$$

L0A/L0B 的 buffer 占用按输入 dtype 字节大小计算。

### baseMNBufferLimit（L0C 约束上限）

`baseMNBufferLimit` 决定了 `baseM * baseN` 乘积的上界，取决于流水模式：

| 条件 | baseMNBufferLimit | 说明 |
|------|------------------|------|
| `usedCoreNum == aicNum`（纯 AIC 模式） | `l0CSize` | 仅受 L0C 容量限制 |
| `usedCoreNum != aicNum`（AIC+AIV 混合模式） | `min(l0CSize, ubSize)` | 还需考虑 UB 容量 |

计算 maxBase 上界时，L0C 约束公式为：

$$
maxBaseFromL0C = \frac{baseMNBufferLimit}{FP32\_SIZE \times CUBE\_UNIT}
$$

> 分母的含义：CUBE_UNIT 是 baseM/baseN 的最小粒度，FP32_SIZE 是 L0C 存储单元大小。相当于以 (CUBE_UNIT × CUBE_UNIT × FP32_SIZE) 为基本块衡量 L0C 能容纳多少块。

### L0C 双缓冲决策

搜索确定 baseM/baseN 后，判定 L0C 是否开启双缓冲：

```
dbL0C = (baseM * baseN * FP32_SIZE * DOUBLE_BUFFER <= l0CSize) ? DOUBLE_BUFFER : 1
```

### UB 双缓冲决策

```
ubDB = (baseM * baseN * FP32_SIZE <= ubSize) ? DOUBLE_BUFFER : 1
```

### L1 分配模型

L1 按矩阵 A、B **各占一半**（2 侧），每侧独立 double buffer，用 `max(baseM, baseN)` 保守估算单侧占用：

$$
L1_{单侧} = \max(baseM, baseN) \times kL1 \times dtypeSize \times DOUBLE\_BUFFER \leq \frac{l1Size}{2}
$$

> L1 不使用 `(mL1*kL1 + kL1*nL1)*dtypeSize*2 ≤ l1Size` 的整体约束，而是分两半独立约束。

有 bias 时，L1 可用空间需扣减 bias 占用：
$$
totalL1Size = l1Size - (hasBias\ ?\ baseN \times DOUBLE\_BUFFER \times FP32\_SIZE : 0)
$$

### Shape 约束

- `baseM ≤ mAligned`，`baseN ≤ nAligned`，`baseK ≤ kAligned`（刚性约束）
- `mAligned = CeilAlign(m, CUBE_UNIT)`，`nAligned = CeilAlign(n, CUBE_UNIT)`，`kAligned = CeilAlign(k, CUBE_UNIT)`
- `baseM` 是 `mL1` 的因子，`baseK` 是 `kL1` 的因子，`baseN` 是 `nL1` 的因子

### baseMN 对齐单位（动态推导）

baseM 和 baseN 的遍历步长不是固定值，根据转置模式和 shape 特征**动态推导**：

#### baseMAlignUnit

| 条件 | baseMAlignUnit | 说明 |
|------|---------------|------|
| `isATrans == true` | `ALIGN_128B / aDtypeSize` | A 转置时 M 是连续内轴，需 128B 对齐 |
| `isATrans == false` | `CUBE_UNIT` | A 非转置时 M 是外轴，只需基本对齐 |

#### baseNAlignUnit

baseN 的对齐依赖 `fixpipeBoundEdge`——fixpipe 流水线是否可能成为瓶颈：

$$
fixpipeBoundEdge = \frac{m \times n \times hbmBW}{(m + n) \times l2BW}
$$

| 条件 | baseNAlignUnit | 说明 |
|------|---------------|------|
| `k < fixpipeBoundEdge` | `ALIGN_256B / bDtypeSize` | K 较小，fixpipe 搬出压力大，强制 256B 对齐 |
| `k >= fixpipeBoundEdge` 且 `isBTrans` | `CUBE_UNIT` | B 转置时 N 是外轴 |
| `k >= fixpipeBoundEdge` 且 `!isBTrans` | `ALIGN_128B / bDtypeSize` | B 非转置时 N 是连续内轴 |

### 芯片特性约束（Ascend950 / DAV-3510）

- 连续内轴需满足 ALIGN_128B 对齐：`mnAlignElems = ALIGN_128B / dtypeSize`
- K 为连续内轴时（`isKInner = !isATrans || isBTrans`），需满足 ALIGN_256B 对齐：`kAlignElems = ALIGN_256B / dtypeSize`
- L1 单侧矩阵 >= L1_MIN_MATRIX_SIZE（软约束，可因更优综合指标放宽）

### maxBase 上界中的 K 内轴约束

当 K 是连续内轴时，maxBase 还需额外受 L1 约束：

$$
maxBaseMN_{KInner} = \frac{l1Size}{2_{(A/B各半)} \times DOUBLE\_BUFFER \times \min(ALIGN\_256B, kAligned)}
$$

此约束确保在最小 stepK=1 时 L1 单侧仍可容纳 double buffer。非 K 内轴场景（TN 模式：`isATrans && !isBTrans`）不受此约束。

### baseK 转置感知约束

| 模式 | isATrans | isBTrans | ALIGN_256B 约束 |
|------|----------|----------|----------------|
| NN / NT / TT | - | - | 需满足 ALIGN_256B 对齐 |
| **TN** | true | false | **跳过** 256B 约束，FloorAlign 到 CUBE_UNIT |

## 小 Shape 退化规则

当 shape 对齐后的值小于对齐粒度时，约束自然退化：

| 条件 | 退化行为 |
|------|---------|
| `mAligned < ALIGN_128B / dtypeSize` | baseM 步长和起始值改为 mAligned |
| `nAligned < ALIGN_128B / dtypeSize` | baseN 同上 |
| `kAligned < ALIGN_256B / dtypeSize` | baseK 不再要求 256B 对齐；kL1 的 256B 对齐条件跳过 |
| 理论最大 L1 矩阵 < L1_MIN_MATRIX_SIZE | 48KB 约束自动放宽，取 L1 容量内最大合法 stepK |

这些退化是从根源约束自然推导出的行为，不是特殊分支。

## 最后一轮负载均衡参数语义

`tailMCnt / tailNCnt` 是**尾轮每个激活核处理的基本块数量**，不是最后一个 tile 的尺寸：

- `tailMCnt`：尾轮每核在 M 方向合并处理的基本块数（>= 1）
- `tailNCnt`：尾轮每核在 N 方向合并处理的基本块数（>= 1）
- 约束：`tailMCnt * tailNCnt * tailCnt <= aicNum`

与 `lastBaseM/lastBaseN`（shape 不整除的余量）独立。Basic 策略只实现 `tailMCnt/tailNCnt`。

## 硬件参数获取

### 强制规则

**硬件参数必须通过平台接口获取，绝对不允许硬编码。**

```c++
auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
platformInfo_.aicNum  = ascendcPlatform->GetCoreNumAic();
platformInfo_.aivNum  = ascendcPlatform->GetCoreNumAiv();
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L1,   platformInfo_.l1Size);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_A, platformInfo_.l0aSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, platformInfo_.l0bSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, platformInfo_.l0cSize);
ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::UB,   platformInfo_.ubSize);
```

### 无 NPU 环境 Fallback

无 NPU 驱动时使用命名常量赋值（仅用于策略验证）：

```c++
static const PlatformInfo kAscend950Defaults = {
    /* aicNum  */ 32,
    /* aivNum  */ 32,
    /* l1Size  */ 512 * 1024,   // 512 KB
    /* l0aSize */ 64 * 1024,    // 64 KB
    /* l0bSize */ 64 * 1024,    // 64 KB
    /* l0cSize */ 256 * 1024,   // 256 KB
    /* ubSize  */ 192 * 1024,   // 192 KB
};
```

### 可变性能参数

| 参数 | 默认值（DAV-3510） | 说明 |
|------|-------------------|------|
| HBM 带宽 | 1.6 TB/s | 约 20 核可打满 |
| L2 带宽 | 5.2 TB/s | 需全部 aicNum 打满 |
| aic 频率 | 1.65 GHz | 单核时钟频率 |
| 单核算力系数 | 8 | 单核单周期 CUBE 算力因子（芯片相关） |
| 总算力 | coreFreq * 单核算力系数 * aicNum | 全芯片计算能力 |

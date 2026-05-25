# 变体覆盖：group_matmul（分组矩阵乘）

> **使用方式**：本文件是 [Step 0 变体路由](analysis.md#step-0变体路由决定字段集与覆盖文档)的 group_matmul 分支落地文档。读取顺序：本文件 → [analysis.md](analysis.md) Step 1–4 → [tiling-fields.md](tiling-fields.md)。

---

## 1. 适用场景

```text
groups = g 个独立 (M_i, K, N) 矩阵乘
A = concat([A_0, A_1, …, A_{g-1}], dim=0)  shape: (Σ M_i, K)
B = stack([B_0, B_1, …, B_{g-1}],  dim=0)  shape: (g, K, N)   或 (g, N, K)
C = concat([C_0, C_1, …, C_{g-1}], dim=0)  shape: (Σ M_i, N)
groupListGm: (g,) 累积 M 索引
```

> **核心特征**：
> - 各 group 共享 K, N，但 **M_i 可不等**
> - **不存在跨 group 的归约**——每个 group 独立完成
> - 常用于 **MoE 专家并行**（g = 专家数）

---

## 2. 子变体路由

```text
group_matmul
    │
    ├─ split-M（按累积 M 切核）
    │   ├─ quant_grouped_matmul_mx (FP4/FP8 + per-group scale)
    │   │   └─ split_m
    │   └─ a16w16 grouped (FP16 + 无 scale)         → 待扩展
    │
    └─ split-N（按 N 维 resplit 到 cube blocks）
        └─ weight_quant_grouped_matmul_mxfp8fp4 (A=BF16，B=FP8/FP4 weight-quant)
```

**选型规则**：

| 触发条件 | 选 split-M | 选 split-N |
|---------|:----------:|:----------:|
| 各 group `M_i` 较大（≥ baseM × 2）| ✅ | |
| 各 group `M_i` 都很小（M_i × N < aicNum × 2KB），但 N 大 | | ✅ |
| weight 量化（B 是 mxfp4/mxfp8，A 是 BF16）| | ✅（A 单独走 prologue 反量化） |
| 全量对称量化（A、B 都是 FP4/FP8）| ✅ | |

---

## 3. split-M 路径（quant_grouped_matmul_mx）

### 3.1 字段集（基于 `QuantGroupedMatmulMxTilingData`）

```cpp
struct QuantGroupedMatmulMxTilingData {
    uint32_t groupNum;           // 新增：g
    uint32_t m, n, k;
    uint32_t baseM, baseN, baseK;
    uint32_t kAL1, kBL1;         // 替代 kL1：A、B 各自的 L1 K 覆盖
    uint32_t scaleKAL1, scaleKBL1; // 替代 scaleKL1
    uint32_t usedCoreNum;
    uint8_t  dbL0C;
};
```

> **与单 matmul 字段集差异**：
> 1. **+`groupNum`**：1 字段
> 2. **`kL1` 拆为 `kAL1` / `kBL1`**：因为 A、B 在 grouped 场景下 stepKa ≠ stepKb 时不能共用一个 kL1
> 3. **`scaleKL1` 拆为 `scaleKAL1` / `scaleKBL1`**：同上理由
> 4. **不下发 `nBufferNum`**：grouped 场景下 pingpong 由 Kernel 编译期常量 `L1_BUFFER_NUM` 控制
> 5. **不下发尾块字段**：split-M 路径下尾块由 Kernel 端按 `groupListGm` 动态推导

### 3.2 关键推导（共用 mxfp4/mxfp8 的 Scale 维度公式）

```python
# CalBasicBlock
baseM = Align(min(m, 256), CUBE_BLOCK)
baseN = Align(min(n, 256), CUBE_BLOCK)
baseK = Align(min(k, 256 if FP4 else 128), MX_DIVISOR_SIZE)
dbL0C = (baseM * baseN * 4 * 2 ≤ l0c_size) ? 2 : 1

# CalL1Tiling: 与 quant_matmul SWAT 流程一致，但 baseScaleASize/B 引入 alignedGroups 二次对齐
alignedGroups = Align(CeilDiv(baseK, MX_GROUP_SIZE), MX_MULTI_SIZE)
baseScaleASize = alignedGroups * baseM
baseScaleBSize = alignedGroups * baseN

# stepK 推导（CalStepKs）：与 quant_matmul SWAT 一致
stepKa = depthA1 == 1 ? 1 : depthA1 / DB_SIZE
stepKb = depthB1 == 1 ? 1 : depthB1 / DB_SIZE
# 互为整数倍约束 + clamp(K / baseK)

# DoOpTiling 末尾：kAL1 / kBL1 / scaleKAL1 / scaleKBL1 写出
kAL1 = Align(min(stepKa * baseK, K), MX_DIVISOR_SIZE)
kBL1 = Align(min(stepKb * baseK, K), MX_DIVISOR_SIZE)
scaleK = Align(min(max(scaleFactorA*stepKa, scaleFactorB*stepKb) * baseK, K),
               MX_DIVISOR_SIZE)
scaleKAL1 = scaleK
scaleKBL1 = scaleK
```

### 3.3 多核切分

```text
usedCoreNum = max(1, aicNum)        # 默认全核
基本切分 = 沿 (累积 M, N) 平面切，每核独立处理多个 group 拼接后的连续 M 段
按 groupListGm 在 Kernel 端动态映射核 → group → (m_offset, m_len)
```

---

## 4. split-N 路径（weight_quant_grouped_matmul_mxfp8fp4）

### 4.1 字段集（基于 `WeightQuantGroupedMatmulTilingData`）

```cpp
struct WeightQuantGroupedMatmulTilingData {
    uint32_t groupNum;
    uint32_t coreNum;            // 即 usedCoreNum
    uint64_t kSize, nSize;
    uint8_t  cubeNumBlocksN;     // N 方向 cube 并行块数
    uint32_t mainBlockSize;      // N 主块大小（典型 256）
    uint64_t mainBlockCount;     // 跨核总主块数 = resplitMainCount × coreNum
    uint16_t firstTailBlockSize, firstTailBlockCount;
    uint16_t secondTailBlockSize, secondTailBlockCount;
    uint16_t baseM;              // 固定 256
};
```

### 4.2 N 维三段切分（专属 split-N）

```text
N 方向分块策略：mainBlock + firstTail + secondTail
    │
    ├─ n % (coreNum × 256) == 0
    │   → mainBlockSize = 256
    │     mainBlockCount = n / (coreNum × 256)
    │     firstTail/secondTail 不出现
    │
    ├─ n > coreNum × 128
    │   → CalcFullNumBlocksResplitTiling
    │     mainBlockSize = 256 (饱和)
    │     mainBlockCount = n / (coreNum × 256) - 1
    │     tailSize = n - mainBlockCount × mainBlockSize × coreNum
    │     若 tailSize > coreNum × 256：tail 再拆 factor=2
    │       firstTailBlockCount + secondTailBlockCount = 2 × coreNum
    │     否则：firstTailBlockCount + secondTailBlockCount = coreNum
    │     firstTailBlockSize, secondTailBlockSize 按 C0=32 对齐相邻
    │
    └─ n ≤ coreNum × 128
        → CalcNoFullNumBlocksResplitTiling
          mainBlockSize = 256, mainBlockCount = 0
          mainBlkCount = ceildiv(n, 256)
          若 groupNum × mainBlkCount ≥ coreNum：
              firstTailBlockSize = Align(ceildiv(n, mainBlkCount), 32)
              firstTailBlockCount = mainBlkCount
          否则：
              taskNum = max(1, n / 128)
              cubeNumBlocksN = taskNum
              firstTailBlockSize = (n / 32 / taskNum) × 32
              secondTailBlockSize = firstTailBlockSize + 32
              secondTailBlockCount = (n / 32) % taskNum
              firstTailBlockCount = taskNum - secondTailBlockCount
```

### 4.3 baseM 处理

`baseM` 固定为 256（`weight_quant_tiling_detail::BASIC_BLOCK_BASE_M`）；M 维通过 `groupListGm` 累积索引在 Kernel 端按 group 动态切分。

### 4.4 Scale 字段在 split-N 路径的形态

由于 weight-quant 路径下 **A 是 BF16（无 scale），B 是 FP4/FP8（有 scale）**，scale 仅作用在 N 一侧：

- 不存在 `scaleKAL1`（A 无 scale）
- B 侧 scale 在 prologue 阶段反量化为 BF16，对 Tiling 透明（不暴露在 TilingData）
- **Step 3 Scale Coalescing 在 split-N 路径下不适用**，自检报告需写明

---

## 5. 决策树落地（覆盖 analysis.md 五步）

### 5.1 split-M 路径

| 步骤 | 落地建议 |
|------|---------|
| **Step 0** | A、B 均量化 ∧ M_i 较大 → split-M |
| **Step 1 StreamK** | **默认不启用**（StreamK 与 group 切分冲突） |
| **Step 2 Full-Load** | 按 [fullload_tiling.md §1](fullload_tiling.md) 五条门禁；**注意 `Bytes_side` 按单 group 计算** |
| **Step 3 Scale Coalescing** | 默认进入，规则同 [mxfp4_with_scale.md §3.4](mxfp4_with_scale.md#34-scale-合并载入step-3)；**字段映射为 `scaleKAL1` / `scaleKBL1` 的重赋值，scaleL1BufferNum 字段集尚待扩展到 grouped data 结构** |
| **Step 4 MTE2 Preload** | 按 [mte2_preload_tiling.md §1](mte2_preload_tiling.md) 四条门禁；通过则 `enableMte2Preload=true` |

### 5.2 split-N 路径

| 步骤 | 落地建议 |
|------|---------|
| **Step 0** | A=BF16 ∧ B=量化 weight ∧ M_i 较小 → split-N |
| **Step 1 StreamK** | **不启用** |
| **Step 2 Full-Load** | **不启用**（split-N 下 N 段已切到 ≤256，B 已天然小） |
| **Step 3 Scale Coalescing** | **不启用**（A 无 scale，B 在 prologue 反量化） |
| **Step 4 MTE2 Preload** | 按 [mte2_preload_tiling.md §1](mte2_preload_tiling.md) 四条门禁；通过则启用 |

---

## 6. 自检清单（group_matmul 专项）

### 6.1 通用

- [ ] `groupNum`, `M_i 列表`, `K`, `N` 已记录；`groupListGm` 累积索引已确认
- [ ] split-M / split-N 路径选择已根据 §2 规则决定，并在自检报告中给出选型理由
- [ ] 子路径下 Step 1 StreamK 默认不启用的声明已写入

### 6.2 split-M 专项

- [ ] `kAL1` / `kBL1` 推导：`Align(min(stepKa·baseK, K), MX_DIVISOR_SIZE)` 已校验
- [ ] `scaleKAL1` / `scaleKBL1` 推导：`Align(min(max(scaleFactorA·stepKa, scaleFactorB·stepKb)·baseK, K), MX_DIVISOR_SIZE)` 已校验
- [ ] `dbL0C` 决策：`baseM·baseN·4·2 ≤ l0c_size ? 2 : 1` 已校验

### 6.3 split-N 专项

- [ ] N 三段路径分支已确定（`n%(c·256)==0` / `n>c·128` / `n≤c·128`）
- [ ] `mainBlockSize=256` / `baseM=256` 已硬编码
- [ ] tail 段 C0=32 对齐：`secondTailBlockSize - firstTailBlockSize == 32` 已校验
- [ ] 覆盖完整性：`coreNum·mainBlockSize·resplitMainCount + ΣtailBlockSize·tailBlockCount == nSize` 已校验

---

## 7. 与其他变体的差异速查表

| 维度 | 单 matmul / a16w16 | mxfp4 | batch_matmul | gmm-split-M | gmm-split-N |
|------|:-----------------:|:-----:|:-----------:|:-----------:|:-----------:|
| 多核主轴 | (M, N) | (M, N) | (B, M, N) | 累积 M, N | 三段 N |
| StreamK 启用 | 按门禁 | 按门禁 | 默认否 | 默认否 | 默认否 |
| `kL1` 字段名 | kL1 | kL1 | kL1 | **kAL1/kBL1** | 不出现 |
| `scaleKL1` 字段名 | — | scaleKL1 | scaleKL1 | **scaleKAL1/scaleKBL1** | 不出现 |
| `nBufferNum` 下发 | ✅ | ✅ | ✅ | **❌（编译期常量）** | ❌ |
| 尾块字段下发 | ✅ | ✅ | ✅ | **❌（Kernel 动态推）** | ❌（mainBlock + tail 段） |
| Step 3 Scale Coalescing | 不适用 | ✅ | ✅（mx 子路径） | ⚠ 字段映射待扩展 | 不适用 |

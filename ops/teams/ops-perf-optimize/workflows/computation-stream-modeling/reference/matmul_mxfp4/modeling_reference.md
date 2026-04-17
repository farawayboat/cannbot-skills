# matmul_mxfp4 理论建模参考（五要素）

本文件为 **operator-theoretical-modeling** 对 `matmul_mxfp4` 的建模入口。详细 Host 推导、常量与分步公式见本目录内的参考文档与工程源码。

**本地参考资产（均位于本目录 `reference/matmul_mxfp4/` 下）：**

- 流程与算法全文：[matmul_fp4_tiling_flow.md](matmul_fp4_tiling_flow.md)
- 参考生成器（Python 单文件）：[tiling_gen.py](../../scripts/matmul_mxfp4/tiling_gen.py)（含 `TilingData`、`TilingSwat`、`TilingAFullLoad` 等完整逻辑，无需编译）

---

## 1. 输入、输出信息

| 项 | 说明 |
|----|------|
| 问题形式 | 矩阵乘 **C = MatMul(A, B)**，MXFP4 分组量化：A、B 为 FP4 数据，配套 per-group **Scale**（与 MX 分组规则一致，见外链文档 §3 与 Cube 数据路径）。 |
| Shape | **M × K**（A）、**K × N**（B），输出 **M × N**（C）。**算子信息**须提供 **M、N、K** 三个数值；各轴与张量的对应关系以本表为准，**不要求**用户在输入中复述各轴说明。**K 须为偶数**（参考生成器校验）。 |
| 数据类型 | 本参考工程实例化为 **FP4 / FP4**（见 `tiling_gen.py` 中 `TilingSwat(DataType.FP4, DataType.FP4)`）。 |
| 输出给 Kernel | 序列化结构体 **`TilingData`**（见 `tiling_gen.py` 中 `TilingData` dataclass 及 §3–4），描述分块、尾块、核数、L1/L0C 相关控制量。 |

更细的 Scale 形状与 L1 中 A/B/Scale 占用计算见 [matmul_fp4_tiling_flow.md §4.5–4.7](matmul_fp4_tiling_flow.md)。

---

## 2. 计算方式（kernel 侧计算流程，至少一种）

Host Tiling 的目标是为 Cube 流水组织 **GM → L1 → L0A/L0B → L0C 累加 → 写出** 的分块与缓冲策略。抽象成与 Tiling 字段对齐的**主路径**如下（与外链 §4 SWAT 一致；A-Full-Load 为另一策略，见 §2.2）。

### 2.1 SWAT（流式，非 A 全载）

1. 按 **baseM × baseN** 将 (M,N) 切为多个块；K 维按 **baseK** 与 **stepK** 分步累加。  
2. **MTE** 将当前 tile 的 A、B 及对应 **Scale** 搬入 L1；**stepK**、**nBufferNum**、**scaleKL1** 等约束 L1 中数据覆盖的 K 范围与缓冲深度。  
3. **Cube**：L0A/L0B 上执行分块乘加，**L0C** 累加；**dbL0c** 决定 L0C 单/双缓冲。  
4. 尾块场景下通过 **mTailTile / nTailTile**、**mTailMain / nTailMain** 等与边缘合并字段协调最后若干块的大小与并行度。  
5. **usedCoreNum** 与总分块数、尾块拆分共同决定实际占用的 AIC 核数。

逐步对应的 Host 函数链见 [matmul_fp4_tiling_flow.md §8 流程图](matmul_fp4_tiling_flow.md)。

### 2.2 A-Full-Load（可选策略）

在 **CanUseAFullLoad** 满足时，A（或合并后的 A 分块）可更大程度驻留 L1，K 向 **stepKa** 与 SWAT 不同（常见为 A 侧覆盖更大 K、B 侧流式），详见 [matmul_fp4_tiling_flow.md §5](matmul_fp4_tiling_flow.md)。

参考生成器对同一 (M,N,K) 会先后打印 **SWAT** 与 **A-Full-Load**（后者可能抛「不适用」），见 [tiling_gen.py](../../scripts/matmul_mxfp4/tiling_gen.py)。

---

## 3. TilingData 字段与计算流程的绑定

`TilingData` 与 §2 中阶段的对应关系如下（字段定义见 `tiling_gen.py` 中 `TilingData` dataclass）。

| 字段 | 绑定的计算/资源阶段 |
|------|---------------------|
| `m`, `n`, `k` | 问题规模，贯穿分块与尾块计算。 |
| `baseM`, `baseN`, `baseK` | Cube 基本 tile 与 K 步进粒度；决定 L0 上单次计算块大小。 |
| `usedCoreNum` | 多核切分结果，与总分块、尾块拆分相关。 |
| `stepK` | K 向分步（与 Host 中 stepKa/stepKb 收敛后的单一输出），绑定 **K 维流水步长** 与 L1 中 K 覆盖。 |
| `nBufferNum` | L1 缓冲深度策略（如 2/4 缓冲），绑定 **MTE 与计算重叠程度**。 |
| `scaleKL1` | Scale 在 L1 中有效覆盖的 K 范围，绑定 **MX Scale 与 Cube 数据对齐**。 |
| `dbL0c` | L0C 单/双缓冲，绑定 **累加写回与流水线**。 |
| `mTailTile`, `nTailTile`, `mBaseTailSplitCnt`, `nBaseTailSplitCnt`, `mTailMain`, `nTailMain` | 尾块与边缘合并，绑定 **最后若干块的调度与形状**。 |

策略分支（SWAT vs A-Full）在生成器内走不同 `_do_op_tiling` 实现（`TilingSwat` vs `TilingAFullLoad`），但最终 `TilingData` 字段名相同；**数值与适用条件**不同。**算子信息**不包含策略；对比时若用户**计算流程**中明确了 SWAT 或 A-Full，则与对应参考路径对齐，否则默认以 **SWAT** 参考输出为主对比基准（并可在结论中并列 A-Full 是否适用）。

---

## 4. 由算子信息生成一种 TilingData（字段含义 + 可复现命令）

### 4.1 参考生成器

直接运行 Python 脚本，无需编译：

```bash
TILING_REF="<本文件所在目录的绝对路径>"
python3 "$TILING_REF/tiling_gen.py" <M> <N> <K> [--aic-num <n>] [--l1-size <bytes>] [--l0a-size <bytes>] [--l0b-size <bytes>] [--l0c-size <bytes>] [--ub-size <bytes>]
```

默认平台参数在 [tiling_gen.py](../../scripts/matmul_mxfp4/tiling_gen.py) 的 `main()` 函数中定义（如 `aic_num=32`、`l1_size=524288` 等）；可通过命令行覆盖。

脚本顺序打印 **SWAT** 与 **A-Full-Load** 两套结果。**算子信息**不声明策略；与用户对比时，若用户计算流程未指定分支，默认以 **SWAT** 输出为主对比基准，必要时说明 A-Full 参考值或「不适用」原因。

### 4.2 字段含义速查

| 字段 | 含义 |
|------|------|
| `m` / `n` / `k` | 原始 M、N、K。 |
| `baseM` / `baseN` / `baseK` | 基础分块大小（L0 粒度）。 |
| `usedCoreNum` | 实际使用的 AIC 核数。 |
| `stepK` | K 向步进（与 SWAT/A-Full 路径推导结果对应）。 |
| `nBufferNum` | L1 缓冲数（如 2 或 4）。 |
| `scaleKL1` | L1 中 Scale 覆盖的 K 范围相关量。 |
| `dbL0c` | L0C 缓冲模式（1=单缓冲，2=双缓冲）。 |
| `mTailTile` / `nTailTile` | 尾块在 M/N 方向的进一步拆分。 |
| `mBaseTailSplitCnt` / `nBaseTailSplitCnt` | 边缘合并后的块计数相关量。 |
| `mTailMain` / `nTailMain` | 合并后的尾块 M/N 大小（无合并时与分块推导一致）。 |

更细的推导与示例数值见 [matmul_fp4_tiling_flow.md §7](matmul_fp4_tiling_flow.md)。

### 4.3 L1 上为何会「打开乒乓」（`nBufferNum` 为 4 或 2），以及为何不是单缓冲

本节回答：**为什么在参考 SWAT 路径下 L1 侧会出现双缓冲/四缓冲（乒乓）**，而不是仅一句「生成器产不出 1」。

**（1）流式路径的并行语义**

SWAT 在 K 维上是 **流式**：反复把 **A、B 及 MXFP Scale** 从 GM 经 MTE 搬入 L1，再由 Cube 从 L1 经 L0 做乘加。若 L1 上 **只有一套** tile 槽位（单缓冲），则典型时序是「搬完 → 再算 → 再搬」，**MTE2 与 Cube 难以在同一套数据上持续重叠**，吞吐会受限于串行。

要在 **搬运与计算** 之间做流水线重叠，L1 上需要 **至少两套** 可轮换的缓冲：**一套供当前计算消费，另一套供 MTE 预取下一拍数据**——这就是 **乒乓（双缓冲）** 的含义。`nBufferNum` 取 **2** 时，对应在 L1 深度上采用 **双缓冲** 档位；取 **4** 时，对应更深的 **四缓冲** 档位（在 L1 预算允许时优先尝试），用于更强的流水重叠。二者都是 **为流式 + 访存与计算重叠服务**，不是无意义的标量。

**（2）Host 如何选定 4 还是 2**

实现见 [tiling_gen.py](../../scripts/matmul_mxfp4/tiling_gen.py) 中 `TilingSwat._calculate_default_n_buffer_num()`：按当前 `stepK`、`baseK`、`baseM`/`baseN` 与 `scaleKL1` 估算 **若按四缓冲布局** 时 A、B 与 Scale 在 L1 上的总占用，并与 `l1_size` 比较：

- 若 **放得下** → `nBufferNum = 4`（四缓冲，更深乒乓）；  
- 若 **放不下** → **回退** `nBufferNum = 2`（双缓冲，仍是乒乓，但比四路更省 L1）。

公式与叙述亦见 [matmul_fp4_tiling_flow.md §4.7](matmul_fp4_tiling_flow.md)。

**（3）为何回退到 2 仍算「开了 L1 乒乓」**

回退 **不是** 为了变成「无乒乓的单缓冲」，而是在 **L1 容量约束** 下，**放弃四路深度，仍保留双路**，以便在有限 L1 内 **继续** 维持 MTE 与 Cube 的 **基本重叠**。因此用户若把「不开乒乓」理解为 **L1 单缓冲（`nBufferNum=1`）**，与参考 SWAT 在 **`nBufferNum=2`** 上的选择 **在语义上不一致**：参考侧 **仍然** 为 L1 配置了 **双缓冲档位**。

**（4）为何参考里没有 `nBufferNum = 1`**

本参考 Tiling 引擎把 L1 缓冲深度 **离散成两档（4 / 2）** 写入 `nBufferNum`，**没有**实现「单槽、完全不乒乓」的档位：这与 **SWAT 流式 + 重叠** 的默认目标一致。因此若用户期望 **1**，差异应解释为 **建模假设不同**（单缓冲 vs 流式双/四缓冲），而不仅是「工具打不出数字」。

### 4.4 SWAT 路径下 TilingData 的代码生成顺序与逐项溯源

以下对应 **`TilingSwat._do_op_tiling()`**（[tiling_gen.py](../../scripts/matmul_mxfp4/tiling_gen.py)）及基类 **`TilingBase.get_tiling_data()` → `_do_op_tiling()`**。**A-Full-Load** 另有一套 `TilingAFullLoad._do_op_tiling()`，字段写入点不同，对比时须先对齐策略。

#### 4.4.1 Host 调用链（生成顺序）

```text
get_tiling_data(m, n, k)               # TilingBase 入口
  set_platform_info(plat)              # 平台：aic_num, l1_size, l0c_size, …
  _do_op_tiling()                      # SWAT (TilingSwat)
    _init_common_tiling_state()
      _calc_basic_block()              # baseM/N/K, mBlockCnt, nBlockCnt, tailBlockCnt, m/nTailSize
      _optimize_edge_basic_block()     # 可选：M 向边缘合并 → mTailMain, mBaseTailSplitCnt
      _can_use_a_full_load()           # 仅标志位，供策略判断；不直接写 TilingData
    _prepare_run_info()                # SWAT：清 A 全载标志等
    _calc_tail_basic_block()           # tailBlockCnt>0 时：mTailTile, nTailTile
    _init_l0c_buffer_mode()            # dbL0c：两 tile 能否同时放入 L0C
    _calc_path_specific_l1()
      _get_depth_a1b1() / 对称深度 …  # depthA1, depthB1
      _cal_step_ks()                   # stepKa, stepKb，互相对齐、上限 4
      _cal_scale_factors()             # scaleFactorA/B，受剩余 L1 与上下限约束
    _calc_scale_kl1()                  # scaleKL1 = min(A侧窗口, B侧窗口)
    _calculate_default_n_buffer_num()  # nBufferNum：4 或 2
    _build_tiling_data()               # 汇总写入 TilingData
```

```mermaid
flowchart TD
  A[get_tiling_data_m_n_k] --> B[_calc_basic_block]
  B --> C[_optimize_edge_basic_block]
  C --> D[_calc_tail_basic_block]
  D --> E[_init_l0c_buffer_mode]
  E --> F[_calc_path_specific_l1]
  F --> G[_calc_scale_kl1]
  G --> H[_calculate_default_n_buffer_num]
  H --> I[_build_tiling_data]
```

#### 4.4.2 字段 → 代码来源与「与用户值不一致」时的说明角度

| 字段 | 主要写入/计算位置 | 依赖什么 | 与用户值不一致时，可引用的原因方向 |
|------|-------------------|----------|-----------------------------------|
| `m`, `n`, `k` | `_build_tiling_data()` ← `self.m/n/k` | `get_tiling_data` 入参 | 用户 Shape 与生成器输入不一致；或 K 非偶数导致未进入同一合法输入。 |
| `baseM`, `baseN`, `baseK` | `_calc_basic_block()`，必要时 `_adjust_basic_block()` | `self.m/n/k`、**aic_num**、L0A 容量与 **FP4** 下 baseK 上限等 | 块数 \< aic_num 会触发 **再平衡**；baseK 受 **L0A** 与 **BASEK_LIMIT** 等约束；与用户手算分块不同。 |
| `mTailTile`, `nTailTile` | `_calc_tail_basic_block()` | `tailBlockCnt`、**aic_num**、`baseM/N` 与尾块大小 | 仅在 **有尾块**（`tailBlockCnt>0`）时扩展；需在 **可用核数** 与 **CUBE_BLOCK** 粒度下搜索。 |
| `mBaseTailSplitCnt`, `mTailMain` | `_optimize_edge_basic_block()`（M 向合并） | M 尾块、`self.k` 是否 **cacheline 对齐**、滑动窗口 | 无尾块或不对齐时可能保持默认 **1 / 0**；用户若假定合并结果需对照 **是否进入合并分支**。 |
| `nBaseTailSplitCnt`, `nTailMain` | SWAT 中主要由 **RunInfo 默认值**（见 `tiling_gen.py` 中 `RunInfo` dataclass） | N 向合并在本 SWAT 路径中未像 M 一样扩展 | 常见为 **1 / 0**；若与用户 N 向假设不同，说明 **当前路径只实现 M 向 OptimizeEdge**（以代码为准）。 |
| `usedCoreNum` | `_build_tiling_data()` 分支 | `totalBlockCnt`、`tailBlockCnt`、`mTailTile`、`nTailTile`、**aic_num** | `totalBlockCnt>1` 或 **无尾块** 时常为 **满 aic_num**；否则为 **尾块数×mTailTile×nTailTile**。用户按「总块数」估算易与尾块分支不一致。 |
| `dbL0c` | `_init_l0c_buffer_mode()` | **baseM×baseN×DATA_SIZE_L0C×2 ≤ l0c_size** 则 2，否则 1 | 用户期望双缓冲累加但 **L0C 放不下两片 tile** 时只能为 **1**。 |
| `scaleKL1` | `_calc_scale_kl1()` | `scaleFactorA/B`、`stepKa/stepKb`、`baseK`（取两侧较小有效 K 窗） | 与 **Scale 复用**、**stepK** 及 **_cal_scale_factors** 后因子有关；改 L1 深度会连锁影响。 |
| `stepK` | `_build_tiling_data()` ← `min(stepKa, stepKb)` | `_cal_step_ks()`：`depthA1/B1` → `stepKa=depthA1//DB_SIZE` 等，再对齐、**上限 4**（`DB_SIZE`=2，见 `tiling_gen.py` 常量区） | 用户只盯 K/baseK 易忽略 **depth 搜索** 与 **A/B 对齐**；与参考不一致时查 **depth** 与 **_cal_step_ks**。 |
| `nBufferNum` | `_calculate_default_n_buffer_num()` | **四缓冲**估算占用 vs **l1_size**；及 **scaleKL1**；实现**仅 4 或 2 两档** | 见 **§4.3**；不存在 **1**。 |

#### 4.4.3 stepK 只能是 2 的幂的原因

`stepK` 的推导链路为 `_get_depth_a1b1()` → `_cal_step_ks()` → `_build_tiling_data()`。其中 `_get_depth_a1b1()` 在第一轮对称搜索（`depth_init=1`）时采用**倍增搜索**策略：

```python
depth_scale = 1
while depth_scale * per_depth_size < left_size:
    depth_scale *= 2
depth_scale = depth_scale if depth_scale == 1 else depth_scale // 2
```

该策略使 `depth_init` **只能为 2 的幂**（1, 2, 4, 8…）。第二轮独立深度细化（`depth_init > 1`）时，虽然逻辑不同（`left_size // per_depth_size` 后做 512 对齐回退），但仍是 `depth_init * depth_scale`，结果也是偶数。最终 `stepK = depth // DB_SIZE`（`DB_SIZE=2`），因此 **stepK 只能取 1, 2, 4**（受上限 4 约束），**不会出现 3, 5, 6 等非 2 幂值**。

若用户期望 `stepK=3`（对应 `kL1 = 3 * baseK = 768`），差异应解释为：

1. **生成器的 depth 倍增搜索机制**限制了候选空间，只能产出 2 的幂，不是「参考不支持 3」
2. **实际 pingpong 实施中 `L1_BUFFER_NUM=3`（`kL1=768`）的理论依据是尽可能用满 L1 空间**——在双缓冲（`PINGPONG_NUM=2`）约束下，`L1_BUFFER_NUM` 的选取原则是：在满足 `2 × singleBufferSize ≤ l1_size` 的前提下，**最大化 `L1_BUFFER_NUM`**，使每个 buffer 覆盖尽可能多的 K 范围，减少外层循环迭代次数，从而减少流水起停开销。具体推导：

   以 `baseM=baseN=256, baseK=256` 为例，单个 buffer 占用为：
   ```
   singleBuffer = (baseM + baseN) × kL1 / 2           # A + B (FP4 半字节)
                + (baseM + baseN) × ceil(kL1/32)       # ScaleA + ScaleB
   ```
   | `L1_BUFFER_NUM` | `kL1` | singleBuffer (bytes) | × 2 (pingpong) | vs L1 (524,288) |
   |-----------------|-------|---------------------|-----------------|-----------------|
   | 2 | 512 | 139,264 | 278,528 | ✅ 53% 利用率 |
   | **3** | **768** | **208,896** | **417,792** | **✅ 80% 利用率** |
   | 4 | 1024 | 278,528 | 557,056 | ❌ 溢出 |

   因此 **`L1_BUFFER_NUM=3` 是在 pingpong 双缓冲约束下，L1 利用率最高的合法值**

3. 生成器输出的 `stepK` 与实施阶段的 `L1_BUFFER_NUM` 是两个独立概念——前者是 K 向分步的理论档位（受 depth 搜索机制约束），后者是面向 pingpong 实施的 L1 空间最优利用。在对比报告中应**同时说明**二者的关系与差异，避免用户混淆

#### 4.4.4 使用方式（与 §5 衔接）

当用户某一 **TilingData** 字段与 `tiling_gen.py` / 本节表不一致时，应 **按上表定位到函数**，再结合 **Shape、PlatformInfo（l1_size/l0c_size/aic_num）** 是否与用户一致，给出 **可复述的因果链**（避免只报「和参考不一样」）。若用户平台与默认值不同，须先对齐 **`--aic-num`、`--l1-size`、`--l0c-size` 等** 再比字段。

---

## 5. 双流程 / 双 Tiling 相似性判定与差异解释

对比对象：**用户给出的计算流程（含 tiling）** 与 **§2–§4 理论流程 + 参考 TilingData**。若需与参考生成器某一策略分支对齐，以用户**计算流程**中是否写明 SWAT/A-Full 为准；**算子信息**不含策略字段。

### 5.1 是否「流程相似」

满足以下可认为 **计算流程相似**（同构）：

- 阶段顺序一致：**分块 →（可选）边缘合并与尾块处理 → L1/L0C 配置 → K 向流水 → 多核占用** 的因果关系一致；  
- 若涉及 SWAT / A-Full 分支，用户**计算流程**中的策略描述与对比所选参考分支一致；未描述时，以 **SWAT** 参考路径为默认对齐对象。

若一方为 SWAT、另一方为 A-Full-Load，或一方缺少「K 向分步 + L1 深度」等关键阶段，通常判为 **流程不相似**（见 §5.4）。

### 5.2 流程相似，仅 Tiling 数值不同

- **判定**：字段集合与语义一致，仅 `baseM/baseN/baseK`、`stepK`、`nBufferNum`、`scaleKL1`、`usedCoreNum`、尾块相关整数等**数值**不同。  
- **解释方向**：shape 变化、尾块与核利用率（`_adjust_basic_block`、尾块拆分）、L1 预算与回退（`nBufferNum` 2↔4）、L0C 容量导致 `dbL0c` 变化、MX Scale 覆盖（`scaleKL1`）等，见外链 §4 各子节；**逐项字段**请查 **§4.4.2** 表。  
- **特别地（用户 `nBufferNum=1` vs 参考 `nBufferNum=2`）**：必须先按 **§4.3** 说明 **为何参考 SWAT 在 L1 上采用双缓冲（乒乓）**；再指出参考 **未提供单缓冲档位**，与用户「完全不开 L1 乒乓」的假设 **不一致**。不得仅用「`tiling_gen` 产不出 1」敷衍，须落到 **流式重叠 + L1 离散档位** 的原因链上。

### 5.3 流程相似，但 Tiling「不一致」（字段名或语义）

- **判定**：阶段同构，但字段**名称**、**个数**或与阶段的**绑定关系**与用户表不一致（例如用户用自定义中间变量，或另一版本 Tiling 结构）。  
- **解释**：给出 **字段对照表**（用户字段 → `TilingData` 字段）；若语义一对多/多对一，说明 Host 打包规则（见 `_build_tiling_data` 相关外链章节）。

### 5.4 计算流程不相似

- **判定**：策略不同（SWAT vs A-Full）、或用户流程缺少 MTE/L1/Cube/K 累加等关键阶段、或数据依赖顺序不同。  
- **解释**：说明 **为何** Host 在何种 shape/资源下选择另一策略（见 [matmul_fp4_tiling_flow.md §5.1 CanUseAFullLoad](matmul_fp4_tiling_flow.md) 与 SWAT 通用场景），不要强行用「仅微调 tiling 数值」概括。

---

## 自检清单（Agent 执行本算子建模前）

- [ ] §1–§5 均已存在且可引用本地参考文档完成推导  
- [ ] 若涉及 **`nBufferNum`** 与用户期望冲突，已阅读并可复述 **§4.3**（为何 L1 乒乓、4/2 回退、无单缓冲档位）  
- [ ] 若涉及 **`TilingData` 任意字段**与用户值不一致，已能对照 **§4.4** 定位到 **函数与依赖**  

若缺任一项，应对用户返回：**该算子建模暂未支持**（对本 `op_id` 不适用）。

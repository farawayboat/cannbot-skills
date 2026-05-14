# FlashAttention 类 Tiling 设计模式

**适用**：FlashAttention / GQA / MHA (推理+前向) | **架构**：`__mix__(1,2)` AIC+AIV | **平台**：跨芯片，禁止硬编码

> 实现级细节（代码模板、K1-K31 约束、反模式索引）见 [`ascendc-direct-invoke-template/references/flashattention/methodology.md`](../../../ascendc-direct-invoke-template/references/flashattention/methodology.md)

---

## 1. 架构选型

| 决策 | 推荐 | 禁止 |
|------|------|------|
| Kernel 类型 | `extern "C" __global__ __mix__(1, 2)` | 拆分为多个独立 kernel |
| UB 模式 | **统一 Streaming**（K24，单一代码路径） | 朴素模式（buffer ∝ m×D）；D 分档双路径 |
| Cube 分块 | L0 级 K25 k-axis + L1 级 K25a M/K 双轴 | 全 D 一次性塞 L0/L1 |
| 流水线 | 三级流水（数据流 C1→V1→C2→V2，loop body 乱序执行 C1→V2→V1+C2，PRELOAD_TASK_CACHE_SIZE=3） | 四级或纯串行 |

---

## 2. 多核切分策略

### 2.1 任务维度

```
taskIdx → (batch, kvHead, gS1Block, gBlock)

  gBlock   = taskIdx % gBlocksPerKvHead           // GQA group 合并维度
  gS1Block = (taskIdx / gBlocksPerKvHead) % gS1BlocksPerHead  // Q 序列切分
  kvHead   = (taskIdx / (gBlocksPerKvHead × gS1BlocksPerHead)) % Hkv
  batch    = taskIdx / (gBlocksPerKvHead × gS1BlocksPerHead × Hkv)
```

### 2.2 不变量

| # | 约束 | 违反后果 |
|---|------|---------|
| I2 | 同 kvHead 的 G 个 qHead **必须在同一 task** | KV 重复搬运 G 次，性能塌陷 |
| I4 | s2 循环**必须在 task 内部顺序执行**，禁止放入任务分发维度 | 多核死锁 / 精度崩塌 |

### 2.3 核数

```cpp
// Host 侧 Tiling，必须查询，禁止硬编码（K19）
uint32_t aicNum = PlatformAscendC::GetCoreNumAic();
usedCoreNum = min(aicNum, totalTasks);
```

各核处理不同 task，负载均衡由 task 的均匀分解保证。空闲核在 kernel 入口处 `if (aiCoreIdx >= taskStart && ...)` 跳过。

---

## 3. UB 切分策略

### 3.1 Streaming 模式（唯一路径）

UB 用固定大小 buffer，与 D 解耦。O_acc 存 GM workspace 不占 UB。

```
mSplitSize = BUFFER_SIZE_BYTE_32K / (D_align × sizeof(float))

D=64  → mSplitSize=128 (loop 1, mPerTaskMax=128 一次装完)
D=128 → mSplitSize=64  (loop 1~2)
D=256 → mSplitSize=32  (loop 2~4)
D=512 → mSplitSize=16  (loop 4~8)
D=1024→ mSplitSize=8   (loop 8~16)
```

### 3.2 UB 预算验算

> **数值约定**：以下是 *设计参数* 选定为 `mPerTaskMax=128, PRELOAD_NUM=2, BUFFER_SIZE_BYTE_32K, dtype=fp16/bf16` 时的占用量级。**硬件 UB 总容量必须用 `PlatformAscendC::GetCoreMemSize(CoreMemType::UB, &ubSize)` 查询**（K19），下表的"上限"列就是查询结果，禁止写死。

| 类型 | 占用量级 | 与什么相关 |
|------|---------|----------|
| inputQue (depth=2) | 64 KB | BUFFER_SIZE_BYTE_32K × depth |
| outputQue / tmpBuf / softmaxTmpBuf | 各 16~32 KB | 设计参数 + SoftmaxFlashV2 Host Tiling |
| softmaxMax/Sum/Exp（×PRELOAD_NUM） | 共 ~24 KB | `mPerTaskMax × {8,16} × {2,4} × PRELOAD_NUM` |
| causalMask（原地操作） | 0 KB | — |
| **占用合计** | **≈ 152 KB** | 与 D 无关（streaming 已解耦） |
| **硬件上限** | `PlatformAscendC::GetCoreMemSize(CoreMemType::UB)` | 查询结果，因芯片不同 |
| **校验** | 占用合计 ≤ 硬件上限 | 不满足则下调 `mPerTaskMax` |

逐项字节数公式与精确数值见 [`methodology.md` §2.1](../../../ascendc-direct-invoke-template/references/flashattention/methodology.md)。

> **参考量级**：dav-2201/910B 单核 UB ≈ 192 KB（实测）；dav-3510 等新平台容量更大，**仅作"已落地配置 PASS"的参考点，不作设计假设**。

### 3.3 Buffer 规划原则

| 原则 | 说明 |
|------|------|
| **inputQue depth=2** | 同时持有本轮 PV chunk 和上轮 O_acc chunk |
| **无 ∝ m×D 的 UB buffer** | 禁止 oAccUbBuf_ / oAccPrevBuf_ / pvUb / sumBcastBuf_ |
| **sum 广播用 BinaryRepeatParams** | `src1RepStride=1` 在 Div 内自动广播，无需中间 buffer |
| **causal mask 原地操作** | 直接在 sHalf 上写 -65504，不分配独立 buffer |

### 3.4 Queue 容量验算（FA references 阶段 1 扩展）

Tiling 设计阶段必须完成以下 Buffer 验算，**不只是 L1/L0**。Queue 容量验算是 FA 类 multi-task / multi-s2 场景下精度回归的最小必要门禁，遗漏会导致 "奇/偶 task FAIL" 类隐性 bug。

#### 验算项 1：L1/L0 验算

详见 §4（L1 容量规划，K25a）与 [`methodology.md` §3.A K25 / §模板 0`](../../../ascendc-direct-invoke-template/references/flashattention/methodology.md)。

#### 验算项 2：Queue 容量验算

设计阶段必须列清单：

**(a) 列出所有 Queue 的容量配置**：

| Queue 名 | 单槽容量 (bytes) | depth | 总占用 (bytes) |
|---------|----------------|-------|---------------|
| `inputQue` | `BUFFER_SIZE_BYTE_32K = 32 KB` | 2 | 64 KB |
| `outputQue` | `BUFFER_SIZE_BYTE_32K = 32 KB` | 1 | 32 KB |
| 其他 `TQue`（按算子需要） | … | … | … |

**(b) 列出所有 kernel 内单次 DataCopy 量**：

例：V1 `DataCopy(sFloat, mm1ResGm, mEff × cols)` — 单次 bytes = `mEff × cols × sizeof(elem)`

**(c) 验算公式**：每次 DataCopy 量必须 ≤ 对应 Queue 的单槽容量

| 场景示例 | 单次 DataCopy | 单槽容量 | 是否需要 chunk |
|---|---|---|---|
| V1 `mEff=64 cols=128 float` | 32 KB | 32 KB | 临界，建议 chunk |
| V1 `mEff=128 cols=128 float` | 64 KB | 32 KB | **必须 chunk** |
| V1 `mEff=16 cols=64 float` | 4 KB | 32 KB | 不需 chunk |
| V2 `dealRows=64 D=128 float` | 32 KB | 32 KB | 临界，建议 chunk |
| V2 `dealRows=32 D=256 float` | 32 KB | 32 KB | 临界，建议 chunk |
| V2 `dealRows=16 D=512 float` | 32 KB | 32 KB | 临界，建议 chunk |

**(d) 超出处理**：若单次 DataCopy 量超过单槽容量 → 必须做 chunk loop 切分（V1/V2 均需），参考 [`methodology.md K29`](../../../ascendc-direct-invoke-template/references/flashattention/methodology.md)。切分公式：

```
mSplit = inputQueSlotBytes / (cols × sizeof(elem))
```

#### 验算项 3：踩坑警告

**单次 DataCopy 量超出单槽容量** 的典型 bug 路径：
1. 单次 `DataCopy` 量 > 单槽容量时，溢出部分写入邻接 buffer
2. 在单 task / 单 s2 场景可能蒙混过关（恰好邻接 buffer 没人覆写）
3. 扩展到 multi-task / multi-s2 场景时，被并发 task 覆写 → 表现为 "奇/偶 task FAIL" 或周期性 chunk 错位
4. 因此 **Tiling 设计期就必须做此验算**，不能留到 kernel 实现期才发现

**最小复现条件**：`mEff × cols × sizeof(float) > inputQue 单槽` + `tasksPerCore > 1`（或 `s2N ≥ 3`）

**反模式速查**：
- 把 V1 一次性 `DataCopy(mm1ResGm, mEff × Bk × sizeof(float))` 不做 chunk —— Bk=128 + mEff=64 + float 时单次 32 KB，与单槽容量临界；mEff > 64 时溢出
- V2 已做 chunk loop（streaming UB 模式）但 V1 没做（早期实现疏漏） —— V1/V2 必须对称做 chunk loop（K29）

---

## 4. L1 容量规划（K25a）

L1 buffer 容量有限，Nd2Nz 一次性搬全 Q 可能超出单槽容量。

### 4.1 验算公式

> **硬件容量必须查询**：A1/B1 端口容量分别用 `PlatformAscendC::GetCoreMemSize(CoreMemType::L1_A, &l1aSize)` / `CoreMemType::L1_B`（K19），下文 `L1_QP_SIZE` / `L1_KV_SIZE` 是**设计阶段为 Q/P 与 K/V 在 A1/B1 上分配的预算**（≤ 查询结果）。

```
perSlotElems = L1_QP_SIZE / PRELOAD_NUM / sizeof(Q_T)
若 mPad × D > perSlotElems → 必须 M 轴 L1 分块
```

### 4.2 两套已验证的预算分配

下表两种配置都是 **A1/B1 端口预算的分配方案**（非硬件容量本身），任选其一前必须先查询硬件容量、确认所选预算 ≤ 端口实际容量：

| 参数 | 精简预算 (D≤256 已验证) | 扩容预算 (D≥512 已验证) |
|------|----------------------|--------------------------|
| L1_QP_SIZE (A1 端口预算) | 64 KB × 2 槽 = 128 KB | 128 KB × 2 槽 = 256 KB |
| per-slot Q 容量 | 32 KB | 128 KB |
| L1_KV_SIZE (B1 端口预算) | 64 KB | 128 KB × 2 槽 = 256 KB |
| D=512 时 Q 需求 (mPad=64,fp16) | 64 KB > 32 KB **溢出** | 64 KB < 128 KB ✅ |
| M_BASE | 64 | 128 |
| K_BASE | 256 | 128 |

选用规则：
- D ≤ 256 → 精简预算够用
- D ≥ 512 → **强制扩容预算或实现 L1 M 轴分块**（只搬 M_BASE 行到 L1，多轮外循环）
- 任一情况下若硬件 A1/B1 端口容量小于预算 → 必须按硬件实际容量下调预算并同步缩小 M_BASE / K_BASE

---

## 5. Host Tiling 决策

### 5.1 决策流程

```
输入:
  - 用户 shape: (B, Sq, Sk, Hq, Hkv, D)
  - 硬件容量（必须查询，禁止硬编码）：
      UB    = PlatformAscendC::GetCoreMemSize(CoreMemType::UB, ubSize)
      L1_A  = PlatformAscendC::GetCoreMemSize(CoreMemType::L1_A, l1aSize)
      L1_B  = PlatformAscendC::GetCoreMemSize(CoreMemType::L1_B, l1bSize)
      aicNum = PlatformAscendC::GetCoreNumAic()

步骤 1: mPerTaskMax
  streaming 模式与 D 解耦，取 M_BASE（推荐 128，最小 64）

步骤 2: prefill / decode 分流
  decode (Sq=1): Bq=1, gMaxPerTask=min(G, mPerTaskMax)
  prefill (Sq≥mPerTaskMax): Bq=mPerTaskMax, gMaxPerTask=1
  prefill (Sq<mPerTaskMax): Bq=Sq, gMaxPerTask=min(G, mPerTaskMax/Sq)

步骤 3: s2BaseSize (Bk)
  推荐 64~128。受 SoftmaxFlashV2 half 重载 srcK≥128 下限约束。
  尾块 curBk<128 时需降级到 float 重载或 isBasicBlock=true。

步骤 4: mSplitSize
  = BUFFER_SIZE_BYTE_32K / (D_align × sizeof(float))
  cap 到 [1, mPerTaskMax]

步骤 5: 多核
  totalTasks = B × Hkv × gBlocks × gS1Blocks
  usedCoreNum = min(aicCoreNum, totalTasks)

步骤 6: GM workspace
  mm1ResSlotSize = mPadPerSlot × s2BaseAlign × sizeof(float)
  mm2ResSlotSize = mPadPerSlot × D_align × sizeof(float)
  bmm2ResSlotElems = mPadPerSlot × D_align
  per-core = mm1Res×2 + vec1Res×2 + mm2Res×2 + vec2Res×3(或2)
  total = per-core × usedCoreNum  (bf16 路径不需要任何额外 V workspace，走 K14b Cube 直通 bf16)
```

### 5.2 GQA 特别注意事项

- **mEff 行排布 Bq-major**：`row(g,i) = g×Bq + i`。违反会导致 causal mask / per-row Mul / 输出写回三处错位
- **GQA mPad>16 验证**：打开 gqa 维度后必须跑 (a) 单 s2+mPad>16、(b) 多 s2+mPad=16、(c) 多 s2+mPad>16 三个组合

---

## 6. GM Workspace 布局

```
Per-core (PRELOAD_NUM=2, PRELOAD_TASK_CACHE_SIZE=3):
  mm1ResGm:  mPadPerSlot × s2BaseAlign × sizeof(float)   × 2 槽
  vec1ResGm: mPadPerSlot × s2BaseAlign × sizeof(KV_T)    × 2 槽   (与 KV_T 同型；fp16→half, bf16→bfloat16_t)
  mm2ResGm:  mPadPerSlot × D_align × sizeof(float)       × 2 槽
  vec2ResGm: mPadPerSlot × D_align × sizeof(float)       × 3 槽 (或 2)

bf16 路径不需要任何额外 V workspace：走 K14b Cube 直通 bf16，
V 全程 bf16（GM → Nd2Nz → L1 → LoadData2D ifTranspose=true → L0B → Mmad(bf16×bf16→fp32)），
无任何 Cast / pre-cast / Reinterpret / halfVGm 中转，
详见 ascendc-direct-invoke-template/references/flashattention/methodology.md K14b
```

| 槽类型 | 槽数 | 语义 |
|--------|------|------|
| mm1ResGm / mm2ResGm | PRELOAD_NUM=2 | Cube↔Vector 跨核握手 |
| vec2ResGm | PRELOAD_TASK_CACHE_SIZE=3 | V2 自读自写 O_acc |

---

## 7. 编译宏策略

条件性功能（causal / bf16）走编译宏分离，禁止运行期 if：

```cmake
add_executable(fa_fp16_noncausal ...)                          # 无宏
add_executable(fa_fp16_causal ...)                             # -DGQA_ENABLE_CAUSAL
add_executable(fa_bf16_noncausal ...)                          # -DUSE_BF16
add_executable(fa_bf16_causal ...)                             # -DGQA_ENABLE_CAUSAL -DUSE_BF16
```

TBuf 成员存在性影响 UB 布局，运行期分支不能避免布局漂移。

---

## 8. 精度门禁

| dtype | 场景 | atol |
|-------|------|------|
| fp16 | non-causal | 2e-3 |
| fp16 | causal | 6e-3 |
| bf16 | non-causal | 6e-3 |
| bf16 | causal | 1e-2 |

---

## 9. D 维度扩展

| D 范围 | 注意事项 |
|--------|---------|
| D ≤ 128 | MVP 默认，K25 单次 Mmad 即可 |
| D = 256 | fp16: 正常。bf16: 走 K14b 标准模板（Cube 直通 bf16，与 fp16 同型，仅 dtype 不同），不可走 host 预转换（违反 development-guide §1.4） |
| D ≥ 256 | V LoadData2D `ifTranspose=true` **可能触发** A2 L0B `read/write conflict` 风险（GQA 重评估推翻早期"必崩"断言，更可能根因是参数公式错位）；正确处理路径：按 [`cube_matmul_pattern.md` 「正确参数公式」](../../../ascendc-direct-invoke-template/references/flashattention/cube_matmul_pattern.md) 重写（A2 official sample E1/E2/...），**禁止** Host CPU V 预转置 |
| D ≥ 512 | **强制 K25a**：L1 M/K 双轴分块 + L1 buffer 扩容到 §4.2 扩容预算 |
| bf16 + D ≥ 512 | 走 K14b Cube 直通 bf16（V 全程 bf16，Mmad bf16×bf16→fp32，accumulator fp32），结构上消除 fp16 中转链饱和；早期 "K26 硬限 D ≤ 256" 是非标准 bf16↔half 中转路径的历史观察，已被 K14b 取代；bf16 + 大 D 精度上界以 Cube 直通 bf16 实测为准 |

---

## 10. FA 子族扩展点

不同 FA 子族复用 §1-§9 的设计骨架，仅在**扩展点**上特化。本节给出三个已蒸馏子族（GQA、MLA、FlashDecoding）的差异速查，便于设计阶段选定子族后定位实现层细节。

### 10.1 子族总览

| 子族 | 数学差异 | Cube 端扩展 | Vector 端扩展 | Workspace 扩展 |
|------|---------|------------|--------------|---------------|
| **FA / GQA**（默认） | Hq = G × Hkv（GQA 合并 G 个 qHead 到一个 task） | Q/K/V 三类 L1 buffer 各自分槽，L1 rotation **2 深** | 标准 SoftmaxFlashV2 + streaming V2 | 标准 4 段（mm1/vec1/mm2/vec2） |
| **MLA** | Latent absorption：KV 压缩为 1 个 latent vector，`kvHeadNum=1` 强制 | L1 rotation **7 深**（QP 4 + KV 3），需要 int32 中间 workspace | 新增 `AmlaVecCompute` + `ProcessAmlaNupdate` 计算链 | 增加 `mm2ResInt32Gm` 段（int32） |
| **FlashDecoding** | Split-KV：将单个 decode（Sq=1）的 KV 按段拆给多核并行 reduce | **不走 Cube**（无 Mmad/Fixpipe） | `TaskInfo` 替代 RunInfo；`ComputeScaleValue` 替代 SoftmaxFlashV2 | 新增 `accumOutGm` + `lseMaxFdGm` + `lseSumFdGm`（partial reduce） |

> 选型规则：
> - Sq ≥ 1, Hq/Hkv = G ≥ 1 → FA / GQA（默认路径，本文档主体）
> - KV 经过 latent compression（如 DeepSeek-V2 MLA）→ MLA 子族
> - Sq = 1（纯 decode）且 Sk 极大（> 2K）且核数有富余 → FlashDecoding 子族（split-KV decode）

### 10.2 L1 buffer rotation 深度（K25b）

L1 rotation 深度因子族而异，**任务级 PRELOAD 与 L1 槽数不同**：

| 子族 | L1 QP 槽数 | L1 KV 槽数 | 触发理由 |
|------|-----------|-----------|---------|
| FA / GQA 推理 (default) | 2 | 2 | 标准 task 级双缓冲；GQA 中 K/V 在同 kvHead 内复用，不需要更深 |
| GQA prefill（高吞吐） | 2 | 2-3 | K/V 长 KV 场景预取 1 个 chunk 提升 mte2 利用率 |
| MLA | 4 | 3 | Latent absorption 需保留更长历史以做 K_compressed 的多轮 Mmad |
| FlashDecoding | n/a | n/a | 不走 Cube |

**反模式**：把 `PRELOAD_NUM`（Cube↔Vector 跨核握手槽，固定 = 2）和 L1 rotation 槽数（变体特定）写在同一常量里。两者语义不同（参见 methodology K24b）。

### 10.3 子族实现层入口（service 类划分）

| 子族 | service 类入口 | 关键计算链 |
|------|---------------|-----------|
| FA / GQA | `cube_service.h::ComputeMm1/Mm2` + `vector_service.h::ComputeVec1/2` | 标准 4 段 Q@K^T → Softmax → P@V → rescale |
| MLA | `cube_service_mla.h::ComputeMm1L/Mm2L` + `vector_service_mla.h::ProcessVec1L/2L` | 标准 4 段 + `AmlaVecCompute` + `ProcessAmlaNupdate` latent absorption 链 |
| FlashDecoding | `vector_service_fd.h::FlashDecode`（无 cube_service） | partial reduce + cross-block combine（无 Cube） |

> **设计阶段输出契约**：DESIGN.md §架构选型 必须显式声明子族（FA / GQA / MLA / FlashDecoding），后续 Tiling 决策、Workspace 公式、Service 类划分按本表对应选取；禁止在同一算子内混用子族。

### 10.4 通用 ConstInfo / RunInfo 字段约定（跨子族共用）

为了让上层 CANNBot / Architect 在不同子族之间复用同一份 Tiling 决策框架，本 skill 蒸馏出统一的 **capability-map** 数据结构：

```
ConstInfo:
  通用字段 (所有子族读)：batchSize / qHeadNum / kvHeadNum / qSeqSize / kvSeqSize / headDim / ...
  GQA  字段 (仅 GQA 子族读)：gMaxPerTask / gBlocksPerKvHead / ...
  MLA  字段 (仅 MLA 子族读)：latentDim / kvCompressDim / ...
  FD   字段 (仅 FD  子族读)：s2SplitNumOfFdHead[] / gS1SplitNumOfFdHead[] / coreStartKVSplitPos / ...

RunInfo (per-task)：23 个公共字段 (bIdx/n2Idx/gS1Idx/s2Idx/actS1Size/actS2Size/mEff/mPad/...)
  + isChangeBatch (跨 batch 重置 KV)
  + isFirstS2 / isLastS2 (online softmax 起止标记)

子族特定 task 结构：
  FA/GQA → 复用 RunInfo
  MLA    → 复用 RunInfo + 加 mSplitInfo 字段 (latent 维元数据)
  FD     → 用 TaskInfo 替代 RunInfo (字段更少：bIdx/n2Idx/gS1Idx/actualCombineLoopSize)
```

设计要点：
- 子族不消费的字段保持默认值即可，**ConstInfo 单一来源**避免多结构维护
- 新增子族时优先扩 ConstInfo + 复用 RunInfo；只有 task 维度本身不同（如 FD）时才另起 TaskInfo

---

## 参考资源

- 完整实现方法论：`../../../ascendc-direct-invoke-template/references/flashattention/methodology.md`
- Cube Matmul 模式：`../../../ascendc-direct-invoke-template/references/flashattention/cube_matmul_pattern.md`
- 工程骨架指南：`../../../ascendc-direct-invoke-template/references/flashattention/skeleton_guide.md`

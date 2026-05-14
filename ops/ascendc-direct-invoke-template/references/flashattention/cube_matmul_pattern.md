# ISASI __mix__(1,2) Cube Matmul 已验证模式

来源: GQA 算子 Round 4+ 节拍模式实现，已通过全场景回归（fp16/bf16 × causal/non-causal × 多核 × 多s2块）

## 关键约束速查

| # | 约束 | 正例 |
|---|------|------|
| C1 | TBuf位置 | A1(L1 Q/P), B1(L1 K/V), A2(L0A), B2(L0B), CO1(L0C)。**Q/P→A1, K/V→B1 必须分离**，Cube 硬件 A1→L0A 和 B1→L0B 是独立数据通路，放错端口导致 L0B 读到全零 |
| C2 | Nd2Nz dstNzC0Stride | 动态值 = mPadAlign(对Q) / curBkAlign(对K), **禁止**硬编码32 |
| C3 | LoadData2D L0A offset | `aL0[(uint64_t)i * kBlocks * 256]`, 256=16×16=CUBE_BLOCK_SIZE |
| C4 | LoadData2D ifTranspose K | **false** (K在NZ中已转置) |
| C5 | Mmad params | m=mPad(已对齐16), n=curBk(不对齐), **k=K_BASE 分块**（K25：禁止 k=headDim 一次性，应 `for(k=0; k<kAlign; k+=K_BASE) Mmad(.k=K_BASE, .cmatrixInitVal=(k==0))`） |
| C6 | PipeBarrier before Mmad | **必须 `PipeBarrier<PIPE_ALL>()`**。`PIPE_MTE2` 只同步 MTE2 内部任务，**不同步**与之后 LoadData2D（PIPE_MTE1）的依赖；`PIPE_M` 同理不跨 MTE2/MTE1。实测细粒度 PIPE 替代会导致 K/V 数据未到达 L0 即开始 Mmad，输出乱值/全零 |
| C7 | M_FIX/FIX_M sync | `SetFlag<HardEvent::M_FIX>(EVENT_ID0)` + `WaitFlag` |
| C8 | Fixpipe template | `Fixpipe<float, float, CFG_ROW_MAJOR>` |
| C9 | Fixpipe quantPre | `fp.quantPre = QuantMode_t::NoQuant;` |

## Q@K^T (Mm1) 完整流程（K25 streaming：k-axis 分块）

> 核心原则（K25）：D 切成 ceil(D/K_BASE) 个小 k 维 Mmad，cmatrixInitVal=(k==0) 让 Mmad 自身做累加。L0A/L0B 容量与 D 解耦。

```cpp
constexpr uint32_t K_BASE = 128;  // Mmad 一次 k 步长，与 L0 容量匹配

// 1. Nd2Nz: Q GM→L1 (Group合并: curG次ndNum=1调用)
//    L1 容量按单槽计算：per-slot = L1_QP_SIZE / PRELOAD_NUM。若 mPad × D > per-slot → 必须 M 轴分块（见 K25a）
//    扩容预算: L1_QP_SIZE=128KB×2槽, per-slot=128KB, D=512 时 mPad=64→64KB<128KB 单槽够
//    精简默认: L1_QP_SIZE=64KB×2槽, per-slot=32KB, D=512 时 mPad=64→64KB>32KB → 溢出，必须 M 分块
for (uint32_t g = 0; g < curG; g++) {
    Nd2NzParams p;
    p.ndNum = 1; p.nValue = curBq; p.dValue = headDim_;
    p.srcNdMatrixStride = 0; p.srcDValue = qRowStride;
    p.dstNzC0Stride = mPadAlign;   // ⚠️ 动态值
    p.dstNzNStride = 1; p.dstNzMatrixStride = 0;
    uint64_t qpL1Off = (uint64_t)g * curBq * BYTE_BLOCK;
    DataCopy(qpL1[qpL1Off], queryGm_[qBaseOffset + g*headDim_], p);
}

// 2. Nd2Nz: K GM→L1 (一次, 同kvHead只搬一次)
Nd2NzParams pk;
pk.ndNum = 1; pk.nValue = curBk; pk.dValue = headDim_;
pk.srcNdMatrixStride = 0; pk.srcDValue = kRowStride;  // kvHeadNum*headDim
pk.dstNzC0Stride = curBkAlign;   // ⚠️ 动态值
pk.dstNzNStride = 1; pk.dstNzMatrixStride = 0;
DataCopy(kvL1, keyGm_[kBaseOffset], pk);
PipeBarrier<PIPE_ALL>();   // ⚠️ K8a PIPE_ALL（不能用 PIPE_MTE2）

// 3. K-axis 分块循环（K25）：每次只把 K_BASE 列加载到 L0，做小 k Mmad，Mmad 自身累加
uint32_t kAlignTotal = AlignUp(headDim_, BYTE_BLOCK);
uint32_t mBlocks = mPadAlign / BYTE_BLOCK;
uint32_t nBlocks = curBkAlign / BYTE_BLOCK;

for (uint32_t k = 0; k < kAlignTotal; k += K_BASE) {
    uint32_t kActSize = MinVal(K_BASE, kAlignTotal - k);
    uint32_t kActAlign = AlignUp(kActSize, BYTE_BLOCK);
    uint32_t kBlocksLocal = kActAlign / BYTE_BLOCK;

    // 3a. LoadData2D: Q L1→L0A，从 L1 上 k 偏移处开始装 K_BASE 列
    for (uint32_t i = 0; i < mBlocks; i++) {
        LoadData2DParams p;
        p.startIndex = i + k * mBlocks / BYTE_BLOCK;  // L1 NZ 排布按 k 偏移定位
        p.repeatTimes = kBlocksLocal;
        p.srcStride = mBlocks; p.dstGap = 0; p.ifTranspose = false;
        LoadData(aL0[(uint64_t)i * kBlocksLocal * 256], qpL1, p);
    }

    // 3b. LoadData2D: K L1→L0B
    LoadData2DParams pk2;
    pk2.startIndex = k * nBlocks / BYTE_BLOCK;       // L1 NZ 按 k 偏移
    pk2.repeatTimes = kBlocksLocal * nBlocks;
    pk2.srcStride = 1; pk2.dstGap = 0; pk2.ifTranspose = false;
    LoadData(bL0, kvL1, pk2);
    PipeBarrier<PIPE_ALL>();

    // 3c. Mmad（K25：k=K_BASE，cmatrixInitVal=(k==0) 让 Mmad 自身累加）
    MmadParams mp;
    mp.m = mPad; mp.n = curBk; mp.k = kActSize;       // ⚠️ k=K_BASE 不是 headDim
    mp.cmatrixInitVal = (k == 0);                      // ⚠️ 首块初始化，后续累加
    mp.cmatrixSource = false;
    Mmad(cL0, aL0, bL0, mp);
    PipeBarrier<PIPE_M>();
}

// 4. M_FIX sync (Mmad→Fixpipe)
SetFlag<HardEvent::M_FIX>(EVENT_ID0);
WaitFlag<HardEvent::M_FIX>(EVENT_ID0);

// 5. Fixpipe L0C→GM
FixpipeParamsV220 fp;
fp.nSize = curBk; fp.mSize = mEff;
fp.srcStride = mPadAlign; fp.dstStride = curBkAlign;
fp.ndNum = 1; fp.srcNdStride = 0; fp.dstNdStride = 0;
fp.quantPre = QuantMode_t::NoQuant;         // ⚠️ K12 必须
Fixpipe<float, float, CFG_ROW_MAJOR>(mm1ResGm_[gmOff], cL0, fp); // ⚠️ K8 模板参数

// 6. FIX_M sync (Fixpipe→下轮Mmad)
SetFlag<HardEvent::FIX_M>(EVENT_ID0);
// 下轮 Mmad 前: WaitFlag<HardEvent::FIX_M>(EVENT_ID0);
```

> **L0 容量验证**：K_BASE=128 时
> - L0A: m × K_BASE × sizeof(half) = mPerTaskMax × 128 × 2 ≤ 32 KB（A2 L0A 64 KB ✓）
> - L0B: K_BASE × n × sizeof(half) = 128 × s2BaseAlign × 2 ≤ 32 KB（A2 L0B 64 KB ✓）
> - L0C: m × n × sizeof(float) = mPerTaskMax × s2BaseAlign × 4 ≤ 128 KB（A2 L0C 128 KB ✓）
>
> **D=1024 验证**（concept）：k 循环次数变成 8（D/K_BASE=1024/128），L0 容量不变，跑得通。

## P@V (Mm2) 补充差异

P@V 中 k = curBk（不是 D），n = headDimAlign（D 对齐值），所以 K25 k-axis 分块在这里是按 curBk 切：

- 同样使用 `for (k = 0; k < curBkAlign; k += K_BASE) Mmad(.k=K_BASE, .cmatrixInitVal=(k==0))`
- V LoadData2D: **ifTranspose=true**（K4），按 k 偏移加载：`startIndex=k_offset_blocks`, repeatTimes=kBlocksLocal*nBlocks, srcStride=kBlocks
- Mmad: mp.n = headDimAlign（D 大时 n 大，**注意 L0C 容量约束 m × n × 4 ≤ 128 KB**），mp.k = K_BASE 分块
- Fixpipe dstStride = headDimAlign

### ⚠️ V Load2D `ifTranspose=true` 已知风险与正确参数公式

#### 风险等级速查

| # | 触发条件 | 现象 | 风险等级 | 推荐修复路径 |
|---|---------|------|---------|------------|
| 1 | `mPad > 16`（GQA group 合并 `gMaxPerTask>1` 或 `Bq>16`）+ `s2BaseSize > 32`（多 K 块） 同时打开 + 参数公式与 official sample 不一致 | 精度漂移（max_diff 超 atol 数倍） | 中 | 优先按下文 official sample 参数公式重写；K17a (c) 用例验证 |
| 2 | **D ≥ 256（含 D=256 / D=512 / D=用户上限）** + 参数错位 | 可能触发 HW `"L0B read/write conflict in MTE (same address)"` 风险 | 高（谨慎使用） | 见下文「正确参数公式」章节，按 official sample 公式重写后实测验证 |
| 3 | `bf16` + D ≥ 512（历史观察，已被 K14b 取代）| 早期非标准路径（bf16↔half kernel 内中转）下精度漂移（max_diff ≈ 1e0）| 历史 | methodology §3.E K14b：bf16 走 Cube 直通 bf16（V 全程 bf16，Mmad bf16×bf16→fp32），结构上消除中转链饱和，bf16 + 大 D 精度上界以实测为准 |

**重要修正（GQA 重评估，FA references 阶段 1 更新）**：早期方法论曾断言 "D ≥ 256 + `ifTranspose=true` 必触发 HW conflict 程序崩溃"，并把 "Host V 预转置" 作为唯一可靠修复路径。**重评估后该结论已被推翻**：
- **Host V 预转置违反公共约束**（`workflows/development-guide.md §1.4` / `CLAUDE.md C9`「禁止 Host 侧对算子输入做预处理」），PyTorch 集成路径下 Device 上的输入张量无法搬回 Host 转置，方案不可用。
- **`D ≥ 256` 并非 HW 硬限制**：GQA 重评估通过 `grep -rn "ifTranspose\s*=\s*true" asc-devkit/{impl,examples}` 全量查证，发现 A2 / NPU_ARCH=2201 平台 official sample（E1: `mmad_unitflag.asc` N=256 + half、E2: `fixpipe_l0c2gm.asc` N=256 + half 等）已在 `N=256 + half + ifTranspose=true` 路径下成功工作，与"必崩"断言不一致。`L0B read/write conflict` 真实触发条件需重测确认，更可能根因是 **参数公式错位**（`srcOffset` / `dstOffset` / `repeatTimes` 与 NZ 排布不匹配）而非 HW 硬限制。
- **本节按"参数错位"假设给出官方权威参数公式（见下文）；HW conflict 真实门槛需在你的具体场景实测后再判断是否还需进一步规避**。

#### 已验证安全配置（fp16 路径）

- `D ≤ 128` 单 K 块：所有参数路径均安全
- `D ≤ 256` + `N=256` + half + `ifTranspose=true` + official sample 参数公式：已在 A2 official sample E1/E2 中验证 PASS
- bf16 路径：走 K14b Cube 直通 bf16（V 全程 bf16，Mmad bf16×bf16→fp32），accumulator 走 fp32 不经 fp16 中转；上文 official sample 参数公式对 half / bfloat16_t 同样适用（FRACTAL_SIZE / repeatTimes / srcStride 公式 dtype 无关），精度上界以 Cube 直通 bf16 实测为准

#### 正确参数公式（采纳 A2 official sample，强制使用此公式）

**适用场景**：V L1（NZ 格式，K 内 N 外）→ L0B（Zn 格式，K 内 N 外）转置加载，dtype = half 或 bfloat16_t（A2 平台 `LoadData2DParams.ifTranspose=true` 支持 `uint16_t/int16_t/half/bfloat16_t`，bf16 路径走 Cube 直通 bf16，V 全程 bf16 不经任何 Cast 中转，详见 methodology K14b/K14c 与下文「dtype 约束（生产代码验证）」）。

**完整公式**：

```cpp
// 约定（与 asc-devkit official sample 一致）：
constexpr uint32_t BLOCK_CUBE   = 16;                            // 16×16 fractal n 维大小
constexpr uint32_t C0_SIZE      = 16;                            // half 的 C0 元素数
constexpr uint32_t FRACTAL_SIZE = BLOCK_CUBE * C0_SIZE;          // = 256 个 half = 512B（一个 16×16 fractal）

uint32_t kBlocks_v = curBkAlign  / C0_SIZE;       // K 轴 16 行一组（V 的 K 维 = curBk）
uint32_t nBlocks_v = headDimAlign / BLOCK_CUBE;   // N 轴 16 列一组（V 的 N 维 = D）

uint32_t srcOffset = FRACTAL_SIZE;                // L1 外层 i 维步进 = 1 个 fractal = 256 half
uint32_t dstOffset = nBlocks_v * FRACTAL_SIZE;    // L0B 外层 i 维步进 = 一整行 N fractal

LoadData2DParams pv;
pv.startIndex  = 0;                               // 从第 0 个 fractal 开始
pv.repeatTimes = nBlocks_v;                       // ⚠️ N 方向迭代数（不是 K 方向！）
pv.srcStride   = kBlocks_v;                       // ⚠️ NZ 中下一个 N fractal 与当前 N fractal 的间距 = K 轴 fractal 数
pv.dstGap      = 0;
pv.ifTranspose = true;

// 外层 i 循环按 K 方向走（k axis 外迭代）
for (uint32_t i = 0; i < kBlocks_v; ++i) {
    LoadData(bL0[i * dstOffset], vL1[i * srcOffset], pv);
}
```

**关键参数速查**：

| 参数 | 取值 | 含义 |
|------|------|------|
| `repeatTimes` | `nBlocks_v = headDimAlign / BLOCK_CUBE` | N 方向（D 方向）fractal 迭代数 |
| `srcStride` | `kBlocks_v = curBkAlign / C0_SIZE` | L1 中沿 N 方向跨 fractal 的步长（按 fractal 数计） |
| `ifTranspose` | `true` | V 需要在 fractal 内做转置 |
| `srcOffset`（外层 i 步进） | `FRACTAL_SIZE = 256` (half) | L1 外层每跳一格 = 1 个 fractal |
| `dstOffset`（外层 i 步进） | `nBlocks_v × FRACTAL_SIZE` (half) | L0B 外层每跳一格 = 整行 N fractal |
| 外层循环上界 | `kBlocks_v` | K 方向 fractal 迭代数（外层） |

**Official sample 引用（A2 / NPU_ARCH=2201，必须查阅至少 3 个验证）**：

- `asc-devkit/examples/01_simd_cpp_api/02_features/03_basic_api/01_matrix_compute/mmad_unitflag/mmad_unitflag.asc` line 143-156（M=128, K=64×8=512, N=256, half）
- `asc-devkit/examples/01_simd_cpp_api/02_features/03_basic_api/01_matrix_compute/fixpipe_l0c2gm/fixpipe_l0c2gm.asc` line 171-185（M=128, K=128, N=256, half）
- `asc-devkit/examples/01_simd_cpp_api/00_introduction/02_matrix/matmul_memory_allocator/matmul.asc` line 161/173
- `asc-devkit/examples/01_simd_cpp_api/02_features/03_basic_api/01_matrix_compute/load_data_l12l0/README.md` line 780-790（官方教程图示）
- `asc-devkit/examples/01_simd_cpp_api/02_features/03_basic_api/01_matrix_compute/load_data_l12l0/load_data_l12l0.asc` line 484/663
- `asc-devkit/examples/01_simd_cpp_api/02_features/03_basic_api/01_matrix_compute/fixpipe_l0c2ub/fixpipe_l0c2ub.asc` line 182

**常见反模式（Round 1 失败原因）**：参考 `asc-devkit/impl/adv_api/detail/matmul/stage/split/load_to_l0b/load_to_l0b_load2d.h` 等 impl 内部模板时，`srcStride` 数值上可能等价（`curBkAlign/16` ≡ `kBlocks_v`），但 **外层循环偏移公式 `srcOffset / dstOffset` 容易写错**（按 fractal × k 计算而非 official sample 的 `FRACTAL_SIZE` / `nBlocks_v × FRACTAL_SIZE`），导致 L1→L0B 映射错位，精度漂移。**禁止照搬 impl 内部模板，必须以 official sample 参数为准**。

#### A5 (DAV_3510) LoadData2DParamsV2 字段映射（K27 治本必读）

> 上文「正确参数公式」基于 **A2/A3 (DAV_2201) LoadData2DParams V1 字段**。**A5 (DAV_3510)** 使用 `LoadData2DParamsV2`，**字段不同**，必须按本节映射重写，否则 D ≥ 256 路径在 A5 上触发 stream abort（GQA Phase 1 R5 实测：L0B 容量错配 4× 溢出）。

**A2 V1 ↔ A5 V2 字段对照**：

| A2 V1 字段 | A5 V2 字段 | A5 取值 |
|---|---|---|
| `startIndex` | `mStartPosition` | `k / CUBE_BLOCK`（K 维起始 fractal，K-pass 内）|
| — | `kStartPosition` | `nOff / CUBE_BLOCK`（**N 维起始 fractal — N-split 关键**，V2 新增）|
| `repeatTimes`（N 方向迭代）| `kStep` | `nActFrac = nActSize / 16 ≤ 8`（N 方向 fractal 数，K27 ≤8 约束）|
| — | `mStep` | `kActSize / 16`（K 维 fractal 粒度，V2 新增）|
| `srcStride` | `srcStride` | `curBkA / CUBE_BLOCK`（数值等价，单位 fractal 数）|
| `dstGap` | `dstStride` | `nActFrac`（V2 把 dstGap 改为 dstStride）|
| `ifTranspose` | `ifTranspose` | `true`（不变）|
| **外层循环维度** | **外层循环维度** | A2 外层切 K-fractal；**A5 外层切 N**（`for(nOff < Dal; nOff += N_BASE=128)`，通用 GQA 模式 fia_block_cube_nonquant.h）|

**A5 N-split 完整模板**（GQA Phase 1 R5 验证）：

```cpp
// A5 mm2 V LoadData N-split 外层循环（headDim > 128 时必须）
constexpr uint32_t N_BASE_MM2 = 128;          // N 方向每次最多 8 fractal（K27 约束）
for (uint32_t nOff = 0; nOff < Dal; nOff += N_BASE_MM2) {
  uint32_t nActSize = MinVal(N_BASE_MM2, Dal - nOff);
  uint32_t nActFrac = nActSize / CUBE_BLOCK;  // ≤ 8

  for (uint32_t k = 0; k < curBkAlign; k += K_BASE) {
    uint32_t kActSize = MinVal(K_BASE, curBkAlign - k);
    LoadData2DParamsV2 pv;
    pv.mStartPosition = k / CUBE_BLOCK;
    pv.kStartPosition = nOff / CUBE_BLOCK;
    pv.mStep          = kActSize / 16;
    pv.kStep          = nActFrac;
    pv.srcStride      = curBkAlign / CUBE_BLOCK;
    pv.dstStride      = nActFrac;
    pv.ifTranspose    = true;
    LoadData(bL0[k_l0_off + n_l0_off], vL1[nz_offset], pv);
    // 内层 K-pass Mmad + 同 N-segment Fixpipe（每 N-segment 独立 L0C → mm2ResGm）
  }
}
```

**官方示例**：`asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/pattern_transformation/pattern_transformation.asc:113-156`（A5 `__NPU_ARCH__=3510` 分支）。

**关键容量验算**（GQA Phase 1 R5 治本证据）：

- 错误配置：`mStep=8, kStep=32`（D=512 一次性加载）→ L0B 写出 `8 × 32 × 512B = 128 KB`
- L0B InitBuffer 容量：32 KB（典型配置）
- **128 KB / 32 KB = 4× 溢出 → A5 硬件触发 stream abort**（`aclrtSynchronizeStream failed`，**不是** numerical drift）
- N-split 后单次 LoadData L0B 写出降为 `mStep × nActFrac × 512B = 8 × 8 × 512B = 32 KB`，恰好适配 InitBuffer
- **K27 (a) 修复路径中"N 方向 fractal 数 ≤ 8" 的数字背后即此容量约束**，A2/A5 在此处约束等价

**反模式（A5 上）**：
- 不做 N-split 直接按 `headDimAlign / CUBE_BLOCK` 全量 N 方向加载 → D ≥ 256 时 L0B 容量错配 → A5 stream abort
- 把 A2 V1 字段直接套到 A5 V2（编译报错 / 字段名不匹配）
- 误判 stream abort 为"V transpose mStep 限制" / "L0C race"（GQA Phase 1 Round 4 Reviewer 推断错误案例）— 根因实为 N-split 缺失导致 L0B 容量错配

#### dtype 约束（生产代码验证）

- A2 平台 LoadData2D `ifTranspose=true` 支持 dtype：`uint16_t / int16_t / half / `**`bfloat16_t`**
- `Load2D.md` 第 91 行措辞 "仅支持 uint16_t/int16_t/half" **遗漏** `bfloat16_t`，与第 49 行 dtype 总览 + 官方生产代码矛盾，**以第 49 行 + 生产代码为准**
- 证据：`ops-transformer-0507/attention/common/op_kernel/arch32/fia_block_cube_nonquant.h::DealMm2SingleMKN` 第 879-892 行（KV_T = `bfloat16_t` 时直接走 `ifTranspose=true` → L0B → `Mmad(bf16×bf16→fp32)`，无任何 Cast / pre-cast / Reinterpret 中转）
- 模板化使用：上文 `FRACTAL_SIZE = BLOCK_CUBE * C0_SIZE` 对 half / bfloat16_t 同为 256（C0=16），公式参数 `repeatTimes / srcStride / srcOffset / dstOffset` 在两种 dtype 下完全一致
- bf16 路径下 Mmad 模板：`Mmad<float, bfloat16_t, bfloat16_t>`（fm/filter 同型 bf16，accumulator fp32），与 fp16 路径 `Mmad<float, half, half>` 结构同型，仅 dtype 不同

#### 修复路径排序（按推荐优先级）

1. **首选**：按上文 official sample 参数公式重写 V `LoadData2D ifTranspose=true`。性能影响 0，实施复杂度最低，C9 完全合规（kernel 内部数据通路，无 Host 计算）。
2. **兜底**：切换到 `LoadDataWithTranspose<T>` + `LoadData2dTransposeParams`（A2 平台白名单 half / bfloat16_t，详见 `asc-devkit/docs/api/context/LoadDataWithTranspose.md` + `asc-devkit/examples/01_simd_cpp_api/02_features/03_basic_api/01_matrix_compute/mmad/mmad.asc::SplitBTranspose` NPU_ARCH=2201 路径）。API 自带转置语义，参数比 `LoadData2DParams.ifTranspose=true` 更直观，fp16/bf16 路径均可直接使用。
3. **次兜底（device 端 V 转置 vector kernel）**：若方案 1 / 2 在你的场景均无法收敛，可在主 kernel 启动前调起一段 AIV V 转置子 kernel（device 端 V→V_t workspace，不在 host 计算），让 C2 走 `ifTranspose=false` 路径加载 V_t。代价：多一段 AIV kernel + B×Hkv×D×Sk×elemSize 额外 workspace。**⚠️ 未经实测**：当前 skill 系列尚无算子实测此路径，仅作方案 1/2 失败时的理论备选；落地前需先做最小可行性验证（单独的 V 转置 kernel + 主 kernel V_t Nd2Nz + `ifTranspose=false` 端到端跑通 + 精度对比）。
4. **最后兜底（性能塌陷）**：放弃 Cube P@V，改用 Vector 端做 P@V（cube 路径仅保留 Q@K^T，V2 之前在 AIV 自己做矩阵乘）。性能塌陷显著，仅在前三方案全部失败时启用。

**禁止路径**：
- **Host CPU V 预转置**：违反 `workflows/development-guide.md §1.4` / `CLAUDE.md C9`「禁止 Host 侧对算子输入做预处理」，PyTorch 集成阻塞，**不可作为可用方案**。
- **Kernel 侧打 PipeBarrier / SetFlag / LoadDataWithTranspose 替换补丁绕路**：曾验证无效，HW conflict（若真实存在）是 L0B 多 fragment 写出冲突，不是同步问题。请走上面 1/2 的参数修订路径。

#### 已删除内容说明

本节早期版本曾给出「Host V 预转置代码骨架（D ≥ 256 必走，K27 (a) 实现模板）」C++ / Python / Kernel 三段代码模板，并将其作为 D ≥ 256 的「唯一可靠路径」推荐。该模板违反 `workflows/development-guide.md §1.4` / `CLAUDE.md C9`，PyTorch 集成阻塞，已于 FA references 阶段 1 更新中整体删除。如需 V 转置，按上文「修复路径排序」走方案 1 / 2 / 3。

#### 规避锁解锁前提（仅风险 #1）

风险 #1 的临时规避锁（`Bq=16, gMaxPerTask=1, Bk=32`）解除前必须跑全 5 个性能场景的精度回归（`ROUND=NNN bash scripts/regression_test.sh`）。规避锁不解决风险 #2 / #3。风险 #2 走上文 official sample 公式重写；风险 #3 走 K26 限 D ≤ 256。

## L1/L0 Buffer 初始化

```cpp
// AIC 侧 — 固定位置TBuf (非TPipe分配)
// C1 强制: Q/P→A1→L0A, K/V→B1→L0B。Load2D API 只支持 A1→A2 和 B1→B2 通路。
pipe_->InitBuffer(qpBufL1_, L1_A1_SLOT_SIZE);   // A1: Q/P → L0A
pipe_->InitBuffer(kvBufL1_, L1_B1_SLOT_SIZE);   // B1: K/V → L0B (不准放A1)
pipe_->InitBuffer(l0aBuf_, L0A_SLOT_SIZE);       // A2
pipe_->InitBuffer(l0bBuf_, L0B_SLOT_SIZE);       // B2
pipe_->InitBuffer(l0cBuf_, L0C_SLOT_SIZE);       // CO1

// A1 和 B1 是独立 L1 端口（独立容量），Q/P 占用 A1 预算，K/V 占用 B1 预算
// L1 仍按全 D 装载（L1 容量 512 KB 对 D=1024 也充裕）：
//   Q/P A1 总量: mPerTaskMax * D_align * sizeof(Q_T) * PRELOAD_NUM
//   K/V B1 总量: s2BaseAlign * D_align * sizeof(KV_T)
// L0 走 K25 k-axis 分块，L0A/L0B 容量与 D 解耦：
//   L0A:  m × K_BASE × sizeof(Q_T)  (K_BASE=128，与 D 无关)
//   L0B:  K_BASE × n × sizeof(KV_T)  (与 D 无关)
//   L0C:  m × n × sizeof(float)  (受 m 与 s2BaseAlign 约束，与 D 无关)
//   qpL1 = qpBufL1_.Get<T>()[qSlotByteOff/sizeof(T)]
//   kvL1 = kvBufL1_.Get<T>()  (单槽, 每 s2 块覆写)
```

// TBuf 声明成员:
AscendC::TBuf<AscendC::TPosition::A1> qpBufL1_;
AscendC::TBuf<AscendC::TPosition::B1> kvBufL1_;  // ⚠️ 必须 B1（不是 A1）
AscendC::TBuf<AscendC::TPosition::A2> l0aBuf_;
AscendC::TBuf<AscendC::TPosition::B2> l0bBuf_;
AscendC::TBuf<AscendC::TPosition::CO1> l0cBuf_;
```

> ⚠️ 历史 bug：早期 GQA 实现把 `kvBufL1_` 错放在 A1，导致 Load2D 时 K/V 无法到达 L0B（Cube A1→L0A 与 B1→L0B 是独立硬件通路），P 段输出全零（已记入 §5 反模式表）。`asc-devkit/docs/api/context/Load2D.md` 明确：Load2D 仅支持 A1→A2 和 B1→B2 两条通路。

## HardEvent ID 说明

- `EVENT_ID0` = 0 (静态常量, 非FetchEventID), 在 __mix__ ISASI 模式中有效
- `EVENT_ID0`/`EVENT_ID1`/`EVENT_ID2`/`EVENT_ID3` 对应 0-3
- 注意: 不能使用 6,7 (可能冲突内部使用)

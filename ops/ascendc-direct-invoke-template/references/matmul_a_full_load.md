# Matmul A_FULL_LOAD_MODE 深度（基于统一模板 `matmul_custom/`）

> **前置阅读**：[`matmul_pattern.md`](matmul_pattern.md) §0 模式总览、§0.5 模板复制与改造（含 §0.5.0 **首次需先拉取 `tensor_api`** 外部依赖：`https://gitcode.com/cann/ops-tensor.git` 的 `include/tensor_api/` 拷至 `matmul_custom/third_party/`）、§0.5.3 **切换 mode 3 行 diff**、§2 Cube 内存层次、§4 ping-pong 流水（流水机制 A 全载完全继承，仅 A 端改单缓冲）；以及 [`matmul_basic.md`](matmul_basic.md) §2（dtype/Bias/MX 等改造点 A 全载下基本沿用，本文只补差异）。
>
> 配套样例工程：[`matmul_custom/`](matmul_custom/) 单一模板，内置两种 mode 的 SFINAE 特化和 Tiling 引擎；A 全载相关代码在 `matmul_block_mmad_a_full_load.h`（特化）和 `matmul_tiling.h::MatmulTilingAFullLoad`（Tiling 引擎）。

## 1. A 全载模板专题（A_FULL_LOAD_MODE）

本章是 A 全载模式的完整指南。

### 1.1 适用场景与触发条件

A 全载的核心红利：**A 在每个核内一次载入 L1，跨多个 N-tile 复用**，省掉 K 循环里反复重传 A 的 GM→L1 带宽。当 N ≫ M 时（典型推理 GEMM：small batch × large vocab/ffn-out），通用模板对 A 的重传是冤枉带宽。

**适用判据（务必同时满足）**：

| 条件                                                          | 阈值 / 备注                                                                                |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| `Align(m,16) × Align(k,16) × sizeof(A) ≤ ~L1−2·B_buf`       | dav-3510 上 L1=512KB，留半给 B 双缓冲 ⇒ M·K·sizeof(A) ≤ ~256KB                                  |
| 每核分到的 N 子段会被切成多个 baseN 的 tile                                | 即 `nPerCore > baseN`，否则 A 复用次数 = 1，毫无收益                                                  |
| 不需要 transA（A 全载 L1 layout 默认 NZ，绕开 transA 的 ZN 分支可大幅简化代码）   | 切换 transA 需要新增一份 SFINAE 特化或 `conditional_t<transA, ...>` 二选一，参考 [`matmul_pattern.md`](matmul_pattern.md) §5 |

**反向不适用**：M·K 装不下 L1（A 单核都放不下，谈何复用）；N 很小（一两个 N-tile 就跑完，A 复用次数 ≤1）；需要 transA/transB；混合精度量化路径（mxfp / quant 有专门变种，需要在本模板上自行扩展 SFINAE 特化）。

### 1.2 L1 内存布局对比

```
通用模板 (NO_FULL_LOAD_MODE)：                A 全载模板 (A_FULL_LOAD_MODE)：

  ┌──────────────────────────┐                ┌──────────────────────────┐
  │ 上半区 [A0|B0]             │                │ A 持久区 (offset=0)        │
  │  (ping group 0)           │                │  size = Align(m,16)*      │
  ├──────────────────────────┤                │         Align(k,16)*       │
  │ 下半区 [A1|B1]             │                │         sizeof(A)         │
  │  (ping group 1)           │                ├──────────────────────────┤
  │                          │                │ B0 ping (offset=aL1)      │
  │ kL1 = baseK*stepK         │                │  size = kL1*baseN*sizeof(B)│
  │ aL1OneBuf = baseM*kL1*A    │                ├──────────────────────────┤
  │ bL1OneBuf = baseN*kL1*B    │                │ B1 pong (offset=aL1+bBuf)  │
  └──────────────────────────┘                └──────────────────────────┘

  K 循环每轮重写 A0/A1                          A 在第一次调度的 K 循环里写完
                                                  之后只动 B0/B1
```

**关键约束**：`Align(m,16) × Align(k,16) × sizeof(A) + 2 × kL1 × baseN × sizeof(B) ≤ L1_SIZE`。tiling 必须 enforce，违反就 throw（实战经验：装不下就让用户调小 shape，别静默截断）。

### 1.3 MatmulTilingAFullLoad 算法

实现位于 [`matmul_custom/include/tiling/matmul_tiling.h`](matmul_custom/include/tiling/matmul_tiling.h)（与 `MatmulTilingSwat` 并存在同一文件）。
替换原 `MatmulTilingSwat` 的 4 步流程为以下 5 步：

```
1. baseM = Align(m, 16)                                    // 不切 M
2. usedCoreNum = min(aicNum, ceil(n / 16))
   nPerCore    = ceil(n / usedCoreNum)
   baseN       = Align(min(nPerCore, 256), 16)              // 切 N，单核 baseN 颗粒
3. baseK = min(
        Align(k, 16),
        FloorAlign(L0A_SIZE / 2 / sizeof(A) / baseM, 16),   // L0A 双缓冲约束
        FloorAlign(L0B_SIZE / 2 / sizeof(B) / baseN, 16))   // L0B 双缓冲约束
4. aL1Reserve  = Align(m,16) * Align(k,16) * sizeof(A)
   bL1Avail    = L1_SIZE - aL1Reserve
   bL1OneBuf   = bL1Avail / 2                                // double buffer
   kL1Cap      = bL1OneBuf / (baseN * sizeof(B))
   stepK       = max(1, FloorAlign(kL1Cap / baseK, 1))
   kL1         = min(baseK * stepK, Align(k, 16))
5. dbL0c = (baseM * baseN * 4 * 2 ≤ L0C_SIZE) ? 2 : 1       // L0C ping-pong
```

写入 `MatmulTilingData`：m/n/k 直传；mTailCnt=1（不切 M）；nTailCnt=ceil(nPerCore/baseN)；其余 tail 字段填中性值。

**Init 阶段断言**（违反就直接 throw，不要让 kernel 默默崩，模板已实现）：
```
aL1Reserve + 2 * baseN * kL1 * sizeof(B) ≤ L1_SIZE
baseM * baseK * sizeof(A) ≤ L0A_SIZE / 2
baseN * baseK * sizeof(B) ≤ L0B_SIZE / 2
```

### 1.4 BlockMmad SFINAE 特化的关键差异

模板把两份 SFINAE 特化分文件存放，编译期通过 `MatmulMultiBlockPolicy<MODE>` 的非类型模板参数静态派发：
- NO_FULL_LOAD_MODE 特化：[`matmul_custom/include/block/matmul_block_mmad.h`](matmul_custom/include/block/matmul_block_mmad.h)
- A_FULL_LOAD_MODE 特化：[`matmul_custom/include/block/matmul_block_mmad_a_full_load.h`](matmul_custom/include/block/matmul_block_mmad_a_full_load.h)，由 `matmul_block_mmad.h` 在 namespace Block 闭合后 `#include` 引入，使二者共享同一命名空间

新特化的关键改动（相对通用模板）：

| 改动点                | 通用模板                                                            | A 全载模板                                                                                       |
| ------------------ | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| L1 偏移              | `l1BufferAOffset_[L1_BUFFER_NUM]` 数组                             | `l1BufferAOffset_` 单 scalar = 0；`l1BufferBOffset_[2]` 紧跟 A 之后                                |
| `Init` 中 A 区计算     | `aL1OneBuffer_ = baseM * kL1 * sizeof(A)`                       | `aL1Total_ = Align(m,16) * Align(k,16) * sizeof(A)`，**全 M·K 不依赖 baseM/kL1**                |
| 状态成员               | 无                                                               | `uint64_t abL1LoopCnt_{0};` —— 跨 `operator()` 调用累计的 K-iter 计数                                |
| K 循环内 A 的 GM→L1   | 每次都 Copy                                                        | `if (abL1LoopCnt_ < kL1Iter_) { Wait<MTE1_MTE2>(A_FLAG); Copy A; Set<MTE1_MTE2>(A_FLAG); }` |
| K 循环内 B 的 GM→L1   | 每次都 Copy（双缓冲）                                                   | 同左，**完全不变**                                                                                  |
| 内层 L1→L0A         | 从当轮 ping/pong 半区读                                                | 始终从持久 A 区按 `kL1Offset` 切片读                                                                   |
| `mmadCmatrixInitVal` | `(iter0==0 && iter1==0)` —— L0C 重置                              | **完全相同**（loop-local，每次调用都正确）                                                                 |
| `unitFlag`         | `(iter0+1==kL1Iter && iter1+1==kL0Iter) ? FINAL : NON_FINAL`    | **完全相同**                                                                                     |
| MTE1↔MTE2 event    | `for i in [0,L1_BUFFER_NUM): SetFlag(i)` + 析构 WaitFlag 全部       | 同左 **+** 构造 `SetFlag<MTE1_MTE2>(A_FLAG)` 并在析构 `WaitFlag<MTE1_MTE2>(A_FLAG)`                  |

### 1.5 改造检查清单（基于本模板创建新算子）

照单核对，少一项就可能 hang 或精度错：

- [ ] `common/kernel_utils/common_utils.h` 已含 `A_FULL_LOAD_MODE = 1UL`（模板默认有，无需改）
- [ ] `policy/dispatch_policy.h::MatmulMultiBlockPolicy` 是非类型模板参数（共用，无需改）
- [ ] `block/matmul_block_mmad.h` 末尾已 `#include "./matmul_block_mmad_a_full_load.h"`（模板默认有，无需改）
- [ ] `block/matmul_block_mmad_a_full_load.h` 内：A 用单 scalar offset 0，B 双缓冲偏移从 `aL1Total_` 起算（模板默认有）
- [ ] `abL1LoopCnt_` 成员初始化为 0；K 循环末端 `++abL1LoopCnt_`（模板默认有）
- [ ] A 端用专用 event slot（`A_FULL_LOAD_A_FLAG=2`），构造 SetFlag、析构 WaitFlag 各一次；守卫内严格成对 Wait/Set（模板默认有）
- [ ] `tiling/matmul_tiling.h::MatmulTilingAFullLoad` 五步算法已实现，含 L1/L0A/L0B 断言（模板默认有，违反直接 throw）
- [ ] launcher 切 `MatmulMultiBlockPolicy<A_FULL_LOAD_MODE>` + `MatmulSwatScheduler<A_FULL_LOAD_MODE>` + `MatmulTilingAFullLoad`（模板默认锁定）
- [ ] launcher 锁 transA=transB=false（默认 layout NDExtLayoutPtn，A 全载特化只支持这条路径）
- [ ] scheduler 复用现有 `MatmulBlockScheduler`，依赖 tiling 给出 `mCnt=1` 让其 serpentine 分支退化为 N 顺序遍历（模板默认有 selector）
- [ ] `gen_data.py` 默认 `trans_b=False`（与 launcher 锁定一致）
- [ ] `run.sh` 默认 shape `M*K*2 ≤ ~256KB` 且 `N ≫ M`（默认 128×256×4096，A·B 占用 64KB，留 ~448KB 给 B 双缓冲）
- [ ] tiling 后打印 `usedCoreNum/baseM/baseN/baseK/kL1` 用于 sanity，方便排错时直接看出参数（模板已打印）

### 1.6 实战陷阱（实施时挨个排雷）

**P1：L0A baseK 上限被 baseM 反向约束**
通用模板里 baseM 最多 256，baseK 跟着配；A 全载里 `baseM = Align(m,16)`（可能直接 = m），baseK 必须重新算：`baseK ≤ L0A_SIZE/2/sizeof(A)/baseM`。例：M=128 bf16 ⇒ baseK ≤ 128。若复制通用模板 tiling 不改这条，runtime hang。模板的 `MatmulTilingAFullLoad` 已包含该约束。

**P2：A 端 event slot 泄漏 / 同步时序错乱**
A 的 MTE1↔MTE2 同步规则：
- 构造时 SetFlag（A_FLAG +1）
- 每次进入 `if (abL1LoopCnt_ < kL1Iter_)` 守卫时严格 1 Wait + 1 Set（净 0）
- 析构时 WaitFlag（A_FLAG -1）
- 总计平衡，构造的 1 Set 由析构的 1 Wait 收尾

常见错写法：① 守卫内只 Wait 不 Set ⇒ 第二轮 K 时 Wait 阻塞 ⇒ kernel hang；② 析构漏 WaitFlag ⇒ event 计数器泄漏 ⇒ 下次 kernel 启动时同 event id 已被占用，第二次调用直接 hang；③ 用 `if (abL1LoopCnt_+1==kL1Iter_) SetFlag(...)` 这种"只在最后一轮才 Set"的写法 ⇒ 第一个 N-tile 内除第一轮外的 Wait 都会阻塞。

**P3：mmadCmatrixInitVal 与 A 缓存解耦的迷思**
直觉上「A 已在 L1，第二次 N-tile 没有新累加，cmatrixInitVal 应该 false」是错的。`cmatrixInitVal` 控制 L0C 累加器：每个 N-tile 调用都从 0 开始累加，所以**第二次 N-tile 的第一发 MMAD 仍需 cmatrixInitVal=true**。代码上：保持 `(iter0==0 && iter1==0)` 不动即可——`iter0`、`iter1` 是 K 循环 local 变量，每次 `operator()` 调用都重新从 0 开始。

**P4：scheduler 退化时的 mainRow_ 下溢**
`MatmulBlockScheduler::mainRow_ = mCnt_ / mCoreNum_ - 1`。A 全载时 `mCnt=1`、`mCoreNum=min(WINDOW_LEN,1)=1` ⇒ `mainRow_ = 0`，**没有下溢**（uint64 减一是大数，但 0/1=0 后再 -1 才下溢；这里 1/1=1，1-1=0，安全）。但若误把 baseM 设得比 m 大导致 `mCnt=0`，就会 0/1-1 = UINT64_MAX 下溢；tiling 的断言要保证 mCnt ≥ 1（模板已保证 baseM=Align(m,16) ≥ m）。

**P5：bf16 + MARE 验证 flakiness**
A 全载和通用模板一样，bf16 输出会有少量 ULP 级数值噪声（max abs_err 0.03–0.06），落到 `count(|abs_err| > 1e-3)` 上是个位数。**严格 `allclose(rtol=atol=1e-3)` 在原模板就过不了**（同 shape 上原 SWAT 模板也有 4–11 个元素 fail），不是 A 全载引入的回归。模板 `verify_result.py` 默认使用 bf16 官方标准（MERE < 2^-7 且 MARE < 10·2^-7）做 PASS/FAIL，allclose 仅打印参考。

**P6：跨 N-tile A 复用的精度切片诊断**
若发现「tile #0 完全正确，tile #2+ 大面积 mismatch」，怀疑 A 复用未生效——可能是 `abL1LoopCnt_` 被错写成局部变量、或者 A 的 L1 区被 B 的 ping-pong 偏移覆盖（`aL1Total_` 计算错）。诊断：在 `abL1LoopCnt_ < kL1Iter_` 守卫处加 `printf("core=%d iter0=%d copy_a\n", GetBlockIdx(), iter0)`，统计每核 A 加载次数应等于 `kL1Iter_`（不是 `nTilesPerCore × kL1Iter_`）。多 tile 误差网格切片诊断的通用方法见 [`matmul_pattern.md`](matmul_pattern.md) §8.6。

### 1.7 切到 A 全载时统一模板内需改造的位置（速查）

A 全载与通用模板共享统一模板 `matmul_custom/`，绝大多数文件在两种 mode 下完全一致。下表只列**用户在切到 A 全载时需要改动**或**模板已内置的 A 全载专属代码**：

| 文件                                          | 默认状态（开箱即用）         | 切到 A 全载时的改动                                                     |
| ------------------------------------------- | ------------------- | --------------------------------------------------------------- |
| `matmul_custom.cpp`                         | NO_FULL_LOAD_MODE 默认 | [MODIFY A1] 替换 3 行：DispatchPolicy / BlockScheduler / TilingEngine → A_FULL_LOAD_MODE 版本；锁 transA=transB=false（见 `matmul_pattern.md` §0.5.3） |
| `include/block/matmul_block_mmad.h`         | 默认提供两份特化            | 末尾已 `#include "./matmul_block_mmad_a_full_load.h"` 注入 A 全载特化；无需改 |
| `include/block/matmul_block_mmad_a_full_load.h` | 内置                  | A 全载特化（A 单缓冲 + abL1LoopCnt_ 守卫 + A_FLAG=2 独立 event slot）；无需改  |
| `include/block/matmul_block_scheduler.h`    | 内置 selector         | 同时注册 NO_FULL_LOAD_MODE / A_FULL_LOAD_MODE 两种 selector；无需改       |
| `include/tiling/matmul_tiling.h`            | 两个 tiling 引擎并存      | `MatmulTilingSwat`（默认，4 步 SWAT）+ `MatmulTilingAFullLoad`（5 步算法）；切换在 launcher 中替换 `tilingEngine` 类型 |
| `run.sh`                                    | 默认 256³ transB=true   | 推荐改 `M=128 K=256 N=4096 TRANS_B=false`（M·K·2=64KB 在 L1 预算内）       |
| `scripts/gen_data.py`                       | 默认 `trans_b=True`     | 改为 `trans_b=False`（与 launcher LayoutB=NDExtLayoutPtn 对齐）          |
| `scripts/verify_result.py`                  | 严格 allclose           | 推荐改用 bf16 官方标准 MERE+MARE 双门作 PASS/FAIL（长 K + bf16 ULP 抖动场景；allclose 仅打印参考） |

### 1.8 性能直觉

A 全载相对通用模板的理论收益：**节省 (nTilesPerCore - 1) × 每轮 A 的 GM→L1 字节数 / GM 带宽**。例如默认 shape M=128 K=256 N=4096 24 核：每核 nTilesPerCore = ⌈4096/24/baseN⌉ ≈ 2，A 复用收益约 50% A 的搬运带宽（nTilesPerCore=2 时省 1 轮）。当 N 拉到 16384 时，nTilesPerCore≈8，收益接近 90%（省 7 轮）。

如果你看到 A 全载比通用模板慢——大概率是 baseN 取太大导致 nTilesPerCore=1（每核只有 1 个 N-tile，A 复用根本没启动），让 tiling 把 baseN 降到 ⌈nPerCore/2⌉ 或更小测一下；或者 MTE2 已经被 B 的搬运打满，A 是否流式不影响关键路径。用 ops-profiling skill 看 mte2/m 利用率即可定位。

## 参考

- 共享基础（四层抽象 / Cube 内存 / 调度器 / 流水 / Layout / Launcher / 排错 / 编译运行）：[`matmul_pattern.md`](matmul_pattern.md)
- 通用模板专属（SWAT Tiling + 常见改造）：[`matmul_basic.md`](matmul_basic.md)
- A 全载代码（嵌入统一模板 `matmul_custom/` 内的两个文件）：
  - [`matmul_custom/include/block/matmul_block_mmad_a_full_load.h`](matmul_custom/include/block/matmul_block_mmad_a_full_load.h) —— A_FULL_LOAD_MODE SFINAE 特化
  - [`matmul_custom/include/tiling/matmul_tiling.h`](matmul_custom/include/tiling/matmul_tiling.h) —— `MatmulTilingAFullLoad` 类（与 `MatmulTilingSwat` 并存）

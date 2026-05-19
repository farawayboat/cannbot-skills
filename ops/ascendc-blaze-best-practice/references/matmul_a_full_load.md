# Matmul A_FULL_LOAD_MODE 深度

> 前置阅读：[`matmul_pattern.md`](matmul_pattern.md) §0 模式总览、§0.5 模板复制、§0.5.3 切换 diff。A 全载相关代码在 `matmul_block_mmad_a_full_load.h`（特化）和 `matmul_tiling.h::MatmulTilingAFullLoad`（Tiling 引擎）。

## 1. 适用判据

A 全载核心红利：**A 在每个核内一次载入 L1，跨多个 N-tile 复用**，省掉 K 循环反复重传 A 的 GM→L1 带宽。

| 条件 | 阈值 |
|---|---|
| `Align(m,16) × Align(k,16) × sizeof(A) ≤ ~256KB` | L1=512KB，留半给 B 双缓冲 |
| `nPerCore > baseN` | 否则 A 复用次数 = 1，无收益 |
| 不需要 transA | A 全载 L1 layout 默认 NZ，transA 需额外 SFINAE 特化 |
| 非量化路径 | mxfp/quant 需自行扩展特化 |

**反向不适用**：M·K 装不下 L1；N 很小（1-2 个 tile 就跑完）；需要 transA/B；混合精度量化。

## 2. L1 布局

```
NO_FULL_LOAD_MODE:                    A_FULL_LOAD_MODE:
┌──────────────────────┐              ┌──────────────────────┐
│ [A0|B0] (ping)       │              │ A 持久区 (offset=0)    │
├──────────────────────┤              │  = Align(m,16)*       │
│ [A1|B1] (pong)       │              │    Align(k,16)*       │
│ kL1 = baseK*stepK    │              │    sizeof(A)          │
└──────────────────────┘              ├──────────────────────┤
                                      │ B0 (offset=aL1)       │
                                      ├──────────────────────┤
                                      │ B1 (offset=aL1+bBuf)  │
                                      └──────────────────────┘
```

约束：`Align(m,16)·Align(k,16)·sizeof(A) + 2·kL1·baseN·sizeof(B) ≤ L1_SIZE`。Tiling 必须 enforce，违反直接 throw。

## 3. Tiling 算法

`MatmulTilingAFullLoad` 替代 `MatmulTilingSwat` 的 5 步：

```
1. baseM = Align(m, 16)
2. usedCoreNum = min(aicNum, ceil(n/16))
   nPerCore = ceil(n / usedCoreNum)
   baseN = Align(min(nPerCore, 256), 16)
3. baseK = min(Align(k,16),
               FloorAlign(L0A_SIZE/2/sizeof(A)/baseM, 16),
               FloorAlign(L0B_SIZE/2/sizeof(B)/baseN, 16))
4. aL1Reserve = Align(m,16)·Align(k,16)·sizeof(A)
   bL1Avail = L1_SIZE - aL1Reserve
   kL1 = min(baseK * max(1, FloorAlign(bL1Avail/2/(baseN*sizeof(B))/baseK, 1)), Align(k,16))
5. dbL0c = (baseM·baseN·4·2 ≤ L0C_SIZE) ? 2 : 1
```

Init 断言：L1 总量 ≤ L1_SIZE；baseM·baseK·sizeof(A) ≤ L0A_SIZE/2；baseN·baseK·sizeof(B) ≤ L0B_SIZE/2。

## 4. BlockMmad 特化关键差异

| 改动点 | 通用模板 | A 全载 |
|---|---|---|
| L1 偏移 | `l1BufferAOffset_[L1_BUFFER_NUM]` 数组 | `l1BufferAOffset_` 单 scalar=0；B 双缓冲紧跟 A 之后 |
| `Init` 中 A 区 | `aL1OneBuffer_ = baseM*kL1*sizeof(A)` | `aL1Total_ = Align(m,16)*Align(k,16)*sizeof(A)` |
| 状态成员 | 无 | `abL1LoopCnt_` 跨 `operator()` 累计 K-iter |
| K 循环内 A GM→L1 | 每次都 Copy | `if (abL1LoopCnt_ < kL1Iter_) { Wait<MTE1_MTE2>(A_FLAG); Copy A; Set<MTE1_MTE2>(A_FLAG); }` |
| 内层 L1→L0A | 从当轮 ping/pong 半区读 | 始终从持久 A 区按 `kL1Offset` 切片 |
| `cmatrixInitVal` | `(iter0==0 && iter1==0)` | **完全相同**（iter0/iter1 是 K 循环局部变量，每次调用重新从 0 开始） |
| MTE1↔MTE2 event | `SetFlag(i)` × L1_BUFFER_NUM | 同左 **+** 构造 `SetFlag(A_FLAG)` + 析构 `WaitFlag(A_FLAG)` |

## 5. 实战陷阱

| # | 现象 | 根因 | 修复 |
|---|---|---|---|
| P1 | runtime hang | baseK 照搬通用模板，被 baseM 反向约束后超 L0A 上限 | 重算 `baseK ≤ L0A_SIZE/2/sizeof(A)/baseM`（模板已包含） |
| P2a | 第二轮 K 卡死 | 守卫内只 Wait 不 Set | 严格成对 `Wait<MTE1_MTE2>(A_FLAG)` + `Set<MTE1_MTE2>(A_FLAG)` |
| P2b | 第二次 kernel 调用 hang | 析构漏 WaitFlag → event 计数器泄漏 | 析构必须 `WaitFlag<MTE1_MTE2>(A_FLAG)`（净平衡：构造 1 Set = 析构 1 Wait） |
| P3 | 多 tile 错误（大面积 mismatch） | 误以为 cmatrixInitVal 在第二次 N-tile 应为 false | 保持 `(iter0==0 && iter1==0)` 不动——每个 N-tile 都从 0 累加 |
| P4 | scheduler 下溢 | `mCnt=0` 时 `mainRow_ = mCnt/mCoreNum-1` = UINT64_MAX | tiling 保证 `mCnt ≥ 1`（`baseM=Align(m,16) ≥ m`） |
| P5 | bf16 allclose 不过（个位元素 fail） | A 全载与通用模板一样有 ULP 级噪声（max abs_err 0.03-0.06） | 改用 MERE+MARE 双门标准作 PASS/FAIL，allclose 仅参考 |
| P6 | tile #0 对、#2+ 大面积错 | A 复用未生效（`abL1LoopCnt_` 错写成局部变量或 L1 区被 B 覆盖） | 诊断：在守卫处 printf 统计每核 A 加载次数应等于 `kL1Iter_` |

## 6. 切换检查清单

- [ ] launcher 3 行替换（DispatchPolicy / Scheduler / TilingEngine → A_FULL_LOAD_MODE）
- [ ] 锁 `transA=transB=false`
- [ ] `run.sh` 默认 shape 改为 `M=128 K=256 N=4096 TRANS_B=false`
- [ ] `gen_data.py` 改 `trans_b=False`
- [ ] `verify_result.py` 改用 MERE+MARE 双门
- [ ] tiling 打印 `usedCoreNum/baseM/baseN/baseK/kL1` 用于 sanity check

不满足 L1 容量时 `MatmulTilingAFullLoad` 直接 throw，提示退回 NO_FULL_LOAD_MODE。

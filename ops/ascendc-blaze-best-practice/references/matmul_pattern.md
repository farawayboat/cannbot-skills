# Ascend C Matmul Kernel 直调（分支入口 + 共享基础）

> **统一模板 + 三份文档**：一份代码 `matmul_custom/` 同时支持两种 mode，默认 NO_FULL_LOAD_MODE，切到 A_FULL_LOAD_MODE 只需 3 行 diff。
> - `matmul_pattern.md`（本文）— 入口、模式总览、模板复制、共享基础：四层抽象 / Cube 内存 / 流水 / Layout / Launcher / 排错
> - [`matmul_basic.md`](matmul_basic.md) — NO_FULL_LOAD_MODE 深度（SWAT Tiling + dtype/Bias/量化/stage 改造）
> - [`matmul_a_full_load.md`](matmul_a_full_load.md) — A_FULL_LOAD_MODE 深度（A 常驻 L1 跨 N-tile 复用）
>
> 阅读顺序：先看一遍 `tensor_api_user_guide.md` 了解 API，再按本文 §0 选 mode → §0.5 复制+改造 → 共享基础 §1–§9 + 专属文档。

## 0. 模式总览

| 维度 | NO_FULL_LOAD_MODE（默认） | A_FULL_LOAD_MODE |
|---|---|---|
| Dispatch tag | `MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>` | `MatmulMultiBlockPolicy<A_FULL_LOAD_MODE>` |
| A 数据流 | K 循环每轮 GM→L1（与 B 同步双缓冲） | 首个 K 循环搬入 L1，之后所有 N-tile 复用 |
| B 数据流 | K 循环每轮 GM→L1（双缓冲） | 同左 |
| L1 布局 | `[A0\|B0] / [A1\|B1]` 上下两半 | A 单缓冲驻留（offset 0），B 双缓冲在 A 之后 |
| L1 容量假设 | `(baseM+baseN)·kL1·dtype·2 ≤ L1` | `Align(m,16)·Align(k,16)·dtype + 2·baseN·kL1·dtype ≤ L1` |
| 跨核切分 | M、N 双向 serpentine | 仅 N 切；mCnt=1，serpentine 退化 |
| 适用 shape | 通用 | M·K·sizeof(A) ≤ ~256KB（L1 留半给 B 双缓冲），N ≫ M |
| 关键文件 | `matmul_block_mmad.h` | `matmul_block_mmad_a_full_load.h` + `MatmulTilingAFullLoad` |

**选 A 全载**：当 `M·K·sizeof(A) ≤ ~256KB`（bf16，dav-3510 L1=512KB）且 `N ≥ 1024`。不满足则保持 NO_FULL_LOAD_MODE。

## 0.5 模板复制与改造

### 0.5.0 拉取 tensor_api 依赖（首次必做）

```bash
git clone --depth 1 https://gitcode.com/cann/ops-tensor.git /tmp/ops-tensor
cp -r /tmp/ops-tensor/include/tensor_api references/matmul_custom/third_party/
rm -rf /tmp/ops-tensor
# 就位后：references/matmul_custom/third_party/tensor_api/include/tensor_api/tensor.h 应存在
```

> CMakeLists.txt 已把 `third_party/tensor_api` 加入 include path。忘拉这一步编译直接报 `file not found`。

### 0.5.1 复制 + [MODIFY] 三档改造

```bash
cp -r references/matmul_custom <your_project_name> && cd <your_project_name>
```

搜索 `[MODIFY]`，按档位逐一改：

| 档位 | 标记 | 内容 |
|---|---|---|
| **必改** | `[MODIFY N1]` | 函数名 / CMake 目标名 / `run.sh::OP_NAME` 三处同步 |
| **必改** | `[MODIFY N2]` | `AType/BType/CType` + `sizeA/B/C` + `matmul_tiling_constant.h::DATA_SIZE_FP16` |
| **必改** | `[MODIFY N3]` | `gen_data.py` 输入分布 + `verify_result.py` dtype/容差；A 全载改 `trans_b=False` + MERE/MARE 双门 |
| 常改 | `[MODIFY C1]` | `layoutA/layoutB` 与 `transA/transB` 模板实例化 |
| 常改 | `[MODIFY C2]` | TilingData / BlockMmadParams 增删字段（bias/scale） |
| 选改 | `[MODIFY A1]` | 切到 A 全载或量化/MX 变种的 3 行替换（见 §0.5.3） |
| 选改 | `[MODIFY A2]` | `L1_BUFFER_NUM = 4` 等更深 stage |

### 0.5.2 关键文件速查

| 文件 | 说明 |
|---|---|
| `matmul_custom.cpp` | Launcher，[MODIFY] 标记按 N1-3/C1-2/A1-2 分级 |
| `include/kernel/matmul_kernel.h` | Kernel 层：GM Tensor 构造 + scheduler/mmad 驱动 |
| `include/block/matmul_block_mmad.h` | NO_FULL_LOAD_MODE 特化 + 末尾注入 A 全载特化 |
| `include/block/matmul_block_mmad_a_full_load.h` | A_FULL_LOAD_MODE 特化（A 单缓冲 + abL1LoopCnt_） |
| `include/block/matmul_block_scheduler.h` | Serpentine 调度器，同时注册两种 mode |
| `include/tiling/matmul_tiling.h` | `MatmulTilingSwat` + `MatmulTilingAFullLoad` 并存 |
| `include/policy/dispatch_policy.h` | `MatmulMultiBlockPolicy<MODE>` dispatch tag |
| `run.sh` | 一键编译+生成数据+运行+校验；`--skip-build` 跳过编译 |

### 0.5.3 mode 切换：3 行 diff

```diff
 // ① launcher 体内（搜 [MODIFY A1]）
-    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
-    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;
+    using BlockScheduler = MatmulSwatScheduler<A_FULL_LOAD_MODE>;
+    using DispatchPolicy = MatmulMultiBlockPolicy<A_FULL_LOAD_MODE>;

 // ② host main 内
-    MatmulTilingSwat tilingEngine;
+    MatmulTilingAFullLoad tilingEngine;
```

A 全载还要锁 `transA=transB=false`，改 `run.sh` 默认 shape 为 `M=128 K=256 N=4096 TRANS_B=false`。不满足 L1 容量时 `MatmulTilingAFullLoad` 直接 throw，提示退回 NO_FULL_LOAD_MODE。

## 1. 四层抽象

```
matmul_custom.cpp (Launcher)      ← 选 DispatchPolicy / Scheduler / LayoutB
        │
MatmulKernel<..., BlockMmad, BlockScheduler>  ← 构造 GM Tensor，驱动循环
        │
BlockMmad<DispatchPolicy, AType, LayoutA, BType, LayoutB, CType, LayoutC>
        │                            ← L1 双缓冲 + L0 ping-pong + MMAD 流水
tensor_api (Mmad/CopyGM2L1/CopyL12L0A/CopyL12L0B/CopyL0C2GM)
                                     ← 硬件指令
```

| 层 | 典型改点 |
|---|---|
| Launcher | dtype/byte size、输入输出个数 |
| MatmulKernel | 新增 bias/scale 时追加 GM 视图 |
| BlockMmad | Buffer 容量、stage 数、MMAD Trait |
| tensor_api | 一般不动；切换架构改 `--npu-arch` |

## 2. Cube 内存层次

dav-3510 容量：**L1=512KB / L0A=L0B=64KB / L0C=256KB / BT=4KB**。

```
GM ─CopyGM2L1─▶ L1 ─CopyL12L0A/B─▶ L0A/L0B ─Mmad─▶ L0C ─CopyL0C2GM(fixpipe)─▶ GM
                                           └── L1 ─CopyL12BT─▶ BIAS (可选)
```

关键约束：
- **L0C 累加 dtype**：bf16/fp16/fp8 → fp32 L0C；**int8 → int32 L0C**。模板用 `L0CType = conditional_t<is_same_v<AType, int8_t>, int32_t, float>` 派生
- **BLOCK_CUBE**（C0 维度）：bf16/fp16 = 16，int8/fp8 = 32，fp4 = 64
- **BLOCK_CUBE_L0C**：dav-3510 上**恒为 16**，不要用 `32/sizeof(L0CType)` 推导（fp32 时 = 8，导致 fixpipe stride 减半）

## 3. BlockScheduler：Serpentine 遍历

`mCoreNum_ = min(WINDOW_LEN=4, mCnt_)`。蛇形遍历：偶数行 N 正向，奇数行 N 反向，让相邻行同一核心复用 B 侧 L1。A 全载时 tiling 设 `mCnt=1`，自动退化为 N 顺序遍历。

## 4. 三级 ping-pong 流水

| 级别 | Buffer 数 | 事件类型 | 切换变量 |
|---|---|---|---|
| L1 | `L1_BUFFER_NUM = 2` | `MTE1↔MTE2` | `abL1LoopCnt_ & L1_BUFFER_MASK` |
| L0A/L0B | 2（隐式 ping-pong） | `M↔MTE1` | `l0PingPong_ & 0x1` |
| L0C | `l0cDB ∈ {1, 2}` | fixpipe 内部串行 | `l0cPingPong_ & 1` |

要点：
- **Bias 搬运已融入流水线**：bias GM→L1 跟 BL1、bias L1→BIAS 跟 BL0，不用独立 `PipeBarrier`
- **`mmadCmatrixInitVal`**：仅在 `(iter0==0 && iter1==0)` 为 true
- **L0C ping-pong 两套同步机制不能混用**：`l0cDB==1` 用 `FINAL_ACCUMULATION` unitFlag + 硬件串行；`l0cDB==2` 用 `M_FIX/FIX_M` 三段显式握手。混用 → 多核死锁
- **L0C 半区偏移单位是字节**：`HALF_L0C_SIZE = L0C_SIZE / DOUBLE_BUFFER_COUNT`，**不能再除 sizeof(L0CType)**

## 5. LayoutA / LayoutB 运行时选择

Launcher 直接传 tensor_api pattern 作为模板参数（不经过 RowMajor/ColumnMajor 中间层）：

| Pattern | 含义 | 构成 GM shape |
|---|---|---|
| `AscendC::Te::NDExtLayoutPtn` | 行主序（ND） | A: (M,K); B: (K,N); C: (M,N) |
| `AscendC::Te::DNExtLayoutPtn` | 列主序（DN） | A: (K,M); B: (N,K) |

`TagToTrans<Pattern>` 在 `layout_utils.h` 派生 transA/transB：NDExt→false，DNExt→true。

**L1 layout 必须与 trans 标志同步**：`transA=false` → AL1=NZ，`transA=true` → AL1=ZN；B 同理。必须用 `conditional_t<transA/ZN/NZ>`，不能硬编码。

**常见错误**：新增 transA=true 但 launcher 里 layoutA 仍硬编码 NDExtLayoutPtn → 编译过但 ≈100% mismatch（K 维和 M 维错位）。

### 5.4 B-NZ 输入变体

B 离线重排为 NZ 分形格式，节省 GM→L1 的 ND→NZ 随路转换带宽。适用：`transB=true` + fp8 + 32/16 对齐。

**两步预防**：
1. `layout_utils.h` 加 `TagToTrans<NZLayoutPtn> { value = true }` 特化
2. baseN 必须 32 对齐（fp8 NZ fractal C0=32），双层保险：host 断言 + tiling `BASIC_BLOCK_SIZE_32`

```python
# gen_data: B (K,N) → NZ (N_blocks, K_blocks, 16, 32)
K0, N0 = 16, 32
b_4d = b.reshape(K//K0, K0, N//N0, N0)
b_nz = b_4d.transpose(2, 0, 1, 3).copy()  # 必须 .copy() 保证物理连续
```

Kernel 端：`MakeLayoutB` / `MakeLayoutBL1` 用 `conditional_t<is_same_v<LayoutB, NZ>, FrameLayoutFormat<NZ, Int<32>>, ...>` 分支。

| b_layout | transB | 实例化 LayoutB |
|---|---|---|
| `nd` | true | `DNExtLayoutPtn` |
| `nd` | false | `NDExtLayoutPtn` |
| `nz` | true | `NZLayoutPtn` |
| `nz` | false | `ZNLayoutPtn` |

## 6. Launcher `<<<>>>` 启动

```cpp
matmul_custom<LayoutB><<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, tilingData);
```

`Params` 聚合初始化字段顺序必须与声明完全一致（错位 → `excess elements in scalar initializer`）：

```cpp
struct Params {
    ProblemShape         problemShape;  // {m, n, k, b=1}
    BlockMmadParams      mmadParams;    // {aGmAddr, bGmAddr, cGmAddr}
    L1Params             l1Params;      // {kL1}
    BlockSchedulerParams schParams;     // {baseM, baseN, mTailTile, nTailTile, mBaseTailSplitCnt, nBaseTailSplitCnt, mTailMain, nTailMain} 共 8 字段
    MatmulTiling         qbmmParams;    // {baseM, baseN, baseK, dbL0C}
};
```

新增 tiling 字段时，**同时**在 ① `matmul_tiling_data.h` 加字段 ② `BuildTilingData` 写入 ③ launcher 取出填入聚合结构体。

## 7. 对齐约束速查

| 维度 | 约束 |
|---|---|
| M / N | baseM/baseN 是 16 倍数（tiling 自动兜底） |
| K | `kL1` 是 `baseK` 整数倍；`baseK` ≤ 256（L0A 限制） |
| fp8 BLOCK_CUBE | C0 = **32**（与 bf16/fp16=16 不同） |
| B-NZ | baseN 必须 32 对齐 + K%16==0 + N%32==0 |
| GM 地址 | 1B 对齐即可 |

## 8. 排障速查

### 8.1 编译期错误

| 报错 | 原因 |
|---|---|
| `excess elements in scalar initializer` | Params 字段顺序/个数与 Kernel 声明不一致 |
| `no matching function for call to MatmulKernelImpl` | 上一条的连锁反应；先修字段顺序 |
| `cannot bind non-const lvalue reference to ... rvalue` | `MakeMemPtr<L1,T>(offset)` 的 offset 未乘 `sizeof(T)`（必须是字节偏移） |

### 8.2 精度问题（matmul 专属）

| 现象 | 根因 |
|---|---|
| fixpipe 写回全 0 | `cmatrixInitVal` 第二次 K 迭代仍为 true；或 unitFlag 未设 `FINAL_ACCUMULATION` |
| ≈100% mismatch，仅 transA/B 某方向触发 | launcher 里 layout 硬编码未跟 trans 标志同步 |
| 精度偏大（rtol 略超 1e-3） | `kL1` 非 `baseK` 整数倍；或首次 `cmatrixInitVal=false` |
| 大 K（>2K）退化 | baseK 过小，bf16 累加误差累积；可 `dbL0c=2` |
| 每个 tile 前 16 列对，后续错 | `BLOCK_CUBE_L0C` 错写成 `32/sizeof(L0CType)` |
| 单 tile PASS，多 tile FAIL | L0C ping-pong 半区重叠（`HALF_L0C_SIZE` 多除了 `sizeof`） |
| B-NZ 路径全错 | gen_data transpose 维度错位；或 baseN 未 32 对齐；或 `TagToTrans<NZ>` 漏特化 |

定位流程：先单 tile（32×32×32）验证计算逻辑，再多 tile（256×256×256）暴露同步/半区/fixpipe 问题。

### 8.3 跑通后快速自检

```bash
bash run.sh 256 256 256          # 默认，流水跑通
bash run.sh 1024 1024 1024       # 大开 K，验证累加
bash run.sh 100 100 100 false false  # 非对齐 + 切 transB
# 检查 output.bin 大小 = m*n*sizeof(CType)
```

## 9. 编译运行

```bash
bash run.sh                              # 默认 M=K=N=256, transA=false, transB=true
bash run.sh 1024 1024 1024               # 指定 M K N
bash run.sh 256 256 256 false false      # 指定 M K N transA transB
bash run.sh --skip-build 256 256 256     # 跳过编译，复用 build/ 产物
```

脚本流程：环境校验 → cmake 编译 → gen_data.py → 上板运行 → verify_result.py。改算子名时 `run.sh::OP_NAME`、kernel 函数名、`CMakeLists.txt::project()/add_executable()` 三处同步。

## 参考

- 通用模板深度（SWAT Tiling + 改造）：[`matmul_basic.md`](matmul_basic.md)
- A 全载深度：[`matmul_a_full_load.md`](matmul_a_full_load.md)
- tensor_api 手册：`tensor_api_user_guide.md`

# Ascend C Matmul Kernel 直调（分支入口 + 共享基础）

> 本文是 SKILL.md 中 **Matmul / Cube 分支** 的全部入口。所有路由（模式选择、模板复制、[MODIFY] 表、模式切换 diff）都在本文 §0 / §0.5 完成，再进入对应的专属深度文档。
>
> 与 `kernel_launch_details.md`（vector 通用基础）互为补充，本文只聚焦 Cube/Matmul 相关内容。阅读本文前建议先看一遍 `tensor_api_user_guide.md`，了解 `MakeMemPtr<Location::*>` / `MakeFrameLayout<Pattern>` / `Mmad`+`.with()` 等新版 tensor_api 的用法。
>
> **统一模板 + 三份文档**（一份代码，按需阅读专属深度）：
> - 代码：`references/matmul_custom/` —— **单一模板同时支持两种 mode**，默认 NO_FULL_LOAD_MODE；切到 A_FULL_LOAD_MODE 只需替换 3 行（详见 §0.5.3）
> - `matmul_pattern.md`（本文）— 入口、模式总览、模板复制、共享基础：四层抽象、Cube 内存层次、调度器、ping-pong 流水、layout、launcher、对齐、排错、编译运行
> - [`matmul_basic.md`](matmul_basic.md) — **NO_FULL_LOAD_MODE 深度**（SWAT 流式）：A、B 都按 K 切片每次 GM→L1 重传，通用、无 shape 限制
> - [`matmul_a_full_load.md`](matmul_a_full_load.md) — **A_FULL_LOAD_MODE 深度**：A 一次性载入 L1 并跨 N-tile 复用，B 仍流式；适用 M·K 较小、N 较大的场景
>
> 两种模式通过 `MatmulMultiBlockPolicy<MODE>` dispatch tag + BlockMmad SFINAE 特化在同一份模板内并存，互不干扰。**读完 §0 选 mode → §0.5 复制模板 + 改 [MODIFY] + (可选) §0.5.3 切 mode → 共享基础 §1–§9 + 专属文档**。

## 章节速览


| 章节                 | 关注点                                                               | 何时阅读                        | 适用模式             |
| ------------------ | ----------------------------------------------------------------- | --------------------------- | ---------------- |
| §0 模式总览            | NO_FULL_LOAD vs A_FULL_LOAD 的数据流、L1 布局、适用场景对比                     | 选型 / 预读                     | 两者               |
| §0.5 模板复制与改造使用 | §0.5.0 拉取 `tensor_api` 外部依赖；§0.5.1 单一模板 `matmul_custom/` 的 `cp` 命令 + [MODIFY] 三档（N/C/A）改造表；§0.5.2 关键文件速查；§0.5.3 切到 A 全载的 3 行 diff | 决定 mode 后下手开始（首次需先做 §0.5.0）              | 两者               |
| §1 四层抽象            | Launcher / Kernel / BlockMmad / tensor_api 的边界                    | 整体把握、新增输入输出时                | 两者               |
| §2 Cube 内存层次       | L1/L0A/L0B/L0C 容量与数据流                                             | 调 buffer / 切 dtype          | 两者               |
| §3 BlockScheduler  | Serpentine 行遍历的工作机制                                               | 改调度策略、debug 多核负载            | 两者（A 全载 mCnt=1 退化）|
| §4 三级 ping-pong 流水 | L1/L0/L0C 的同步事件                                                   | 加 stage、调 buffer 数          | 两者（A 全载 A 端单缓冲）  |
| §5 LayoutA/B 运行时选择 | conditional_t 模板分派的整套链路；§5.4 B-NZ 输入变体（fp8 + 离线 NZ 重排）                | 支持 transA / 修改 layout / B-NZ 输入       | 两者               |
| §6 `<<<>>>` 启动要点   | Params 聚合初始化的字段顺序                                                 | 调 launcher、加 tiling 字段      | 两者               |
| §7 对齐约束            | 维度 / 地址对齐速查（含 fp8 BLOCK_CUBE=32、NZ fractal、B-NZ baseN 32 对齐）        | shape 报错、对齐报错、切 fp8/NZ      | 两者               |
| §8 编译/运行排错         | §8.1 模板报错 / §8.2 dtype static_assert / §8.3 数值问题 / §8.5 hang 三连环 / §8.6 多 tile 切片 / **§8.7 LSP & env 假阳性** | 报错时第一站                      | 两者               |
| §9 编译运行            | `run.sh` 用法、参数、流程                                                 | 跑用例、配置 CI                   | 两者               |
| `matmul_basic.md`  | SWAT Tiling 算法 + 常见改造（dtype / Bias / 量化 / 多 stage）                | NO_FULL_LOAD_MODE 改算子时        | NO_FULL_LOAD_MODE |
| `matmul_a_full_load.md` | A_FULL_LOAD_MODE 的 L1 布局 / Tiling / BlockMmad 特化 / 切换 diff / 实战陷阱     | 切换到 A 全载时                   | A_FULL_LOAD_MODE  |


## 0. 模式总览

两种 BlockMmad 模式的核心差异速查：


| 维度          | 通用模板（`NO_FULL_LOAD_MODE`）         | A 全载模板（`A_FULL_LOAD_MODE`）                              |
| ----------- | ---------------------------------- | -------------------------------------------------------- |
| Dispatch tag | `MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>` | `MatmulMultiBlockPolicy<A_FULL_LOAD_MODE>`            |
| A 数据流       | K 循环每轮 GM→L1（与 B 同步）              | 首个 N-tile 的 K 循环里搬入 L1，之后所有 N-tile 复用                  |
| B 数据流       | K 循环每轮 GM→L1（双缓冲）                  | 同左                                                       |
| L1 布局       | `[A0\|B0] / [A1\|B1]` 上下两半，两组双缓冲   | A 单缓冲驻留（offset 0），B 双缓冲在 A 之后                         |
| L1 容量假设     | `(baseM+baseN)·kL1·dtype·2 ≤ L1`   | `Align(m,16)·Align(k,16)·dtype + 2·baseN·kL1·dtype ≤ L1` |
| baseM       | tiling 切分（≤ 256）                   | 等于 `Align(m,16)`，整 M 不切                                  |
| 跨核切分        | M、N 双向切（serpentine 4×4 窗口）         | 仅 N 切；每核拿一行 N 子段，M 全部本地处理                                |
| BlockScheduler | mCnt × nCnt 二维遍历                  | 形式上同 scheduler，但 tiling 让 mCnt=1，自动退化为 N 顺序            |
| BlockMmad 状态 | 无跨调用状态                             | `abL1LoopCnt_` 跨 `operator()` 累计；A 仅在前 kL1Iter 次 K 加载  |
| 适用 shape    | 通用，M·K 任意大小                        | 需 `Align(m,16)·Align(k,16)·sizeof(A) ≤ ~L1−2·B_buf`     |
| 性价比场景       | 大 M、大 K、N 中等                       | 小 M·K（推理、small-batch GEMM）+ 大 N（vocab、ffn out_proj）     |
| 关键事件 slot   | MTE1↔MTE2（A、B 共用 ping-pong 槽）      | 同左 + **A 专用 MTE1↔MTE2 slot**（如 `A_FLAG=2`）             |
| 改造入口        | 无（默认即此）                            | 新增 BlockMmad SFINAE 特化 + 新 tiling 类 + launcher 切 policy |


**何时切到 A 全载**：当 `M·K·sizeof(A)` 远小于 L1 且 N 远大于 M 时；典型阈值是 M·K·2 ≤ ~256KB（bf16，dav-3510 上 L1=512KB 留半给 B 双缓冲），N ≥ 1024。如果 M 很大（M·K 装不下 L1），保持 NO_FULL_LOAD_MODE；如果 N 也小（一两个 N-tile 就跑完），A 复用收益不显著，也保持 NO_FULL_LOAD_MODE。

**Pattern 入口**（统一模板 `matmul_custom/`，两种 mode 并存）：

- 默认 NO_FULL_LOAD_MODE → §0.5 复制 + 改造，深度细节见 [`matmul_basic.md`](matmul_basic.md)（SWAT Tiling、dtype / Bias / 量化 / stage 改造）
- 切到 A_FULL_LOAD_MODE → §0.5 复制 + 改造 + §0.5.3「切换 mode 3 行 diff」，深度细节见 [`matmul_a_full_load.md`](matmul_a_full_load.md)（适用判据、L1 布局、Tiling 算法、SFINAE 特化、实战陷阱）

## 0.5 模板复制与改造使用

按 §0 选定 mode 后，本节给出统一模板 `matmul_custom/` 的复制、[MODIFY] 改造、模式切换 3 行 diff；共享基础在 §1–§9。

### 0.5.0 步骤 0：准备 tensor_api 依赖（首次必做）

Matmul 模板依赖 dav-3510 的硬件 API 头集合 `tensor_api/`（CopyGM2L1 / CopyL12L0A/B / Mmad / fixpipe 等），放在 `references/matmul_custom/third_party/` 下。**仓内该目录为空**，必须先从 [`ops-tensor`](https://gitcode.com/cann/ops-tensor.git) 仓拉取并就位：

```bash
# 1) 临时克隆 ops-tensor（在 skill 外的工作目录里做）
git clone --depth 1 https://gitcode.com/cann/ops-tensor.git /tmp/ops-tensor

# 2) 把 include/tensor_api 拷到模板的 third_party 下
cp -r /tmp/ops-tensor/include/tensor_api \
      references/matmul_custom/third_party/

# 3) 清理临时克隆
rm -rf /tmp/ops-tensor
```

**就位后的结构**：
```
references/matmul_custom/third_party/tensor_api/
    ├── impl/tensor_api/   {algorithm, arch, atom, tensor, utils}
    └── include/tensor_api/ {algorithm, arch, atom, tensor, utils, tensor.h}
```

**校验依赖到位**：
```bash
# 应该能找到 CopyGM2L1 入口
find references/matmul_custom/third_party/tensor_api -name "tensor.h" | head -1
# 应该输出： .../tensor_api/include/tensor_api/tensor.h
```

> [PITFALL] CMakeLists.txt 已经把 `third_party/tensor_api` 加进 include path（`target_include_directories(matmul_tensor_api INTERFACE ...)`）。如果忘记拉这一步，编译期 launcher 直接报 `'include/tensor_api/tensor.h' file not found`。

复制工程模板时（下面 §0.5.1 的 `cp -r ...`），`third_party/tensor_api/` 已含真实文件后会一并被复制到 `<your_project_name>/`，新工程不需要再重新拉一次。

### 0.5.1 复制统一模板 `matmul_custom/`（两种 mode 通用）

**1. 复制样例目录**（前提：§0.5.0 已完成）：

```bash
cp -r references/matmul_custom <your_project_name>
cd <your_project_name>
```

**2. 按 `matmul_custom.cpp` 顶部的 `[MODIFY]` 三档分级**逐一改动（搜索 `[MODIFY]` 即可定位）：

| 档位 | 标记 | 内容 |
|------|------|------|
| **必改** | `[MODIFY N1]` | 函数名 / CMake 目标名 / `run.sh::OP_NAME` 三处保持一致 |
| **必改** | `[MODIFY N2]` | `AType / BType / CType` + `sizeA/B/C` 字节数 + `matmul_tiling_constant.h::DATA_SIZE_FP16` |
| **必改** | `[MODIFY N3]` | `scripts/gen_data.py` 输入分布 + `verify_result.py` dtype/容差。**A 全载场景**：把 `gen_data.py::trans_b` 默认改 False、`verify_result.py` 改用 MERE/MARE 双门作 PASS/FAIL（详见 §0.5.3） |
| 常改 | `[MODIFY C1]` | `layoutA/layoutB` 与 `transA/transB` 的模板实例化（NO_FULL_LOAD_MODE 默认 transA=false；A_FULL_LOAD_MODE 锁 transA=transB=false） |
| 常改 | `[MODIFY C2]` | TilingData / BlockMmadParams 增删字段（bias / scale 等）—— 见 `matmul_basic.md` §2.2 |
| 选改 | `[MODIFY A1]` | **切到 A 全载或量化/MX 变种**：3 行替换详见 §0.5.3；量化/MX SFINAE 见 `matmul_basic.md` §2.3 |
| 选改 | `[MODIFY A2]` | `L1_BUFFER_NUM = 4` 等更深 stage —— 见 `matmul_basic.md` §2.4 |

### 0.5.2 关键文件速查

| 文件 | 说明 |
|------|------|
| `matmul_custom.cpp` | 核心样例 launcher，[MODIFY] 标记按 N1-3 / C1-2 / A1-2 三档分级；默认走 NO_FULL_LOAD_MODE |
| `include/kernel/matmul_kernel.h` | Kernel 模板层：GM Tensor 构造 + scheduler/mmad 驱动；LayoutA/B 直接吃 tensor_api pattern |
| `include/block/matmul_block_mmad.h` | NO_FULL_LOAD_MODE SFINAE 特化（三级 ping-pong MMAD 流水）；末尾 `#include matmul_block_mmad_a_full_load.h` 注入 A 全载特化 |
| `include/block/matmul_block_mmad_a_full_load.h` | A_FULL_LOAD_MODE SFINAE 特化（A 单缓冲常驻 + abL1LoopCnt 守卫 + A_FLAG=2 独立事件 slot） |
| `include/block/matmul_block_scheduler.h` | BlockScheduler：WINDOW_LEN=4 serpentine 行遍历；末尾注册两种 mode 的 selector（A 全载在 tiling mCnt=1 时自动退化为 N 顺序） |
| `include/policy/dispatch_policy.h` | DispatchPolicy tag `MatmulMultiBlockPolicy<MODE>`（扩展量化/MX/Attention 变种的入口） |
| `include/tiling/matmul_tiling.h` | 同文件并存：`MatmulTilingSwat`（默认 SWAT 4 步算法）+ `MatmulTilingAFullLoad`（A 全载 5 步算法 + L1/L0A/L0B 断言） |
| `scripts/gen_data.py` | A/B 生成 + fp32 golden cast（默认 trans_b=True；A 全载需改 False） |
| `scripts/verify_result.py` | bf16 精度对比（默认严格 allclose rtol=atol=1e-3；长 K + A 全载场景建议改 MERE/MARE 双门） |
| `run.sh` | 默认 M=K=N=256 transA=false transB=true（A 全载推荐 M=128 K=256 N=4096 transB=false） |

### 0.5.3 mode 切换：NO_FULL_LOAD ↔ A_FULL_LOAD 的 3 行 diff

切到 A 全载只需要替换 `matmul_custom.cpp` 中的 3 行；其余 `include/` 内容**无需改动**（两种特化和两种 Tiling 已经在同一份代码里并存）。

```diff
 // ① launcher 体内（搜 [MODIFY A1] 的 BlockScheduler / DispatchPolicy）
-    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
-    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;
+    using BlockScheduler = MatmulSwatScheduler<A_FULL_LOAD_MODE>;
+    using DispatchPolicy = MatmulMultiBlockPolicy<A_FULL_LOAD_MODE>;

 // ② host main 内（搜 [MODIFY A1] 的 tilingEngine）
-    MatmulTilingSwat tilingEngine;
+    MatmulTilingAFullLoad tilingEngine;
```

A 全载模式还需要锁定 `transA=transB=false`（A 全载特化静态 assert 拒绝其它组合）。把 launcher 内 `bool transB = true;` 改为 `bool transB = false;`，并加一条 `if (transB) throw ...`（参考 `matmul_a_full_load.md` §1.4）。Host 端 dtype 字节常量切换、verify_result 改 MERE/MARE 见 [MODIFY N3]。

A 全载默认推荐 shape：`M=128 K=256 N=4096`（M·K·2=64KB 在 L1 预算内）。把 `run.sh` 中 `M="${1:-256}" K="${2:-256}" N="${3:-256}" TRANS_B="${5:-true}"` 改为 `M="${1:-128}" K="${2:-256}" N="${3:-4096}" TRANS_B="${5:-false}"` 即可。

> 不要尝试在不满足 A 全载适用条件（`Align(m,16)·Align(k,16)·sizeof(A) > ~L1−2·B_buf`）的 shape 上启用 A 全载——`MatmulTilingAFullLoad` 会直接 throw `"A matrix exceeds L1 capacity"`，提示退回 NO_FULL_LOAD_MODE。

**编译、运行、精度验证**：见 §9。两种 mode 的深度细节分别见 [`matmul_basic.md`](matmul_basic.md) / [`matmul_a_full_load.md`](matmul_a_full_load.md)。

## 1. Matmul Kernel 的四层抽象

相比逐元素 vector 算子，matmul 直调工程采用**分层模板 + SFINAE dispatch** 的结构，自顶向下 4 层：

```
matmul_custom.cpp (Launcher)
        │  ① 选择 DispatchPolicy / Scheduler / LayoutB
        ▼
Kernel::MatmulKernel<ProblemShape, BlockMmad, BlockScheduler>
        │  ② 组装 GM Tensor，驱动 scheduler 循环
        ▼
Block::BlockMmad<DispatchPolicy, AType, LayoutA, BType, LayoutB, CType, LayoutC>
        │  ③ 单 block 的 L1 双缓冲 + L0 ping-pong + MMAD 流水
        ▼
tensor_api::Mmad / CopyGM2L1 / CopyL12L0A / CopyL12L0B / CopyL0C2GM
            ④ 硬件指令封装（mmad / load_data / fixpipe）
```


| 层            | 职责                                              | 典型改点                         |
| ------------ | ----------------------------------------------- | ---------------------------- |
| Launcher     | 运行时选 `LayoutB`、分配 HBM、准备 TilingData、`<<<>>>` 启动 | dtype / byte size、输入输出个数     |
| MatmulKernel | 构造 `gmA/gmB/gmC` Tensor 视图、驱动 scheduler 与 mmad  | 新增 bias/scale 时在此处追加 GM 视图   |
| BlockMmad    | L1/L0 buffer 布局、双缓冲事件、K 循环                      | Buffer 容量、stage 数、MMAD Trait |
| tensor_api   | 架构相关硬件 API（dav-3510 等）                          | 一般不动；切换架构改 `--npu-arch`      |


## 2. Cube 专属内存层次

Matmul 使用 **L1/L0A/L0B/L0C/BT** 五级 Cube 缓存（与 vector UB 完全独立）。dav-3510 容量速记：**L1=512KB / L0A=L0B=64KB / L0C=256KB / BT=4KB**；其他架构与 `__NPU_ARCH__` 对应关系 → 详见 `/ascendc-npu-arch §架构代际`。容量常量在 `common/kernel_utils/common_utils.h` 中。

数据流：

```
GM ──CopyGM2L1──▶ L1 ──CopyL12L0A/B──▶ L0A/L0B ──Mmad──▶ L0C ──CopyL0C2GM──▶ GM
                                                  (fp32/int32 累加) (fixpipe 自动 cast)
                              └── L1 ──CopyL12BT──▶ BT (Bias Table，可选)
```

关键事实：

- **L0C 累加 dtype 由输入决定**：fp32/bf16/fp16/fp8/fp4 → fp32 L0C；**int8 → int32 L0C**。模板里用 `L0CType` 通过 `conditional_t<is_same_v<AType, int8_t>, int32_t, float>` 派生（见 `matmul_block_mmad.h:77`）。非法组合由硬件 `check_data_type_3510.h` 静态检查拒绝 → 详见 `/ascendc-api-best-practices §dtype 组合约束`。
- C 侧的 dtype 只影响 fixpipe 写回 GM 时的 `quantPre`（bf16/fp16/fp32/int32 自动选择）。
- **BLOCK_CUBE**（C0 维度颗粒度）随 dtype 变化：bf16/fp16 = 16，int8/fp8 = 32，fp4 = 64。具体改造与 fp8 落盘细节见 [`matmul_basic.md`](matmul_basic.md) §2.1。
- **BLOCK_CUBE_L0C**（L0C cube 边长）**dav-3510 上恒为 16**，与 `L0CType` 字节宽度无关。⚠️ 不要用 `32 / sizeof(L0CType)` 自动推导（会得到 fp32/int32 时 = 8）。算错为 8 后，fixpipe 沿 N 方向把每 16 列当作 2 个 cube 写出、stride 减半，会产生「每个 tile 前 16 列正确，后续 (baseN-16) 列错」的特征性 mismatch（baseN ≥ 32 时尤为明显）。模板里硬编码 `static constexpr uint64_t BLOCK_CUBE_L0C = 16UL;` 即可。
- **L1 半区布局**：上下两半，每半放一组 `A|B`，两组构成 `L1_BUFFER_NUM = 2` 的 ping-pong（`matmul_block_mmad.h:155-163`）。

## 3. BlockScheduler：Serpentine 遍历

`MatmulBlockScheduler`（`matmul_block_scheduler.h`）把 `[mCnt][nCnt]` 的 block 格分配到各 AIC。`mCoreNum_ = min(WINDOW_LEN=4, mCnt_)` 决定一行的核数；多行用 **serpentine（蛇形）遍历**：偶数行 N 正向，奇数行 N 反向。

```
mCoreNum=4, nCnt=6（一行 4 个核服务 6 列）
Row 0 (→):  core0→b(0,0), core1→b(0,1), core2→b(0,2), core3→b(0,3), core0→b(0,4), core1→b(0,5)
Row 1 (←):  core0→b(1,5), core1→b(1,4), core2→b(1,3), core3→b(1,2), core0→b(1,1), core1→b(1,0)
            ↑ rowIdx & 1 时 nTileIdx 取反，让相邻行同一核心复用 B 侧 L1
```

**优点**：奇数行 core_x 拿到的 N 坐标与上一轮（偶数行结尾）相同，直接复用 L1 中的 B 数据，减少 GM→L1 搬运。改 row-major（删 `matmul_block_scheduler.h:196-198` 反转段）或调大 `WINDOW_LEN`（需保 `mCnt_ ≥ WINDOW_LEN`）是常见微调，不影响正确性。

## 4. BlockMmad 流水：L1/L0/L0C 三级 ping-pong

> 本节描述通用模板的三级 ping-pong。A 全载模板的差异：A 端**没有 L1 ping-pong**，使用单缓冲跨调用驻留 + 专用 MTE1↔MTE2 event slot；其余 L0 / L0C 流水机制完全相同。详见 [`matmul_a_full_load.md`](matmul_a_full_load.md) §1.4。

代码入口：`matmul_block_mmad.h::operator()`（`:167-263`）。

```
外层 K 循环 (步长 = kL1) ──────────────────────────────┐
                                                       │
GM ─CopyGM2L1(A)─▶ L1.A[l1BufId] ┐                    │
GM ─CopyGM2L1(B)─▶ L1.B[l1BufId] ┤  L1 双缓冲 (NUM=2)  │
GM ─CopyGM2L1──▶ L1.bias (iter0) ┘  ① 首轮同拍发出    │
                                                       │
内层 K 子循环 (步长 = baseK) ─────┤                    │
L1.A[l1BufId] ─CopyL12L0A─▶ L0A[l0BufId] ┐            │
L1.B[l1BufId] ─CopyL12L0B─▶ L0B[l0BufId] ┤  L0 ping-pong
L1.bias ──CopyL12BT──▶ BIAS (iter0+iter1=0)┘  ② 首片子循环发出
                                         │            │
L0A × L0B ─Mmad(+bias 首轮)─▶ L0C[l0cBufId] ┤  L0C ping-pong (l0cDB)
                                         │            │
(最后一次 mmad) ─CopyL0C2GM─▶ GM ────────┘ fixpipe 自动量化
```

三级缓冲对应的同步事件（参考代码已就位，改 stage 数时需要同步重排）：


| 级别      | Buffer 数            | 事件类型         | 切换变量                            |
| ------- | ------------------- | ------------ | ------------------------------- |
| L1      | `L1_BUFFER_NUM = 2` | `MTE1↔MTE2`  | `abL1LoopCnt_ & L1_BUFFER_MASK` |
| L0A/L0B | 2（隐式 ping-pong）     | `M↔MTE1`     | `l0PingPong_ & 0x1`             |
| L0C     | `l0cDB ∈ {1, 2}`    | fixpipe 内部串行 | `l0cPingPong_ & 1`              |


要点说明：

- **Bias 搬运已融入流水线**：bias GM→L1 跟随首轮 BL1（iter0==0）、bias L1→BIAS 跟随首轮 BL0（iter0==0 && iter1==0），不再使用独立前置 `PipeBarrier` 阶段。详见 [`matmul_basic.md`](matmul_basic.md) §2.2。
- **mmad 的 unitFlag 必须与 L0C ping-pong 模式配套**：
  - `l0cDB == 1`：mmad/fixpipe `unitFlag` 在 K 最末一拍置 `FINAL_ACCUMULATION`，其它置 `NON_FINAL_ACCUMULATION`，硬件自动负责 M→FIX 串行。
  - `l0cDB == 2`：mmad/fixpipe `unitFlag = 0`，调用方显式 `M_FIX/FIX_M` 三段握手（构造 `SetFlag<FIX_M>(0/1)`、`operator()` 起头 `WaitFlag<FIX_M>(half)`、mmad 后 `SetFlag<M_FIX>+WaitFlag<M_FIX>`、fixpipe 后 `SetFlag<FIX_M>(half)`、析构 `WaitFlag<FIX_M>(0/1)`）。
  - **两套机制不能混用**：开 ping-pong 但仍用 `FINAL_ACCUMULATION` → 隐式 fixpipe 完成事件与显式握手冲突 → 多核同步死锁 → `aclrtSynchronizeStream` 永不返回。诊断形态见 §8.5。
- **mmadCmatrixInitVal**：仅在 K 循环首迭代为 `true`，后续累加必须为 `false`，否则会清掉 L0C 重新累加。
- **L1 半区布局**：上下两半，每半放 `[A|B]` 一组，2 组构成 ping-pong（具体 offset 见 `matmul_block_mmad.h::Init`）。扩到 4 stage 见 [`matmul_basic.md`](matmul_basic.md) §2.4。
- **L0C 半区偏移单位是字节**：`MakeMemPtr<Location::L0C, T>(offset)` 吃字节偏移，`HALF_L0C_SIZE = L0C_SIZE / DOUBLE_BUFFER_COUNT`，**不能再除 sizeof(L0CType)**——fp32 时会让两半区物理重叠，相邻 tile 互相覆写（特征：单 tile PASS、多 tile 大面积 mismatch）。同 §2 BLOCK_CUBE_L0C 的字节单位陷阱。

## 5. LayoutA / LayoutB 运行时选择

A/B 两侧的 layout 必须是**编译期模板参数**（`CopyL12L0A` / `CopyL12L0B` 在 `NZLayoutPtn` / `ZNLayoutPtn` 之间静态分派），但 host 侧通常按 `transA/transB` 动态切换。套路：**launcher 按组合实例化 kernel 模板**。

本工程**直接传 tensor_api 的 layout pattern** 作为模板参数（不再经过 `RowMajor`/`ColumnMajor` 中间层）：


| Pattern                       | 含义                          | host 落盘形状                     |
| ----------------------------- | --------------------------- | ----------------------------- |
| `AscendC::Te::NDExtLayoutPtn` | 行主序（ND）                     | A: (M, K)；B: (K, N)；C: (M, N) |
| `AscendC::Te::DNExtLayoutPtn` | 列主序（DN，等价于 ND 上的 transpose） | A: (K, M)；B: (N, K)           |


`matmul_kernel.h` 直接把 LayoutA/LayoutB 当作 pattern 包进 `FrameLayoutFormat`，无需 conditional_t 映射：

```cpp
using MakeLayoutA = AscendC::Te::FrameLayoutFormat<LayoutA>;
using MakeLayoutB = AscendC::Te::FrameLayoutFormat<LayoutB>;
```

`TagToTrans<Pattern>`（`common/kernel_utils/layout_utils.h`）派生 `transA / transB`：

```cpp
template <> struct TagToTrans<AscendC::Te::NDExtLayoutPtn> { static constexpr bool value = false; };
template <> struct TagToTrans<AscendC::Te::DNExtLayoutPtn> { static constexpr bool value = true;  };
```

本模板 `matmul_custom.cpp` 默认锁死 `transA=false`（`layoutA = NDExtLayoutPtn`），仅按 `transB` 实例化两份 kernel。打开 transA 需 3 步：

1. **kernel 签名加 LayoutA 模板参数**：`template <class LayoutA, class LayoutB> __global__ ...`
2. **launcher 内删 transA throw、改 4 路 dispatch**（`matmul_custom.cpp` 中 [MODIFY C1] 标记处）：`(transA, transB) ∈ {(F,F)→ND/ND, (F,T)→ND/DN, (T,F)→DN/ND, (T,T)→DN/DN}`
3. **gen_data.py / verify_result.py** 同步处理 transA 的 host 落盘方向（A 按 (K, M) 而不是 (M, K)）

> **常见错误（克隆模板改新算子时）**：把 launcher 里 `layoutA` 硬编码成 `NDExtLayoutPtn`，但 `transA=true` 又没改对应的 layout 选择。这种模板编译时不会报错，但跑出来 ≈100% mismatch（K 维和 M 维错位）。开 transA 时务必让 `layoutA` 与 `transA` 标志同步切换。

> **L1 layout 必须与 transA/transB 同步**：`BlockMmad` 里的 `MakeLayoutAL1` / `MakeLayoutBL1` 决定 GM→L1 搬运时 L1 上的存储格式：
>
> - `transA=false` (A 行主序 ND) → AL1 = NZ；`transA=true` (A 列主序 DN) → AL1 = ZN
> - `transB=false` (B 行主序 ND) → BL1 = NZ；`transB=true` (B 列主序 DN) → BL1 = ZN
>
> 必须用 `AscendC::Std::conditional_t<transA, ZN..., NZ...>` / `conditional_t<transB, ZN..., NZ...>` 二选一；不能硬编码。

### 5.4 B 矩阵 NZ 输入变体（高级用法）

适用：B 已离线重排为 NZ 分形格式（如 fp8 量化场景跳过 GM→L1 ND→NZ 随路转换，节省 MTE2 带宽）。本变体仅适用 `transB=true` + 32/16 对齐的 shape，是默认 ND/DN 路径的补充而非替代。

**触发的两个隐性阻塞（实战必修）**：

1. **`TagToTrans<NZLayoutPtn>` 必须显式特化**。`common/kernel_utils/layout_utils.h` 的 primary template 是 `static_assert(always_false_v<T>, ...)`，未特化新 LayoutB pattern 会在 `matmul_block_mmad.h:75` 直接编译失败：

   ```cpp
   // common/kernel_utils/layout_utils.h
   template <>
   struct TagToTrans<AscendC::Te::NZLayoutPtn> {
       static constexpr bool value = true;   // 与 DN 一致（N-外，K-内）
   };
   ```

   取 `value = true` 的理由：① NZ 标准排布 N-外 K-内，与 DN 物理排布同向；② `BlockScheduler` 的 `TransB_` 仅用于类型实例化区分，不进入 serpentine 切分算法；③ L1→L0B 路由 `(noTrans=0, isB8B4Type=1) → TRANS_B8B4` 派发自洽。

2. **`baseN` 必须 32 对齐（不止 16）**。fp8 NZ fractal 块宽 = C0 = 32；现有 tiling 引擎只按 `BASIC_BLOCK_SIZE_16=16` 对齐 baseN，N=48/80/112 等 shape 下会让 NZ buffer 实际占用 > `bL1OneBuffer_ = baseN * kL1 * sizeof(BType)`，撞坏 L1 ping-pong。双层保险：

   - Host 端 `assert(N % 32 == 0 && K % 16 == 0)`，违反立即 throw（防御性，最容易写）
   - Tiling 引擎新增 `BASIC_BLOCK_SIZE_32 = 32` 常量，在 b_layout=nz 路径下用它对齐 baseN（防御 tiling 内 `CalcBasicBlock / HandleLargeSingleSide` 子路径重算 baseN 的情况）

   两层并存的必要性：仅 host 断言不够——tiling 的子路径可能在断言之后再次重算 baseN，不强制 32-对齐就会回退到 16。

**Kernel 端模板分支**：

```cpp
// include/kernel/matmul_kernel.h：MakeLayoutB 编译期分支
using MakeLayoutB = AscendC::Std::conditional_t<
    AscendC::Std::is_same_v<LayoutB, AscendC::Te::NZLayoutPtn>,
    AscendC::Te::FrameLayoutFormat<AscendC::Te::NZLayoutPtn, AscendC::Std::Int<32>>,
    AscendC::Te::FrameLayoutFormat<LayoutB>>;

// include/block/matmul_block_mmad.h：MakeLayoutBL1 编译期分支
using MakeLayoutBL1 = AscendC::Std::conditional_t<
    AscendC::Std::is_same_v<LayoutB, AscendC::Te::NZLayoutPtn>,
    AscendC::Te::FrameLayoutFormat<AscendC::Te::NZLayoutPtn, AscendC::Std::Int<32>>,
    /* 默认 ND/DN */ ...>;
```

L0B 始终是 ZN（硬件 MMAD 固定要求）。GM-NZ → L1-NZ 走 `CopyGmToCbufAlignV2NZ`，L1-NZ → L0B-ZN 走 `LoadDataL12L0BNZ2ZNB8B43510`（fp8 fractal TRANS_B8B4），均由 routing 表自动派发，调用方代码无需改。

**gen_data 端 NZ 重排公式**：

```python
# B 原始 (K, N) → NZ 分形 (N_blocks, K_blocks, K0=16, N0=32)
K0, N0 = 16, 32
K_blocks, N_blocks = K // K0, N // N0
b_4d = b.reshape(K_blocks, K0, N_blocks, N0)
b_nz = b_4d.transpose(2, 0, 1, 3).copy()   # 关键：transpose 后必须 .copy() 保证物理连续
```

**(b_layout, transB) 4 行组合表**（解耦两层语义，禁止把 transB 同时当 layout 选择器）：

| b_layout | transB | 实例化 LayoutB | 备注 |
|---|---|---|---|
| `nd` | true | `DNExtLayoutPtn` | ND 基线，B 文件存 (N, K) |
| `nd` | false | `NDExtLayoutPtn` | ND 基线，B 文件存 (K, N) |
| `nz` | true | `NZLayoutPtn` | B-NZ 路径，B 文件已 NZ 重排 |
| `nz` | false | — | host 端 throw（NZ 不支持 K-外） |

Launcher 推荐新增独立的第 7 个 argv `b_layout`，缺省 `nd` 保持向后兼容。

**字节级 PoC 建议（首次实现必做）**：`asc-devkit/examples/` 没有 GM-NZ 张量做 K-tile slicing 的现成案例。`gmB.Slice(MakeCoord(kL1Offset, 0), MakeShape(curKL1, curN))` 在 NZ 下走 `MakeSliceLayout` 的「2-tuple SliceShape + 4-tuple OriginShape」分支，数学上 work（`local_tensor_impl.h:130` + `layout_impl.h:81-94`），但若 stride 计算意外不符合预期，错误特征是**精度全错而不报任何错**。建议先用 M=16, K=16, N=32 构造最小张量 dump 字节验证偏移正确后再扩到默认 shape。

**Trait 类型隐患说明**：`MakeFrameLayout<NZLayoutPtn, Std::Int<32>>` 解为 `LayoutTraitDefault<uint16_t, 32>`，`TraitType::type` 是 `uint16_t` 而不是 fp8。Layout 仅消费 `C0_ELEMENT=32` 计算 stride，下游 routing（如 `nz2nz.h`）从 `tensor::elementType` 取数据类型，当前路径**无功能影响**，但未来扩展 trait（如量化 scale）需注意。


## 6. Launcher 的 `<<<>>>` 启动要点

```cpp
matmul_custom<LayoutB><<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, tilingData);
```

- **第一参数**：`usedCoreNum`（混合核工程通常再乘以 `GetTaskRation()`，纯 Cube 场景直接用）。
- **第二参数**：`nullptr`（tpipe，Matmul 直调不需要）。
- **第三参数**：`stream`（ACL stream）。
- **tilingData** 按值传递（POD，`#pragma pack(8)`）。kernel 内拆成 5 个聚合结构体。

`MatmulKernel::Params` 是聚合初始化，**字段顺序、个数必须与 `matmul_kernel.h:102-108` 中的声明完全一致**，否则触发 `excess elements in scalar initializer`：

```cpp
struct Params {
    ProblemShape         problemShape;  // {m, n, k, b=1}
    BlockMmadParams      mmadParams;    // {aGmAddr, bGmAddr, cGmAddr}
    L1Params             l1Params;      // {kL1}
    BlockSchedulerParams schParams;     // 见下，8 个字段全列
    MatmulTiling         qbmmParams;    // {baseM, baseN, baseK, dbL0C}
};
```

`BlockSchedulerParams`（`matmul_block_scheduler.h:74-83`）共 8 个字段，缺一不可：

```cpp
struct Params {
    int64_t baseM;
    int64_t baseN;
    int64_t mTailTile;          // <- tilingData.mTailCnt
    int64_t nTailTile;          // <- tilingData.nTailCnt
    int64_t mBaseTailSplitCnt;
    int64_t nBaseTailSplitCnt;
    int64_t mTailMain;
    int64_t nTailMain;
};
```

新增 tiling 字段（如 bias / scale 地址）时，记得**同时**在：① `matmul_tiling_data.h` 加 POD 字段；② `matmul_tiling.h::BuildTilingData` 写入；③ launcher 取出来填进对应聚合结构体。三处不一致会直接打到 `static_assert` 或 silent 错位。

## 7. 尺寸 / 对齐约束速查


| 维度         | 约束                                                  |
| ---------- | --------------------------------------------------- |
| M / N      | baseM / baseN 通常是 16 的倍数（BLOCK_CUBE=16）；tiling 自动兜底 |
| K          | `kL1` 是 `baseK` 的整数倍；`baseK` ≤ 256（dav-3510 L0A 限制） |
| fp8 BLOCK_CUBE | C0 = **32**（fp8 fractal 宽度），与 bf16/fp16=16 不同；切 fp8 时 `BLOCK_CUBE` 必须改 32 |
| B-NZ 输入路径 | baseN 必须 **32 对齐**（C0=32），双层保险（host 断言 + tiling `BASIC_BLOCK_SIZE_32`）；详见 §5.4 |
| NZ fractal | 块尺寸 (K0=16, N0=32) for fp8；K%16==0 && N%32==0 是 B-NZ 路径的入参硬约束 |
| A 地址       | GM 地址 1B 对齐即可                                       |
| B 地址       | 同上                                                  |
| C 地址       | GM 地址 1B 对齐即可                                       |
| Mmad m/k/n | 非 mx 场景直接传实际值，无需 16 对齐（mx 场景另有 BLOCK_CUBE 颗粒度要求）    |


## 8. 编译期 / 运行期排障

按错误来源分组（编译期模板错误 → 运行期 static_assert → 数值精度问题）。

### 8.1 编译期模板报错


| 报错                                                         | 原因                                                                                                                                     |
| ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `excess elements in scalar initializer`                    | `Params` 聚合初始化字段顺序/个数与 Kernel 声明不一致。对照 §6 表格逐项核对。                                                                                      |
| `a type specifier is required for all declarations`（构造函数处） | BlockScheduler 构造函数名没和类名一致，或 clone 模板后忘记改名。                                                                                            |
| `no matching function for call to MatmulKernelImpl`        | 上面两项失败后 `Params` 被推断成 `int`，引发连锁错误；先修字段顺序与构造函数名。                                                                                       |
| `cannot bind non-const lvalue reference to ... rvalue`     | `MakeMemPtr<Location::L1, T>(offset)` 的 `offset` 应是 **byte 字节偏移**，不是元素偏移；漏乘 `sizeof(T)` 时容易触发各种模板推断错误。见 `matmul_block_mmad.h:152-153`。 |


### 8.2 硬件 static_assert（数据类型相关）

L0C dtype 必须与 A/B 输入派生关系一致，模板内通过 `L0CType = conditional_t<is_same_v<AType, int8_t>, int32_t, float>` 在编译期固定：

| AType / BType | L0CType（强制） | CType（写回）可选 |
|---|---|---|
| bf16 / fp16 / fp8_e4m3fn / fp32 | **float** | bf16 / fp16 / fp32 |
| int8 | **int32** | int32（int8 写回需额外量化 trait） |

其它 routing 表细节（含 mx / quant 路径的合法组合）→ 详见 `/ascendc-api-best-practices §dtype 组合约束`。


### 8.3 运行期数值问题（matmul 专属症状）

> 通用精度调试方法论（ULP/MARE、rtol/atol 选取、cast 路径分析、跨调用累积误差）→ 详见 `/ascendc-precision-debug`。本节只列 matmul 模板独有的特征性 mismatch。

| 现象                                     | 原因                                                                                                                                          |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| fixpipe 写回全 0                          | `CType` 设成 `float` 但 L0C 路径仍按 bf16；或 `FixpipeParams` 未设 `FINAL_ACCUMULATION`；或 `mmadCmatrixInitVal` 在第二次 K 迭代仍为 `true`，覆盖了上轮累加。             |
| 精度大面积 mismatch（≈100%）且仅 transA=true 触发 | launcher 模板参数没把 LayoutA 暴露出来，或 layoutA 硬编码成 `NDExtLayoutPtn` 没跟 `transA` 标志同步切换；见 §5。                                                       |
| 精度偏大（rtol/atol 略超 1e-3）                | `kL1` 不是 `baseK` 整数倍，K 子循环最后一片错位；或 Mmad 首次累加 `mmadCmatrixInitVal=false`（应为 `true`）。                                                         |
| 精度仅在大 K（>2K）时退化                        | Tiling 选了过小的 `baseK`，导致 K 方向迭代次数过多，bf16 累加误差累积。可让 `dbL0c=2` 同时跑两片 L0C 以避免重复 cast 回写。                                                        |
| 多核间结果不一致                               | `BlockScheduler` 的 `blockIdx_ = GetBlockIdx() / GetTaskRation()` 在混合核上 AIV 也会进；记得 `if ASCEND_IS_AIV { return; }` 守卫（`matmul_kernel.h:132`）。 |


### 8.4 跑通后的快速自检清单

代码改完编译过了之后，建议跑这套：

1. `bash run.sh 256 256 256`：默认形状，能 pass 说明流水跑通。
2. `bash run.sh 1024 1024 1024`：开大 K，验证 `kL1Iter > 1` 时累加正确。
3. `bash run.sh 100 100 100 false false`：故意非对齐 + 切 transB，验证尾块与 LayoutB 切换。
4. **多 tile 精度切片**：256×256×256 这类跨 tile 形状如果 corner 4×4 全对，**别立刻判定 PASS**——还要看 `count(|abs_err| > tol)` 占比 + per-tile 切片，参考 §8.6。
5. 检查 `output/output.bin` 文件大小与 `m * n * sizeof(CType)` 一致，避免改 dtype 后只改 launcher 没改 verify。


### 8.5 多 tile 精度问题：误差网格切片诊断


完整切片诊断流程（按 baseM×baseN tile 切、按 trans 方向反查 layout、随机种子复现）→ 详见 `/ascendc-precision-debug §错误网格切片`。

**matmul 模板的错误特征对照表**（本模板已知 bug 历史）：

| 错误模式                                                 | 大概率根因                                                                                      | 相关章节          |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------ | ------------- |
| 每个 tile 内 N 方向「前 16 列对，后 (baseN-16) 列错」              | `BLOCK_CUBE_L0C` 错写成 `32/sizeof(L0CType)`（fp32 时 = 8），fixpipe 沿 N 用 8 当 cube 边长，stride 减半  | §2            |
| 多 tile 分布看似随机的大面积错误，**单 tile shape 反而能过**            | L0C ping-pong 半区物理上重叠（`HALF_L0C_SIZE` 错除了 `sizeof(L0CType)`，fp32 偏移仅 1/4），相邻 tile 互相覆写 L0C | §4            |
| 仅 transA 或 transB 某个方向触发 ≈100% mismatch（编译过、不 hang）  | launcher 模板参数把 LayoutA/LayoutB 硬编码、未跟 trans 标志同步切换                                         | §5 主体         |
| 某方向 trans 触发 hang（不到精度比对就死）                          | `MakeLayoutAL1` / `MakeLayoutBL1` 硬编码 NZ/ZN，未按 transA/transB 条件分派                          | §5 末尾 + §8.5  |
| B-NZ 路径全错（无 hang、编译过）                                | gen_data NZ 重排公式 transpose 维度错位；或 baseN 未 32-对齐（fp8 fractal C0=32）；或 `TagToTrans<NZLayoutPtn>` 漏特化 | §5.4 |
| 仅大 K（K > 2K）退化                                       | tiling 选了过小 `baseK`，bf16 累加误差累积                                                            | `matmul_basic.md` §1 |
| 单核 tile（M ≤ baseM, N ≤ baseN）PASS、多核 multi-tile FAIL | 大概率是**跨 tile 的 ping-pong 同步 / L0C 半区重叠**，而不是单 tile 计算逻辑错                                   | §4 + §8.5 ②   |


定位流程：先用单 tile shape（如 32×32×32）确认计算逻辑本身正确，再开 multi-tile（256×256×256）暴露同步 / 半区 / fixpipe stride 类问题。


## 9. 编译运行

`run.sh` 一键串起「编译 → 生成数据 → 上板 → 精度校验」，常用命令：

```bash
bash run.sh                              # 默认 M=K=N=256, transA=false, transB=true
bash run.sh 1024 1024 1024               # 指定 M K N
bash run.sh 256 256 256 false false      # 指定 M K N transA transB
bash run.sh --skip-build 256 256 256     # 跳过编译，复用 build/ 产物（代码审查阶段用）
```

脚本流程（见 `run.sh`）：


| 阶段         | 动作                                                                                        |
| ---------- | ----------------------------------------------------------------------------------------- |
| [1/4] 环境   | 校验并 source `${ASCEND_HOME_PATH}/set_env.sh`                                               |
| [2/4] 编译   | `cmake -S . -B build && cmake --build build`（`--skip-build` 跳过）                           |
| [3/4] 生成数据 | `python3 scripts/gen_data.py M K N transA transB`，把 A/B/golden 写到 `build/{input,output}/` |
| [4/4] 运行   | 先 `rm -f output/output.bin`，再 `./build/${OP_NAME} M K N transA transB`                    |
| 校验         | `python3 scripts/verify_result.py M N` 与 cpu golden 对比（rtol=atol=1e-3）                    |


要点：

- `--skip-build` 复用产物时会先检查 `build/${OP_NAME}` 存在，缺失会直接报错。
- kernel 运行前 `output/output.bin` 会被强制删除，避免精度验证读到上一次的旧产物。
- 改算子名时，`**run.sh::OP_NAME` 必须与 launcher kernel 函数名、`CMakeLists.txt::project()/add_executable()` 三处同步**（即 [MODIFY N1]）。

## 参考

- 通用模板专属内容（SWAT Tiling + 常见改造）：[`matmul_basic.md`](matmul_basic.md)
- A 全载模板专属内容：[`matmul_a_full_load.md`](matmul_a_full_load.md)
- tensor_api 用法手册：`references/tensor_api_user_guide.md`
- tensor_api 硬件封装：`matmul_custom/third_party/tensor_api/impl/tensor_api/arch/npu_arch_3510/`
- 一般通用优化（Double Buffer / PipeBarrier / TILE_LENGTH）见同目录 `kernel_launch_details.md`

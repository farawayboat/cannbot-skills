# Matmul NO_FULL_LOAD_MODE 深度（基于统一模板 `matmul_custom/`）

> **前置阅读**：[`matmul_pattern.md`](matmul_pattern.md)（特别是 §0.5 模板复制与改造，含 §0.5.0 **首次需先拉取 `tensor_api`** 外部依赖：`https://gitcode.com/cann/ops-tensor.git` 的 `include/tensor_api/` 拷至 `matmul_custom/third_party/`）。本文聚焦 NO_FULL_LOAD_MODE 专属内容（SWAT Tiling 算法 + 常见改造），与 pattern 选择、四层抽象、Cube 内存层次、ping-pong 流水、layout、launcher、对齐、排错、编译运行等共享章节互为补充。
>
> 切换到 A_FULL_LOAD_MODE 请改读 [`matmul_a_full_load.md`](matmul_a_full_load.md)（同一份模板，3 行 diff 切换 mode，详见 `matmul_pattern.md` §0.5.3）。

## 1. Tiling 策略：SWAT

> A 全载模板的 tiling 算法不同，请直接看 [`matmul_a_full_load.md`](matmul_a_full_load.md) §1.3「MatmulTilingAFullLoad 算法」。本节只描述通用模板的 SWAT。

`MatmulTilingSwat`（Streaming With A/B Tile，non-full-load）是 bf16/fp16 matmul 的默认 tiling 引擎。`DoOpTiling` 主流程（`include/tiling/matmul_tiling.h:51-72`）：


| 步骤                          | 作用                                                                                             |
| --------------------------- | ---------------------------------------------------------------------------------------------- |
| `FormulateBasicBlock`       | 以 256×256 基块起步，按 `mCore*nCore ≥ aicNum` 做 N/M 轴分裂，得到初版 `baseM / baseN`                         |
| `OptimizeEdgeBasicBlock`    | 合并尾块，消除最后一行/列负载不均（`mBaseTailSplitCnt`/`nBaseTailSplitCnt`/`mTailMain`/`nTailMain`）             |
| `CalcTailBasicBlock`        | 剩余块数 < AIC 数时把尾块 `mTailTile / nTailTile` 切分，提高占核率                                              |
| `CalL1Tiling`               | 按 L1 容量反推 `stepKa/stepKb / depthA1/depthB1`，确保 `(baseM+baseN)*stepK*sizeof(dtype) ≤ L1_SIZE/2` |
| `FormulateLoadBalanceBlock` | 256×256 不能填满核时，参考内置 `BLOCK_TABLE` 重选更均衡的 (baseM, baseN, baseK)                                 |


输出落入 `MatmulTilingData`（见 `include/tiling/matmul_tiling_data.h`），字段一览：


| 字段                                                              | 含义                            | kernel 端使用情况                                                           |
| --------------------------------------------------------------- | ----------------------------- | ---------------------------------------------------------------------- |
| `m / n / k`                                                     | 问题规模                          | 构造 `ProblemShape`                                                      |
| `baseM / baseN / baseK`                                         | L0 切分颗粒度                      | 构造 `MatmulTiling` qbmmParams                                           |
| `kL1`                                                           | L1 上 K 方向窗口 = `baseK * stepK` | `L1Params{kL1}`，控制 GM→L1 切分                                            |
| `mTailCnt / nTailCnt`                                           | 尾块 split 次数                   | 进 `BlockSchedulerParams` 当 `mTailTile/nTailTile`                       |
| `mBaseTailSplitCnt / nBaseTailSplitCnt / mTailMain / nTailMain` | 尾块合并均衡参数                      | 进 `BlockSchedulerParams`                                               |
| `usedCoreNum`                                                   | 启动核数                          | `<<<usedCoreNum, nullptr, stream>>>`                                   |
| `l0cDB`                                                         | L0C ping-pong 级数（1 或 2）       | `enableL0cPingPong = (l0cDB > 1)`                                      |
| `mL1 / nL1`、`l1BufferNum`                                       | 预留字段                          | **当前 BlockMmad 用 constexpr `L1_BUFFER_NUM = 2`，未读取这两项**；扩展 stage 数时再启用 |


> [MODIFY] 切换数据类型：`matmul_tiling.h` 内按 `DATA_SIZE_FP16 = 2` 做 L1 预算（`matmul_tiling_constant.h`）。切 fp8 (=1)、fp32 (=4)、fp4×2 (=0.5) 时需新增分支或调整 byte 常量；同步检查 `BASIC_BLOCK_SIZE_128 / DATA_SIZE_FP16` 等推算 `baseK` 的分母。

## 2. 常见改造

### 2.1 切换 dtype（bf16 → fp16 / fp32 / fp8 / int8 / fp4）


| 位置               | 改动                                                                                      |
| ---------------- | --------------------------------------------------------------------------------------- |
| Launcher         | `AType/BType/CType`、`sizeA/B/C` 字节数                                                     |
| gen_data.py      | 输入 dtype；golden 在高精度上算后 cast                                                            |
| verify_result.py | 读取 dtype 与 `ERROR_TOL` 容差（int8→int32 应 bit-exact 比对）                                    |
| BlockMmad        | `BLOCK_CUBE`（bf16/fp16=16, int8/fp8=**32**, fp4=64）；`L0CType` 选择（int8 in→int32 acc，否则 fp32） |
| tiling           | `DATA_SIZE_FP16` 分支或新增常量（按"输入字节数"语义）；fp8 时设 1，与 sizeof(AType) 同                                                    |

**dtype 速查表**：

| dtype | C++ 类型 | sizeof | BLOCK_CUBE | L0CType | gen_data 落盘 |
|---|---|---|---|---|---|
| bf16 | `bfloat16_t` | 2 | 16 | float | `.numpy().tofile()` |
| fp16 | `half` | 2 | 16 | float | `.numpy().tofile()` |
| fp32 | `float` | 4 | 16 | float | `.numpy().tofile()` |
| fp8_e4m3 | `fp8_e4m3fn_t` | 1 | **32** | float | `.to(torch.float8_e4m3fn).view(torch.uint8).numpy().tofile()` |
| fp8_e8m0 | `fp8_e8m0_t` | 1 | 32 | float | scale 专用，见 mx 路径 |
| int8 | `int8_t` | 1 | 32 | **int32** | `.astype(np.int8).tofile()` |
| fp4 | `fp4x2_e2m1_t` | 0.5 | 64 | float | 2 元素打包，stride 减半 |


> **fp8 落盘的特殊性**：fp8 没有 numpy native dtype，必须先 `torch.tensor(...).to(torch.float8_e4m3fn)` 再走 `.view(torch.uint8).numpy()` 取原始 1B/elem 字节流；host 端 `aclrtMemcpy` 时 `sizeA = M * K * 1`。golden 计算建议用 `A_fp8.float() @ B_fp8.float()`（先 cast 回 fp32 再 matmul，匹配硬件 L0C fp32 累加精度），避免 fp64 golden 与 fp32 累加的 ULP 偏差被 verify 误判。完整示例见 `operators/matmul_fp8_bias/scripts/gen_data.py::float32_to_fp8_e4m3fn`。

> **L0C 累加 dtype**：硬件静态检查（`check_data_type_3510.h`）拒绝 `int8 → fp32 L0C` 与 `fp16 → int32 L0C` 等错误组合。bf16/fp16/fp8 使用 fp32 L0C；**int8 必须使用 int32 L0C**。模板中 `BlockMmad::L0CType = conditional_t<is_same_v<AType, int8_t>, int32_t, float>`。同时 `MakeMemPtr<Location::L0C, L0CType>` 与 `HALF_L0C_SIZE` 的字节单位需保持一致；`BLOCK_CUBE_L0C` 在 dav-3510 上**恒为 16**，**不要**用 `32 / sizeof(L0CType)` 自动推导（详见 `matmul_pattern.md` §2）。

> A 全载下 dtype 切换还要重算 `baseK = L0A_SIZE/2/sizeof(A)/baseM`（baseM 锁为 `Align(m,16)`），细节见 [`matmul_a_full_load.md`](matmul_a_full_load.md) §1.6 P1。

### 2.2 增加 Bias / Scale 输入

1. `MatmulTilingData` 里加 `biasAddr / scaleAddr`（或直接在 kernel 签名加 `GM_ADDR`）。
2. `BlockMmad::Params` 追加字段；`MatmulKernel::ResetGmAddr` 里映射。
3. `CopyL0C2GM` 的 `FixpipeParams` 打开 `biasFlag` 或 `quantPreScaleFlag`。
4. L1 预留 `BIAS_TABLE_NUM` 空间（默认 0，见 `matmul_constant.h`）。

#### 2.2.1 Bias 搬运流水线优化：跟随 BL1/BL0 而非独立预加载

**核心原则**：bias 数据移动（GM→L1→BIAS）不应该做独立前置阶段（产生 `PipeBarrier<PIPE_ALL>()` 停顿），而应**合并到已有的 A/B 双缓冲流水线中**——L1 搬运跟随 B 的 BL1（GM→L1），L0 搬运跟随 B 的 BL0（L1→L0B）。

**问题（独立预加载的反模式）**：

```
[Bias]   GM→L1 → PipeBarrier ALL → L1→BIAS → PipeBarrier ALL
[K-loop] WaitFlag → A GM→L1, B GM→L1 → SetFlag/Wait → [L0 loop] ...
```

两个 `PipeBarrier<PIPE_ALL>()` 把 bias 搬运暴露在关键路径上，MTE2 与 BIAS-load 管道时间被完全串行化。

**解决方案（流水线合并）**：

```
[K-loop iter0]  WaitFlag → A GM→L1, B GM→L1, Bias GM→L1    ← L1 bias 跟随 BL1
                SetFlag/WaitFlag                                MTE2 管道同拍发出
[L0-loop iter0] WaitFlag → A L1→L0A, B L1→L0B, Bias L1→BIAS  ← L0 bias 跟随 BL0
                SetFlag/WaitFlag → MMAD(with bias)
[K-loop iter1+] WaitFlag → A GM→L1, B GM→L1  (bias 已在 BIAS buffer 中)
```

**实施步骤**：


| 步骤                  | 位置                                                               | 操作                                                                                              |
| ------------------- | ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| ① 声明 staging buffer | `operator()` 内、K-loop **之前**                                     | 构造 `gmBias`/`gmBiasBlock`/`tensorBiasL1`/`copyL12BT`/`tensorBiasBT`，**不做任何 Copy 和 PipeBarrier** |
| ② L1 bias 插入 BL1    | K-loop 内、B 的 `Copy(copyGM2L1AB, tensorBL1, gmBlockB)` **之后**     | `if (iter0 == 0) { Copy(copyGM2L1AB, tensorBiasL1, gmBiasBlock); }`                             |
| ③ L0 bias 插入 BL0    | L0 子循环内、B 的 `Copy(copyL12L0B, tensorBL0, tensorBlockBL1)` **之后** | `if (iter0 == 0 && iter1 == 0) { Copy(copyL12BT, tensorBiasBT, tensorBiasL1); }`                |
| ④ 删除 PipeBarrier    | 原 bias 独立预加载代码块                                                  | 整个删除，同步由已有的 `WaitFlag<MTE2_MTE1>` 和 `WaitFlag<MTE1_M>` 自然覆盖                                     |


**同步保证分析**：

- `WaitFlag<MTE2_MTE1>(l1BufId)` 等待 A/B/bias 三个 GM→L1 全部完成 → bias 在 L1 中就位
- `WaitFlag<MTE1_M>(l0BufId)` 等待 A L1→L0A / B L1→L0B / bias L1→BIAS 全部完成 → bias 在 BIAS buffer 中就位
- `mmadCmatrixInitVal == true` 仅在 `iter0==0 && iter1==0` 时为真 → MMAD 读 BIAS buffer 时数据已就位
- **无需额外 event slot**：复用已有的 double-buffer event pair

**约束与前提**：


| 条件                | 说明                                                                                               |
| ----------------- | ------------------------------------------------------------------------------------------------ |
| Bias dtype = fp32 | `using BiasType = float`，shape `(1, N)`，ND 行主序排列                                                 |
| BIAS buffer 容量    | dav-3510 BT = 4 KB；不开 L0C ping-pong 时可容 1024 fp32（单 baseN ≤ 1024）；开 ping-pong 后需切分双缓冲（见下） |
| L1 staging 区预留    | `biasL1Offset_ = TOTAL_L1_SIZE - Align(baseN * sizeof(BiasType) + 32, 32)`（**32B 安全 margin** 防止 LOAD2D off-by-one，见下） |
| MMAD 调用           | 带 bias 的 MMAD 仅首轮累加调用（`cmatrixInitVal=true`），后续累加调用无 bias 参数                                     |
| 管道适用性             | MTE2 同时承载 A/B/bias 的 GM→L1；L1→BIAS 独立于 L1→L0A/L0B，无资源冲突                                          |
| 反方向 transB        | 不影响此优化——bias 总是 `(1, N)` ND 布局，与 B 的 trans 无关                                                    |


#### 2.2.2 BT 双缓冲与 L0C ping-pong 协同

当 `l0cDB == 2`（开 L0C ping-pong）时，**BT 也必须切两半**：每个 L0C 半区在不同时刻持有不同 N-tile 的累加，对应的 bias BT 必须随 L0C ping-pong 交替。否则第二个 L0C 半区会读到第一个 tile 的 bias，跨 tile bias 错位（特征：单 tile PASS，多 tile 前 baseN 列错）。

```cpp
// dav-3510 BT=4KB ÷ 2 半 ÷ 8B(fp32 pair) = 256 元素/半
constexpr uint64_t BIAS_HALF_ELEMENTS = 256UL;
uint64_t biasBtOffset = (l0cPingPong_ & 1) * BIAS_HALF_ELEMENTS * sizeof(BiasType);
auto tensorBiasBT = AscendC::Te::MakeTensor(
    AscendC::Te::MakeMemPtr<AscendC::Te::Location::BIAS, BiasType>(biasBtOffset),
    layoutBiasBT);
```

不开 ping-pong（`l0cDB == 1`）时 `biasBtOffset = 0` 即可。

#### 2.2.3 L1 staging offset 的 32B 安全 margin

bias L1 staging 必须在 L1 末尾，**不能硬编码偏移**（例如 `524284 = 512*1024 - 4`）。`524284` 仅适用 baseN ≤ 252 个 fp32 元素（≤ 1008 字节，离 L1 末尾 4B），其它 baseN 时会与 A/B ping-pong 半区重叠 → 撞坏 L1 双缓冲，运行期 hang 或精度全错。正确写法：

```cpp
biasL1Offset_ = AscendC::TOTAL_L1_SIZE
              - AscendC::Te::Align(baseN_ * sizeof(BiasType) + 32UL, 32UL);
```

**32B safety margin** 的作用：tensor_api `LoadDataL12L0B` 在 fp8/fp16 路径下读 L1 的 stride 是 32B 颗粒，靠近 L1 末尾时可能预取超出 baseN 实际占用 16B–28B，安全 margin 防止越界写。这条规则与 ND/B-NZ 两种 LayoutB 路径无关，所有 baseN 都成立。


**完整示例**（以 `matmul_block_mmad.h` 为参考）：

```cpp
// ① 在 operator() 中，K-loop 之前声明 bias staging（不做 Copy）
auto layoutBiasGM = AscendC::Te::MakeFrameLayout<AscendC::Te::NDExtLayoutPtn>(1, n_);
auto gmBias = AscendC::Te::MakeTensor(
    AscendC::Te::MakeMemPtr<AscendC::Te::Location::GM>(biasGmAddr_), layoutBiasGM);
auto gmBiasBlock = gmBias.Slice(
    AscendC::Te::MakeCoord(0, nGmOffset), AscendC::Te::MakeShape(1, curN));
auto layoutBiasL1 = AscendC::Te::MakeFrameLayout<AscendC::Te::NDExtLayoutPtn>(1, curN);
auto tensorBiasL1 = AscendC::Te::MakeTensor(
    AscendC::Te::MakeMemPtr<AscendC::Te::Location::L1, BiasType>(biasL1Offset_), layoutBiasL1);
auto copyL12BT = AscendC::Te::MakeCopy(AscendC::Te::CopyL12BT{});
auto layoutBiasBT = AscendC::Te::MakeFrameLayout<AscendC::Te::NDExtLayoutPtn>(1, curN);
// BT 双缓冲偏移：跟随 L0C ping-pong
constexpr uint64_t BIAS_HALF_ELEMENTS = 256UL;
uint64_t biasBtOffset = (l0cPingPong_ & 1) * BIAS_HALF_ELEMENTS * sizeof(BiasType);
auto tensorBiasBT = AscendC::Te::MakeTensor(
    AscendC::Te::MakeMemPtr<AscendC::Te::Location::BIAS, BiasType>(biasBtOffset), layoutBiasBT);

for (uint64_t iter0 = 0; iter0 < kL1Iter_; ++iter0) {
    // ... A/B GM→L1 ...
    AscendC::Te::Copy(copyGM2L1AB, tensorBL1, gmBlockB);
    // ② L1 bias 跟随 BL1：仅在首轮 K 迭代发出
    if (iter0 == 0) {
        AscendC::Te::Copy(copyGM2L1AB, tensorBiasL1, gmBiasBlock);
    }

    AscendC::SetFlag<AscendC::HardEvent::MTE2_MTE1>(l1BufId);
    AscendC::WaitFlag<AscendC::HardEvent::MTE2_MTE1>(l1BufId);

    for (uint16_t iter1 = 0; iter1 < kL0Iter; ++iter1) {
        // ... A/B L1→L0 ...
        AscendC::Te::Copy(copyL12L0B, tensorBL0, tensorBlockBL1);
        // ③ L0 bias 跟随 BL0：仅在首轮 K 迭代的首个 L0 切片发出
        if (iter0 == 0 && iter1 == 0) {
            AscendC::Te::Copy(copyL12BT, tensorBiasBT, tensorBiasL1);
        }

        AscendC::SetFlag<AscendC::HardEvent::MTE1_M>(l0BufId);
        AscendC::WaitFlag<AscendC::HardEvent::MTE1_M>(l0BufId);

        // ④ MMAD 首轮带 bias，后续不带
        bool mmadCmatrixInitVal = (iter0 == 0 && iter1 == 0);
        if (mmadCmatrixInitVal) {
            AscendC::Te::Mmad(..., tensorL0C, tensorAL0, tensorBL0, tensorBiasBT);
        } else {
            AscendC::Te::Mmad(..., tensorL0C, tensorAL0, tensorBL0);
        }
        // ...
    }
}
```

> A 全载模板的 Bias 接入逻辑相同（B 端流水未改），只在 BlockMmad 特化里跟原通用模板一样合并到 BL1/BL0 中即可。

> **实战验证**：fp8 + bias + L0C ping-pong + B-NZ 输入全路径已在 `operators/matmul_fp8_bias/include/block/matmul_block_mmad.h:198-297` 落地，多 shape 精度通过（atol/rtol=1e-3）。B-NZ 输入变体本身见 [`matmul_pattern.md`](matmul_pattern.md) §5.4。

### 2.3 新增 MX/量化 Trait

参考本工程 `matmul_custom/include/block/matmul_block_mmad.h` 中的 SFINAE 头（fusion 变种参考 `references/matmul_fusion_kernel/`）：

```cpp
template <...>
class BlockMmad<
    ..., AscendC::Std::enable_if_t<AscendC::Std::is_base_of_v<
        MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>, DispatchPolicy_>>>
{ ... };
```

三步并存多条计算路径：

1. 在 `policy/dispatch_policy.h` 加新 dispatch tag（如 `QuantMatmulMxPolicy<...>`）。
2. 在 `matmul_block_mmad.h` 复制一份 SFINAE 特化，把 `enable_if_t` 的 base 类换成新 tag。
3. 在 launcher 切换 `using DispatchPolicy = ...` 即可。模板层自动分派；不影响其它路径。

> A 全载下的量化变种参考 cann-samples `matmul_recipes/include/block/quant_matmul_mx_block_mmad_a_full_load.h`，见 [`matmul_a_full_load.md`](matmul_a_full_load.md) §1.1 末尾。

### 2.4 调大 L1 stage 数（2 → 4）

> 本节通用模板专用。A 全载模板 A 端是单缓冲驻留、B 端默认双缓冲，无 L1 stage 数概念。

1. `policy/dispatch_policy.h` 加 `STAGES_` 模板参数：`MatmulMultiBlockPolicy<FULL_LOAD, STAGES>`。
2. BlockMmad 把 `L1_BUFFER_NUM` 改为 `DispatchPolicy::stages`。
3. 重算 `l1BufferAOffset_/l1BufferBOffset_`（4 个半区 interleave，而不是 2 组）。
4. Tiling 需要缩小 `kL1`（半区容量减半）。

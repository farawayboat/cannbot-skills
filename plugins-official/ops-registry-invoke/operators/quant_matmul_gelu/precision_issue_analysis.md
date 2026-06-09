# 问题分析：MIX 融合算子大 shape 精度错乱（CV 同步 WAR 竞争）

> 算子：`quant_matmul_gelu`（int8 量化 matmul + perchannel/pertoken 反量化 + bias + gelu 融合，MIX：AIC matmul + AIV epilogue）
> 平台：Ascend950 / DAV_3510，CANN 9.0.0
> 结论：**AIV 在通知 AIC「UB 已消费完」之前未排空 PIPE_V 读流水，导致 AIC 提前覆盖单缓冲 UB → WAR 竞争**。修复为在 AIV epilogue 的跨核 SetFlag 之前加 `PipeBarrier<PIPE_ALL>()`。

---

## 1. 现象

- **小 shape / 每核单 tile**：全部 PASS。
- **大 shape（输出 tile 数 ≫ AIC 核数 → 每核处理多个 tile，即“多轮”）**：精度错乱。
  - 例：`1536³`、`2048³`、`2048×256×2048` FAIL，`256³`~`1280³`、`2048×?×256`（N 小，tile 少）PASS。
- 错误特征：
  - 约 **40~50%** 元素错；同一 tile 内 sub0(上半)/sub1(下半) 都约 50% 错（不是单个 subblock）。
  - 错误值是**偏小/部分的 matmul 结果**（如 golden 69.5 → npu 26.75，golden 97.5 → npu −0.03），量级相近但数值错。
  - **非确定性**：相同输入两次运行结果不同（`1536³` 约 0.9% 元素在两次间翻转，`2048²` 约 33%）。
  - 个别 shape（`1792³`）直接 device 崩溃——**这是另一个独立问题**（见 §6）。

---

## 2. 定位过程（含走过的弯路，供参考方法论）

### 2.1 维度隔离 → 锁定触发条件
固定其它维、单独放大 M / N / K：

| 形状 | 输出 tiles | 结果 |
|---|---|---|
| 仅 M 大 / 仅 N 大 / 仅 K 大 | ≤8 | PASS |
| M 大+K 大 / N 大+K 大 | ≤8 | PASS |
| **M 大 且 N 大**（如 2048×2048×256） | 64 | **FAIL** |
| 1280³ (25 tiles) | 25 | PASS |
| 1536³ (36 tiles) | 36 | FAIL |

**结论**：触发条件是“输出 tile 总数 ≫ AIC 核数 → 每核多个 tile（多轮 `roundIdx≥1`）”，**与 K 无关**。
旁证：纯 cube 的 `matmul_bf16`（无 AIV epilogue、无 CV 同步）大 shape 正常 → 问题在 **AIC↔AIV 交互**。

### 2.2 确定性测试 → 锁定“竞争”
同输入跑两次比对：结果不一致（diff≠0）→ **race**，不是纯确定性的 addressing/tiling 错误。
（注：大部分元素是“稳定地错”，少部分在两次间翻转——典型的时序竞争：AIC 覆盖进度随时序小幅波动。）

### 2.3 错误值分析 → 锁定“UB 被提前覆盖”
dump NPU 输出做空间+数值分析：
- 行不发生错位（npu 第 r 行仍最匹配 golden 第 r 行）。
- 错误值是“偏小的 matmul 结果”——说明 AIV 读到的 int32 matmul 结果**被部分改写**，即 AIC 下一个 tile 的结果覆盖了一部分。

→ 假设：**单缓冲 UB 的 WAR 竞争**（AIC 写 vs AIV 读）。

### 2.4 关键代码确认
`op_kernel/arch35/include/block/matmul_block_mmad.h`：
```cpp
auto ubTensor = MakeTensor(MakeMemPtr<UB, L0CType>(0), layoutUB);  // 固定 UB 偏移 0
copyOp.Call(ubTensor, tensorL0C, FixpipeParams{...});              // 每个 tile 都写 UB[0]
```
epilogue 也读 `cLocal_`（UB 偏移 0）。**单缓冲、无 ping-pong**（baseM*baseN*4 = 128KB，双缓冲 256KB > UB 248KB，放不下）。→ 必须靠 CV 同步严格串行化。

### 2.5 走过的弯路（均已回退，记录避免重复踩）
- **blockNum_ 不除 GetTaskRation()**：猜测 AIC/AIV 多轮 tile 发散。改 `blockNum_ = GetBlockNum()/GetTaskRation()` 后**单轮都死锁**。读 devkit 源码确认 `get_block_idx()` 在 AIC/AIV 都返回 0~23、`GetBlockNum()` 两侧一致 → blockIdx_/blockNum_ 本就一致，AIC/AIV **tile 序列相同**。此路不通。
- **AIV set/wait 加 `GetSubBlockIdx()*16` 子块偏移**（仿 `matmul_cross_core_sync.h`）：256³ 仍过、1536³ 仍同样错 → 子块 flag 配对不是根因。
- **`COUNT_ID_MAX` 15→1（每 tile 轮换 flag）**：未修复（曾因 `M K N` 参数顺序看错以为修好，实为 N 小的 8-tile 用例本就过）。

---

## 3. 根因

AIV epilogue 结尾用 `CrossCoreSetFlag<MODE4, PIPE_MTE3>(flagId)` 通知 AIC「本 tile 的 UB 已消费完，可覆盖」。

但 AIV 对 `cLocal_`(int32 matmul 结果) 的读取在 **PIPE_V**（`__VEC_SCOPE__` 里的 `Reg::DataCopy`），而通知 flag 挂在 **PIPE_MTE3**（输出写回 GM 的流水）。每个 stage 内的 `V_MTE3` 栅栏只保证“**输出**写回的 V→MTE3 顺序”，**并不保证** AIV 对 `cLocal_` 的 V 读取在跨核 flag 被 AIC 观测到之前真正排空。

于是当一个核处理多个 tile 时：
```
AIC tile N+1 : Wait(AIV_done_N) → CopyL0C2UB 覆盖 UB[0]
AIV tile N   : 读 cLocal_(UB[0]) ...(PIPE_V 尚未排空) ... CrossCoreSetFlag<MTE3>(AIV_done_N)  ← 早发
```
AIC 收到“早发”的 done，提前覆盖 UB[0]，AIV 的 V 读取读到**新旧混合**数据 → 部分元素是下一个 tile 的（偏小/不同的）matmul 结果 → 非确定性错乱。

**为什么单轮不触发**：每核只 1 tile，UB[0] 不复用，不存在 AIC 覆盖 AIV 正在读的 buffer。
**为什么参考实现“验证过”却有此 bug**：参考（`matmul_int8_scale_gelu`、模板 `matmul_fusion_kernel`）只在 ≤ 单轮（如 512³=4 tiles）验证过，多轮路径从未覆盖。

---

## 4. 修复

`op_kernel/arch35/include/epilogue/scale_gelu_epilogue_regbase.h`，operator() 结尾：
```cpp
        }   // while (stage) 结束

        // 在通知 AIC“本 tile 已消费完 UB”之前，排空所有 AIV 流水，
        // 确保对 cLocal_(int32 matmul 结果) 的 PIPE_V 读取真正完成，避免 AIC 提前覆盖单缓冲 UB。
        AscendC::PipeBarrier<PIPE_ALL>();
        AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_MTE3>(flagId);
    }
```
**仅此一行**（`PipeBarrier<PIPE_ALL>()`）相对 baseline 改动。

- 代价：每核每 tile 多一次 AIV 全流水栅栏。AIV 非瓶颈（等 AIC matmul），perf 影响可忽略。
- 可优化方向：用更轻的栅栏（仅保证 V 排空，或把跨核 SetFlag 改挂 PIPE_V）替代 `PIPE_ALL`，需进一步验证；当前以正确性优先。

---

## 5. 验证

全部 PASS、failCount=0、两次运行 diff=0（竞争消除）：
`256³`、`512³`、`1024³`、`1280³`、`1536³`、`2048³`、`2048×256×2048`、`1536×1536×256`、`3072×512×1024`、`512×256×128`、`80×96×64`。

复现/验证命令：
```bash
cd examples && bash run.sh 1536 1536 1536   # 参数顺序 M K N
```

---

## 6. 顺带发现的独立问题（非本次精度问题）

`1792³`（7×7=49 tiles, K=1792）触发 device 端 aic error：
```
The operation address of L0B exceeds the maximum range of L0B. Instruction address misalign.
```
属该特定 shape 的 **tiling / L0B 缓冲边界**问题（修复前后都崩，与 CV 同步无关），待单独定位。

---

## 7. 经验沉淀（遇类似 MIX 融合精度问题的排查清单）

1. **先隔离触发维度**：单独放大 M/N/K，确定是 tile 数（每核多 tile / 多轮）还是某维度触发。
2. **判定确定性**：同输入跑两次比对。diff≠0 → 竞争（查跨核/流水同步）；diff=0 → 确定性错误（查 addressing/tiling/scheduler）。
3. **dump 输出做结构分析**：是否行/列错位（addressing）、是否值偏小/部分（buffer 被覆盖）、是否单 subblock（子块 flag/寻址）。
4. **跨核同步三查**：
   - 生产者 SetFlag 的 pipe 是否覆盖了“真正要保护的访存所在 pipe”（本例：保护 V 读，却挂在 MTE3）。**这是最隐蔽的一类 bug。**
   - 单/双缓冲：共享 UB/L1 是否单缓冲，是否完全依赖同步严格串行化。
   - 子块（GetSubBlockIdx）flag 偏移、count/flag-id 轮换是否与参考一致。
5. **别轻信“参考已验证”**：参考常只覆盖单轮/小 shape；多轮、尾块、奇数 tile 数等路径可能从未跑过。
6. **改同步前先用源码确认语义**：`GetBlockIdx/GetBlockNum/GetTaskRation/GetSubBlockIdx` 在 AIC/AIV 的返回值（见 `asc-devkit/impl/basic_api/dav_c220/kernel_operator_common_impl.h`），避免凭猜测改 tiling/scheduler 反而死锁。

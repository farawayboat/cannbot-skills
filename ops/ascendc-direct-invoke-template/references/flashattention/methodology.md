# FlashAttention 类算子开发指南

**适用**：FlashAttention / GQA / MHA | **平台**：跨芯片（A3/A5），禁止硬编码硬件参数

---

## §0 速读导航

### 0.1 起步（第一次开发，按顺序读）

| 步骤 | 读哪节 |
|------|--------|
| 1. 整体架构选型 | §3.A 架构选型（K24/K24a/K24b/K24c/K25）+ §模板 7 |
| 2. 数学模型 + 不变量 | §1（FA-2 公式 + 数据流 + I1-I4） |
| 3. 开发起点（脚手架） | §2.0 + §模板 0（TilingData + Buffer 声明） |
| 4. Host Tiling 决策 | §模板 6（mPerTaskMax / Bq / Bk / mSplitSize） |
| 5. Cube wiring | [`cube_matmul_pattern.md`](./cube_matmul_pattern.md) |
| 6. Vector wiring | §模板 4（Softmax）+ §模板 7（V2 streaming） |

### 0.2 调试（按症状）

| 症状 | 读哪节 |
|------|--------|
| 编译过但运行全零/乱值 | §5 反模式索引（按主题分组） |
| **D > K_BASE silent zero**（D ∈ {192,256,512} 输出全 0、加 printf 就 PASS）| **K32 + §5.1.1 单 printf 二分定位法**（K-pass 起始 PIPE_ALL 治本）|
| Cube 输出全零 | §5.2 + cube_matmul_pattern.md |
| 首块 NaN / 精度漂移 | §5.3 + K20（DeQue 返回值） |
| GQA 维度首次打开（mPad>16） | K17a 验证清单（3 个用例必跑） |
| Streaming 重构相关 | §5.1 + K24a/K24b/K24c |
| bf16 + 大 D 精度爆 | K14b（K26 已被 Cube 直通 bf16 覆盖：accumulator 全程 fp32 消除 bf16↔half 中转链）|
| Causal 路径慢（vs noncausal）| **K15 向量化模板**（CompareScalar + Select 替代 scalar SetValue，GQA 实测 4-8x 加速）|
| AIV1 利用率 < 1% / AIC scalar_wait 高 | **K33 双核 M-split**（FIA SetMSplitInfo 同款）|
| 修复多轮还在崩 | §2.4 修复循环纪律 + §5.1.1 单 printf 二分 |

### 0.3 设计决策

| 问题 | 答案 |
|------|------|
| FA 子族怎么选 | FA / GQA（默认）/ MLA（latent absorption）/ FlashDecoding（Sq=1 split-KV）。详见 §3.H K31 + [`patterns.md §10`](../../../ascendc-tiling-design/references/flashattention/patterns.md) |
| FA 类算子内存模式怎么选 | **统一 streaming**（K24+模板 7），不分 D 档。已实测 D=128/256/512 fp16 全 PASS |
| D=512/1024 是否可行 | fp16 streaming 下 D 无硬上限；bf16 走 K14b Cube 直通 bf16，accumulator 走 fp32，结构上不再有 fp16 中转链限制；实际精度上界以 Cube 直通 bf16 实测为准 |
| 用户 shape 该不该限上限 | K23：仅校验非法（Hkv≠0/Hq%Hkv==0），不限尺寸上限 |
| 大 Sk workspace 怎么算 | K22：按运行时 Sk + PRELOAD_TASK_CACHE_SIZE 槽轮转 |
| PyTorch 集成错误处理 | development-guide §1.4 TORCH_CHECK 模式 |
| inputQue / outputQue bufNum=1 是否够 | **不够**（K24a 强化）— task 级 PRELOAD 不能替代 buffer 级双缓冲，必须 bufNum=2 |
| L1 KV buffer 单槽是否够 | **不够**（K25b）— 单槽阻断 Cube 连续 K/V 预取，必须 ≥ 2 槽，MLA 子族需 3 槽 |
| PIPE_ALL barrier 数量上限 | K8b：实际 / 设计契约 < 30%，> 50% 是性能阻塞项 |

---

## §1 算子模型与不变量

### §1.1 数学公式（FA-2 Online Softmax）

```
对每个 KV 分块 j = 0, 1, ..., (Sk/Bk)-1:
    S_j   = (Q · K_j^T) * scale              # [Bq, Bk]
    m_j   = max(m_{j-1}, rowmax(S_j))        # [Bq]   (m_{-1}=-INF)
    sum_j = exp(m_{j-1}-m_j)*sum_{j-1} + rowsum(exp(S_j-m_j))  # [Bq]
    O_j   = exp(m_{j-1}-m_j)*O_{j-1} + exp(S_j-m_j)·V_j       # [Bq, D]
最终: O = O_last / sum_last
```

### §1.2 数据流四阶段（C1/V1/C2/V2）

| 阶段 | 核 | 操作 | 跨核同步 |
|------|---|------|---------|
| C1 | AIC | Nd2Nz Q,K→L1→LoadData→L0→Mmad（K25 k 维分块）→Fixpipe→mm1ResGm | 完成 SetFlag(C1_V1) |
| V1 | AIV | DataCopy mm1ResGm→UB, Muls(scale), Cast, SoftmaxFlashV2, →vec1ResGm | Wait(C1_V1), 完成 SetFlag(V1_C2) |
| C2 | AIC | Nd2Nz P,V→L1→LoadData→L0→Mmad（K25 k 维分块）→Fixpipe→mm2ResGm | Wait(V1_C2), 完成 SetFlag(C2_V2) |
| V2 | AIV | **Streaming 模式**（K24+模板 7）：mSplitSize 行级 chunk loop。每 chunk 从 mm2ResGm 读 PV → 非首块从 vec2ResGm 读上轮 O_acc + RowMul rescale + Add → 末块 RowDivs 归一化 + 写回 attentionOut；非末块写回 vec2ResGm 槽 | Wait(C2_V2) |

### §1.3 四个不变量（违反必崩）

| # | 不变量 | 违反后果 |
|---|--------|---------|
| I1 | **数据流方向 C1→V1→C2→V2 严格**（同一 task 内的 stage 依赖；禁止角色分段，禁止 C1→C2→V1→V2）。三级流水的 loop body 执行顺序见 §模板 1（C1 本轮 → V2 上两轮 → V1+C2 上一轮），与本不变量不冲突 | Mm2 Fixpipe ADDR_MISALIGN / 跨核数据未就绪 |
| I2 | **GQA 同 kvHead 的 G 个 qHead 在同一任务** | KV 重复搬运 G 次，性能塌陷 |
| I3 | **跨 s2 分块状态按 task slot 隔离** | O_acc 被上一轮污染，输出乱值 |
| I4 | **s2 循环必须在任务内部顺序执行**，禁止将 s2 放入任务分发维度 | 多核死锁 / 精度崩塌 |

---

## §2 开发流程

### §2.0 开发起点

0. **基线验证（强制）**：在编写任何自定义 kernel 代码之前，**必须**编译并运行以下至少一个参考示例，确认 `__mix__(1,2)` + TPipe 模式在当前 CANN 版本下可用：
   - `asc-devkit/examples/.../data_copy_ub2l1/data_copy_ub2l1.asc` — AIC+AIV 协作 + Cube pipeline 标准模板
   - `asc-devkit/examples/.../cross_core_set_wait_flag/cross_core_set_wait_flag.asc` — 跨核同步原语验证
   - 如参考示例编译/运行失败，先排查环境问题（ACL 初始化、CANN 版本、编译器），**禁止**因此更换 kernel 架构
1. **工程骨架**：加载 `/ascendc-direct-invoke-template` skill，基于模板创建项目文件。Kernel 入口结构**必须**以参考示例的代码骨架为准（`__mix__` + TPipe + 服务类分离），禁止从零搭建
2. **Cube matmul**：开发 C1/C2 前**必须**读 [`cube_matmul_pattern.md`](./cube_matmul_pattern.md)，C1-C10 约束任意一条违反都会导致输出全零
3. **测试脚本**：从 [`scripts/`](./scripts/) 复制 `gen_data.py`、`verify_result.py`、`regression_test.sh` 到算子目录

**CANN 9.0.0 已知关键差异**（相对于旧版模板）：
- `__mix__(1,2)` 入口支持 `extern "C"` + `AscendC::TPipe`，**无需**使用静态 Tensor（手动地址管理）
- `CrossCoreSetFlag<PIPE>` → `CrossCoreWaitFlag` 之间 **WaitFlag 无需模板参数**（`CrossCoreWaitFlag(id)` 不是 `CrossCoreWaitFlag<mode, PIPE>(id)`）
- 跨核同步 PIPE 类型：AIC→AIV 用 `PIPE_FIX`，AIV→AIC 用 `PIPE_MTE3`。**SetFlag 需要模板参数** `<2, PIPE_FIX>` 或 `<2, PIPE_MTE3>`，**WaitFlag 无需模板参数** `CrossCoreWaitFlag(id)`（CANN 9.0.0 实测通过）
- `LoadData2DParams`（无 V1/V2 后缀）是当前版本 API
- kernel 查找失败 (ret 107000) → 99% 是 Host 侧 ACL 初始化缺失，**不是** kernel 类型不兼容
- AIC/AIV hang → 99% 是 SetFlag/WaitFlag 参数/PIPE 类型错误，**不是** `__mix__` 模式问题

**`__mix__(1,2)` 常见误判 → 正确诊断**（FA 类实测教训：以下症状都曾被误判为"架构不兼容"而导致错误的重写）：

| 症状 | 常见误判 | 正确根因（>90% 概率） | 排查手段 |
|------|---------|---------------------|---------|
| kernel 函数查找失败 (ret 107000) | `__mix__` 不支持 | **ACL 初始化缺失**（aclInit/aclrtSetDevice/aclrtCreateStream） | 检查 main() 中 ACL 初始化是否完整 |
| kernel 运行 hang/死锁 | TPipe 在 `__mix__` 中不兼容 | **SetFlag/WaitFlag 参数/PIPE 类型错误** | 检查 PIPE_FIX vs PIPE_MTE3、WaitFlag 是否有模板参数 |
| 输出全零 | 静态 Tensor 才能正确搬运数据 | **HardEvent 同步缺失或顺序错误**（MTE2_V / V_MTE3 / M_FIX） | 逐 stage dump 中间值，定位首个全零 stage |
| SoftmaxFlashV2 不工作 | `__mix__` 不支持 TPipe API | **SoftmaxTiling 计算错误或 dtype 不匹配**（half 重载要求 srcK≥128） | 检查 SoftMaxShapeInfo 参数、tiling 计算、dtype 选择 |
| bf16 数据精度崩塌 | kernel 内逐 s2 块 bf16→half Cast | kernel 内逐 s2 块 bf16→half Cast 是结构性缺陷（C23 / C25）；**Cube 直通 bf16 才是标准（K14b）** | 检查 Cube 路径是否走 Cube 直通 bf16（V 全程 bf16，无任何 Cast / pre-cast / Reinterpret / halfVGm，Mmad bf16×bf16→fp32）；如未走，按 K14b 重构 |

**已验证的 `__mix__(1,2)` 架构骨架**（CANN 9.0.0 + Atlas 910B3，全场景回归通过）：

```
Kernel 入口: extern "C" __global__ __mix__(1, 2) void kernel_name(GM_ADDR ..., GM_ADDR tilingGm)
初始化:     AscendC::InitSocState()                          // 必须首行
           AscendC::TPipe pipe;                              // kernel 入口创建，传入 Init()
           op.Init(..., tiling, &pipe);
模式:       if ASCEND_IS_AIC { cube.InitBuffers(&pipe); }
           if ASCEND_IS_AIV { vector.InitBuffers(&pipe); }
同步:       AIC→AIV: CrossCoreSetFlag<2, PIPE_FIX>(fId)  → CrossCoreWaitFlag(fId)
           AIV→AIC: CrossCoreSetFlag<2, PIPE_MTE3>(fId) → CrossCoreWaitFlag(fId)
Buffer:     TBuf (A1/B1/A2/B2/CO1 for L1/L0) + TQue (VECIN/VECOUT for UB) + GlobalTensor (GM)
服务分离:   cube_service.h (AIC: Nd2Nz+Mmad+Fixpipe) + vector_service.h (AIV: Softmax+V2)
三级流水:   loop body 执行顺序 C1(本轮) → V2(上两轮) → V1+C2(上一轮)（V2 先于 V1，避免覆盖 softmax state；PRELOAD_TASK_CACHE_SIZE=3）。同一 task 内的数据流方向仍是 C1→V1→C2→V2（I1）
```

详细模板见 §4（模板 0-7）和 [`cube_matmul_pattern.md`](./cube_matmul_pattern.md)。

### §2.1 Phase 0 — MVP

限定条件：**单核（blockNum=1）** + **单 qHead 单 kvHead（Nq=Nkv=1，无 GQA group 合并）** + fp16 + non-causal + 对齐 shape (Sq=Sk=64) + D=128 + B=1。

Kernel 类型：`extern "C" __global__ __mix__(1, 2) void` — AIC 做 Cube (Mmad+Fixpipe)，AIV 做 Vector (Softmax+V2)。

不追求性能，只追求正确性。

**MVP 必须验证的硬性约束**（违反任何一项 → 阻塞，不得进入 Phase 1）：
1. **UB 预算**（streaming 模式，与 D 无关）：AIV UB 总使用量 ≤ `PlatformAscendC::GetCoreMemSize(CoreMemType::UB)`（K19）。参考：dav-2201/910B 实测约 152 KB / 192 KB（占用 79%），dav-3510 等新平台 UB 更大，按查询结果实际校验
2. **输出非全零**：跑完 kernel 后 output.bin 至少有非零元素
3. **精度达标**：fp16 non-causal atol=2e-3 通过

**Streaming UB 预算数值验算**（K24，与 D 解耦）：

```
AIV UB 逐项清单（默认配置，mPerTaskMax=128，与 D 无关）：
  inputQue        = 32 KB × depth=2                =  64 KB  (K24a)
  outputQue       = 16 KB × depth=1                =  16 KB  (chunk 输出 ≤ mSplitSize×D×2)
  tmpBuf          = 16 KB × depth=1                =  16 KB  (float 中间值)
  softmaxMaxBuf_  = mPerTaskMax × FLOAT_BLOCK × sizeof(float) × PRELOAD_NUM
                  = 128 × 8 × 4 × 2               =   8 KB
  softmaxSumBuf_  = 同上                            =   8 KB
  softmaxExpBuf_  = mPerTaskMax × BYTE_BLOCK × sizeof(half) × PRELOAD_NUM
                  = 128 × 16 × 2 × 2              =   8 KB
  softmaxTmpBuf_  = GetSoftMaxFlashV2MaxTmpSize    ≈ 32 KB
  causalMaskBuf_  = 0 (causal 时原地操作 sHalf, 无独立 buffer)
  ─────────────────────────────────────────────────────────
  合计 (non-causal / causal 相同):                  ≈ 152 KB ✅

  D=64 / 128 / 256 / 512 / 1024 同一份代码同 UB 占用，与 D 无关。
  原因：所有大 buffer（PV chunk / O_acc / 中间结果）都在 chunk 内分块流转
        m × D 不再常驻 UB（K24），而是 32K 固定大小 ping-pong
        O_acc 跨 S2 通过 GM workspace（vec2ResGm）流转，不占 UB
```

### §2.2 Phase 1 — 通用化

逐维度打开，每次打开后跑全场景精度回归：

```
MVP → [1] non-aligned / gqa / bf16 → [2] causal → [3] multicore → [4] 3级流水 → [5] D 维度扩展（256 → 512 → 用户上限）
```

每个维度打开规则：改动代码 + 改动 gen_data.py / verify_result.py → 精度通过 → 再打开下一维。禁止多维度同时打开。

**维度隔离调试纪律**：某维度失败时，先回退到 MVP 跑一次确认共享组件（SoftmaxFlashV2、C1/C2 Cube 路径、CrossCore sync）完好。若 MVP 通过而新维度失败，问题在维度特定代码；若 MVP 也失败，回退代码到上一已知良好状态。

**GQA 维度打开特别注意**（K17a）：当 Phase 1 打开 `gqa` 维度（即 `gMaxPerTask>1` 或 `Bq>16`）时，**必须**额外跑 3 个 mPad 维度组合用例：
- (a) 单 s2 块 (Sk≤s2BaseSize) + mPad=32（小 K + 大 m）
- (b) 多 s2 块 (Sk>s2BaseSize) + mPad=16（大 K + 小 m）
- (c) 多 s2 块 + mPad=32（大 K + 大 m）

实测 (a)(b) PASS 不等价于 (c) PASS。若 (c) 失败，规避方案：在 Host Tiling 锁 `Bq=16, gMaxPerTask=1`，性能塌陷但精度通过；根因调查见 [`cube_matmul_pattern.md`](./cube_matmul_pattern.md) "V Load2D 已知风险"。

#### §2.2.1 D 维度扩展专章（用户硬指标 D ≥ 256 时强制走）

D 维度从 MVP 的 D=128 起，必须**逐档**打开 D=256 → D=512 → 用户上限，每打开一档跑全场景精度回归。原因：A2 平台上 V LoadData2D `ifTranspose=true` 在 `D ≥ 256` + 参数错位时**可能触发** `L0B read/write conflict in MTE` 风险（早期方法论曾断言 "必崩"，FA references 阶段 1 更新中已经过 official sample 重评估推翻——更可能根因是参数公式错位，详见 [`cube_matmul_pattern.md` V Load2D 已知风险与正确参数公式](../../../ascendc-direct-invoke-template/references/flashattention/cube_matmul_pattern.md)）。

**症状判定决策树**：

| 现象 | 根因 | 应对 |
|------|------|------|
| D=256 程序崩溃，错误信息含 `"L0B read/write conflict"` | V LoadData2D `ifTranspose=true` 在多 fragment 写出冲突（多为参数公式错位，HW 硬限制需重测确认） | 优先按 cube_matmul_pattern.md 「正确参数公式」（采纳 A2 official sample E1/E2/...）重写 V LoadData2D；若仍崩，按其「修复路径排序」切换 `LoadDataWithTranspose` 或 device 端 V 转置 vector kernel |
| D=256 输出全零，可执行文件正常退出 | Mmad fragment shape 与 L0B 实际 layout 不匹配 | 复查 K_BASE 与 `mp.k` 字段、L0B InitBuffer 大小 |
| D=256 输出非零但精度超 atol | K17a (c) 路径触发 + Mul/Div 外层 col 循环漏写 | 见 K17a + K11 |
| bf16 + D ≥ 512 精度严重漂移（max_diff ≈ 1e0）| bf16 路径未走 K14b（Cube 直通 bf16），走了非标准 bf16↔half kernel 内中转链 + 大 D 累加放大 | K14b + K26：按 Cube 直通 bf16 标准实现，accumulator 走 fp32，结构上消除中转饱和 |

**强制门禁**：用户需求中 D 上限 ≥ 256 时，MVP 之后必须在 [4] 三级流水通过后立即打开 D=用户上限的精度回归，**不允许**只测 D=128 就交付 D=用户上限。**禁止**走 Host CPU V 预转置路径（违反 `workflows/development-guide.md §1.4` / `CLAUDE.md C9`），**禁止**在 kernel 侧打 PipeBarrier / SetFlag / LoadDataWithTranspose 等补丁绕路 — 正确处理路径是按 cube_matmul_pattern.md 中 official sample 参数公式重写 V LoadData2D。

### §2.3 编译宏分离

条件性功能（causal / bf16）走编译宏：

```cmake
add_executable(fa_fp16_noncausal ...)                           # 无宏
add_executable(fa_fp16_causal ...)                              # -DGQA_ENABLE_CAUSAL
add_executable(fa_bf16_noncausal ...)                           # -DUSE_BF16
add_executable(fa_bf16_causal ...)                              # -DGQA_ENABLE_CAUSAL -DUSE_BF16
```

原因：TBuf 成员存在性影响 UB 布局（K16），运行期 `if` 跳过不能避免布局漂移。

### §2.4 修复循环纪律

通用修复循环纪律（Round 1/2/3 治标 vs 治本判断、破例门禁）由调用方工作流提供（如 CANNBot `workflows/development-guide.md §7.5`）。FA 类特别注意：

1. Round 3 FAIL 后破例评估应优先检查 K24（streaming 是否落实）和 K17a（GQA mPad>16 + 多 s2 块组合）。

2. **平台审计先行（GQA Phase 1 R7 教训）**：当 Round 1 治本失败、症状是 `silent zero` / `kernel hang` / `cross-core wait timeout` 时，**优先核对 cross-core sync / LoadData API 在目标平台的版本差异**，再做 hardevent / SetFlag / PIPE_ALL 二分定位。具体审计清单：
   - **A5 vs A2/A3**：CrossCoreSetFlag flagId 映射（K34）、LoadData2DParams V1 ↔ V2 字段（cube_matmul_pattern.md §A5 V2 字段映射）、新增 mode=4、PIPE_FIX 仅 AIC（K35）、printf 隐式调度副作用（K36）
   - **审计资源**：`asc-devkit/docs/guide/跨代迁移兼容性指南/3510架构迁移指导/2201到3510架构变更.md` + API 文档 `§产品支持情况` + `表 2 参数范围`
   - **反模式**（GQA Round 1+2 浪费 2 整轮）：Round 1 失败后继续二分 hardevent / SetFlag / PIPE_ALL 等同步原语，而不先做平台 API 版本审计。R7 工件根因实为 K34 mode=4 / mode=2 flagId 偏移未识别，靠 hardevent 二分无法治本。

---

## §3 K1-K36 关键约束速查

> 按主题分组：**A. 架构选型（最先读）** / B. 数据搬运 / C. 计算 / D. 同步 / E. 内存（GM workspace） / F. 跨芯片可移植 / **G. D 维度调试（A2 关键点 + K32 治本配方）** / **I. 结构性 race（K29/K30）** / **H. FA 子族扩展（MLA / FlashDecoding / 量化）+ K33 双核 M-split** / **J. A5 平台差异（DAV_3510）— K34/K35/K36**

> **K29 / K30**：GQA 治本修复中沉淀的两类结构性模式（V1/V2 chunk loop 对称、task slot vs loop slot 语义分离）。原 K29-MLA/K29-FD/K29-Quant 重编号为 K31-MLA/K31-FD/K31-Quant（位于 §3.H）。
> **K32**：A2 `__mix__(1,2)` 多 K-pass Mmad 治本配方（Round 4-A3 二分定位）— K-pass 起始 `PipeBarrier<PIPE_ALL>` 是 D > K_BASE silent zero 的唯一治本。
> **K33**：AIV0/AIV1 双核 M-split 并行（Round 4-B GQA 实测 1.37x 加速）— FIA `SetMSplitInfo` 同款模式。

### A. 架构选型（**新算子起步必读**）

| # | 约束 |
|---|------|
| K24 | **统一 Streaming UB + GM workspace 模式**（FA 类**默认且唯一**推荐路径）：(a) UB 用固定大小 ping-pong 32KB buffer（与 D 解耦）；(b) O_acc 存 `vec2ResGm` GM workspace 而非 UB；(c) 每 S2 循环按 `mSplitSize = BUFFER_SIZE / headDimAlign` 行级分块循环处理。**关键**：单一代码路径，不分 D 档；D=64 时 mSplitSize 大、loop 少，D=512 时 mSplitSize 小、loop 多，运行期参数自适应。**禁止**：把"朴素模式"和"streaming 模式"做成两套 codebase 用 D 分流。**反模式**：`oAccUbBuf_ = m × D × 4 × PRELOAD_NUM` 全部分配在 UB（D=512 时无法实现）。**已验证**：FA 类实测 D=128 全场景 PASS + D=256 PASS + D=512 fp16 PASS（仅改 D_MAX 1 行常量）。**性能开销实测**：5 场景均值 +1.98%，4/5 场景 ≤ 5%；decode 长 KV (Sq=1, Sk≥2K) 单场景 +7.45%。详见 §模板 7 |
| K24a | **Streaming 必备 inputQue / outputQue 双缓冲**：`pipe->InitBuffer(inputQue, 2, 32 * 1024)` 且 `pipe->InitBuffer(outputQue, 2, ...)`，**depth 必须 ≥ 2**。两个理由：(1) streaming 模式 inputQue 需要同时持有 (a) 本轮 PV chunk 和 (b) 上轮 O_acc chunk 用于 rescale+add，depth=1 会触发"AllocTensor on a full queue"错误；(2) outputQue depth=1 会让搬运 / 计算无法重叠，即使有 task 级 PRELOAD（跨 task）也不能替代 buffer 级（task 内 chunk loop）双缓冲——前者解决跨任务的 cube↔vec 握手延迟，后者解决 chunk loop 内 DataCopy ↔ Compute 的流水。**反模式**：以"反正 PRELOAD_NUM=2 已经够"为由把 inputQue/outputQue/workQue bufNum 全部设 1，chunk loop 性能塌陷而精度仍 PASS（隐性回退） |
| K24b | **PRELOAD_NUM (=2) vs PRELOAD_TASK_CACHE_SIZE (=3) 必须显式注释区分**：(1) **PRELOAD_NUM=2** — Cube↔Vector 跨核握手槽（mm1ResGm/mm2ResGm 用）；(2) **PRELOAD_TASK_CACHE_SIZE=3** — V2 自读自写 vec2ResGm 槽。**注**：vec2ResGm 槽数取决于流水线编排，部分已蒸馏实现使用 2 槽（与 PRELOAD_NUM 同），本模板推荐 3 槽（三级流水中 V2 阶段最多 3 个 task 同时活跃），新算子应根据实际流水线深度选择。**反模式**：vec2ResGm 与 mm1ResGm 用同一常量不分 — 跨核握手和自读自写语义不同，混用导致 silent 数据污染 |
| K24c | **streaming 必须删除所有 ∝ m × D 的 UB buffer**（不只是缩到 chunk）：`oAccUbBuf_ / oAccPrevBuf_ / pvUb / sumBcastBuf_` 都不能保留。最优做法：sum 广播用 `BinaryRepeatParams(src1RepStride=1)` 在 Div 内自动消费 SoftmaxFlashV2 原生 [m, FLOAT_BLOCK] 输出，根本不需要中间 buffer（FA 类实测最优解）。**反模式**：streaming 重构只改了 inputQue/oAcc 的 buffer 但保留 sumBcast → UB 仍 ∝ D |
| K25 | **Cube 侧 Mmad 必须 k-axis 分块**：`for (k = 0; k < kAlign; k += K_BASE) Mmad(.k=K_BASE, .cmatrixInitVal=(k==0))`。L0A 只需 `m × K_BASE`，L0B 只需 `K_BASE × n`，L0C 装 `m × n`。**单一代码路径，不分 D 档**：D 小 k 循环少、D 大 k 循环多，自动适配。**反模式**：把全 D 一次性塞 L0A/L0B（D=512 时 16KB/L0A，D=1024 不够），或按 D 分两套实现 |
| K25a | **L1 级 M/K 轴分块（Cube 侧，D≥256 时强制）**。K25 只解决了 L0 容量问题——L0A/L0B 通过 k-axis 分块与 D 解耦。但 L1 buffer 容量有限，Nd2Nz 一次性搬入全 Q（mPad×D）可能超出单槽容量，需要 L1 级再分块。**验算公式**：`perSlotElems = L1_QP_SIZE / PRELOAD_NUM / sizeof(Q_T)`，若 `mPad × D > perSlotElems` → 必须 M 轴分块。**已蒸馏参考实现**：(1) `M_BASE=128, K_BASE=128` 双循环；(2) L1 buffer `L1_QP_SIZE=128KB×2槽`（per-slot=128KB 容纳 m=128×D=128 全行）；(3) `L1_KV_SIZE=128KB×2槽`；(4) C1/Q 外层 `for(m=0;m<mDealSize;m+=M_BASE)` 只搬 M_BASE 行到 L1；(5) C2/P L1 同理 M 分块；(6) **L0A/B 容量按 M_BASE×K_BASE 规划**（非 m×D）。**反模式**：(a) 假设"L1 容量 512KB 充裕"而不做 L1 分块——512KB 是 A1+B1 总容量，单块 buffer 分不到这么多；(b) D≥256 时 Nd2Nz 全量搬 Q 到 L1 导致溢出；(c) 只做 K25 L0 分块而忽略 L1 溢出——症状：D=512 精度崩塌（max_diff≈0.25）或 kernel 静默输出错乱 |
| K25b | **L1 rotation 深度因 FA 子族而异，不可统一**：FA / GQA 推理走 **L1 QP=2 槽 / KV=2 槽**（标准 task 级双缓冲）；MLA 走 **L1 QP=4 槽 / KV=3 槽**（latent absorption 需保留更长 K_compressed 历史）；FlashDecoding 不走 Cube，无 L1 rotation。**反模式**：(a) **kvBufL1_ 单槽**（仅 1 个 L1 KV buffer） — 阻断 Cube 的连续 K/V 预取，task 间 KV 搬运无法 overlap，prefill 场景实测 Cube 流水利用率下降 10-20%；(b) 把 `PRELOAD_NUM`（Cube↔Vector 跨核握手槽，固定=2）和 L1 rotation 槽数（子族特定）写在同一常量里，混用语义。**正确做法**：单独定义 `L1_QP_ROTATION` 和 `L1_KV_ROTATION` 常量，按子族查 [`patterns.md §10.2`](../../../ascendc-tiling-design/references/flashattention/patterns.md) 表选值 |

### B. 数据搬运

| # | 约束 | 
|---|------|
| K1 | Fixpipe `srcStride` = Align(mEff, 16)，单位 C0_Size=16*sizeof |
| K2 | Fixpipe `dstStride` = 全局对齐值（C1: Align(Sk,16) / C2: Align(D,16)），非尾块实际值 |
| K3 | Vector Nd2Nz 的 `srcDValue` = Fixpipe 的 `dstStride` |
| K4 | V LoadData2D `ifTranspose` = **true** |
| K5 | K LoadData2D `ifTranspose` = **false**（NZ 中已转置） |
| K15 | **Causal mask 向量化模板**：<br>(a) `Duplicate` 起址必须 32B 对齐，非对齐段用 SetValue 逐元素兜底（基础约束）<br>(b) **逐元素 `SetValue(row × cols + j, -INF)` 是 scalar 路径反模式**——GQA 实测 S3 (causal) 比 S2 (noncausal) 慢 6.5x 即此根因。**正确做法用 `CompareScalar + Select` 向量化**：<br>```cpp<br>// Init 阶段（一次性）：在 UB 预生成 colIdx tensor [0, 1, ..., curBkAlign-1]<br>// 注意 ArithProgression 在 Init 阶段可能踩 PIPE_S→V 同步坑，可用 SetValue 逐元素 + S_V 同步兜底<br>auto colIdx = causalColIdxBuf_.Get<half>();    // 预生成的列下标<br><br>// per-row 向量化：<br>for (uint32_t row = 0; row < chunkRows; ++row) {<br>  const uint32_t mEffRow = chunkRowStart + row;<br>  const uint32_t qGlobalIdx = info.gS1Idx + (mEffRow % curBq);<br>  const int32_t  effectiveMaxJ = qGlobalIdx + causalOffset - kjStart;<br>  // 整行保留 (j < curBk && all j ≤ maxJ)：continue 跳过<br>  // 整行 mask  (effectiveMaxJ < 0)：Duplicate -INF<br>  // 部分 mask：<br>  AscendC::CompareScalar<half, uint8_t>(maskRow, colIdx, static_cast<half>(effectiveMaxJ),<br>                                          AscendC::CMPMODE::LE, /*count=*/curBkAlign);<br>  AscendC::Select<half, uint8_t>(sHalfRow, maskRow, sHalfRow,<br>                                  static_cast<half>(-65504.0f),<br>                                  AscendC::SELMODE::VSEL_TENSOR_SCALAR_MODE,<br>                                  /*count=*/curBkAlign);<br>}<br>```<br>**收益**（GQA 实测）：S3 Causal Task Duration 281us → 70us (**4.02x**)，S3 vs S2 比从 6.5x 收敛到 1.07x（与 noncausal 几乎持平）。AIV scalar bound 转回 vector compute bound。<br>**边界门控**：CompareScalar 256B 对齐约束 → `curBkAlign × sizeof(half) = 256B` ⇒ `curBkAlign = 128` 时启用向量化；非 128 边界保留 scalar fallback。D > 128 + causal 场景因浮点累加序差异可能突破紧 atol，必要时也走 scalar fallback（GQA 实测 T30 全场景压力可触发）。<br>(c) **GQA group 复制**：`curG` 份 mask 模式相同 + 整体平移，mEff 行排布按 Bq-major（K21），j-loop 公式一致<br>(d) **A5 (DAV_3510) 平台 Phase 2 H1 再次实测**（GQA Phase 2，2026-05）：本模板在 A5 平台上**直接复用 PASS**，新增收益数据：<br>- P7 (causal Sq=Sk=512 D=128) **Task Duration -73.1%**（6826 → 1835 μs），aiv_scalar 占比 88.9% → 49.1%（-40 pp）<br>- P5 (causal D=512 Sq=Sk=128) **Task Duration -45.4%**（83 → 46 μs），aiv_scalar 64.9% → 22.6% (-42 pp)<br>- 26 用例 max_diff bit-exact 等于 baseline（零精度回归）<br>**API 等价性提示**：GQA Phase 2 H1 实测用 `Compares<half, uint8_t>(maskRow, colIdx, static_cast<half>(jLocalMaxKept), CMPMODE::LE, cols)`（接受 scalar 作为第三参），与上文 `CompareScalar<half, uint8_t>` 在 A5 上**功能等价**（两 API 在 A5 实测互可替换；如官方仅推荐 `CompareScalar`，按官方推荐选）。<br>**A5 平台门控建议**：`cols % 128 == 0 && cols >= 128` 启用向量化（满足 256B 对齐 + 单次 Compares ≥ 128 个 half 元素的有效负载），否则 scalar fallback。GQA T15 (cols=64) 走 scalar fallback 仍 PASS，本路径在 A5 与 A2/A3 同。<br>**整行特殊处理**（A5 实测确认必要）：`jLocalMaxKept < 0` 走 `Duplicate<half>(sHalf[r*cols], HALF_NEG_LARGE, cols)` 块状填充；`jLocalMaxKept >= cols-1` 整行保留 skip — 避免逐元素 Compares+Select 的 setup 开销。 |
| K16a | **GQA 输出 BSND 写回必须逐行 DataCopy**：`Q/Out` BSND layout `[B, Sq, Hq, D]` 中同 qHead 内相邻 Sq 行间隔 `Hq*D`，**Bq 行不连续**。若用批量 `DataCopy(GM, UB, curBq*headDim)` 会破坏邻 qHead 的输出。正确做法：按 (g, i) 二维循环，每行单独 `DataCopyPad(outGm[gOff + i*qRowStride], outUb[(g*Bq+i)*DAlign], {1, D, ...})` |

### C. 计算

| # | 约束 |
|---|------|
| K7 | Mmad `m` ≥ 16（m=1 需 pad 到 16，否则运行时错误） |
| K9 | SoftmaxFlashV2 首块 `isUpdate=false`，后续 `true` |
| K9a | SoftmaxFlashV2 `expMaxTensor` dtype 必须 `half`（即使 max/sum 是 float） |
| K9b | 首块前必须 `Duplicate` 初始化 max=-INF, sum=0, expMax=1（见 §4 模板 4） |
| K11 | Per-row scalar Mul：`src1BlkStride=0, src1RepStride=0`，按行循环 |
| K11a | **末块归一化推荐用 `Div<float>` 单步**而非 `Reciprocal+Mul` 两步：A3 `Div.md` 已支持 float dtype，单步 1e-7 误差优于 reciprocal 后再 mul 的累积误差。**禁止 GetValue+Duplicate 嵌套循环作为 sum 广播**——直接用 `BinaryRepeatParams(src1RepStride=1)` 在 Div 内消费 SoftmaxFlashV2 原生 [m, FLOAT_BLOCK] 输出。**反模式实测**：GetValue+Duplicate per-row 循环单 task 末块需 `mEff` 次 scalar↔vec 转换，mEff=64 即 64 次（更优的等价代码用 `Brcb` 一步广播或 `Adds(0)+stride` 复制），主循环热路径之外仍属次优。<br><br>**⚠️ A5 (DAV_3510) 平台例外**（GQA Phase 2 H1+H2 实测，2026-05）：K11a 原推荐的 `Brcb+Maxs+Div<float>(src1RepStride=0)` 广播路径**在 A5 上得不偿失**，实测**得不偿失副作用如下**：<br>- **短 chunk + 单 task 场景**（chunkRows ≤ 64）：vec setup cost > scalar 收益，7/10 性能场景 Task Duration **上升 17-54%** 而非下降（K11a A2/A3 上预期相反）<br>- **D=512 系列**：Brcb 广播在 UB 地址布局触发 **bank conflict 25-26%**（vs 同场景 scalar 路径 0.5%），D=512 noncausal 场景 Task Duration **退步 -44 / -54%**<br>- **最终采纳**：A5 平台回退原 scalar 路径（per-row GetValue + S→V hardevent flag + Muls），保留 K11a A2/A3 模板未触动<br><br>**按平台分支推荐**：<br>- **A2/A3 (DAV_2201)**：Brcb / Div<float> 广播（K11a 原推荐）— 反模式判定成立<br>- **A5 (DAV_3510)**：scalar 路径（per-row GetValue + Muls）— 反模式判定**不成立**，scalar 路径反而最优<br><br>**结论**：K11a "GetValue+Duplicate 循环作为反模式"是 A2/A3 平台结论，**A5 上需重新评估**（Brcb 在 A5 UB 地址布局有副作用 + 短 chunk vec setup 过重）。Phase 2 H1+H2 实测中性能收益主要来自 K15 causal mask 向量化（H1，见 K15），**不是 K11a 末块归一化向量化**（H2 全量回退后保留 Round 5 P5/P7 H1 大胜）。 |
| K17 | Mmad m 上限由硬件决定（A3=128），超限沿 G 二次切分引入 `gBlock` 维度 |
| K17a | **Mmad m 维度扩展验证清单**：`mPad>16`（即 `mEff>16`，对应 GQA group 合并或 `Bq>16`）首次启用时必须做：(a) 单 s2 块 + mPad>16 精度回归；(b) 多 s2 块 + mPad=16 精度回归；(c) 两者同时打开的精度回归。FA 类实测：(a)(b) 均 PASS，但 (c) 在 P@V 路径精度漂移（详见 cube_matmul_pattern.md "V Load2D ifTranspose=true 多 K 块场景的已知风险"）。新算子必须在 Phase 1 的 GQA 维度打开后单独跑一次 (c) 用例 |
| K21 | **mEff 行排布必须 Bq-major**：`mEff = curBq * curG`，`row(g, i) = g * Bq + i`。理由：Causal mask 模板可一份 + 整体平移 curG 次；Q 的 Nd2Nz BSND→NZ 自然连续；V2 输出按 (g, i) 二维循环（K16a）。**违反**：Causal mask Duplicate / per-row Mul / 输出写回三处全部错位，silent 数据错乱 |
| K26 | **bf16 大 D 精度门禁的历史观察**。早期方法论曾在 "bf16 V→fp16 kernel 内中转" 的非标准路径下记录 D ≥ 512 max_diff=1.06e0 远超 atol（D=128/256 安全），根因归为 (a) 中转链 Mins(±65504) 饱和频繁触发 + (b) 累加项数 = D 时 per-element 量化误差被 reduce 放大。该路径已被 K14b（Cube 直通 bf16）取代——bf16 全程不经 fp16 中转，accumulator 走 fp32，结构上消除了 (a)(b) 两个根因。bf16 + 大 D 场景的真实精度上界以 Cube 直通 bf16 标准实现实测为准；本条作为历史观察保留以便回溯，不再作为修复路径推荐 |

### SoftmaxFlashV2 dtype / 参数约束速查

> 来源：`asc-devkit/docs/api/context/SoftmaxFlashV2.md` 产品支持表和参数约束。

| 约束 | half 重载 | float 重载 | 说明 |
|------|----------|-----------|------|
| A3 支持 | √ | √ | Atlas A3 两种 dtype 均支持 |
| 最小 srcK (isBasicBlock=false) | **128** | 无限制 | half 重载 n<128 编译无报错但运行时静默失败 |
| 最小 srcK (isBasicBlock=true) | 64 | 无限制 | isBasicBlock 由 Host Tiling 参数控制 |
| 输出 P 归一化 | 是 (isKeepOutput=false 时) | 是 | 仅推理版本使用 isKeepOutput=false |
| expMax dtype | 必须 half | 必须 float | 与 SoftmaxFlashV2 模板参数 dtype 一致 |

**选型决策**：当 MVP 阶段 srcK < 128 时（如 D=64, s2BaseSize=64），若 isBasicBlock=false，必须使用 `SoftmaxFlashV2<float>`，不能使用 `<half>`。若需 `<half>`，需将 isBasicBlock 设为 true（通过 Host Tiling 参数）。

### D. 同步

| # | 约束 |
|---|------|
| K6 | K 轴多 pass 累加 `SetAtomicAdd`，结束 `SetAtomicNone` |
| K8 | 每次 Mmad 后必须 `PipeBarrier<PIPE_ALL>` |
| K8a | **Cube `Nd2Nz`(MTE2)→`LoadData2D`(MTE1) 之间必须 `PipeBarrier<PIPE_ALL>`**（不能用 `PIPE_MTE2` 简化）。`PIPE_MTE2` 仅同步 MTE2 内部任务，不跨 MTE1，违反会导致 K/V 数据未到达 L0 即被 Mmad 读取，输出全零或乱值 |
| K8b | **PipeBarrier<PIPE_ALL> 冗余率验收**：K8/K8a 规定的"必须 PIPE_ALL"位置之外，禁止额外散布 PIPE_ALL barrier。审查时按 DESIGN.md §3.5（或同等位置）的"PipeBarrier 设计契约"逐项比对实现，冗余率（实际数量 / 设计数量 - 1）必须 < 30%，达到 50% 即视为性能阻塞项。**反模式**：以"PIPE_ALL 是保险屏障，跟精度无关"作为辩护——精度未受影响 ≠ 性能合规，冗余 barrier 会让 Cube 流水利用率系统性下降 5-15%。**正确做法**：跨 pipe 依赖（MTE2↔MTE1、M↔FIX 等）用对应 HardEvent，pipe 内顺序不需要 barrier |
| K8c | **vec2ResGm 自读自写必须走 outputQue + MTE3_MTE2 fence**：直接 `DataCopy(vec2ResGm, LocalTensor)` 不触发 MTE3 同步事件，多 s2 时下一轮 V2 读到的 prev O_acc 可能尚未落盘 → 输出周期性 chunk 错位（典型 max_diff = 8e-2 ~ 1e-1）。配方：outputQue.AllocTensor → DataCopy → EnQue → DeQue → DataCopy(vec2ResGm) → FreeTensor → SetFlag/WaitFlag\<MTE3_MTE2\>。**易掩盖陷阱**：`gMaxPerTask=1` 或缩小 Bk 让单 task 内 s2 块数 = 1 可让 race 不显眼但未根治，扩展到多核 GQA / 长 KV 时仍会重现。完整配方代码见 §模板 7 V2 节拍 else 分支 |
| K12 | FixpipeParamsV220 必须显式 `ndNum=1/srcNdStride=0/dstNdStride=0` |
| K13 | Cube 内 Mmad↔Fixpipe 用 `SetFlag/WaitFlag<HardEvent::M_FIX>` 和 `<FIX_M>` |
| K20 | **`TQue::DeQue<T>()` 必须捕获返回值**：`auto x = que.DeQue<T>();` 是同步语义的关键；仅调用 `que.DeQue<T>();` 而不接收返回值会绕过同步原语，调用者继续访问旧 LocalTensor 时会读到未完成 DataCopy 的数据。这是隐性同步 bug，常导致首块 NaN/精度漂移 |
| K20a | **三级流水 cache slot 命名必须语义化**：禁止用 `info0/info1/info2`（数字下标与节拍号 1/2/3 错位易写错），应用 `taskC1`（本轮 C1）/ `taskV2`（上两轮 V2，节拍 3 但先执行）/ `taskV1C2`（上一轮 V1+C2）。详见 §4 模板 1 |

### E. 内存（GM workspace）

| # | 约束 |
|---|------|
| K10 | O_acc 初始化用固定值 `Bq * D_align`（非 curBq），避免尾块脏数据污染 |
| K14 | 跨 S2 状态（max/sum）按 `taskIdx % PRELOAD_NUM` 分槽 |
| K14b | **bf16 V 路径标准模板 = Cube 直通 bf16（与 fp16 同型，无任何 Cast 预处理）**。bf16 路径下 Cube GEMM2 (P×V) 与 fp16 路径**完全同型**，全程 bf16，仅 dtype 不同：<br>- vec1ResGm dtype = bf16（V1 输出 P 经 `Cast<bf16, float>` 写回 GM；V1 末尾保留与 KV_T 同型，**禁止**把 P Cast 到 half）<br>- L0A (P) dtype = bf16，LoadData2D `ifTranspose=false`<br>- L0B (V) dtype = bf16，LoadData2D `ifTranspose=true`（按 [`cube_matmul_pattern.md` 「正确参数公式」](./cube_matmul_pattern.md)）<br>- Mmad fm × filter → accumulator：bf16 × bf16 → fp32（A2 Cube 硬件原生支持）<br>- Fixpipe L0C(fp32) → mm2ResGm(fp32)，V2 末块 `Cast<bf16, float>` → outGm<br>**证据**：<br>- `ops-transformer-0507/attention/common/op_kernel/arch32/fia_block_cube_nonquant.h::DealMm2SingleMKN` 第 879-892 行：V 直接以 `LocalTensor<bfloat16_t>` 进入 `LoadData2D ifTranspose=true` → L0B → `Mmad(bf16×bf16→fp32)`，**无任何 Cast / pre-cast / Reinterpret / halfVGm**<br>- `ops-transformer-0507/attention/prompt_flash_attention/op_kernel/prompt_flash_attention_arch32.h` 554-648 行：`PFAType<..., bfloat16_t, ..., bfloat16_t>` 多处生产实例化，KV_T 直接 = bfloat16_t<br>- `asc-devkit/docs/api/context/Load2D.md` 第 49 行：A2 平台 dtype 总览含 `bfloat16_t`<br>**文档矛盾说明**：`Load2D.md` 第 91 行 ifTranspose=true 子约束的措辞 "仅支持 uint16_t/int16_t/half" **漏写** bfloat16_t，与第 49 行 dtype 总览 + 官方生产代码矛盾，**应当以第 49 行 + 生产代码为准**。<br>**反模式（一律禁止）**：<br>- 把 V 在 AIV 端 pre-cast 到 half workspace 后再走 Cube：增加 AIV Cast 开销 + 额外 GM workspace + cross-core sync 一次，无任何性能/正确性收益，与官方生产实现偏离<br>- 把 V 在 L1 上 Cast：Cast 仅在 UB 上执行，不能在 L1 执行<br>- Host CPU bf16→half 预转换：违反 `workflows/development-guide.md §1.4` / `CLAUDE.md C9`<br>- 在 V1 末尾把 P Cast 到 half 让 vec1ResGm 走 half：偏离官方实现，vec1ResGm 必须与 KV_T 同型 = bf16 |
| K14c | **Mmad fm 与 filter 必须同 dtype（隐含约束）**。Mmad 模板签名 `<dst_t, fm_t, filter_t>` 中 `fm_t == filter_t` 是 `Mmad.md` 表 4 dtype 矩阵的隐含前提（每一行 fm/filter 同列）。bf16 路径下走 K14b Cube 直通 bf16 模板：C2 阶段 V dtype = bf16，P (softmax 输出, vec1ResGm) 也保持 bf16，C2 fm/filter dtype 均为 bf16 → `Mmad<float, bfloat16_t, bfloat16_t>`(bf16×bf16→fp32)，满足 K14c 同型约束。fp16 路径同型：fm/filter 均为 half → `Mmad<float, half, half>`(half×half→fp32)。**反模式**：`P_T = half` + `KV_T = bf16` 或 `P_T = bf16` + `KV_T = half` 同型约束未满足直接喂 Mmad → 编译失败 → 错误归因为 "DAV-2201 mad builtin 不接受 bf16 ptr" / "架构不兼容"（D9 典型反模式，dtype 编译错诊断速查见 development-guide §9.3）。**真根因**：模板参数同型约束未满足，bf16 路径下 P_T 必须等于 KV_T = bf16（与 fp16 路径同型，仅 dtype 不同；vec1ResGm 必须与 KV_T 同 dtype） |
| K16 | Causal mask buffer 必须 `#ifdef` 屏蔽整个 TBuf 成员声明（K23 编译宏分离原则） |
| K22 | **Workspace 必须按运行时 Sk 分配 + 槽轮转**，禁止按 Sk_max 静态预留：`mm1ResGm`（B*Hq*Bq*Sk*sizeof(float)）单块在 Sk_max=32768 时可达 384 MB。正确做法：Host 暴露 `GetXxxWorkspaceSize(...)` API 按运行时 Sk 计算，slot 数 = `PRELOAD_TASK_CACHE_SIZE`（=3）。Caller 负责按返回 size 分配 workspace。实测：Sk=8192 单核约 5 MB |
| K23 | **输入 shape 泛化 vs 内部基本块的边界**：用户输入 shape (B, Sq, Sk, Hq, Hkv, D) 应**泛化不限上限**（D 由 K24 streaming 自适应；bf16 路径走 K14b Cube 直通 bf16，accumulator 走 fp32，实际精度上界以实测为准），仅做合法性校验（Hkv≠0、Hq%Hkv==0、D 为支持档位等）；**Host Tiling 内部基本块**（mPerTaskMax / mBaseSize / s2BaseSize）仍按模板 6 决策。**反模式**：(a) 校验 B≤256 / Hq≤64 硬上限并拒绝（应只校验非法值）；(b) 让 Bq 跟 Sq 浮动到比 mPerTaskMax 更大 |

### F. 跨芯片可移植

| # | 约束 |
|---|------|
| K19 | **核数、L1/L0/UB 容量必须通过 PlatformAscendC 运行时查询**，禁止硬编码。A3→A5 移植时这些值变化 |

### G. D 维度调试（A2 关键点）

| # | 约束 |
|---|------|
| K27 | **A2 平台 V LoadData2D `ifTranspose=true` 在 D ≥ 256 风险及修复路径**（GQA Round 3-3b 重评估 + Round 4-A3 治本验证）：早期方法论曾断言 "D ≥ 256 必触发 L0B read/write conflict 程序崩溃，host V 预转置为唯一可靠路径"，**该结论已被推翻**——GQA 重评估通过 A2 official sample（mmad_unitflag.asc / fixpipe_l0c2gm.asc 等 N=256 + half + ifTranspose=true 已 PASS）发现 HW conflict 更可能根因是参数公式错位 + 多 K-pass 同步缺失，而非 HW 硬限制。<br><br>**⚠️ 参考实现选型反模式（GQA Round 3 浪费 1 整轮的教训）**：A2 ops-transformer 中 `fia_block_cube_nonquant*.h` 系列**不是同质**，选错文件会得出错误的 D 上限假设：<br>- ❌ `fia_block_cube_nonquant_gqa.h`：**MLA 子族专用**，文件头注释明确 "V dim Dn ≤ 128"（这是 MLA NoPE 部分的架构约束，不是通用 GQA 的 D 上限）。`mm2LoadDataBToL0Params.repeatTimes = headDim/16` 全量一次加载假定 D ≤ 128，D > 128 时 N-split 会触发 L0B read/write conflict<br>- ✅ `fia_block_cube_nonquant.h`：**通用 GQA**，文件头注释 "support all headDim and M"。`ComputeMm2` 主循环为 N_SPLIT_SIZE=128 + K_BASE=128 + M_SPLIT_SIZE 三层切分（L1006-1046），`LoadBToL0` 按 K-fractal 外层循环 + N 方向 fractal 数 ≤ 128（L879-892），支持任意 headDim<br>**辨识标志**：读文件头注释 + 跳到 ComputeMm2 看是否有 N-split 外层循环（有=通用版；没有=MLA/特化版，D 受限）<br><br>**修复路径（按收益从高到低排序）**：<br>(a) **首选**：按 [`cube_matmul_pattern.md` 「正确参数公式」](./cube_matmul_pattern.md) + 通用版 `fia_block_cube_nonquant.h` L879-892 重写 V LoadData2D：外层 K-fractal 循环（`kLoop = kActSizeAlign / 16`），每次 `repeatTimes = Align(nDealSize, 16) / 16`（N 方向 fractal 数 ≤ 8），`srcStride = Align(kDealSize, 16) / 16`（单位 = BLOCK_CUBE 元素分形数，**不是字节、不是 C0_SIZE**），`ifTranspose = true`。N-split 外层支持 D > 128。性能影响 0，C9 合规<br>(b) **多 K-pass 同步必备**（K32 强化）：D > K_BASE 触发 K-axis 多 pass 时，**必须配合 K32 治本配方**（K-pass for 循环起始 PIPE_ALL + L0A/L0B M_MTE1 同步），否则 race 暴露为 silent zero。注意：(a) 修对了公式但漏了 K32 同步，仍会 D > 128 silent zero<br>(c) **兜底**：切换 `LoadDataWithTranspose<T>` + `LoadData2dTransposeParams`（A2 平台白名单 half / bfloat16_t）<br>(d) **次兜底**：device 端 V 转置 vector kernel（主 kernel 启动前调起 AIV V 转置子 kernel 写 V_t workspace，C2 走 `ifTranspose=false` 加载 V_t）。代价：多一段 AIV kernel + B×Hkv×D×Sk×elemSize workspace。**⚠️ 未经实测**：当前 skill 系列尚无算子落地此路径，仅作 (a)/(b)/(c) 失败时的理论备选<br>(e) **最后兜底**：放弃 Cube P@V，改用 Vector 端做 P@V（性能塌陷）<br><br>**禁止路径**：<br>- Host CPU V 预转置：违反 `workflows/development-guide.md §1.4` / `CLAUDE.md C9`「禁止 Host 侧对算子输入做预处理」，PyTorch 集成阻塞，不可用<br>- 误参考 MLA 版 `fia_block_cube_nonquant_gqa.h` 然后尝试 N-split：会触发 HW L0B conflict（GQA Round 3 实测 errcode 0x8000004000）<br>- 看到 silent zero 就盲改 LoadData 公式 / 切 API——若加 printf 就 PASS，则是同步问题（K32），不是公式问题（详见 §5.1 单 printf 二分定位法） |
| K28 | **A2 平台 D 维度 MVP→上限的逐档打开**：D=128 通过后，必须在 §2.2 [4] 三级流水通过后立即打开 D=256，再打开 D=用户上限。**禁止**只测 D=128 就交付 D=用户上限。详见 §2.2.1 D 维度扩展专章。 |

### I. 结构性 race 模式（GQA 治本修复沉淀）

K29 / K30 是 FA references 阶段 1 更新中新增的结构性约束，来源于 GQA 算子治本修复中沉淀的两类模式（V1/V2 chunk loop 对称、task slot vs loop slot 语义分离）。这两条与具体子族无关，所有 FA 类算子必须满足。

| # | 约束 |
|---|------|
| K29 | **V1/V2 chunk loop 对称 — streaming UB inputQue 容量约束**。<br>**问题**：当 `mEff × cols × sizeof(elem) > inputQue 单槽容量` 时，单次 `DataCopy` 会溢出 UB，破坏邻接 buffer。<br>**切分公式**：`mSplit = inputQueSlotBytes / (cols × sizeof(elem))`。例：`inputQueSlotBytes = 32 KB, cols = 128, elem = float (4B)` → `mSplit = 64 rows`。<br>**V1 chunk loop 模板（伪代码）**：<br>`for (chunkRowStart = 0; chunkRowStart < mEff; chunkRowStart += mSplit) { chunkRows = min(mSplit, mEff - chunkRowStart); AllocTensor + DataCopy(chunkRows × cols) + Muls + [CausalMask] + Softmax + Cast + DataCopy out }`<br>**V1 与 V2 对称要求**：<br>- V2 已有 chunk loop（patterns/模板 7），V1 此前缺失 → 必须对称补全<br>- 切分公式相同（`mSplit = inputQueSlotBytes / (cols × sizeof(elem))`）<br>- softmax stat slot 偏移按 `chunkRowStart × FLOAT_BLOCK` 映射<br>- `SoftMaxShapeInfo.srcM = chunkRows`（不是 mEff）<br>- causal mask 行索引按 chunk 范围内的 task-local 行映射<br>**踩坑警告**：一次性 `DataCopy` 大块（`mEff × cols × 4B > 32KB`）在 standalone 小用例可能蒙混过关（恰好落在邻接 buffer），但 multi-task 时被并发 task 覆写 → 表现为"奇/偶 task FAIL"。这种 bug 的最小复现需要 `mEff × cols × sizeof(float) > inputQue 单槽 + tasksPerCore > 1` |
| K30 | **task slot vs loop slot 语义分离 — 跨阶段握手 buffer 与跨 s2 状态 buffer 的 slot 算式区分**。<br>**问题**：FA 三级流水（C1→V1→C2→V2）中，loop body 内 C1(loop k+1) 与 V1(loop k) 在同一 `ExecuteTask iter` 并行执行；如果 slot 算式选错，AIC 会在 AIV 读取前覆写同槽数据 → cross-loop race。<br>**Slot 语义分离**：<br>- **task-level slot**：跨 s2 块需要在线累积的状态（softmax max/sum/exp）<br>  - 公式：`taskSlot = info.taskIdx % PRELOAD_NUM`<br>  - 作用：task 内 s2 顺序累积，task 间互不干扰<br>  - 涉及 buffer：`softmaxMaxBuf` / `softmaxSumBuf` / `softmaxExpBuf`<br>- **loop-level slot**：跨 stage 的握手 buffer（C1 写 → V1 读 / V1 写 → C2 读 / C2 写 → V2 读）<br>  - 公式：`loopSlot = (uint32_t)info.loop % PRELOAD_NUM`<br>  - 作用：相邻 loop 错开物理位置，避免 C1 写后续 loop 时覆盖前 loop 的 V1 读取<br>  - 涉及 buffer：`mm1ResGm` / `vec1ResGm` / `mm2ResGm` / L1 QP/KV slot<br>**误用症状**：<br>- 用 `taskSlot` 替代 `loopSlot`：表现为 multi-s2 块在 s2N≥3 时精度漂移<br>- 用 `loopSlot` 替代 `taskSlot`：表现为 s2 累积状态错乱（max/sum 跨 task 串扰）<br>**最小复现条件（task slot vs loop slot 错用导致的 race）**：single task + multi s2 块（s2N ≥ 3），或 multi task per core + multi s2 块。<br>**排查清单**：<br>- 所有跨 stage handshake buffer（`mm1Res` / `vec1Res` / `mm2Res` / L1 QP/KV）必须用 `loopSlot`<br>- 所有跨 s2 累积状态（softmax max/sum/exp）必须用 `taskSlot`<br>- 二者不能混用，亦不能用单一 slot 公式覆盖所有 buffer |

### H. FA 子族扩展（MLA / FlashDecoding / 量化路径）

K31 系列是 FA 子族扩展占位项。本节给指针，**实现细节不在本 methodology 展开**；子族选型与 Tiling 决策见 [`patterns.md §10`](../../../ascendc-tiling-design/references/flashattention/patterns.md)。

> 历史命名：本节早期称为 K29 系列（K29-MLA/K29-FD/K29-Quant）；FA references 阶段 1 更新中 K29/K30 被新内容占用（§3.I 结构性 race），子族扩展统一改用 K31-* 前缀。

| # | 约束 |
|---|------|
| K31-MLA | **MLA 子族扩展点**：(a) `kvHeadNum=1` 强制，所有 KV 压缩为 1 个 latent vector；(b) Vec 端在 V1 之后增加 `AmlaVecCompute` + `ProcessAmlaNupdate` 两步 latent absorption 计算；(c) Cube 端需 int32 中间 workspace（`mm2ResInt32Gm` 段），float 精度不足；(d) L1 rotation 必须扩到 QP=4/KV=3 槽（K25b）；(e) SoftmaxFlashV2 模板加 `SOFTMAX_WITH_BRC` flag。**禁止**：在 MLA 算子里复用 FA / GQA 的 `cube_service.h` / `vector_service.h`，必须各自分文件 |
| K31-FD | **FlashDecoding 子族扩展点**：(a) 仅适用 Sq=1 纯 decode 且 Sk 极大（> 2K）+ 核数富余场景；(b) **不走 Cube**(无 Mmad/Fixpipe，去掉 cube_service.h)；(c) `TaskInfo`（4 字段）替代 `RunInfo`（23 字段），任务结构本质不同；(d) Workspace 增加 `accumOutGm + lseMaxFdGm + lseSumFdGm` 三段，存 partial reduce；(e) `ComputeScaleValue` 替代 `SoftmaxFlashV2`（无 stateful softmax，每个 KV chunk 独立计算）；(f) 新增 4 个 sync flag（`SYNC_LSE_MAX_SUM_BUF1/2`, `SYNC_MM2RES_BUF1/2`, `SYNC_FDOUTPUT`, `SYNC_LSEOUTPUT`）替换标准 6 flag |
| K31-Quant | **量化路径扩展点占位**：(a) post-quant int8 输出路径所有变体共用 logic；(b) batch padding 用 left-padding sizes per batch；(c) per-channel scale 在 Fixpipe 后整合。当前 skill 实测算子全部为非量化，本约束作为**占位**，落地第一个量化 FA 类算子时再细化（蒸馏纪律：跨算子可复用前不固化具体规则） |
| K32 | **A2 平台 `__mix__(1,2)` 多 K-pass Mmad 治本配方**（Round 4-A/4-A3 GQA 验证，治本范围由 24 个二分实验确定）：<br>**适用范围**：A2 dav-2201 平台 `__mix__(1,2)` 模式下 Cube 多 K-pass Mmad 循环（典型场景：D > K_BASE 触发 K-axis 分块，K-pass ≥ 2）。<br>**A2 EVENT_ID 资源限制**：只支持 EVENT_ID0-3。通用 FA 同步模型（4 L1 + 2 L0AB + 2 L0C = 8 EVENT_ID）**不可直接移植**，单 slot L0A/B/C 时建议只用 EVENT_ID0。<br><br>**治本配方（缺一即 silent zero 或部分错误）**：<br>1. **K-pass for 循环最起始位置插入 `PipeBarrier<PIPE_ALL>()`**（充分条件，Round 4-A3 二分定位）— A2 dav-2201 cube 核多 K-pass 间存在隐式核内 pipeline 状态污染，单/多 pipe barrier 组合（PIPE_MTE1 / PIPE_M / PIPE_FIX / PIPE_S 等任意单条或 2/3/4 条串联）均**不能等价替代** PIPE_ALL，**仅 PIPE_ALL 整核 drain 可治**<br>2. **K-pass 间 L0A/L0B `SetFlag/WaitFlag<HardEvent::M_MTE1>+<MTE1_M>` 配对**（必要条件，保护单 slot L0A/L0B 跨 pass read-after-write）<br><br>**完整配方**：<br>```cpp<br>SetFlag<M_MTE1>(EVENT_ID0);            // pre-arm 第 1 个 pass 的 Wait 配对<br>for (k = 0; k < kTotal; k += K_BASE) {<br>  AscendC::PipeBarrier<PIPE_ALL>();    // 【充分条件】A2 cube 核 K-pass 间隐式状态 drain<br>  WaitFlag<M_MTE1>(EVENT_ID0);         // 等上一 pass Mmad 读完 L0A/L0B<br>  LoadData2D Q/K → L0A/L0B<br>  SetFlag<MTE1_M>(EVENT_ID0); WaitFlag<MTE1_M>(EVENT_ID0);  // MTE1 → M<br>  Mmad; PipeBarrier<PIPE_M>;<br>  SetFlag<M_MTE1>(EVENT_ID0);          // 释放 L0A/L0B<br>}<br>WaitFlag<M_MTE1>(EVENT_ID0);           // 末尾配对最后一次 SetFlag<br>```<br><br>**位置敏感性**（Round 4-A3 关键发现）：PIPE_ALL **必须放在 K-pass for 循环起始**，放到 ComputeMm1 末尾（Fixpipe 之后 / CrossCoreSetFlag<PIPE_FIX>(SYNC_C1_V1) 之前）**无效**——`CrossCoreSetFlag<...,PIPE_FIX>` 本身已含 PIPE_FIX drain 语义，但治本要 drain 的是 K-pass 之间的核内状态，位置错则失效。<br><br>**易掩盖陷阱**：D ≤ K_BASE（典型 D=128, K_BASE=128）时 K-pass=1，单次循环无 race，掩盖此 bug；D > K_BASE（典型 D ∈ {192, 256, 512}, K-pass ≥ 2）时暴露为 **silent zero** 或部分输出错误。**最小复现条件**：D > K_BASE + 单 task 单 s2 即可（不需多核多 task）。<br><br>**性能开销**：每 K-pass 一次 PIPE_ALL，D=512 时 4 次。GQA 实测占总 Task Duration < 1%（S2 ~0.5%，S6 ~0.5%）。<br><br>**反模式与诊断信号**：<br>- 仅用 `PipeBarrier<PIPE_ALL>` 兜底但**位置在同 pass 内 LoadData→Mmad 之间**——不跨 K-pass 同步，效果与无相同<br>- 仅用 `SetFlag/WaitFlag<M_MTE1>` 而不加 K-pass 起始 PIPE_ALL——只能保护 L0A/L0B race，不能 drain 隐式状态<br>- 尝试 `LoadDataWithTranspose` 替换 `LoadData2D` / 改 N-split 公式来"绕过 HW 冲突"——若实测加 printf 就 PASS、不加就 FAIL，则是同步问题不是 HW/公式问题（详见 §5.1 单 printf 二分定位法）<br><br>**EVENT_ID 复用建议**（A2 资源限制下）：(a) 单 slot L0A/B/C 时只用 EVENT_ID0（不做 L0 ping-pong）；(b) 跨函数 EVENT_ID 链如果必须用，先单独验证 `AllocEventID()` 在 `__mix__` 模式下 AIC/AIV 端是否需要协同 pre-arm（GQA Round 4-A2 实测：仅 AIC pre-arm 导致 kernel hang）。 |
| K33 | **AIV0/AIV1 双核 M-split 并行**（Round 4-B GQA 验证；FIA `SetMSplitInfo` 同款模式）：<br>**适用范围**：`__mix__(1, 2)` 双 AIV 模式下，Vector 路径（ComputeVec1 + ProcessVec2）。<br>**问题**：若 ComputeVec1/ProcessVec2 仅由 AIV0 执行（AIV1 只参与 `CrossCoreSetFlag<FIA_SYNC_MODE2>` 双 set），AIV1 vec_ratio 仅 0.03%（GQA 实测），第二个 AIV 计算资源完全浪费。<br>**治本配方**（参考 [`ops-transformer-0507/.../fia_block_vec_nonquant.h::SetMSplitInfo`](https://...) L382-399）：<br>```cpp<br>struct VecMSplit { uint32_t vecStartM; uint32_t vecDealM; };<br>VecMSplit ComputeMSplit(uint32_t mEff) {<br>  VecMSplit sp{};<br>  if (mEff <= 16) {                              // 太小不切：AIV0 处理全部，AIV1 早返回<br>    sp.vecDealM = mEff;<br>  } else {<br>    sp.vecDealM = ((mEff + 15) / 16 + 1) / 2 * 16; // 对半向下 16 对齐<br>  }<br>  sp.vecStartM = 0;<br>  if (GetBlockIdx() % 2 == 1) {                  // AIV1<br>    sp.vecStartM = sp.vecDealM;<br>    sp.vecDealM = mEff - sp.vecDealM;<br>  }<br>  return sp;<br>}<br><br>// ComputeVec1/ProcessVec2 入口：<br>auto sp = ComputeMSplit(info.mEff);<br>if (sp.vecDealM == 0) return;                   // mEff ≤ 16 时 AIV1 早返回<br>const uint32_t mStartLocal = sp.vecStartM;<br>const uint32_t mEndLocal   = sp.vecStartM + sp.vecDealM;<br>// chunk loop 起始改为 mStartLocal，结束为 mEndLocal（替代原 0..mEff）<br>```<br><br>**关键不变量**：<br>- **chunkRowStart 必须为绝对行索引**：`chunkRowStart = mStartLocal + i * mSplit`，下游 mm1ResGm / vec1ResGm / outGm 偏移均按 chunkRowStart 计算，两个 AIV 自然写不同行段无 race<br>- **softmax stat buffer（max/sum/expMax）自然按段隔离**：原 `taskSlot × mPerTaskMax × FLOAT_BLOCK + chunkRowStart × FLOAT_BLOCK` 公式不需改动，AIV0 写 [0, vecDealM) 段，AIV1 写 [vecDealM, mEff) 段<br>- **AIC↔AIV CrossCoreSetFlag mode=2 双 set 必须保留**：删除"仅 AIV0 执行"判断后，两个 AIV 都执行实际计算同时都执行 `CrossCoreSetFlag<FIA_SYNC_MODE2>`，AIC `CrossCoreWaitFlag` 才会 unblock<br>- **mEff ≤ 16 不切**：保证下层 chunk 起始地址 32B 对齐 + 避免 AIV1 段长度为 0<br><br>**性能收益（GQA 实测）**：<br>- AIV1 vec_ratio：0.03% → 30.6%（约 1000x 改善）<br>- S2 GQA typical: 89us → 64us (**1.39x**)<br>- S3 Causal: 577us → 281us (**2.05x**)<br>- S4 BF16: 91us → 67us (**1.35x**)<br>- S7 Decode (Sq=1, mEff=8 ≤ 16): 持平（设计上 mEff ≤ 16 不切）<br>- AIC scalar_wait_id8: 33-92% 大幅下降（vector bound 不再是瓶颈）<br><br>**反模式**：<br>- AIV1 永远只参与 `CrossCoreSetFlag` 双 set 不做计算——AIV1 vec_ratio < 0.1% 是明确信号<br>- 切分粒度不按 16 行对齐——下层 chunk DataCopy 起始地址不 32B 对齐<br>- 用同一 stat buffer 段 + AIV 写入冲突 — 实际不会发生（两个 AIV 物理 UB 独立 + chunkRowStart 偏移自然分段） |

> 选型规则：DESIGN.md §架构选型 必须显式声明 FA 子族（默认 FA/GQA、或 MLA、或 FlashDecoding、或量化），后续 Tiling 决策与 Workspace 公式按所选子族对应 K31 条目实施；禁止子族混用。

### J. A5 平台差异（DAV_3510 / Ascend 950PR/950DT）

> 本节专门收录 A5 平台（DAV_3510）与 A2/A3 (DAV_2201) 的关键 API 差异，避免在 A5 上误用 A2/A3 同步范式踩坑。GQA Phase 1 R7 工件根因即 K34 未识别，Round 1/2 在错误的 hardevent 二分路径上浪费 2 轮才靠 K34 治本（Round 3）。新算子在 A5 平台开发前必读本节。

| # | 约束 |
|---|------|
| K34 | **A5 (DAV_3510) cross-core sync 与 A2/A3 (DAV_2201) flagId 映射差异**（GQA Round 3 实测 + A5 文档证据链）：<br><br>**A5 新增 mode=4**（仅 Ascend 950PR/950DT 支持）：AIV0/AIV1 可**单独**触发 AIC 等待。A2/A3 不存在 mode=4。<br><br>**A5 mode=2 flagId 映射偏移**（与 A2/A3 不同）：<br>| 发起方 | 发起 flagId | 接收 flagId（接收方） |<br>|---|---|---|<br>| AIV0 → AIC | 0-10 | AIC: 0-10 |<br>| AIV1 → AIC | 0-10 | AIC: **16-26** ⚠️ |<br>| AIC → AIV0 | 0-10 | AIV0: 0-10 |<br>| AIC → AIV1 | **16-26** ⚠️ | AIV1: 0-10 |<br><br>**推荐**：A5 mix kernel 优先用 **mode=4**（AIV1 早返回 + AIC↔AIV0 独立 set/wait）比 mode=2 双发更简洁、无额外 PIPE_FIX 开销。<br><br>**A5 mode=4 标准模板**（GQA Phase 1 R3 验证）：<br>```cpp<br>// AIC ↔ AIV0 独立同步（mode=4）<br>if (g_coreType == AscendC::AIC) {<br>  // ... ComputeMm1 ...<br>  AscendC::CrossCoreSetFlag<4, PIPE_FIX>(SYNC_C1_V1);    // 通知 AIV0<br>  AscendC::CrossCoreWaitFlag<4, PIPE_MTE2>(SYNC_V1_C2);  // 等 AIV0<br>}<br>if (g_coreType == AscendC::AIV) {<br>  if (AscendC::GetBlockIdx() % 2 == 1) return;           // AIV1 早返回<br>  AscendC::CrossCoreWaitFlag<4, PIPE_MTE2>(SYNC_C1_V1);  // 等 AIC<br>  // ... ComputeVec1 ...<br>  AscendC::CrossCoreSetFlag<4, PIPE_MTE3>(SYNC_V1_C2);   // 通知 AIC<br>}<br>```<br><br>**反模式**：<br>- 照搬 A2/A3 mode=2 单次 `SetFlag<2, PIPE_FIX>(8)` 调用 → AIC 发起的 flag 只到 AIV0，AIV1 永远收不到 → AIV1 silent zero（GQA R7 工件根因）<br>- 误以为 mode=2 是"广播到两个 AIV"——A5 上**不是**，AIV1 必须用 flagId 16-26<br>- 用 `AscendC::printf` 充当隐式 cross-core sync（GQA R7 工件副作用，见 K36）<br><br>**官方范式**：`asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/matmul_s4_950/matmul_s4.asc:124-161`（A5 mix kernel mode=4）<br><br>**文档证据**：`asc-devkit/docs/api/SIMD-API/基础API/同步控制/核间同步/CrossCoreSetFlag(ISASI).md` 表 2 + `跨代迁移兼容性指南/3510架构迁移指导/2201到3510架构变更.md:60` |
| K35 | **HardEvent 跨核约束（mix kernel 易错点）**：<br><br>`PIPE_FIX` 仅存在于 **AIC**（L0C→GM Fixpipe 流水）。AIV 端流水仅有 **PIPE_V / PIPE_MTE2 / PIPE_MTE3 / PIPE_S**，**不含 PIPE_FIX**。<br><br>因此 HardEvent::**FIX_MTE2 / FIX_M / M_FIX** 等"FIX_*"系列在 AIV 端**无效**，`WaitFlag<HardEvent::FIX_MTE2>` 永远不会触发 → 死锁。<br><br>**正确做法**：AIC Fixpipe → AIV DataCopy 走 `CrossCoreSetFlag<2或4, PIPE_FIX>` + `CrossCoreWaitFlag<2或4, PIPE_MTE2>` 跨核同步（K34），**不要**在 AIV 端加 FIX_MTE2 hardevent。<br><br>**反模式**：GQA Round 1 曾误推荐"ProcessVec2 入口加 `SetFlag<HardEvent::FIX_MTE2>` / `WaitFlag<HardEvent::FIX_MTE2>`"作为 R7 工件的 hardevent 治本路径，导致 60s timeout 死锁 — 因为 AIV 无 PIPE_FIX，wait 永不触发。<br><br>**文档证据**：`asc-devkit/docs/guide/编程指南/高级编程/硬件实现/架构规格/同步控制简介.md:49` (PIPE_FIX 仅 AIC) + `:63-67` (AIV 流水列表) |
| K36 | **`AscendC::printf` 在 A5 mix kernel 内的隐式调度副作用**（GQA R7 实测 + 官方文档自承）：<br><br>`AscendC::printf` 走 PIPE_S syscall，包含 **GM coherent 屏障 + scalar pipe drain** 副作用。A5 mix kernel 的 cross-core 路径下，printf 凑巧能让 AIC Fixpipe→GM 写入对 AIV 可见。<br><br>**症状**：调试期插入的 `AscendC::printf` 移除后 silent zero / hang，但加回去就 PASS。GQA Round 1 即此现象，曾被误判为"必须保留 printf 作为 production 同步"。<br><br>**真根因**：cross-core sync 配置错误（K34 mode=2 vs mode=4 flagId 映射），不是 printf 真的不可移除。<br><br>**正确治本**（GQA Round 3 验证）：<br>- 切换到 mode=4 cross-core sync（K34 标准模板）+ AIV1 早返回<br>- 用 `CrossCoreSetFlag<4, PIPE_FIX>` + `CrossCoreWaitFlag<4, PIPE_MTE2>` 替代 printf 隐式 GM 屏障<br>- 完整移除 `[DBG-MVP] AscendC::printf` 调试日志后 T1 仍 PASS（GQA Round 3 实测 max_diff=1.53e-5 fp16 ULP）<br><br>**反模式**：<br>- 把 `AscendC::printf` 当作 cross-core sync 的隐式替代留在 production 代码中（违反 K36；调试用途）<br>- 用 `PipeBarrier<PIPE_ALL>` 替代 printf：A5 mix kernel 上实测**不等价**（GQA Round 2 H1-H4 二分 24 个组合全部死锁，仅 printf 本身有效）<br>- 在 AIV 端加 `HardEvent::FIX_MTE2` 替代 printf：见 K35（AIV 无 PIPE_FIX）<br><br>**文档证据**：`asc-devkit/docs/api/context/AscendC::printf.md` 自承"对计算结果有副作用，仅调试用途" |

> A5 平台开发起点（新增）：除标准 §2.0 开发起点外，建议先编译运行 `asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/matmul_s4_950/matmul_s4.asc`（mode=4 同步范式）+ `pattern_transformation/pattern_transformation.asc`（LoadData2DParamsV2 字段，参见 cube_matmul_pattern.md A5 V2 章节），确认 A5 mix kernel 基座可用后再嫁接 GQA 主体逻辑。

> 以下模板全部来自已通过全场景回归的 GQA 实现（fp16/bf16 × causal/non-causal × 多核 × 多s2块）。

### 模板 0：TilingData 结构体 + Buffer 初始化（**Streaming 模式**）

K19：所有硬件容量由 Host 侧 `PlatformAscendC` 查询后传入 TilingData。
K24：UB 用固定大小 ping-pong buffer，O_acc 存 GM workspace。

```cpp
// ==================== 编译期常量 ====================
static constexpr uint32_t PRELOAD_NUM = 2;              // Cube↔Vec 握手槽（mm1/mm2 用）
static constexpr uint32_t PRELOAD_TASK_CACHE_SIZE = 3;  // V2 自读自写 vec2ResGm 槽（K24b）
static constexpr uint32_t BUFFER_SIZE_BYTE_32K = 32 * 1024;
static constexpr uint32_t BYTE_BLOCK = 16;
static constexpr uint32_t FLOAT_BLOCK = 8;
static constexpr uint32_t HALF_BLOCK = 16;

// ==================== Host 侧硬件查询（K19） ====================
// platform_ascendc::PlatformAscendC plaf(ascendcPlatform);
// plaf.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
// plaf.GetCoreMemSize(platform_ascendc::CoreMemType::L1, l1Size);
// plaf.GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, l0bSize);
// uint32_t aicNum = plaf.GetCoreNumAic();
// 写入 TilingData 传递给 Kernel。

// ==================== TilingData（Host → Kernel） ====================
struct FaTilingData {
    uint32_t batchSize, qHeadNum, kvHeadNum, gSize;
    uint32_t qSeqSize, kvSeqSize, headDim, headDimAlign;
    uint32_t mBaseSize, s2BaseSize, s2BaseAlign;       // 模板 6 决策
    uint32_t mPerTaskMax, gMaxPerTask, gBlocksPerKvHead, gS1BlocksPerHead;
    uint32_t usedCoreNum, totalTasks, tasksPerCore;
    uint32_t mm1ResSlotSize, mm2ResSlotSize;           // PRELOAD_NUM 槽
    uint32_t bmm2ResSlotElems;                         // = mPerTaskMax * D_align（K24b vec2ResGm 单槽元素数）
    uint64_t totalWorkspaceSize;                       // 含 vec2ResGm 区段（K22 + K24）
    float scaleValue;
    uint32_t causalMaskFlag;
    uint32_t ubSize, l1Size, l0bSize, aicCoreNum;      // K19 硬件容量
    uint8_t softmaxTilingData[128];                    // SoftmaxFlashV2 Host Tiling
};

// ==================== AIC L1/L0 Buffer（与 D 解耦，走 K25 k-axis 分块 + K25a L1 分块） ====================
// L1 buffer 验算（K25a）：
//   perSlotElems = L1_QP_SIZE / PRELOAD_NUM / sizeof(Q_T)
//   若 mPerTaskMax × D > perSlotElems → M 轴 L1 分块（只搬 M_BASE 行到 L1，参见 K25a）
// 扩容配置 (D≥512 已验证)：
//   L1_QP_SIZE = 128 KB × 2 槽  → per-slot = 128 KB → m=128,D=128 时 Q=32KB < 128KB ✅
//   L1_KV_SIZE = 128 KB × 2 槽  → K/V per-slot = 128 KB
//   K_BASE = 128, M_BASE = 128   → L0A=128×128×2=32KB, L0B=128×128×2=32KB（ping-pong ×2 = 64KB）
// 精简默认配置（D≤256 安全）：
//   L1_QP_SIZE = 64 KB × 2 槽   → per-slot = 32 KB  → m=64,D=128 时 Q=16KB < 32KB ✅
//   L1_KV_SIZE = 64 KB           → K/V 全量
//   K_BASE = 256, M_BASE = 64    → L0A=64×256×2=32KB, L0B=256×64×2=32KB
//   ⚠ D≥512 时 mPad×D×sizeof(Q_T) 可能 > per-slot → 必须切到 M 轴 L1 分块
//
// K25：D 切成 ceil(D/K_BASE) 个 Mmad，cmatrixInitVal=(k==0) 累加。
//      L0 容量与 D 解耦——D=1024 同样跑得通（前提：L1 已做 M/K 分块，K25a）。
// K25a：L1 级 M/K 双轴分块——Nd2Nz 不搬全 Q，只搬 M_BASE 行 × D 列到 L1，L0 再从 L1 读 M_BASE×K_BASE 块。

// ==================== AIV UB Buffer（与 D 解耦，走 K24 streaming） ====================
// inputQue:    BUFFER_SIZE_BYTE_32K × 2 (depth=2，K24a 必备)
// outputQue:   BUFFER_SIZE_BYTE_32K × 1
// tmpBuf:      BUFFER_SIZE_BYTE_32K（chunk 工作区）
// softmaxMax:  mPerTaskMax × FLOAT_BLOCK × sizeof(float) × PRELOAD_NUM
// softmaxSum:  mPerTaskMax × FLOAT_BLOCK × sizeof(float) × PRELOAD_NUM
// softmaxExp:  mPerTaskMax × HALF_BLOCK  × sizeof(half)  × PRELOAD_NUM
// softmaxTmp:  GetSoftMaxFlashV2MaxTmpSize(...)
// causalMask:  mSplitSize × s2BaseAlign × sizeof(half)（causal 时，#ifdef 屏蔽）
//
// UB 总和 ≈ 134 KB（与 D 完全无关，K24 streaming 默认值）。
// ⚠️ 不要分配 oAccUbBuf_ / oAccPrevBuf_ / pvUb / sumBcastBuf_（这些是朴素模式遗留，K24c 反模式）。
// ⚠️ O_acc 存 vec2ResGm（GM workspace），跨 chunk/跨 S2 通过 inputQue 流转。

// ==================== GM Workspace（K22 运行时按 Sk 分配） ====================
// per-core layout（usedCoreNum 个 core 各自一份）:
// mm1ResGm:    mm1ResSlotSize  × PRELOAD_NUM
// vec1ResGm:   mm1ResSlotSize  × PRELOAD_NUM           (P 缓存)
// mm2ResGm:    mm2ResSlotSize  × PRELOAD_NUM           (PV 缓存)
// vec2ResGm:   bmm2ResSlotElems × sizeof(float) × PRELOAD_TASK_CACHE_SIZE  (K24b 槽数=3)
// bf16 路径不需要任何额外 V workspace（Cube 直通 bf16，K14b）

// ==================== AIC TBuf 声明 ====================
// K19 强制：Load2D 仅支持 A1→A2 和 B1→B2 通路（cube_matmul_pattern.md C1）。
// Q/P → A1→L0A，K/V → B1→L0B。放错端口 → L0B 全零。
AscendC::TBuf<AscendC::TPosition::A1>  qpBufL1_;
AscendC::TBuf<AscendC::TPosition::B1>  kvBufL1_;
AscendC::TBuf<AscendC::TPosition::A2>  l0aBuf_;
AscendC::TBuf<AscendC::TPosition::B2>  l0bBuf_;
AscendC::TBuf<AscendC::TPosition::CO1> l0cBuf_;

// ==================== AIV TBuf/TQue 声明 ====================
AscendC::TQue<AscendC::QuePosition::VECIN, 2>  inputQue_;   // ⚠️ depth=2（K24a）
AscendC::TQue<AscendC::QuePosition::VECOUT, 1> outputQue_;
AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuf_;
AscendC::TBuf<AscendC::TPosition::VECCALC> softmaxMaxBuf_, softmaxSumBuf_, softmaxExpBuf_;
AscendC::TBuf<AscendC::TPosition::VECCALC> softmaxTmpBuf_;
#ifdef GQA_ENABLE_CAUSAL
AscendC::TBuf<AscendC::TPosition::VECCALC> causalMaskBuf_;  // K16
#endif
// ⚠️ 没有 oAccUbBuf_ / oAccPrevBuf_ / pvUb / sumBcastBuf_——这些 m × D 大 buffer 在 streaming 中不存在
```

### 模板 1：ExecuteTask 节拍编排

**关键**：节拍 3 (V2) 在节拍 2 (V1+C2) 之前执行，避免 V1 覆盖 V2 需要的 softmax state。

```cpp
// 同步链: C1 --SetFlag(C1_V1,PIPE_FIX)--> V1 --SetFlag(V1_C2,PIPE_MTE3)--> C2 --SetFlag(C2_V2,PIPE_FIX)--> V2
// CANN 9.0.0: SetFlag 需要模板参数 <2, PIPE>；WaitFlag 无需模板参数（见 §2.0）

static constexpr uint32_t FIA_SYNC_MODE2 = 2;  // AIC↔AIV 跨核同步
static constexpr uint32_t SYNC_C1_V1 = 7, SYNC_V1_C2 = 8, SYNC_C2_V2 = 9;
static constexpr uint32_t PRELOAD_TASK_CACHE_SIZE = 3;

// 命名约定（K20a）：cache slot 别名按"该轮在哪个节拍执行"语义化命名，
//   禁止用 info0/info1/info2（数字下标与节拍号 1/2/3 错位，易写错）
__aicore__ inline void ExecuteTask(uint64_t loop,
                                    RunInfo extraInfo[PRELOAD_TASK_CACHE_SIZE])
{
    RunInfo& taskC1    = extraInfo[(loop + 0) % PRELOAD_TASK_CACHE_SIZE]; // 本轮 C1
    RunInfo& taskV2    = extraInfo[(loop + 1) % PRELOAD_TASK_CACHE_SIZE]; // 上两轮 V2
    RunInfo& taskV1C2  = extraInfo[(loop + 2) % PRELOAD_TASK_CACHE_SIZE]; // 上一轮 V1+C2

    // ---- 节拍 1: C1（本轮） ----
    if (taskC1.isValid) {
        if ASCEND_IS_AIC {
            ComputeMm1(taskC1);
            CrossCoreSetFlag<FIA_SYNC_MODE2, PIPE_FIX>(SYNC_C1_V1);
        }
    }

    // ---- 节拍 3: V2（上两轮）—— 先于 V1 ----
    if (taskV2.isValid) {
        if ASCEND_IS_AIV {
            CrossCoreWaitFlag(SYNC_C2_V2);
            ComputeVec2(taskV2);
        }
        taskV2.isValid = false;
    }

    // ---- 节拍 2: V1 + C2（上一轮）—— AIV/AIC 并行 ----
    if (taskV1C2.isValid) {
        if ASCEND_IS_AIV {
            CrossCoreWaitFlag(SYNC_C1_V1);
            ComputeVec1(taskV1C2);
            CrossCoreSetFlag<FIA_SYNC_MODE2, PIPE_MTE3>(SYNC_V1_C2);
        }
        if ASCEND_IS_AIC {
            CrossCoreWaitFlag(SYNC_V1_C2);
            ComputeMm2(taskV1C2);
            CrossCoreSetFlag<FIA_SYNC_MODE2, PIPE_FIX>(SYNC_C2_V2);
        }
    }
}
```

主循环驱动（Process 方法中）：

```cpp
uint64_t s2LoopCount = (kvSeqSize + s2BaseSize - 1) / s2BaseSize;
uint64_t totalLoops = (uint64_t)taskCount * s2LoopCount;  // taskCount 不含 s2（I4）
uint64_t totalExecutes = totalLoops + 2;

while (executedCount < totalExecutes) {
    if (createdCount < totalLoops) {
        // s2 从 loop 序号解码，不参与 taskIdx（I4）
        CreateTask(createdCount, taskStart, s2LoopCount, extraInfo);
        createdCount++;
    } else {
        extraInfo[createdCount % PRELOAD_TASK_CACHE_SIZE].isValid = false;
        createdCount++;
    }
    ExecuteTask(executedCount, extraInfo);
    executedCount++;
}
```

### 模板 2：CreateTask — GQA Group 合并任务维度

任务维度 `(batch, kvHead, gS1Block, gBlock)`。同 kvHead 下 `gMaxPerTask` 个 qHead 合并。s2 不参与 taskIdx（I4）。

```cpp
__aicore__ inline void CreateTask(
    uint64_t loop, uint32_t taskStart, uint32_t s2LoopCount,
    RunInfo extraInfo[PRELOAD_TASK_CACHE_SIZE])
{
    RunInfo& info = extraInfo[loop % PRELOAD_TASK_CACHE_SIZE];
    uint32_t s2Cur = (uint32_t)(loop % s2LoopCount);
    uint32_t taskOffset = (uint32_t)(loop / s2LoopCount);
    uint32_t taskIdx = taskStart + taskOffset;

    // 解码: gBlock → gS1Block → kvHead → batch
    uint32_t gBlockIdx = taskIdx % gBlocksPerKvHead_;
    uint32_t tmp0 = taskIdx / gBlocksPerKvHead_;
    uint32_t gS1Block  = tmp0 % gS1BlocksPerHead_;
    uint32_t tmp1 = tmp0 / gS1BlocksPerHead_;
    uint32_t kvHead   = tmp1 % kvHeadNum_;
    uint32_t batch    = tmp1 / kvHeadNum_;

    uint32_t gS1Idx = gS1Block * mBaseSize_;
    uint32_t curBq = MinVal(mBaseSize_, qSeqSize_ - gS1Idx);
    uint32_t qHeadStart = kvHead * gSize_ + gBlockIdx * gMaxPerTask_;
    uint32_t curG = MinVal(gMaxPerTask_, kvHead * gSize_ + gSize_ - qHeadStart);
    uint32_t mEff = curBq * curG;
    uint32_t mPad = AlignUp(mEff, 16);

    uint32_t kjStart = s2Cur * s2BaseSize_;
    uint32_t curBk = MinVal(s2BaseSize_, kvSeqSize_ - kjStart);
    uint32_t curBkAlign = AlignUp(curBk, 16);

    info.taskIdx = taskIdx; info.batch = batch; info.kvHead = kvHead;
    info.qHeadStart = qHeadStart; info.curG = curG;
    info.gS1Idx = gS1Idx; info.s2Idx = s2Cur;
    info.curBq = curBq; info.curBk = curBk; info.curBkAlign = curBkAlign;
    info.mEff = mEff; info.mPad = mPad;
    info.isFirstS2 = (s2Cur == 0);
    info.isLastS2 = (s2Cur + 1 >= s2LoopCount);
    info.isValid = true;
}
```

### 模板 3：BSND Layout GM 偏移计算

Q: [B, Sq, Hq, D] | K,V: [B, Sk, Hkv, D] | Stride 不同。

```cpp
// C1: Q 和 K 的 GM 基地址
uint64_t qRowStride = (uint64_t)qHeadNum_ * headDim_;    // Q: Hq * D
uint64_t kRowStride = (uint64_t)kvHeadNum_ * headDim_;   // K: Hkv * D
uint64_t qBaseOffset = (uint64_t)batch * qSeqSize_ * qRowStride
                     + (uint64_t)gS1Idx * qRowStride
                     + (uint64_t)qHeadStart * headDim_;
uint64_t kBaseOffset = (uint64_t)batch * kvSeqSize_ * kRowStride
                     + (uint64_t)s2Cur * s2BaseSize_ * kRowStride
                     + (uint64_t)kvHead * headDim_;

// C2: V 与 K 同 stride
uint64_t vRowStride = kRowStride;
```

### 模板 4：SoftmaxFlashV2 正确调用

K9/K9a/K9b/K14 完整实现。

```cpp
// ---- ResetStatBuffersForSlot（每个 task 的首个 s2 块前调用） ----
__aicore__ inline void ResetStatBuffersForSlot(uint32_t taskIdx)
{
    uint32_t slotIdx = taskIdx % PRELOAD_NUM;
    uint32_t statOff = slotIdx * mPerTaskMax_ * FLOAT_BLOCK;
    uint32_t expOff  = slotIdx * mPerTaskMax_ * HALF_BLOCK;
    AscendC::Duplicate<float>(softmaxMaxBuf_.Get<float>()[statOff], -INFINITY, mPerTaskMax_ * FLOAT_BLOCK);
    AscendC::Duplicate<float>(softmaxSumBuf_.Get<float>()[statOff], 0.0f, mPerTaskMax_ * FLOAT_BLOCK);
    AscendC::Duplicate<half>(softmaxExpBuf_.Get<half>()[expOff], 1.0h, mPerTaskMax_ * HALF_BLOCK);
}

// ---- SoftmaxFlashV2 调用（ComputeVec1 中） ----
AscendC::SoftMaxShapeInfo shape;
shape.srcM = mEff;          // 有效 Q 行数（含 group 合并）
shape.srcK = curBkAlign;    // src K 宽度（对齐后）
shape.oriSrcM = mEff;
shape.oriSrcK = curBk;      // 有效 K 宽度（对齐前！按此做 padding 感知）

if (isFirstS2) {
    AscendC::SoftmaxFlashV2<half, false, false, false>(
        sHalf, sumT, maxT, sHalf, expT, sumT, maxT, tmp, softmaxTiling, shape);
} else {
    AscendC::SoftmaxFlashV2<half, true, false, false>(
        sHalf, sumT, maxT, sHalf, expT, sumT, maxT, tmp, softmaxTiling, shape);
}
```

### 模板 5：V2 数学结构（概念性）

> ⚠️ V2 的**实际实现**走 streaming chunk loop（见模板 7）；本节只列数学结构供理解。

每个 S2 循环对每个 chunk 行做：
- **isFirstS2**：直接 `O_acc_chunk = PV_chunk`
- **非首块**：`O_acc_chunk = O_acc_prev_chunk * exp(m_old - m_new) + PV_chunk`
  - 实现：先从 `vec2ResGm` 读 `O_acc_prev_chunk` → per-row Mul（`BinaryRepeatParams.src1BlkStride=0`，K11） → Add
- **isLastS2**：`out_chunk = O_acc_chunk / sum_new`
  - 实现：单步 `Div<float>`（K11a），sum 广播用 `BinaryRepeatParams.src1RepStride=1`（K11，sum 张量原生 [m, FLOAT_BLOCK] 布局）
  - **禁止 GetValue + Duplicate 嵌套循环作为广播**（K11a 反模式）
  - **禁止单独分配 sumBcastBuf_**（K24c：直接用 src1RepStride=1 在 Div 内自动广播，无需中间 buffer）

完整 chunk loop 代码见**模板 7**。

### 模板 6：Host Tiling 统一决策骨架（streaming，单代码路径）

**适用场景**：Host 侧根据 (B, Sq, Sk, Hq, Hkv, D) 决定 `mPerTaskMax / gMaxPerTask / Bq / Bk`。**所有 D 共用此决策**，不分 D 档。

```cpp
// 输入：用户 shape + 硬件容量（K19 已查询）
// 输出：mPerTaskMax / gMaxPerTask / mBaseSize(Bq) / s2BaseSize(Bk)
struct TilingDecision {
    uint32_t mPerTaskMax;   // 单 task 内 mEff 上限
    uint32_t gMaxPerTask;   // 每个 task 合并的 qHead 数（≤ G = Hq/Hkv）
    uint32_t mBaseSize;     // Bq（每 task 内 Sq 切分）
    uint32_t s2BaseSize;    // Bk（s2 内层 KV 切分）
    uint32_t mSplitSize;    // V2 streaming 内层 chunk 行数（运行期由 D 派生）
};

inline TilingDecision DecideTiling(
    uint32_t B, uint32_t Sq, uint32_t Sk, uint32_t Hq, uint32_t Hkv, uint32_t D,
    uint32_t ubSize, uint32_t l1ASize, uint32_t l1BSize)
{
    TilingDecision t{};
    const uint32_t G = Hq / Hkv;
    const uint32_t D_ALIGN = AlignUp(D, 16);

    // 步骤 1：mPerTaskMax 与 D 解耦（K24 streaming 模式）
    // 唯一选值依据：Mmad m 配置（默认 M_BASE=128）+ 调度粒度
    // 不需要按 D 档分支——D 大 buffer 不会超标，因为 streaming 已经把 buffer ∝ D 解掉
    t.mPerTaskMax = 128;  // M_BASE，与 D 无关；如需更小可下调到 64/32

    // 步骤 2：prefill / decode 分流决定 Bq vs gMaxPerTask
    // - decode (Sq=1)：Bq=1, 优先吃满 gMaxPerTask = min(G, mPerTaskMax)
    // - prefill (Sq>1)：先吃 Bq，再 GQA 合并填满 mPerTaskMax
    if (Sq == 1) {
        t.mBaseSize    = 1;
        t.gMaxPerTask  = MinVal(G, t.mPerTaskMax);
    } else if (Sq >= t.mPerTaskMax) {
        t.mBaseSize    = t.mPerTaskMax;
        t.gMaxPerTask  = 1;
    } else {
        t.mBaseSize    = Sq;
        t.gMaxPerTask  = MinVal(G, t.mPerTaskMax / Sq);
    }

    // 步骤 3：s2BaseSize（Bk）选择
    // 受 L1_B 容量约束 + SoftmaxFlashV2 srcK ≥ 128 (half 重载) 下限
    // 注：L1 也走 K25 k-axis 分块，所以 Bk 不会让 L1 超标，受限于"调度粒度"而非"容量"
    t.s2BaseSize = 128;  // 经验值，A2/A3 64~128 性能最好

    // 步骤 4：mSplitSize（V2 streaming 内层 chunk 行数，K24）
    // 公式：每 chunk UB ≤ BUFFER_SIZE_BYTE_32K
    //   D=64  → 32K / (64*4)  = 128 行/chunk（mPerTaskMax=128 一次装完）
    //   D=128 → 32K / (128*4) = 64 行/chunk
    //   D=256 → 32K / (256*4) = 32 行/chunk
    //   D=512 → 32K / (512*4) = 16 行/chunk（loop 8 次）
    //   D=1024→ 32K / (1024*4)= 8 行/chunk（loop 16 次）
    // 同一份 V2 代码在不同 D 下行为自适应，无需 D 分支
    constexpr uint32_t BUFFER_SIZE_BYTE_32K = 32 * 1024;
    t.mSplitSize = BUFFER_SIZE_BYTE_32K / (D_ALIGN * sizeof(float));
    if (t.mSplitSize > t.mPerTaskMax) t.mSplitSize = t.mPerTaskMax;

    return t;
}
```

**为什么不按 D 分支**（设计原则）：
1. **D 范围本身是连续的**——FA 类算子要支持 D=64/128/256/512/1024 等任意值，按 D 分支会变成 N 套代码
2. **streaming 在小 D 下性能开销 < 5%**——HBM 多一次 O_acc 往返，被 PRELOAD 流水线掩盖。代价 ≪ 多代码路径的维护成本
3. **buffer ∝ D 是朴素模式的根本缺陷**——streaming 解决的是"buffer 与 D 解耦"这个原则性问题，不是"D=512 才用"的临时方案
4. **扩展性**：未来 D=1024 / 2048 不需要新增分支；新硬件 UB 容量变化也不需要重做决策表

**禁止反模式**：
- 把 Tiling 决策做成 `if (D <= 256) 朴素 else streaming` 两套代码——streaming 的小 D 路径已退化为单 chunk loop（开销 < 5%），单代码路径就够
- 在 Kernel 里运行时算 UB 容量决定 Bq/mPerTaskMax（必须 Host 决策）

### 模板 7：统一 Streaming UB 模式（FA 类**默认实现路径**）

**适用场景**：所有 FA 类算子的**默认且唯一**实现路径，覆盖 D ∈ [小, 大] 全范围。**禁止**做朴素+streaming 双路径。

**核心原则**：
1. UB 用**固定大小** ping-pong buffer（32K/16K/8K 等），与 D 解耦
2. O_acc 存于 GM workspace（K22 运行时分配），不占 UB
3. m × D 矩阵在 UB 内分 chunk 处理：`mSplitSize = BUFFER_SIZE / headDimAlign`（运行期参数，非编译期分支）
4. Cube Mmad 用 k-axis 分块（K25），L0/L1 也与 D 解耦
5. 同一份代码、同一份二进制处理 D=64 到 D=1024+，自动适配

**FA 类实测验证**（streaming 模式重构后）：
- D=128 全 29/29 PASS（max_diff=4.88e-4，PRELOAD_TASK_CACHE_SIZE=3 配置）
- D=256 1/1 PASS（max_diff=4.88e-4）
- D=512 fp16 PASS（noncausal max_diff=4.88e-4，causal max_diff=9.77e-4，**仅改 D_MAX 1 行常量**）
- D=512 bf16 FAIL（K26：bf16→fp16 中转链 D 上界问题，与 streaming 正交）
- 这是 K24/K25/模板 7 在 CANN 9.0.0 + Atlas 910B3 工具链上的**最强证据**

**Streaming 模式 Buffer 布局**：

| Buffer | 配置 |
|--------|------|
| inputQue (PV result / 输入) | `BUFFER_SIZE_BYTE_32K`（×2 pingpong，K24a） |
| outputQue | 32K + 8K 固定 |
| O_acc 跨 S2 累加 | `vec2ResGm[PRELOAD_TASK_CACHE_SIZE * mmResSize]` GM workspace（K24b，不占 UB） |
| oAccPrevBuf_ | 不存在（每次从 GM 读，K24c） |
| tmpBuff (中间计算) | 32K，按 chunk 复用 |
| **UB 总和** | **固定 ~160 KB（与 D 无关）** |
| **代码路径数** | **1（覆盖全 D 范围）** |

> 不做"D 小走朴素 / D 大走 streaming"的双路径——streaming 在小 D 下退化为单 chunk loop，性能开销 < 5%，多一份 codebase 不值得。详见 §模板 6 末尾"为什么不按 D 分支"。

**InitBuffer 标准配置**（K24a + K24c 必备）：

```cpp
// inputQue depth 必须 >= 2（同时持有 PV chunk + prev O_acc chunk）
pipe->InitBuffer(inputQue, 2, BUFFER_SIZE_BYTE_32K);   // ⚠️ depth=2 是 streaming 必备
pipe->InitBuffer(outputQue, 1, BUFFER_SIZE_BYTE_32K);
pipe->InitBuffer(tmpBuf, BUFFER_SIZE_BYTE_32K);

// ⚠️ K24c 反模式提醒：以下 buffer 在 streaming 模式中**不应分配**
//   - oAccUbBuf_ / oAccPrevBuf_  → O_acc 改存 vec2ResGm（GM workspace）
//   - pvUb                        → 通过 inputQue chunk 流转
//   - sumBcastBuf_                → 直接用 BinaryRepeatParams(src1RepStride=1) 在 Div 内自动广播
//                                   （SoftmaxFlashV2 输出原生 [m, 8] 布局，不需要任何中间广播 buffer）
// 实测：streaming 模式删除 sumBcastBuf_ 后 UB -32KB，精度 bit-identical
```

**vec2ResGm 槽数选择**（K24b 必读）：

```cpp
// 三级流水中 V2 阶段同时活跃的 task 数 = PRELOAD_TASK_CACHE_SIZE = 3
// vec2ResGm 必须按 3 槽分配，禁止用 PRELOAD_NUM=2（与 cube↔vec 握手槽数同名但语义不同）
constexpr uint32_t PRELOAD_NUM = 2;              // Cube↔Vec 握手槽（mm1ResGm/mm2ResGm 用）
constexpr uint32_t PRELOAD_TASK_CACHE_SIZE = 3;  // V2 自读自写 vec2ResGm 槽
uint64_t vec2ResGmSize = PRELOAD_TASK_CACHE_SIZE * mPerTaskMax * D_align * sizeof(float);
```

**Streaming V2 主循环骨架**（DealBmm2ResBaseBlock 模式）：

```cpp
__aicore__ inline void ProcessVec2(const RunInfo& info) {
    // chunk 大小：每次 UB 内处理多少行
    constexpr uint32_t VEC_CHUNK_FLOAT_ELEMS = BUFFER_SIZE_BYTE_32K / sizeof(float);  // 8192
    uint32_t mSplitSize = VEC_CHUNK_FLOAT_ELEMS / headDimAlign;  // D=512 → 16 行
    if (mSplitSize > mPerTaskMax) mSplitSize = mPerTaskMax;
    if (mSplitSize > maxRepeatTimes) mSplitSize = maxRepeatTimes;

    uint32_t loopCount = (mDealM + mSplitSize - 1) / mSplitSize;
    for (uint32_t i = 0; i < loopCount; i++) {
        uint32_t dealRows = (i == loopCount - 1) ? tailSplitSize : mSplitSize;
        DealBmm2ResChunk(info, i * mSplitSize, dealRows, headDimAlign, headDim);
    }
}

__aicore__ inline void DealBmm2ResChunk(const RunInfo& info, uint32_t chunkRowStart,
                                         uint32_t dealRows, uint32_t columnCount, uint32_t actCols) {
    // 1. 从 mm2ResGm 读本轮 PV chunk 进 UB
    auto bmm2ResUb = inputQue.AllocTensor<MM2_OUT_T>();    // ⚠️ K24a inputQue depth >= 2
    DataCopy(bmm2ResUb, mm2ResGm[srcGmOffset], dealRows * columnCount);
    inputQue.EnQue(bmm2ResUb);
    auto bmm2ResUbDq = inputQue.DeQue<MM2_OUT_T>();        // ⚠️ K20 必须捕获返回值

    // 2. 非首块：从 vec2ResGm 读上一轮 O_acc chunk 进 UB（同 inputQue 第二个 slot）
    if (!info.isFirstS2Loop) {
        auto bmm2ResPreUb = inputQue.AllocTensor<COMPUTE_T>();
        // ⚠️ K24b: vec2ResGm 槽数 = PRELOAD_TASK_CACHE_SIZE=3，不是 PRELOAD_NUM=2
        uint64_t prevGmOffset = ((info.loop - 1) % PRELOAD_TASK_CACHE_SIZE) * bmm2ResUbSize + chunkOffset;
        DataCopy(bmm2ResPreUb, vec2ResGm[prevGmOffset], dealRows * columnCount);
        inputQue.EnQue(bmm2ResPreUb);
        auto bmm2ResPreUbDq = inputQue.DeQue<COMPUTE_T>();
        // 3. rescale: O_acc *= softmaxExp（per-row 广播 Mul）
        // sumBcastBuf_ 大小已按 mSplitSize × D_align（K24c），不再 ∝ mPerTaskMax × D
        RowMuls(bmm2ResPreUbDq, bmm2ResPreUbDq, softmaxExpUb[rowOff], dealRows, columnCount, ...);
        // 4. accumulate: PV_chunk += O_acc_chunk
        Add(bmm2ResUbDq, bmm2ResUbDq, bmm2ResPreUbDq, dealRows * columnCount);
        inputQue.FreeTensor(bmm2ResPreUbDq);
    }

    // 5. 末块：归一化输出；非末块：写回 vec2ResGm
    if (info.isLastS2Loop) {
        // ⚠️ K11a: 末块归一化用 Div<float> 单步（不是 Reciprocal+Mul）
        RowDivs(bmm2ResUbDq, bmm2ResUbDq, softmaxSumUb[rowOff], dealRows, columnCount, ...);
        // ⚠️ K16a: GQA 输出 BSND 写回必须按 (g, i) 二维循环，逐行 DataCopyPad
        Bmm2ResCopyOut(info, bmm2ResUbDq, chunkRowStart, dealRows, columnCount);
    } else {
        // ⚠️ K8c: vec2ResGm 自读自写必须走 outputQue + MTE3 fence，禁止直接 DataCopy(GM, LocalTensor)
        // 详见 §模板 1 节拍 3 V2 同步配方
        uint64_t curGmOffset = (info.loop % PRELOAD_TASK_CACHE_SIZE) * bmm2ResUbSize + chunkOffset;
        auto vec2Out = outputQue.AllocTensor<float>();
        DataCopy(vec2Out, bmm2ResUbDq, dealRows * columnCount);
        outputQue.EnQue(vec2Out);
        auto vec2OutDq = outputQue.DeQue<float>();
        DataCopy(vec2ResGm[curGmOffset], vec2OutDq, dealRows * columnCount);
        outputQue.FreeTensor(vec2OutDq);
        // 防 prev O_acc 在下一轮 V2 读时尚未落盘（多 s2 race fence）
        SetFlag<HardEvent::MTE3_MTE2>(EVENT_ID3);
        WaitFlag<HardEvent::MTE3_MTE2>(EVENT_ID3);
    }
    inputQue.FreeTensor(bmm2ResUbDq);
}
```

> **K8c — vec2ResGm 多 s2 自读自写同步配方（多 s2 race 防护）**：当单 task 内 s2 块数 > 1 时，V2 节拍存在 "本轮(loop k) 写 vec2ResGm 槽 X" 与 "下一轮(loop k+1) 读 vec2ResGm 槽 X 作为 prev O_acc" 的自读自写依赖。直接 `DataCopy(vec2ResGm, LocalTensor)` **不触发 MTE3 同步事件**，下一轮 V2 读到的 prev O_acc 可能尚未落盘 → 输出呈周期性 chunk 错位（每 mSplitSize 行一段污染，典型 max_diff = 8e-2 ~ 1e-1）。必须用 outputQue EnQue/DeQue 包装写出 + `MTE3_MTE2` fence 保证可见性。**反模式**：直接 `DataCopy(vec2ResGm[...], bmm2ResUbDq, count)` 写出（无 outputQue 包装）— 单 s2 时无 race 不报错，扩展到多 s2 后才暴露，是结构性精度缺陷而非数值精度问题。**易掩盖陷阱**：用 `gMaxPerTask=1` 或缩小 Bk 让单 task 内 s2 块数 = 1，可让 race 不显眼但未根治，扩展到多核 GQA / 长 KV 时仍会重现。

**Streaming Cube k-axis 分块骨架**（K25 已蒸馏模式）：

```cpp
constexpr uint32_t K_BASE = 128;  // Mmad 一次 k 步长，与 L0 容量匹配
for (uint32_t k = 0; k < kAlignTotal; k += K_BASE) {
    uint32_t kActSize = MinVal(K_BASE, kAlignTotal - k);
    // L0A/L0B 只装 m×K_BASE / K_BASE×n
    LoadData(aL0[k_off], qpL1[qOff + k * mAlign], {.repeatTimes=kActSize/16, ...});
    LoadData(bL0[k_off], kvL1[kOff + k * Align(n, 16)], {.repeatTimes=(kActSize/16)*(n/16), ...});
    Mmad(cL0, aL0, bL0, {.m=mActSize, .n=n, .k=kActSize, .cmatrixInitVal=(k==0)});
    // cmatrixInitVal=false 让 Mmad 自身做 k 维累加，cL0 自然 = sum_k(A_k * B_k)
}
```

**HBM 带宽预算**（vec2ResGm 往返，**已实测背书**）：
- 每 S2 循环：读+写 O_acc = `2 × m × D × 4` bytes，跨所有核 = `2 × totalTasks × m × D × 4`
- FA 类实测 5 场景对比朴素模式基线：

| 场景 | 朴素基线 | streaming | diff | 是否 ≤ 5% |
|------|-----------|-----------|------|----------|
| MVP 单核 (1×64×64×1×1×128) | 10.82 µs | 10.02 µs | **-7.39%** | ✅ 反向收益 |
| fp16 prefill GQA causal (1×512×512×8×2×128) | 603 µs | 621 µs | +2.96% | ✅ |
| **fp16 decode GQA (4×1×2048×8×2×128)** | 253 µs | 272 µs | **+7.45%** | ⚠️ 超 |
| bf16 noncausal MHA (2×128×128×4×1×128) | 51.3 µs | 53.7 µs | +4.72% | ✅ |
| bf16 causal GQA (1×256×256×4×2×128) | 109 µs | 112 µs | +2.17% | ✅ |
| **5 场景算术均值** | — | — | **+1.98%** | ✅ |

- **结论**：4/5 场景 ≤ 5% 开销承诺达成；**1 个例外**：decode 长 KV (Sq=1, Sk≥2K) 场景因 chunk loop 调度开销 + AIV mte3 +88% 而 +7.45%
- **流水变化**：AIV mte3_ratio 系统性 +3.5~5.3 pp（vec2ResGm 写回）、AIV mte2_ratio +1.2~2.2 pp（下一 chunk 读回 O_acc）、AIC cube/fixpipe 不变
- **L2 命中**：vec2ResGm 流量被 L2 cache 高效吸收（命中率 95~99%），HBM 实际读放大仅 +5.6~36.8%
- **decode 长 KV 场景**：若不达标，可考虑独立 V1 fallback 路径（Sq=1 时 m=1，UB 占用极小，HBM 来回是纯开销）

---

## §5 反模式索引（按症状查根因）

### 5.0 架构选型类（最常见）

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| 大 D（≥256）算子 UB 怎么算都不够 / D=512 编译过但运行 UB 溢出 | 用了朴素模式（O_acc 常驻 UB） | K24 + 模板 7 |
| 新算子实现里出现「if (D≤256) 朴素 else streaming」分支 | 错误架构选择 | 删除分支，统一走 streaming |
| L0A/L0B 容量不足（D=1024 等极大 D） | 一次性加载全 D 进 L0 | K25 Mmad k-axis 分块 |
| **D ≥ 256 程序崩溃 + 错误含 "L0B read/write conflict in MTE"** | V LoadData2D `ifTranspose=true` 参数公式错位（GQA 重评估推翻早期 "必崩" 断言；HW 硬限制需重测确认）| **K27 (a)**：按 [`cube_matmul_pattern.md` 「正确参数公式」](./cube_matmul_pattern.md) 采纳 A2 official sample E1/E2 公式重写 V LoadData2D；**禁止**用 PipeBarrier/SetFlag 补丁；**禁止**用 Host CPU V 预转置（违反 C9 / development-guide §1.4）|
| D=256 输出全零（可执行正常退出） | Mmad fragment shape 与 L0B 实际 layout 不匹配 | 复查 K_BASE 与 mp.k 字段、L0B InitBuffer 大小 |
| **D=512 精度崩塌（max_diff≈0.25）、D≤256 正常** | L1 A1 溢出：mPad×D×sizeof(Q_T) > L1_QP_SIZE/PRELOAD_NUM。Q Nd2Nz 写入超出单槽容量，破坏邻槽或 KV L1 数据 | K25a：L1 M 轴分块，或增大 L1_QP_SIZE 到 128KB×2 槽 |
| D=512 decode(Sq=1) 精度差(max_diff≈0.06)、prefill 崩塌 | L1 M 分块未做 + K27 V LoadData2D params 与大 D 不兼容的组合症状。decode mPad=16 时 L1 未溢出但 V L0B 加载错误 | K25a + 重新核对 LoadBToL0 的 L1 src 偏移方式（与 K25/K25a/K27 联合诊断） |
| **D=512 prefill stream abort（`aclrtSynchronizeStream failed`）/ Sk≥128 时崩、Sk<128 时 PASS** | **K25a L1 M 分块未做 + K27(a) mm2 V LoadData N-split 未做**导致 **L0B 容量错配**（A5 上典型：mStep=8 × kStep=32 × 512B = 128 KB，远超 InitBuffer 32 KB，4× 溢出 → 硬件 stream abort，**不是 numerical drift**）| **K25a + K27(a) 联合**，N 方向 fractal 数 ≤ 8 限制 L0B 占用 ≤ 32 KB；A5 平台 V2 字段公式见 [`cube_matmul_pattern.md` §A5 V2 字段映射](./cube_matmul_pattern.md)。**实测**：GQA Phase 1 R5 通过此联合切分解锁 D=512 全 5 例（T4/T12/T17/T19/T24），max_diff 收敛至 fp16/bf16 ULP 量级。**误判反模式**：把 stream abort 推断为"V transpose mStep 限制"/"L0C reuse race"（GQA Round 4 Reviewer 错例），不审计 L0B 容量验算 |

### 5.1 Streaming 实施类（重构典型踩坑）

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| streaming 重构后 inputQue.AllocTensor 报"queue full" | inputQue depth=1 不够 | K24a |
| streaming 三级流水后 V2 输出 silent 错乱 | vec2ResGm 槽数误用 PRELOAD_NUM=2 | K24b |
| streaming 重构 D 仍受限 / UB 仍涨 | 漏改 sumBcastBuf_ 等仍 ∝ D 的尾巴 buffer | K24c |

### 5.2 Cube 路径类

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| C1/C2 输出全零 | Nd2Nz C0Stride 硬编码 / Fixpipe 缺 quantPre+模板参数 / Mmad n 用了 AlignUp | [`cube_matmul_pattern.md`](./cube_matmul_pattern.md) |
| ADDR_MISALIGN (0x3000042) | Fixpipe ND 三字段未初始化 | K12 |
| P 段全零（S 非零时） | A1/B1 端口放错 → Q/K 都放 A1，K 到不了 L0B | cube_matmul_pattern.md C1 |
| PV 段乱值（Cube 输出非零但与 reference 不符） | Nd2Nz(MTE2)→LoadData2D(MTE1) 间用 PIPE_MTE2 简化 | K8a |
| S3 段全错 | LoadB(V) 漏 `ifTranspose=true` | K4 |
| GQA prefill (mPad>16 + 多 s2 块) 精度超 atol | V Load2D `ifTranspose=true` + 多 K 块语义未明 | K17a + cube_matmul_pattern.md "V Load2D 已知风险" |
| **D > K_BASE silent zero（生产模式 FAIL、加 printf 就 PASS）** | A2 dav-2201 cube 核多 K-pass 间隐式 pipeline 状态污染；ComputeMm1 K-pass 起始缺 `PipeBarrier<PIPE_ALL>` 整核 drain | **K32** + §5.1.1 单 printf 二分定位法 |
| 误参考 MLA 版 `fia_block_cube_nonquant_gqa.h` 后 D > 128 触发 HW errcode 0x8000004000（L0B read/write conflict）| 该文件是 MLA 子族专用（V dim Dn ≤ 128 NoPE 约束），不是通用 GQA；应参考 `fia_block_cube_nonquant.h`（"support all headDim"）| **K27**（参考实现选型反模式）|

### 5.2a bf16 V 处理类（Cube 直通 bf16 标准，K14b）

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| **C25**: bf16 GQA (Hkv>1) max_diff > 0.2 | bf16 路径未走 Cube 直通 bf16；kernel 内 Cast 流程中用 flat 1D DataCopy 从 BSND V 拷贝 `[curBk, D]`，未感知 `vRowStride`(Hkv×D)；Cube 直通 bf16 下 V 直接走 Nd2Nz BSND→NZ，源排布由 srcDValue/srcNdMatrixStride 描述，结构上不会触发该 race | K14b |
| **C23**: bf16 multi-S2 (≥3 块) max_diff 退化 82x | bf16 路径未走 Cube 直通 bf16；逐 s2 块 bf16→float→half Cast 链经 rescale+accumulate 非线性放大累积误差。Cube 直通 bf16 下不存在 bf16↔half 中转，无累积退化 | K14b + K26 |

**正确做法（K14b 标准模板 = Cube 直通 bf16，与 fp16 同型，无任何 Cast 预处理）**：
1. **V 全程 bf16**：GM (bf16) → Nd2Nz → L1 (bf16) → LoadData2D `ifTranspose=true` → L0B (bf16) → `Mmad<float, bfloat16_t, bfloat16_t>` (bf16×bf16→fp32)，**禁止**任何 Cast / pre-cast / Reinterpret / halfVGm 中转。
2. **vec1ResGm 与 KV_T 同型 = bf16**：V1 末尾 P 经 `Cast<bf16, float>` 写回 vec1ResGm；**禁止**把 P Cast 到 half 让 vec1ResGm 走 half（偏离官方实现）。
3. **Fixpipe L0C(fp32) → mm2ResGm(fp32)**，V2 末块 `Cast<bf16, float>` → outGm。
4. **证据**：`ops-transformer-0507/attention/common/op_kernel/arch32/fia_block_cube_nonquant.h::DealMm2SingleMKN` 第 879-892 行 bf16 KV_T 路径直接走 `LoadData2D ifTranspose=true` → Mmad，与 fp16 路径同型仅 dtype 不同。

**反模式（一律禁止）**：
- **AIV pre-cast 到 halfVGm workspace**：增加 AIV Cast 开销 + 额外 GM workspace + cross-core sync 一次，无任何性能/正确性收益，与官方生产实现偏离。
- **L1 内 Cast<half, bfloat16_t>**：Cast 仅在 UB 上执行，不能在 L1 执行。
- **Host CPU bf16→half 预转换**：违反 `workflows/development-guide.md §1.4` / `CLAUDE.md C9`。
- **Kernel 内逐 s2 块 bf16→half Cast + 3 槽 workspace 轮转**：BSND flat DataCopy 不兼容（C25）+ 逐 s2 Cast 累积精度退化（C23）两个结构性缺陷。
- **V1 末尾把 P Cast 到 half 让 vec1ResGm 走 half**：偏离官方实现，vec1ResGm 必须与 KV_T 同型 = bf16。

**文档矛盾说明**：`Load2D.md` 第 91 行 ifTranspose=true 子约束的措辞 "仅支持 uint16_t/int16_t/half" **漏写** bfloat16_t，与第 49 行 dtype 总览 + 官方生产代码矛盾，**应当以第 49 行 + 生产代码为准**。

### 5.3 Vector 路径类（Softmax + V1/V2）

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| 输出 NaN | Duplicate 起址非 32B 对齐 | K15 |
| P 段首块 NaN | softmax stat buf 未初始化 | K9b + 模板 4 |
| P 段值漂移 | expMaxTensor dtype 写成 float | K9a |
| 首块 NaN / 精度首块漂移 | `TQue::DeQue<T>()` 没接收返回值（绕过同步） | K20 |
| 输出全零（S/P/PV 都非零） | V2 双重归一化：SoftMax 已输出归一化 P，V2 又除以 sum | §1.1 |
| Causal mask / per-row Mul / 输出写回 三处全部错位 | mEff 行排布约定（Bq-major vs G-major）未声明 | K21 |
| Causal mask 路径 6.5x 慢于 noncausal，scalar_ratio > 80% | per-element scalar SetValue 双循环未向量化 | K15 |
| 向量化 mask 后输出全 0 / 全 mask val | CompareScalar count×sizeof(T) 未满足 256B 对齐 | K15 |

### 5.4 数据搬运/写回类

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| GQA 邻 qHead 输出污染 | `DataCopy(out, oUb, curBq*headDim)` 批量写回（Bq 行不连续） | K16a |

### 5.5 多核 / 跨任务类

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| 多核死锁 | s2 放入任务分发维度导致跨核状态共享失败 | I4 + 模板 1 |
| 多核输出乱值 | s2 跨核切分 → online softmax 状态跨核无法同步 | I4 |
| bf16 GQA 精度崩塌 (max_diff > 0.2) | bf16 路径未走 Cube 直通 bf16；走了 kernel 内 Cast 流程时 flat DataCopy 不感知 BSND 行间 stride。Cube 直通 bf16 下 V 走 Nd2Nz 由 srcDValue 描述源排布，结构上不会触发该 race | K14b + §5.2a C25 |
| bf16 multi-S2 精度退化 (82x 单 s2) | bf16 路径未走 Cube 直通 bf16；走了 kernel 内 Cast 流程时逐 s2 块 bf16→half Cast 经 rescale+accumulate 链非线性放大。Cube 直通 bf16 下无任何 bf16↔half 中转 | K14b + §5.2a C23 |
| `__mix__(1,2)` 模式下 AIV1 几乎完全空转（vec_ratio < 1%），AIC scalar_wait > 33% | 同 AI Core 内 2 个 AIV 仅 AIV0 跑实际计算，AIV1 仅参与 mode=2 双 set 同步 | K33 |

### 5.6 Workspace / HBM 类

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| Sk 增大到 4K+ 后 workspace OOM 或 HBM 不足 | mm1ResGm/mm2ResGm 按 Sk_max 静态分配 | K22 |
| 算子打成 .so 后 Python 调用挂掉整个进程 | Host 侧用了 `std::exit(1)` 校验维度 | development-guide §1.4 |
| 大 B/Sq 用户输入被算子拒绝（理论可跑） | Host 把 B≤256 / Hq≤64 当作运行期上限做硬校验 | K23 |

### 5.7 dtype 类

| 症状 | 高概率根因 | 查 |
|------|----------|---|
| bf16 输出 ~1.0 | bf16 路径走了非 K14b 路径（如 Mmad 模板参数同型约束未满足、V1 末尾把 P Cast 到 half 让 vec1ResGm 走 half、kernel 内逐 s2 bf16↔half Cast 中转）。正确做法：Cube 直通 bf16（K14b），V 全程 bf16，vec1ResGm 与 KV_T 同型 = bf16，Mmad bf16×bf16→fp32 | K14b |
| bf16 + 大 D（≥512）max_diff 突然超 atol 数十倍 | bf16→fp16 中转链饱和 + 累加放大 | K26 |

## §5.1 调试纪律

**逐维度隔离**：非 MVP 分支（causal/bf16/多核/多S2）失败时，先回退到 MVP 验证共享组件完好，再逐维度打开。禁止因非 MVP 失败修改已验证组件。

**中间值诊断**：输出全零或精度不达标时，先 dump 中间值（S→P→PV→output）定位出错阶段。Host 侧 `aclrtMemcpy` 读 workspace。跳过诊断直接改 API 是最高耗时反模式。

**精度调试 skill 强制**：Developer 遇到输出全零/精度不达标时，CANNBot 必须先加载 `/ascendc-precision-debug`，按决策树走完前三步（查同步→查对齐→查搬运），诊断完成前禁止改 API 或重写代码。

### §5.1.1 timing race 单 printf 二分定位法（GQA Round 4 Step 1+A3 验证）

**触发信号**：「加 `AscendC::printf` 就 PASS、不加（生产模式）就 FAIL（典型 silent zero / 部分输出错误）」。这是 **timing race 的明确诊断指纹**，**禁止**当作 HW 限制 / 公式错误 / API 不支持来处理。

**为什么 printf 改变结果**：`AscendC::printf` 实质是 PIPE_S（scalar 流水）操作，会触发**等同 PIPE_ALL 的隐式 pipeline drain**。printf 出现/消失改变了某个 pipe 边界的执行时序，让 race 窗口关闭。

**严格单 printf 二分定位流程**：

1. **Baseline 确认**：完全不加 printf 跑失败用例 → 确认 FAIL；加一整套 printf（每个 stage 入口/出口）→ 确认 PASS。差异点就在这之间
2. **逐位置二分**：以失败用例为 fixture，**每次只保留一个 printf**（其他全删），按 AIC/AIV 端 ComputeMm1 入口 → K-loop 起始 → 每 pass 起始 → 每 pass 末 → Fixpipe 前 → Fixpipe 后 → ComputeMm1 出口 → ComputeMm2 入口 → ... 顺序逐个跑
3. **找最小 PASS 位置**：哪个单 printf 位置能让 D=X 用例 PASS，race 就在该位置前后两个操作之间
4. **替换 printf 为显式同步**：在该位置依次试 `SetFlag/WaitFlag<HardEvent::X>` / `PipeBarrier<PIPE_X>`，找等价同步原语。GQA Round 4-A3 实测 24 个组合中**仅 `PipeBarrier<PIPE_ALL>` 可等价**——A2 dav-2201 cube 核多 K-pass 间隐式状态污染无法用单/多 pipe barrier 替代（详见 K32）

**反模式（一律禁止）**：

- ❌ 跳过二分，直接尝试通用同步组合（M_MTE1 / MTE1_M / M_FIX / FIX_M 等单独/串联）——GQA Round 4-A2 实测试了 15 种组合都失败，浪费 1 整轮
- ❌ 把 race 归因为"HW 限制"或"API 不支持"（如错误归因为 `LoadData2D ifTranspose=true` 不支持 D > 128）——若加 printf 就 PASS，问题在同步不在 API
- ❌ 在 race 出现的位置加 PipeBarrier，但实际 race 在另一个位置（如 GQA Round 4-A2 把 PIPE_ALL 加在 ComputeMm1 末尾失败，正确位置是 K-pass for 循环起始）

**最小复现条件提示**：A2 平台 K-pass 间 race 在 D > K_BASE（典型 D ∈ {192, 256, 512}, K_BASE=128）+ 单 task 单 s2 就能复现，不需要多核多 task。这是定位时缩小 fixture 的关键

---

## §5.2 FA 结构性 race 检查清单

进入 Step 4 审查前，开发者必须按以下清单逐项自检。本清单覆盖 K29 / K30 / K8c / K14b / K16a / K15 / K21 等结构性约束，是 FA 类算子 multi-task / multi-s2 场景下精度回归的最小必要门禁。

### 清单 1：streaming UB 容量（K24a + K29）

- [ ] 所有 Queue（`inputQue` / `outputQue` / 其他 `TQue`）的单槽容量 × depth 列出（与 §模板 0 注释保持一致）
- [ ] 所有 kernel 内单次 `DataCopy` 量（如 `mEff × cols × sizeof(elem)`）≤ 单槽容量
- [ ] 当单次 `DataCopy` 量超过单槽容量时，已实施 chunk loop（参考 K29 切分公式 `mSplit = inputQueSlotBytes / (cols × sizeof(elem))`）
- [ ] V1 与 V2 chunk loop 在切分公式、softmax stat slot 偏移、`SoftMaxShapeInfo.srcM`、causal mask 行映射四方面对称

### 清单 2：slot 语义（K30）

- [ ] 跨 stage handshake buffer（`mm1Res` / `vec1Res` / `mm2Res` / L1 QP/KV）使用 `loopSlot = (uint32_t)info.loop % PRELOAD_NUM`
- [ ] 跨 s2 累积状态（`softmaxMax` / `softmaxSum` / `softmaxExp`）使用 `taskSlot = info.taskIdx % PRELOAD_NUM`
- [ ] 没有用同一 slot 公式同时覆盖两类 buffer
- [ ] vec2ResGm 自读自写槽数 = `PRELOAD_TASK_CACHE_SIZE`（不是 `PRELOAD_NUM`，参考 K24b）

### 清单 3：cross-core sync 时序（K8 / K8a / K8b / K8c）

- [ ] AIV→AIC 的 `CrossCoreSetFlag` 在数据写完之后
- [ ] AIC→AIV 的 `CrossCoreWaitFlag` 在数据读取之前
- [ ] 同核内的 PIPE 同步（`PIPE_FIX` / `PIPE_M` / `PIPE_MTE3` 等）使用 `SetFlag/WaitFlag`
- [ ] `mode=2 CrossCoreSetFlag` 是 fire-and-forget，不阻塞后续操作 → 不能依赖它做 back-pressure
- [ ] `vec2ResGm` 自读自写走 `outputQue` + `MTE3_MTE2` fence（K8c），禁止直接 `DataCopy(vec2ResGm, LocalTensor)`
- [ ] 每次 Mmad 后有 `PipeBarrier<PIPE_ALL>`（K8）；`Nd2Nz`(MTE2)→`LoadData2D`(MTE1) 之间有 `PipeBarrier<PIPE_ALL>`（K8a）
- [ ] `PipeBarrier<PIPE_ALL>` 冗余率（实际数量 / 设计契约数量 - 1） < 30%（K8b）

### 清单 4：M 轴尾块 padding 行

- [ ] `mPad > mEff` 时，padding 行的 mask / softmax 处理已明确（padding 行 mask 写 -INF 或在 Mul/Add 中跳过）
- [ ] `SoftMaxShapeInfo.srcM = mEff`（不是 mPad），确保 padding 不参与归约（K9 + K21）
- [ ] mEff 行排布 Bq-major（`row(g, i) = g × Bq + i`，K21），causal mask / per-row Mul / 输出写回三处保持一致

### 清单 5：causal mask 边界（K15）

- [ ] `Duplicate` 起址 32B 对齐
- [ ] 尾块 padding 行 mask 处理（padding 行整体写 -INF）
- [ ] GQA group 复制（`curG` 份 mask 模式相同 + 整体平移）

### 清单 6：bf16 V 路径（K14b / K14c — Cube 直通 bf16）

- [ ] V 全程 bf16：GM (bf16) → Nd2Nz → L1 (bf16) → LoadData2D `ifTranspose=true` → L0B (bf16) → Mmad，**无任何 Cast / pre-cast / Reinterpret / halfVGm 中转**
- [ ] vec1ResGm dtype = bf16（与 KV_T 同型；V1 末尾 P 经 `Cast<bf16, float>` 写回；**禁止**把 P Cast 到 half）
- [ ] Mmad 模板 = `Mmad<float, bfloat16_t, bfloat16_t>`（bf16×bf16→fp32），fm/filter 同型 = bf16（K14c）
- [ ] Fixpipe L0C(fp32) → mm2ResGm(fp32)，V2 末块 `Cast<bf16, float>` → outGm
- [ ] **未引入** halfVGm / AIV pre-cast / kernel 内逐 s2 bf16↔half Cast 等反模式

### 清单 7：输出写回（K16a）

- [ ] GQA 输出 BSND 写回按 `(g, i)` 二维循环，逐行 `DataCopyPad`，禁止批量 `DataCopy(GM, UB, curBq*headDim)`（Bq 行不连续，会破坏邻 qHead 的输出）

### 清单 8：mPad>16 + 多 s2 块规避锁（K17a）

- [ ] 当 `mPad > 16` **同时** `s2LoopCount > 1`（多 s2 块）触发条件成立时，Host Tiling 已实施 K17a 规避锁（强制 `mBaseSize=16, gMaxPerTask=1, Bk=32`），落入 cube_matmul_pattern「已验证安全配置」
- [ ] 触发条件用例（如 GQA Hkv=1/2 + Sk≥2×Bk + Hq>1）已纳入 PLAN §测试用例并跑通
- [ ] 未触发条件的常规场景未误启用规避锁（避免不必要的性能塌陷）

### 清单 9：长 Sk workspace 槽轮转（K22）

- [ ] `mm1ResGm` / `mm2ResGm` / `vec2ResGm` workspace 大小**按运行时 Sk** 在 Host Tiling 阶段计算（`mPadPerSlot × s2BaseAlign × sizeof(elem)`），**禁止**按编译期常量 Sk 上限分配（容易在用户 Sk 超出预期时越界）
- [ ] PRELOAD_NUM=2（mm1/mm2 跨 stage 握手槽）与 PRELOAD_TASK_CACHE_SIZE=3（vec2Res 自读自写槽）分清楚（参考 K30 / K24b）
- [ ] 长 Sk 用例（Sk ≥ 2048 decode 场景）已纳入 PLAN §测试用例并跑通

> **进入 Step 4 门禁**：以上 9 个清单任一项未通过 → 必须先修复再请求审查。Reviewer 在审查时也按此清单逐项核对（视为 §3 K-约束的实施验证）。

---

## §6 精度门禁

| dtype | 场景 | atol |
|-------|------|------|
| fp16 | non-causal | 2e-3 |
| fp16 | causal | 6e-3 |
| bf16 | non-causal | 6e-3 |
| bf16 | causal | 1e-2 |

---

## 参考资源

- **Cube Matmul**：[`cube_matmul_pattern.md`](./cube_matmul_pattern.md) — ISASI `__mix__` Nd2Nz+Mmad+Fixpipe 完整流程 + C1-C9 约束
- **API 文档**：`asc-devkit/docs/api/context/`
- **测试脚本**：[`scripts/`](./scripts/) — gen_data.py / verify_result.py / regression_test.sh

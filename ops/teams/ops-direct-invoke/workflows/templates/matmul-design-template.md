# MatMul 融合算子设计文档模板

> **适用范围**：**mxfp8 + eltwise 融合算子**（MatMul + Div / Mul / Relu / Add / ...）。
> 本模板不再覆盖单算子（`__cube__`）路径——该路径已从 skill 移除。
>
> **API 体系**：Tensor API 分层设计（禁止使用 Matmul 高阶 API）
>
> **工程基础**：基于 `skills/ascendc-direct-invoke-template/references/matmul_fusion_kernel/`
> 参考工程增量修改（L0C→UB Fixpipe 单路径，扁平目录结构）
>
> ⚠️ **SubAgent 生成此文档时必须替换以下占位符**：
> - `{operator_name}` → 实际算子名称
> - `{AType}` / `{BType}` / `{CType}` → 实际数据类型
> - `{EltwiseType}` → 融合操作（Div / Mul / Relu / Add / ...）

---

## 0.A Architect 设计指南（撰写本文档前必读）

> 本章节提供 Architect agent 在为 mxfp8+eltwise 融合算子撰写 DESIGN.md 时的规范与决策要点。
> Developer 可跳过此章节直接看 §0 开始。

### API 选择原则

**Matmul 部分（Cube 数据通路）** — 必须使用 Tensor API 分层设计：

| 阶段 | Tensor API | 说明 |
|------|-----------|------|
| GM→L1 | `Te::Copy(CopyGM2L1{}, ...)` | 自动 ND→Nz/Zn 格式转换 |
| L1→L0 | `Te::Copy(CopyL12L0A{}, ...)` / `Te::Copy(CopyL12L0B{}, ...)` | Nz/Zn 格式 |
| Cube 计算 | `Te::Mad(MmadMxAtom{}, ...)` | mxfp8 量化 matmul |
| L0C→UB | `Te::Fixpipe<FIXPIPE_TRAIT_SPLIT_M>(...)` | 融合算子 Fixpipe 到 UB（双 AIV SplitM 恒定路径） |

接口签名/用法详情**不要单独加载 Tensor API 知识库 skill**；这 4 个调用已在参考工程 `[PATTERN]` 禁改层封装：
- `Te::Copy(CopyGM2L1{}, ...)` / `Te::Copy(CopyL12L0A{}, ...)` → `include/tile/copy_scale_gm_to_l1.h` + `include/tile/copy_scale_l1_to_l0a.h`
- `Te::Mad(MmadMxAtom{}, ...)` → `include/tile/tile_mmad_mx.h`
- `Te::Fixpipe<FIXPIPE_TRAIT_SPLIT_M>(...)` → `include/block/block_mmad_swat.h`
DESIGN.md 中只需列出 API 名字与数据通路映射，无需签名/模板参数细节。

**禁止使用 Matmul 高阶 API**：
- `REGIST_MATMUL_OBJ` / `SetTensorA` / `SetTensorB` / `Iterate()` / `IterateAll()` / `End()`
- 原因：高阶 API 内部使用 CrossCoreSetFlag/WaitFlag 做核间同步，与手动 CrossCoreFlag 存在 Flag ID 冲突风险

**AIV Epilogue 部分（Vector 数据通路）** — 使用 ascendc API：Add / Mul / Div / Relu / Cast / DataCopy 等，通过 `/ascendc-docs-search` 查阅官方文档。

### DESIGN.md 必备 3 块内容

1. **Epilogue 三接口伪代码** — 对齐 `skills/ascendc-direct-invoke-template/references/matmul_fusion_guide.md` 的“三接口合约”章节
   - `Params` 字段名与 dtype
   - `Init` 内 UB 分 stage 策略（`stageNum`、`stageSize_` 计算）
   - `operator()` 内每 stage 计算体伪代码
2. **dtype 流水表** — 从输入到输出每一级 dtype，并明确 cast 点（若有）
   - 当前参考工程的**样例选择**：matmul 结果在 L0C 为 float，Epilogue 全链路 float，输出 float
   - 若输出非 float（half/bf16），必须在 Epilogue `operator()` 内新增 Cast 步骤，
     并同步修改 `ALIGN_ELEM` / `rowBytes` / `GlobalTensor<T>` 模板参数
3. **`[SAMPLE]` 重评表** — `matmul_fusion_guide.md` “附录 A：[SAMPLE] 重评清单”中的 10 项逐一声明是否沿用

### 设计 ↔ 参考工程映射

| DESIGN.md 章节 | 参考工程对应 |
|---------------|------------|
| §1.2 Cube API 映射 | `include/tile/*.h` — `[PATTERN]` 层，无需修改 |
| §1.2 Vector API 映射 | `include/epilogue/<op>_epilogue.h` — `[USER]` 自实现层，基于 `div_epilogue.h`（主样板）或 `epilogue_skeleton.h`（骨架） |
| §1.5 AIC Buffer | `include/block/block_mmad_swat.h` — `[PATTERN]`（L0C→UB 单路径） |
| §1.5 AIV UB Buffer | `include/epilogue/<op>_epilogue.h` — `[USER]`（Init 里静态分 stage） |
| §2.4 融合伪代码 | `include/kernel/matmul_kernel_fused.h` — `[PATTERN]`（模板，Developer 不改） |
| §3 工程结构 | `references/matmul_fusion_kernel/` — 扁平目录：src/ include/ common/ scripts/ third_party/ |

### Architect 交付清单

- [ ] DESIGN.md 中所有伪代码使用 `[MODIFY]/[EXTEND]/[CONFIG]/[PATTERN]/[USER]/[SAMPLE]` 标注
- [ ] §0.1 基本信息表填写完整（算子名称、dtype、shape、特殊约束）
- [ ] §1 的 Epilogue 三接口、dtype 流水、`[SAMPLE]` 重评表齐备
- [ ] §2.4.3 AIV Epilogue 伪代码与 `div_epilogue.h` Step b 对应清晰
- [ ] §4 确认清单中的融合算子 7 条自检无缺漏

---

## 0. 概述

### 0.0 需求类型判断

**判断标准**：
- **特定用例**：用户明确指定了具体的 M/K/N 和 dtype
- **通用**：用户未明确指定 shape，需支持通用 M×K×N 矩阵乘法

### 0.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | |
| 算子类别 | MatMul + {EltwiseType}（mxfp8 量化 × eltwise 融合） |
| 算子模式 | MIX 模式（AIC + AIV；无 `__cube__`；L0C→UB Fixpipe 恒定路径） |
| 需求类型 | 特定用例 / 通用 |
| 支持数据类型 | A={AType}, B={BType}, C={CType} |
| 支持芯片 | |
| target_arch | **Ascend950**（默认；mxfp8 仅 Ascend950 支持）|
| 特殊约束 | |
| 参考工程 | `references/matmul_fusion_kernel/` |

> **target_arch 的单一事实来源在 init CLI**：MatMul 融合算子由
> `init_operator_project.sh --template matmul` 启动时，默认把 `target_arch=Ascend950`
> 写入 `environment.json.npu.target_arch`；verify_environment.sh 据此把 `npu.available`
> 清算为复合位（硬件可用 AND soc_version 匹配）。下游各 Agent 只读 `npu.available`
> 决定是否跑运行时，不再读 DESIGN.md 做任何公式计算。
>
> 本处 `target_arch` 条目属于**人类可读回显**：用来让 Architect / Developer / Reviewer
> 快速看到算子的芯片约束，并由 Reviewer Step 0 核对与 `environment.json.npu.target_arch`
> 字符串一致（不一致则判为阻塞问题，说明 init 参数与设计意图漂移）。
>
> ⚠️ **不要与 bisheng 编译器的 `--npu-arch=dav-3510` 混淆**：后者是编译时架构代号，
> 在 `CMakeLists.txt` 中硬编码；前者是运行时芯片名（`npu-smi` Chip Name 格式）。

**推荐 front-matter 回显**（可选，便于自动化一致性校验）：

```yaml
---
target_arch: Ascend950
---
```

---

## 1. 算子设计

### 1.1 数学公式

```
输入:
  A       - shape [M, K], dtype = {AType}     // mxfp8
  B       - shape [K, N], dtype = {BType}     // mxfp8
  scaleA  - mxfp8 scale for A                  // [PATTERN]
  scaleB  - mxfp8 scale for B                  // [PATTERN]
  D       - shape [M, N], dtype = {EltwiseType} // [USER] 可选第二输入（单输入算子如 Relu 删除）

输出:
  C       - shape [M, N], dtype = {CType}

数学公式:
  C = f(dequant(matmul(A * scaleA, B * scaleB)), D)   // f 为 Div / Mul / Add / Relu / ...
```

### 1.2 API 映射（Tensor API 分层）

> **约束**：Matmul 部分必须使用 Tensor API，禁止使用 Matmul 高阶 API。
> 融合算子的 vector Epilogue 部分使用 ascendc API。

#### 1.2.1 Cube 数据通路（AIC 侧，Tensor API）

| 阶段 | 数学操作 | Tensor API | 关键参数 | 参考工程位置 | 标注级别 |
|------|---------|-----------|---------|------------|---------|
| GM→L1 | A 矩阵搬运 | `Te::Copy(CopyGM2L1{}, l1A, gmA)` | 自动 ND→Nz 格式转换 | `tile/tile_copy_gm2l1.h` | `[PATTERN]` |
| GM→L1 | B 矩阵搬运 | `Te::Copy(CopyGM2L1{}, l1B, gmB)` | 自动 ND→Zn 格式转换 | `tile/tile_copy_gm2l1.h` | `[PATTERN]` |
| L1→L0 | A 加载到 L0A | `Te::Copy(CopyL12L0A{}, l0A, l1A)` | Nz 格式 | `tile/tile_copy_l12l0.h` | `[PATTERN]` |
| L1→L0 | B 加载到 L0B | `Te::Copy(CopyL12L0B{}, l0B, l1B)` | Zn 格式 | `tile/tile_copy_l12l0.h` | `[PATTERN]` |
| Cube 计算 | 矩阵乘 | `Te::Mad(MmadAtom{}, l0C, l0A, l0B)` | float 累加到 L0C | `tile/tile_mmad.h` | `[PATTERN]` |
| L0C→UB | 写回（融合恒定路径） | `Te::Fixpipe<FIXPIPE_TRAIT_SPLIT_M>(ubTensor, l0C, ...)` | SplitM 双 AIV | `block/block_mmad_swat.h` | `[PATTERN]` |

> **MxMatmul 场景**：将 `MmadAtom` 替换为 `MmadMxAtom`，增加 Scale 搬运通路。

#### 1.2.2 Vector 数据通路（AIV 侧 Epilogue，仅融合算子）

> **说明**：AIV 侧的计算逻辑由自定义 Epilogue 类实现，不使用枚举或预设分支。
> 下表列出本算子 Epilogue 中使用的 ascendc API，根据实际融合操作填写。
> 详见 `references/matmul_fusion_guide.md` 的“CV 同步与 Hard Event”“DataCopyPad 与 stride”“附录 B：派生算子改动矩阵”章节。

| 阶段 | 数学操作 | ascendc API | 关键参数 | 标注级别 | 官方文档 |
|------|---------|------------|---------|---------|---------|
| GM→UB | 融合输入搬运 | `DataCopy(dLocal, gmD, len)` | 32 字节对齐 | `[USER]` | [DataCopy API] |
| 计算 | 融合操作 | （根据需求填写：Mul/Div/Relu/Add/...） | float 操作 | `[USER]` | （对应 API 文档） |
| Cast | 类型转换（如需） | `Cast(dst, src, roundMode, count)` | CAST_NONE/CAST_RINT | `[USER]` | [Cast API] |
| UB→GM | 结果写回 | `DataCopy(gmC, out, len)` | 32 字节对齐 | `[USER]` | [DataCopy API] |

#### 1.2.3 核间同步（仅融合算子）

| 方向 | 机制 | 参考工程常量 | 标注级别 |
|------|------|------------|---------|
| AIC→AIV | `CrossCoreSetFlag` + `CrossCoreWaitFlag` | `CvSync::AIC_TO_AIV_FLAG` (cv_sync_constants.h) | `[PATTERN]` |
| AIV→AIC | `CrossCoreSetFlag` + `CrossCoreWaitFlag` | `CvSync::AIV_TO_AIC_FLAG` (cv_sync_constants.h) | `[PATTERN]` |

> **重要**：CrossCoreFlag 常量必须复用参考工程 `cv_sync_constants.h` 中已验证的定义，禁止自定义 Flag ID。

#### 1.2.4 API 语义验证

> 仅对 `[MODIFY]` 和 `[EXTEND]` 标注的 API 需要逐项验证。
> `[PATTERN]` 标注的 Tensor API 已在参考工程中验证，无需重复验证。

**验证表格**（仅 `[MODIFY]`/`[EXTEND]` API）：

| API | 数据布局 | 功能需求 | API选择 | 限制条件 | 匹配 | 文档 |
|-----|---------|---------|---------|---------|-----|------|
| | | | | | | |

**验证清单**：
- [ ] 1. `[MODIFY]`/`[EXTEND]` API 的数据布局确认
- [ ] 2. 功能需求明确
- [ ] 3. 已查阅官方文档（提供链接）
- [ ] 4. 匹配验证
- [ ] 5. `[PATTERN]` API 已通过参考工程验证（无需重复）

### 1.3 数据流

#### 融合算子数据流（MIX 模式，AIC + AIV）

```
A [M,K] {AType} ──┐
B [K,N] {BType} ──┤
                    ▼
              ┌───────────────┐
              │  AIC (Cube)    │
              │ GM→L1→L0→MMAD │  Tensor API 分层处理
              │ L0C→UB (Fix)  │  CopyL0C2UB, Fixpipe NZ→ND
              │               │
              └──────┬────────┘
                     │ CrossCoreSetFlag (AIC→AIV)
                     ▼
              ┌───────────────┐
              │  AIV (Vector)  │
              │ GM→UB: D      │  DataCopy
              │ Cast + Eltwise │  ascendc API
              │ UB→GM: C      │  DataCopy
              │               │
              └──────┬────────┘
                     │ CrossCoreSetFlag (AIV→AIC)
                     ▼
              C [M,N] {CType}
```

### 1.4 核心计算步骤

**融合算子核心步骤**：
```
1. Host Tiling — 计算 baseM/baseN/baseK, L1 depth, 核数
2. Kernel Launch — <<<usedCoreNum, stream>>> 启动 MIX Kernel（AIC/AIV 共入口）
3. BlockScheduler — 蛇形多核调度，分配 tile 坐标
4. AIC BlockMmad — K 轴迭代:
   4.1 GM→L1: A(Nz), B(Zn) — Te::Copy(CopyGM2L1{})
   4.2 L1→L0: A(L0A), B(L0B) — Te::Copy(CopyL12L0A/B{})
   4.3 MMAD: float 累加到 L0C — Te::Mad(MmadMxAtom{})
   4.4 L0C→UB: Fixpipe<FIXPIPE_TRAIT_SPLIT_M>（恒定路径，无条件分支）
4.5 CrossCoreSetFlag: AIC→AIV 通知数据就绪
5.  AIV Epilogue:
   5.1 CrossCoreWaitFlag: 等待 AIC 数据就绪
   5.2 GM→UB: D 张量 — DataCopy（单输入算子删除）
   5.3 Eltwise 计算 — ascendc API
   5.4 UB→GM: 结果写回 — DataCopy
   5.5 CrossCoreSetFlag: AIV→AIC 通知消费完成
6.  CrossCoreWaitFlag: AIC 等待 AIV 完成，进入下一 tile
```

**关键设计要点**：
1. **L1 Layout 不随转置变化** — `MakeLayoutAL1=Nz`、`MakeLayoutBL1=Zn` 是 Cube 硬件要求
2. **Tile 层不修改** — `[PATTERN]` 标注的硬件指令封装通过 trait 自动分发
3. **CrossCoreFlag 复用参考工程** — 禁止自定义 Flag ID，使用 `cv_sync_constants.h`
4. **L0C 输出单一路径** — 不再存在 `if (enableFusion) { ... } else { ... }` 分支，
   `block_mmad_swat.h` 恒定走 `Fixpipe<FIXPIPE_TRAIT_SPLIT_M>` 到 UB

### 1.5 内存管理（Buffer 规划）

#### AIC 侧 Buffer（Cube 数据通路）

| Buffer 名称 | 用途 | 大小计算 | TPosition | 标注级别 |
|------------|------|---------|-----------|---------|
| L1_A | A 矩阵滚动 Buffer | depthA1 × baseM × baseK × sizeof({AType}) | L1 | `[PATTERN]` |
| L1_B | B 矩阵滚动 Buffer | depthB1 × baseN × baseK × sizeof({BType}) | L1 | `[PATTERN]` |
| L0A | A 分块计算 Buffer | baseM × baseK × sizeof({AType}) | L0A | `[PATTERN]` |
| L0B | B 分块计算 Buffer | baseN × baseK × sizeof({BType}) | L0B | `[PATTERN]` |
| L0C | 累加结果 | dbL0C × baseM × baseN × sizeof(float) | L0C | `[PATTERN]` |

> MxMatmul 场景需额外规划 ScaleA/ScaleB 的 L1 Buffer。

#### AIV 侧 UB Buffer（仅融合算子，静态偏移分配）

| Buffer 名称 | 用途 | 大小计算 | 标注级别 |
|------------|------|---------|---------|
| UB_L0COut | L0C→UB Fixpipe 输出 | baseM × baseN × sizeof(float) | `[EXTEND]` |
| UB_Eltwise | D 张量暂存 | baseM × baseN × sizeof({EltwiseType}) | `[EXTEND]` |
| UB_Cast | Cast 输出暂存 | baseM × baseN × sizeof({CType}) | `[EXTEND]` |

> **融合算子禁止使用 TPipe 管理 UB**，采用静态偏移分配。

**UB 容量检查**：
```
总 UB 使用量 = UB_L0COut + UB_Eltwise + UB_Cast < TOTAL_UB_SIZE
```

---

## 2. 架构设计

### 2.1 多核切分策略

| 项目 | 说明 |
|-----|------|
| 切分维度 | M×N 二维切分（K 轴在核内迭代） |
| 单核任务量 | singleCoreM × singleCoreN，由 SWAT Tiling 引擎自动计算 |
| 使用的核数 | **强制动态计算**：`usedCoreNum = CeilDiv(M, singleCoreM) × CeilDiv(N, singleCoreN)` |
| 负载均衡方式 | 蛇形调度（BlockScheduler `[PATTERN]`） |

### 2.2 UB/L1 切分策略

| 项目 | 说明 |
|-----|------|
| L1 容量 | 由 SWAT Tiling 引擎管理 |
| L1 滚动深度 | depthA1/depthB1，由 Tiling 引擎计算 |
| baseM/baseN/baseK | 由 Tiling 引擎优化 |
| UB 容量（融合算子） | baseM × baseN × (sizeof(float) + sizeof({EltwiseType}) + sizeof({CType})) |
| 是否需要分 tile | 是，当 singleCoreM×singleCoreN > baseM×baseN 时核内多次迭代 |

### 2.3 分支场景覆盖

| 分支条件 | 处理策略 |
|---------|---------|
| 数据类型 | `[MODIFY]` 标注处修改类型别名 |
| 转置组合 | `[MODIFY]` 标注处条件化 GM Layout：Host 侧按 `transA/transB` 选择 `RowMajor/ColumnMajor`，L1 Layout 始终保持 `Nz/Zn`（Cube 硬件要求） |
| 大 shape | 多核 M×N 切分 + 核内 K 迭代，L1 滚动 |
| 小 shape | 减少核数，baseM/baseN 适当缩小 |
| M/N 尾块 | BlockScheduler 蛇形调度自动处理 `[PATTERN]` |
| K 对齐 | Host 侧 padding（如 mxfp 场景 K 到 64 倍数） |

### 2.4 融合算子实现要点

> **写伪代码时必须使用 Tensor API**，与 §1.2 API 映射表一致。
> 伪代码应标注 `[MODIFY]`/`[EXTEND]`/`[PATTERN]`/`[USER]`/`[SAMPLE]` 与参考工程代码对应。

#### 2.4.1 Kernel 入口（MIX 模式）

```cpp
// [PATTERN] MIX Kernel 入口（参考工程 matmul_kernel_fused.h；Developer 不应修改结构）
__global__ __aicore__ void {OperatorName}FusedKernel(GM_ADDR dA, GM_ADDR dB,
    GM_ADDR dScaleA, GM_ADDR dScaleB, GM_ADDR dOutput, GM_ADDR dD,  // dD [USER]
    const QuantMatmulTilingData tilingData)
{
    if ASCEND_IS_AIV {
        RunAIV(params);   // [PATTERN] AIV: Epilogue 入口
    } else {
        RunAIC(params);   // [PATTERN] AIC: BlockMmad 入口
    }
}
```

#### 2.4.2 AIC 侧流程（L0C→UB 恒定路径）

```cpp
// [PATTERN] AIC 侧：BlockMmad + Fixpipe SPLIT_M（无条件分支）
for (k_iter = 0; k_iter < kL1Iter; k_iter++) {
    // GM→L1→L0→MMAD（Tensor API，[PATTERN]，Developer 不修改）
}
// [PATTERN] L0C→UB（唯一输出路径）
auto ubTensor = Te::MakeTensor(Te::MakeUBmemPtr<float>(0), layoutUB);
Te::Fixpipe<FIXPIPE_TRAIT_SPLIT_M>(ubTensor, l0C, Te::FixpipeParams{FINAL_ACCUMULATION});
// [PATTERN] AIC→AIV 同步（使用参考工程 cv_sync_constants.h 常量）
CrossCoreSetFlag<mode, pipe>(CvSync::AIC_TO_AIV_FLAG + countId);
CrossCoreWaitFlag<mode, pipe>(CvSync::AIV_TO_AIC_FLAG + countId);
```

#### 2.4.3 AIV 侧 Epilogue 伪代码（Developer 主战场）

```cpp
// 在 include/epilogue/<op>_epilogue.h 中实现；CV 同步由 Kernel 层统一管理
// [PATTERN] 三接口：Init / UpdateParams / operator()
// 1. L0C→UB 已由 AIC 侧 Fixpipe 完成；AIV 直接从 UB offset 0 读取 mmResult
auto mmLocal = ubBuf_.template GetWithOffset<float>(count, 0);

// 2. [USER] 加载融合输入（单输入算子如 Relu 删除此段）
DataCopy(dLocal, gmD[offset], alignedLen);
PipeBarrier<PIPE_MTE2>();  // 跨 pipe：MTE2 → V

// 3. [USER] Eltwise 计算（Div / Mul / Add / Relu / ...，本行是算子核心差异）
Div(cLocal, mmLocal, dLocal, count);

// 4. [SAMPLE] 输出 Cast（输出 float 可删除；half/bf16 必须保留）
Cast(castOut, cLocal, RoundMode::CAST_RINT, count);

// 5. [PATTERN] 写回 GM
PipeBarrier<PIPE_V>();     // 跨 pipe：V → MTE3
DataCopy(gmC[offset], castOut, alignedLen);
```

**PipeBarrier 最小集规则**：
- 仅在**跨 pipe 依赖**处添加 PipeBarrier
- 同一 pipe 内的连续操作（如连续 V pipe 的 Cast→Add→Cast）硬件保序，**禁止添加冗余 Barrier**
- CrossCoreSetFlag/WaitFlag 使用 `PIPE_S`（系统流水，控制流指令专用）

**Buffer 需求**：与 §1.5 AIC 侧 + AIV 侧 Buffer 一致。

---

## 3. 工程结构（标注修改点）

基于 `skills/ascendc-direct-invoke-template/references/matmul_fusion_kernel/` 参考工程
（扁平目录结构，本 skill 仅提供融合路径）：

```
ops/{operator_name}/
├── src/
│   └── matmul_fused_swat.cpp        # [MODIFY]+[USER] 融合 Host Launcher
├── include/
│   ├── kernel/
│   │   └── matmul_kernel_fused.h    # [PATTERN] MIX 模式 Kernel 模板（Developer 不改）
│   ├── block/
│   │   ├── block_mmad_swat.h        # [PATTERN] BlockMmad（L0C→UB Fixpipe SPLIT_M 单路径）
│   │   ├── block_mmad.h             # [PATTERN] BlockMmad 基类
│   │   └── block_scheduler.h        # [PATTERN] 蛇形调度
│   ├── epilogue/
│   │   ├── cv_sync_constants.h      # [PATTERN] CV 同步常量
│   │   ├── div_epilogue.h           # [USER]+[SAMPLE] 主样板（mxfp8+Div）
│   │   └── epilogue_skeleton.h      # [USER] 三接口骨架
│   ├── policy/*.h                   # [PATTERN] Dispatch Policy
│   ├── tile/*.h                     # [PATTERN] 硬件指令封装（不修改）
│   ├── tiling/
│   │   ├── tiling_data.h            # [MODIFY]+[EXTEND] Tiling 参数
│   │   └── tiling_swat.h            # [CONFIG] SWAT Tiling 引擎
│   └── utils/
│       ├── constants.h              # [CONFIG] 全局常量
│       ├── hardware_constants.h     # [PATTERN]+[SAMPLE] UB_SIZE 等硬件级常量
│       └── tiling_key.h             # [EXTEND] 转置模式枚举
├── common/                          # [PATTERN] 跨算子共享工具（block/host/kernel utils）
├── scripts/
│   ├── gen_data.py                  # [MODIFY]+[USER] 测试数据生成
│   └── verify_result.py             # [MODIFY] 精度验证
├── third_party/
│   └── tensor_api/                  # [PATTERN] Tensor API 头文件与模板库
├── CMakeLists.txt                   # [MODIFY]+[CONFIG]（仅融合 target）
└── run.sh                           # [MODIFY]
```

> **注意**：本 skill 只产出融合算子工程。参考工程无 `base/` / `fused/` 分层，无 `matmul_swat.cpp` 单算子文件。
> 通过 `init_operator_project.sh --template matmul` 一条命令复制整个扁平工程。

---

## 4. 确认清单

### 通用检查
- [ ] 多核切分策略已确定（M×N 二维切分，蛇形调度）
- [ ] Buffer 规划已完成（AIC L1/L0 + AIV UB）
- [ ] 分支场景已覆盖（转置组合、大/小 shape、尾块、对齐）
- [ ] `[MODIFY]`/`[EXTEND]`/`[USER]` API 映射已验证
- [ ] `[PATTERN]` API 已确认无需修改
- [ ] `[SAMPLE]` 硬编码已按 `references/matmul_fusion_guide.md` “附录 A：[SAMPLE] 重评清单”逐项重评估

### 融合算子检查（本 skill 强制）
- [ ] MIX 模式（无 `__cube__`；`__aicore__` + `ASCEND_IS_AIC/AIV` 分发）
- [ ] L0C→UB Fixpipe 恒定路径（`FIXPIPE_TRAIT_SPLIT_M`，无 `enableFusion` 开关）
- [ ] CrossCoreFlag 使用参考工程常量（`cv_sync_constants.h`）
- [ ] AIV Epilogue PipeBarrier 仅在跨 pipe 依赖处添加
- [ ] 工程**不包含**单算子残留（`matmul_swat.cpp`、`matmul_kernel.h`、`--mode single/both`）
- [ ] `CMakeLists.txt` 仅包含融合 target（`matmul_fused_swat`）
- [ ] `mmadParams` 仅 5 个 GM 地址（`ubAddr`/`enableFusion` 已删除）

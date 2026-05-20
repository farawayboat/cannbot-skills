---
name: catlass-op-design
description: 在已有算子需求（输入输出、dtype、布局、目标芯片）的基础上，决定 op_kernel 内部如何用 catlass 模板拼装计算 pipeline——选 ArchTag / BlockMmad / BlockEpilogue / BlockScheduler / Kernel，匹配参考 example，必要时设计自定义 Tile Epilogue。本 skill **只产出 catlass kernel 代码生成所需的选型决策**，工程层（命名、目录、OpDef、Tiling 注册、构建、上库）由 cannbot 主线负责。
---

# Catlass Kernel 设计

> **职责边界**：本 skill 仅决定 **op_kernel 内部 catlass 模板如何拼装**。算子工程结构、目录约定、OpDef、`ASCENDC_TPL_*` 宏、TilingData 落盘位置、构建命令、UT/ST、上库流程一律不在本 skill 范围内——这些由 cannbot 主线（`ops-registry-invoke-workflow` / `ascendc-ops-architect` / `ascendc-tiling-design` / `ascendc-registry-invoke-template`）规定。

## 输入

由调用方（通常是 `catlass-op-architect`）准备：

| 字段 | 说明 |
|------|------|
| 算子功能 | 例如：`D = GELU(A × B)` |
| 输入 / 输出 | dtype（fp16 / bf16 / fp32 / int8）、shape、布局（RowMajor / ColumnMajor / NZ） |
| 目标芯片 | ascend910b / ascend910_93 / ascend950 |
| 转置约定 | `transA` / `transB` 取值范围（来自上游算子契约） |
| 是否量化 | W8A8 / W8A16 / 否 |

信息不全则向上游 agent 追问，**禁止臆测**。

## 前置

| 检查项 | 说明 |
|--------|------|
| Catlass 源码可读 | 工作区可访问 `catlass/include/`、`catlass/examples/`、`catlass/docs/`；缺失由调用方处理（不是本 skill 的工程职责） |
| 必读参考 | 本 skill `references/` 下全部文件 |

### 必读参考

| 文件 | 用途 |
|------|------|
| [matmul-templates.md](references/matmul-templates.md) | catlass GEMM 模板清单与 DispatchPolicy 速查 |
| [epilogue-components.md](references/epilogue-components.md) | Epilogue 组件（Tile / Block 两层）清单与组合模式 |
| [custom-epilogue.md](references/custom-epilogue.md) | 自定义 Tile Epilogue 的设计契约 |
| [design-document.md](references/design-document.md) | 选型表格章节模板（嵌入 DESIGN.md 的 catlass 部分） |

---

## 选型方法

### Step 1：定位最接近的 catlass example

阅读 `catlass/examples/` 下与算子形态最接近的样例，记录路径与选型理由（例如 `00_basic_matmul` 作基线，`03_matmul_add` 看 BlockEpilogue 组装，`12_quant_matmul` 看 AIC/AIV 协同）。**只读结构、抄组件组合思路，不照搬 example 本身**。

### Step 2：组件选型表格

| 层级 | 字段 | 来源 |
|------|------|------|
| Arch | `ArchTag`（如 `Arch::AtlasA2`） | 目标芯片 → `catlass/include/catlass/arch/` |
| BlockMmad 主算 | `DispatchPolicy` + `L1TileShape` + `L0TileShape` + `AType/BType/CType` | `catlass/include/catlass/gemm/block/` |
| BlockEpilogue | DispatchPolicy + Tile 槽序列（详见 Step 2.5） | [epilogue-components.md](references/epilogue-components.md) |
| BlockScheduler | Swizzle 类型（如 `GemmIdentityBlockSwizzle<offset, direction>`） | `catlass/include/catlass/gemm/block/scheduler/` |
| Kernel 类型 | `BasicMatmul` / `MatmulEpilogue` / `MatmulActivation` / `QuantMatmulMultiStageWorkspace` 等 | `catlass/include/catlass/gemm/kernel/` |

### Step 2.5：BlockEpilogue 槽位清单（关键前置）

> **只要 BlockEpilogue 不是 `void`，本步骤强制执行**。catlass 的 `BlockEpilogue` 是按 `DispatchPolicy` **特化**的——每个 DispatchPolicy 对应一份 `block_epilogue_*.hpp` 中的特化模板，**Tile 槽数量、顺序、签名固定**，不能随意追加 / 删减。

操作步骤：

1. 选定 `EpilogueDispatchPolicy`（如 `EpilogueAtlasA2PerTokenDequant<UB_STAGES>`、`EpilogueAtlasA2ElemWiseNoSource`、`EpilogueAtlasA2ElemWiseOneSource` 等）后，立即打开 `catlass/include/catlass/epilogue/block/block_epilogue_<policy>.hpp` 对应特化。
2. 读出该特化的**模板形参列表**（每个形参就是一个 Tile 槽），列出**槽位清单**：

   | 槽位 # | 模板形参名 | 期望接口签名 | 必要的 typedef / 常量 |
   |--------|-----------|------------|---------------------|
   | 1 | 例如 `TileRowBroadcastMul_` | `operator()(ubOut, ubIn0, ubIn1)` | `TileShape` |
   | 2 | 例如 `TileBroadcastOneBlk_` | `operator()(ubOut, ubIn0)` | `COMPUTE_LENGTH` |
   | … | … | … | … |

3. 逐槽决策——把每个槽标记为以下三类之一：

   | 标记 | 含义 | 后续动作 |
   |------|------|---------|
   | ✅ 现成 | catlass 提供的现成 Tile 直接满足 | 在选型表写入现成 Tile 类名 |
   | 🔧 粒度 A 自定义 | 现成 Tile 数学行为不匹配，但**接口签名能严格对齐** | 进入 Step 3，按粒度 A 写自定义 Tile 契约 |
   | ❌ 槽不够 / 签名差异大 | 没有合适槽位（如想插一个 Activation 槽，但 BlockEpilogue 特化里没有） | 进入 Step 3，按粒度 B 写新 BlockEpilogue 特化（重得多，慎选） |

4. **典型陷阱**（务必排查）：
   - 想把 GELU / SILU 等 Activation 接到 dequant pipeline 末尾 → 看 `EpilogueAtlasA2PerTokenDequant` 特化，会发现**没有** Activation 槽位（5 个槽分别是 `TileRowBroadcastMul / TileBroadcastOneBlk / TileOneBlkColumnBroadcastMul / TileCopy / EpilogueTileSwizzle`）。此时**不要**误用 27_matmul_gelu 的 `EpilogueAtlasA2ElemWiseNoSource` 路径——它对应的是 `MatmulActivation` Kernel，不是 `QuantMatmulMultiStageWorkspace`。正确做法是用粒度 A：把 Activation 折进 `TileOneBlkColumnBroadcastMul_` 槽（数学上 fp32 域是结合的，融合无损）。
   - 想新增任意 dtype Cast → `TileCopy` 槽通常已包含 `CopyUbToGmD` 的隐式 Cast，再加一遍是浪费 UB。

> **本 step 输出**：槽位清单 + 每槽决策（✅ / 🔧 / ❌）。把这份清单写进 DESIGN.md 的 BlockEpilogue 选型小节。

### Step 3：自定义 Tile（按 Step 2.5 的决策）

按 [custom-epilogue.md](references/custom-epilogue.md) 写出契约：

- **粒度 A（推荐）**：替换 BlockEpilogue 特化中某个 Tile 槽。契约必须包含「目标槽位」+「现成 Tile 的接口签名」+「数学行为差异」。**接口签名（模板形参集合 / `operator()` 入参 / 必要 typedef）必须与现成 Tile 严格对齐**，BlockEpilogue 才能直接替换。
- **粒度 B（重）**：写新 BlockEpilogue 特化。契约必须包含「新 DispatchPolicy 类型」+「Tile 槽序列定义」+「主循环伪代码」。代码量约 500–700 行，谨慎选择。

不写可编译代码。

### Step 4：识别需要分支实例化的条件

catlass 是模板库，**任何会改变 catlass 模板参数的条件**都需要在 op_kernel 入口分支实例化。识别清单：

| 条件 | 影响 catlass 模板 |
|------|-------------------|
| 输入/输出 dtype | `BlockMmad` 的 `AType` / `BType` / `CType` |
| `transA` / `transB` | catlass `LayoutA` / `LayoutB` |
| Swizzle offset / direction | `BlockScheduler` |
| Activation 变体（GELU / SILU / …） | BlockEpilogue 中的 Tile 组件 |
| BUFFER_MODE / Preload 等 | DispatchPolicy |

把这些条件**枚举出取值集合**——**调用方**会按主线规范将它们落到 host TilingKey 装配机制；本 skill 只产出"哪些条件、各自取值集合、合法组合"。

### Step 5：Workspace 量级

记录 catlass kernel 的 `GetWorkspaceSize` 来源（哪个 catlass `Kernel::GetWorkspaceSize` 函数 / 表达式），不计算具体字节数（具体计算落到主线 tiling 阶段）。

---

## 产出

按 [design-document.md](references/design-document.md) 模板，向上游 agent 提交以下章节内容（**不**关心最终落到哪个文件）：

1. **参考 Example 与选型理由**
2. **Catlass 组件选型表**（Step 2 表格填实）
3. **BlockEpilogue 槽位清单**（Step 2.5；BlockEpilogue ≠ void 时强制）
4. **Kernel 适配方案**：catlass example 的 `main()` host launch 拆为「上游 host tiling + op_kernel device 调用」的拆分思路；不写 host tiling 字段定义
5. **需要分支实例化的条件**（Step 4 清单 + 合法组合）
6. **Workspace 量级来源**（Step 5）
7. **自定义 Tile 契约**（如有，注明粒度 A / B）

调用方负责把这些内容嵌入它管理的 DESIGN.md 模板。

---

## NEVER / ALWAYS

**NEVER**：
- 在选型输出中规定算子目录、文件名、CMake 选项、构建命令——这些是工程层职责
- 决定 host TilingKey 装配语法（`ASCENDC_TPL_ARGS_DECL` 等是主线约定）
- 决定 OpDef / InferShape / Tiling 注册写法
- 把 catlass example 整份照抄进设计输出
- 信息不全时臆测需求

**ALWAYS**：
- 选型用**表格**呈现，不贴大段代码
- BlockEpilogue ≠ void 时**先**列槽位清单（Step 2.5），再决定 ✅ / 🔧 / ❌
- 对每个分支条件给出取值集合与合法组合
- 自定义 Tile 先确认 catlass 无现成组件再设计，并显式标注粒度（A / B）
- 引用 catlass 仓库内的具体路径（`catlass/include/...` / `catlass/examples/...`）

---

## 参考资料

| 文件 | 用途 |
|------|------|
| [design-document.md](references/design-document.md) | catlass 章节模板 |
| [matmul-templates.md](references/matmul-templates.md) | GEMM 模板清单 |
| [epilogue-components.md](references/epilogue-components.md) | Epilogue 组件清单与组合 |
| [custom-epilogue.md](references/custom-epilogue.md) | 自定义 Tile 契约 |
| `catlass/examples/` | 选型参考 |
| `catlass/docs/3_API/gemm_api.md` | catlass GEMM API 分层模型 |

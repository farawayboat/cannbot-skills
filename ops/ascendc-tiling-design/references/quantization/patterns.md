# Quantization 类算子 Tiling 场景路由

> 本文档用于 quant 类算子在子工作流接入时的**场景判定 + 策略选择**。确定场景后，按链接进入对应详细文档。
>
> **当前覆盖范围**：
> - ✅ **动态 MX 量化**（mx-floor / mx-cublas / mx-custom-max + 共享指数 E8M0 + FP4/FP8 + 三模板 A/B/C + 尾轴 FP8 最佳实现）
> - ✅ **静态量化**（外部输入 scale/zp，per-tensor / per-channel / per-head 三类粒度，per-channel 在尾轴 < 32B 时自动降级 PC_NDDMA；real-quant + fake-quant）
> - 📋 其他动态量化（absmax / minmax / percentile / per-tensor / per-axis(reduce=尾轴/非尾轴)）— 占位，骨架可借用 MX 模板，公式插槽需自实现
>
> **适用平台**：arch35 / ascend950（DAV_3510）。

---

## 🚨 强制问诊门控（HARD GATE — 进入路由前必走）

> **子工作流接入 quant 类算子时，第一动作必须是问诊**。在用户对**算子卡片 YAML** 给出明确"是 / 否 / 修改"确认之前，**禁止**：
> - 加载 §1 / §2 / §3 任何具体 tiling/kernel reference；
> - 派发下游 architect / developer / tester 等 subagent；
> - 创建 / 修改 REQUIREMENTS / DESIGN 等设计文档；
> - 接受"按建议"/"差不多"/"看着像"等模糊回复作为确认。
>
> 本节只规定**问诊流程 + 门控判定**。每轮的具体选项、追问模板、算子卡片 YAML 模板、约束矩阵、确认要点见 [intake-checklist.md](intake-checklist.md)。

### 问诊流程（四步）

| 步骤 | 动作 | 通过条件 |
|---|---|---|
| **Q1 子分类** | `AskUserQuestion` 三选一：静态 / 动态 MX / 其他动态 | 用户明确选定；模糊回复按 checklist §Q1 追问（scale 来源 / y dtype / scale 编码） |
| **Q2 量化粒度** | 按 Q1 分支问：静态 = PT / PC / PH（PC 在尾轴 < 32B 时由 host 自动降级 PC_NDDMA，无需用户配置）；MX = **per-block 单轴**（+ 量化轴位置 + blocksize）；其他动态 = PT / per-axis(reduce=尾轴 / 非尾轴) | 用户明确选定；非法组合（如 MX per-tensor / per-channel）原地拒绝 |
| **Q3 dtype·公式·原型** | 一次并发问 dtype 矩阵 / scaleAlg / zp / roundMode / direction / 融合 / 算子原型（inputs/outputs/attrs） | 全部字段有值，且与 [intake-checklist.md §Q3.1](intake-checklist.md) 约束矩阵不冲突 |
| **算子卡片确认** | 主 agent 贴出 [intake-checklist.md §Q3.2](intake-checklist.md) 的算子卡片 YAML 终稿 | 用户回复明确"是 / 否 / 修改"；任一字段 ⚠️ 或冲突 → 回炉对应 Q 重问 |

### 门控判定（每次推进前必查 3 项）

进入 §1 / §2 / §3 之前，必须满足：

1. 对话或 LOG 中存在一条**由主 agent 发出**、内容为算子卡片 YAML 完整段的消息；
2. 用户对该消息回复明确"是 / 否 / 修改"；若用户回了"修改"，必须重贴卡片二次确认；
3. 卡片中 `category` / `granularity` / `prototype` / `formula` 四块**无空字段、无 ⚠️**。

任一项缺失 → 视为门控**未通过**，主 agent 暂停其他动作，回到对应 Q 续问。

### 违规处理

| 情况 | 处理 |
|---|---|
| 已加载 §1 reference 或派发 subagent，但未做 Q1–Q3 | 立即中止；已生成的中间产物标记为草稿，禁止打补丁 |
| 卡片字段不齐就进入路由表 | 回炉对应 Q，重出卡片 YAML 让用户重新确认 |
| 由 subagent 代问 Q1–Q3 | 整段作废，必须由主 agent 通过 `AskUserQuestion` 直接对接用户 |

> 卡片确认后才进入下面的路由表；卡片 YAML + formula 段作为 prompt 上下文交给下游 architect。本子工作流不接管主流程 1.2 需求分析。

---

## 场景判定流程（卡片确认后）

```
卡片确认 → category 已落
    │
    ├─ category = dynamic_mx      → §1 MX 量化（深度覆盖）
    │   └─ 由 granularity (per-block 单轴) + 量化轴位置 + blocksize 选模板 A/B/C
    │
    ├─ category = static          → §2 静态量化（深度覆盖）
    │   └─ 由 granularity (PT/PC/PH) 选 SelectMode；PC 在尾轴 < 32B 时由 host 自动降级 PC_NDDMA
    │
    └─ category = dynamic_other   → §3 其他动态量化（占位）
        └─ 骨架可借 §1 模板 A/B，公式插槽按 D5 自实现
```

---

## §1 MX 量化（深度覆盖）

> **触发条件**：卡片 `category = dynamic_mx`。
>
> **入口要点**：BaseCalc 合轴后视图 `(P, Q, M, isTailAxis, K, B)` —— P=preAxisSize, Q=quantAxisSize, M=postAxisSize, K=ceil(Q/B), B=blockSize。

### 1.1 模板路由（合轴后 dispatch）

```
BaseCalc → (P, Q, M, isTailAxis, K, B)
        │
        ▼
IsOptForNotLastQuantAxis 准入？（非尾轴 + B==32 且 M∈[64,128] / 或 M>128 + groupPerUb>0）
  ├─ ✓                                  → 模板 B（非尾轴优化）
  │      ├─ M ≤ 128                     → B-小尾（tilingKey 1xxxx）
  │      └─ M > 128                     → B-大尾（tilingKey 2xxxx）
  └─ ✗
        │
        ▼
  isTailAxis && B==32?
        ├─ ✓                            → 模板 C（tilingKey 10/11/12）
        └─ ✗                            → 模板 A（通用兜底）
                 ├─ 非尾轴 + M > maxUbAvailable      → A-1（key 110/111）
                 ├─ 非尾轴 + M ≤ maxUbAvailable     → A-2（key 120/121）
                 └─ isTailAxis + B≠32              → A-3（key 100/101）
```

| 模板 | 适用 | TilingData | tilingKey |
|---|---|---|---|
| **A 通用** | 尾轴 B≠32 / 非尾轴小尾非 BS32 / 非尾轴极小 M | `DynamicMxQuantTilingData` | 100/101/110/111/120/121 |
| **B 非尾轴优化** | 非尾轴大尾 M>128（B-大尾）/ 非尾轴小尾 M∈[64,128] 且 B=32（B-小尾） | `DynamicMxQuant4OptimizeTilingData` | 1xxxx / 2xxxx |
| **C 尾轴 BS=32** | isTailAxis 且 B=32（含 Q<32 夹紧情形） | `DynamicMxQuantTailAxisTilingData` | 10/11/12 |

完整路由 + per-core 计算量 + TilingData 字段速查见 [mx-quant-tiling.md §4-§5](mx-quant-tiling.md)。

### 1.2 实施阶段流程

| 阶段 | 输出 | 参考入口 |
|---|---|---|
| **1.2.1 Tiling 设计** | TilingKey 编码 + TilingData 字段（含模板差异）+ 切核 + UB 切分 | [mx-quant-tiling.md](mx-quant-tiling.md) §0 入口 → §3 三模板分述 |
| **1.2.2 Kernel 实现** | 偏移公式 + 数据搬运（含跨距）+ 主循环（含双缓冲流水）+ Compute VF 段 | [mx-quant-kernel.md](mx-quant-kernel.md) §1-§4 |
| **1.2.3 尾轴 BS=32 + FP8 实现照抄**（高频场景，含前置融合） | 完整 VF (MaxExp / Scale / Data 三段) + AutoTiling (m×n) + 15 字段 TilingData + 前置融合插槽契约 + 踩坑速查 | [mx-quant-tail-axis-fp8.md](mx-quant-tail-axis-fp8.md) 全文 |

> **路由强约束**：模板 A/B/C 的 TilingData 字段集与 Kernel 主类**不可互相借用**。同仓库已有的其他 quant 算子可作为**工程结构**（CMakeLists / 目录布局 / OpDef 注册 / apt 文件骨架）参考，但**设计骨架**（合轴 / TilingKey 编码 / 切核 / TilingData 字段集 / Kernel 主类结构）必须 100% 套用本节 reference。

### 1.3 关键决策（卡片落定，开发前确认）

| 决策点 | 选项 | 影响 |
|---|---|---|
| **量化轴位置** | 尾轴 (-1) / 非尾轴 / 任意轴 | 决定路由是否进 C；任意轴需实现全部路径 |
| **blocksize** | 仅 32 / 32 倍数 ≤ 1024 / 自定义 | B=32 解锁模板 C；B>320 不能走非尾轴优化 |
| **目标 dtype** | FLOAT4_E2M1 (40) / FLOAT4_E1M2 (41) / FLOAT8_E4M3FN (36) / FLOAT8_E5M2 (35) | FP4/FP8 编译期分离；FP4 末维必须偶数 |
| **scaleAlg** | 0 (OCP/mx-floor) / 1 (cuBLAS, 仅 FP8) / 2 (扩展 FP4, 仅 FP4_E2M1 + B=32) | calcMode 映射 + dtype 约束矩阵 |
| **输入 dtype** | FP16 / BF16 / 全部 | binary 实例化维度（DTYPE_X × DTYPE_Y） |

### 1.4 反模式速查（开发踩坑）

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| InferShape 给 mxScale 末维 `((K+2)//2)*2`（多一格 pad） | 必须 `ceil(K/2)*2`，与 kernel `scaleColNum_` 紧凑写出对齐；否则 scale 通过率仅 6-22% |
| 把 scaleAlg / calcMode / roundMode 编进 TilingKey | 这些应进 TilingKey 低位（B-小尾/大尾）或保持单一 key（模板 C 仅 10+scaleAlg）；dtype 一律走 binary `DTYPE_X/DTYPE_Y` 编译宏，不进 TilingKey |
| 模板 A ubDim=2 路径漏掉跨 preK 跳转 | `Process` 主循环里 `(loopIdx + blockLoopOffset) % uo == 0` 时必须 `xGmOffset += M × (blockCount-1)`，跨过 preK 边界 |
| FP4 输出 + B=32 走通用路径 | scaleAlg=2 + FP4_E2M1 + B=32 才走 V2 扩展路径；普通 FP4 走模板 C |
| 前置融合（gelu/silu/RMSNorm）忘记把 fp32 临时 buffer 算进 UB 预算 | 模板 C 的 `maxUbBlockNum` 公式里每多 1 个 fp32 中间 buffer，per-256-tile 字节 +1024；不算进去会 UB 欠分配导致 VEC 越界 |
| 借用同仓库不匹配算子的设计骨架（例如把 fake_quant per-tensor 当 DynamicMxQuant per-block 范式）| 设计骨架 100% 套本节 reference；同仓库算子只能给工程结构 |

---

## §2 静态量化（深度覆盖）

> **触发条件**：卡片 `category = static`。
>
> **范围**：外部输入 `scale` / `zero_point` 的 real-quant 与 fake-quant，含 per-tensor / per-channel / per-head 三类粒度。per-channel 在尾轴 < 32B 且切合轴时由 host 自动降级到 PC_NDDMA 模板（运行时模板切换，非用户配置）。

### 2.1 粒度路由（SelectMode + PC ⇄ PC_NDDMA 降级）

```
SelectMode：
  scale.numel == 1                     → PER_TENSOR (PT)
  scale.numel != 1 && axis == rank-1   → PER_CHANNEL (PC)
  scale.numel != 1 && axis != rank-1   → PER_HEAD (PH)

PC 运行时降级（host 自动判定，非用户配置）：
  PC && dim1 < 32 && blockAxis == 0    → PER_CHANNEL_NDDMA (PC_NDDMA)
                                          （尾轴 < 32B 时改走 NDDMA 多 loop 搬运）
```

| 粒度 | 合轴后视图 | 切核轴竞争 | UB tile | scale/zp 形态 |
|---|---|---|---|---|
| **per-tensor (PT)** | `(1, N)` | 固定切 dim1（N） | `1 × baseLen` 一维 | 标量，独立 32B Queue，整核共享 |
| **per-channel (PC)** | `(M, N)` | dim0 vs dim1 二选一 | `baseN × baseLen` 二选一（多行 / 单行退化）| 长度 tailDim 向量，按 baseLen 段加载 |
| **per-channel NDDMA (PC_NDDMA)** | 同 PC | 同 PC | 同 PC（无 cacheLine 对齐） | 同 PC，搬运 API 改 `MultiCopy` |
| **per-head (PH)** | `(B, M, N)` | dim0 / dim1 / dim2 三路竞争 | 三级退化（整块 / 整行 / 部分列） | 长度 M 向量，按行索引 |

### 2.2 实施阶段流程

| 阶段 | 输出 | 参考入口 |
|---|---|---|
| **2.2.1 Tiling 设计** | SelectMode + 合轴 + 四类切核策略（PT/PC/PC_NDDMA/PH）+ UB 切分（含 baseN × baseLen 二维）+ TilingData 字段 + 函数拆分（TilingResult） | [static-quant-tiling.md](static-quant-tiling.md) §一–§六 |
| **2.2.2 Kernel 实现** | 四类 kernel 视图 + UB Queue 分配 + 各场景偏移参数 + VF Compute 三段式 + fake-quant mask 链路 + arch35 条件分支 | [static-quant-kernel.md](static-quant-kernel.md) §二–§十 |
| **2.2.3 TilingKey 编码** | 维度选择原则（粒度 / zpDtype / div / round / sqrt 进 TilingKey；x/scale/y dtype + shape + coreNum 不进） | [static-quant-tiling.md §七](static-quant-tiling.md) |
| **2.2.4 fake-quant 专项** | mask 链路三跳 cast + UB 预算翻倍 + 数值陷阱 | [static-quant-kernel.md §九](static-quant-kernel.md) |

### 2.3 关键决策（卡片落定，开发前确认）

| 决策点 | 选项 | 影响 |
|---|---|---|
| **粒度** | per-tensor / per-channel / per-head | 决定 SelectMode 分支与切核策略；PC 在尾轴 < 32B 时由 host 自动降级 PC_NDDMA，无需用户配置 |
| **对称性** | symmetric（zp 恒 0 可省）/ asymmetric（必传 zp） | TilingKey 是否含 zp；VF 是否做 Adds |
| **real / fake** | real-quant（输出低 bit）/ fake-quant（输出仍 float + mask） | fake 多 mask 输出、回乘 scale；UB 预算翻倍（fp32 ~68B/elem、fp16 ~46B/elem） |
| **输出 dtype** | int8 / uint8 / int4 / int32 / float8_e4m3fn / float8_e5m2 / hifloat8 / 同输入(fake) | CastTrait 选择 + UB 字节预算 + arch35 浮点溢出寄存器开关 |

### 2.4 反模式速查（开发踩坑）

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| 静态量化 Tiling 入口单函数 400+ 行 | **TilingResult 中间结构体 + 函数拆分**：SelectMode / CalcPT / CalcPC / CalcPH / WriteTilingData |
| per-tensor 写 `blockAxis=0, ubAxis=0` | 应为 `blockAxis=1, ubAxis=1`（PT 切拉平后的 N 轴）；PT kernel 不读这两字段不报错，但与规范不符 |
| PC 一次性把完整 `[tailDim]` scale/zp 装 UB | `baseN × baseLen` 二维 tile，scale/zp 按 baseLen 段加载，跨 baseN 行复用 |
| 行无关字节（scale/zp）按 `× baseN` 计入 → `maxN` 算错 | scale/zp 单独计入"行无关常驻"段，不乘 baseN |
| PC 与 PC_NDDMA 混在一个模板里 `if` 分支 | 拆 `mode`：`PER_CHANNEL` 与 `PER_CHANNEL_NDDMA` 各一份模板 + 各自 TilingKey |
| per-head kernel `ProcessParamOneLoop` 漏掉内层 `baseLen` 循环 | `ProcessParamLoop` 外层 n 批次内**必须**有 `blockLen_/baseLen_` 的 len 内循环；漏掉时 ubAxis=2 路径静默丢输出 |
| CastTrait 字段（RegLayout / RoundMode）凭印象写 | 对照 base 类一字不差复制；half ↔ fp32 用 `ZERO + UNKNOWN` |
| dav_3510 用 `MicroAPI::Reciprocal` | 该 API 不存在；PT 用 host `1/scale` 标量、PC/PH 用 `Div<float, ZEROING>` 直接除 |
| kernel `*_regbase.h` 不 include `*_tiling_key.h` | codegen 解析不到 `ASCENDC_TPL_ARGS_DECL` → "couldn't infer D_T_X"；每份 kernel 头都 include |
| fake-quant 沿用 `headNum` 切核 → 小 headNum 欠并行 | 按拉平后 `numel` 切（per-tensor），充分利用核数 |

---

## §3 其他动态量化（占位）

> **触发条件**：卡片 `category = dynamic_other`（absmax / minmax / percentile / 自定义公式族）。

当前本子工作流未深度覆盖此族。建议路径：

1. **per-block 骨架可复用 §1**：模板 A/B 的合轴 + 切核 + UB 切分逻辑通用，仅 `ComputeScale` 算法插槽要按公式重写（absmax: `absmax/Qmax`；minmax: `(max-min)/(qmax-qmin)` + zp）；fp32 scale 一般不需 post 重排
2. **per-axis 模板**不在本子工作流范围；走父 skill `ascendc-tiling-design` 的 `reduction/` + `elewise/` 组合，或参考同仓库 `dynamic_quant` 算子
3. 后续在本目录下扩 `dynamic-peraxis-*.md` / `absmax-minmax-specifics.md`

---

## 跨场景参考

| 主题 | 文档 |
|---|---|
| **问诊清单**（Q1/Q2/Q3 完整选项 + 算子卡片 YAML 模板 + 约束矩阵）| [intake-checklist.md](intake-checklist.md) |
| MX host tiling 三模板分述 | [mx-quant-tiling.md](mx-quant-tiling.md) |
| MX kernel 四实现 + 数据连续性 | [mx-quant-kernel.md](mx-quant-kernel.md) |
| MX 尾轴 + B=32 + FP8 实现照抄 | [mx-quant-tail-axis-fp8.md](mx-quant-tail-axis-fp8.md) |
| 静态 host tiling 四模板（PT / PC / PC_NDDMA / PH）+ TilingResult 函数拆分 + 完整伪代码 | [static-quant-tiling.md](static-quant-tiling.md) |
| 静态 kernel 偏移参数 + VF 化最优实践 + fake-quant mask 链路 | [static-quant-kernel.md](static-quant-kernel.md) |

---

## 与父 skill / 兄弟子工作流的边界

| 技能 | 本子工作流 vs 对方 |
|---|---|
| 父 `ascendc-tiling-design` | 父给通用 Tiling 方法论（多核切分原则、UB 规划框架、reduction/elewise/broadcast/matmul 各类）；本子工作流给 **quant 算子在 arch35 上的具体模板**（MX A/B/C + 静态 PT/PC/PH） |
| `reduction/` 子工作流 | reduction 给纯归约算子的合轴 + AR/ARA 模板；本子工作流的动态量化族在 reduce scale 时**复用**对方的归约模式，但量化主干仍在本目录 |
| `elewise/` 子工作流 | elewise 给逐元素算子的 ubFormer / 升精度分支；本子工作流的量化 kernel 在公式段**可借鉴** elewise 的 UB 预算思路，但 scale 加载、cast 链路、mask 输出等是 quant 专属 |

# Design.md Quality Improvement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve design.md generation quality by providing a user-fillable design template and upgrading the AI design guidelines with concrete quality standards.

**Architecture:** New design-template.md for user input, rewritten design-guidelines.md with per-section quality checklists and pass/fail examples, workflow integration in new_operator.md Step 2.0.

**Tech Stack:** Markdown

---

### Task 1: Create design-template.md

**Files:**
- Create: `teams/ascendc-fusion-ops-team/references/guidelines/design-template.md`

- [ ] **Step 1: Create the template file**

Create `teams/ascendc-fusion-ops-team/references/guidelines/design-template.md` with the following content. Each section has high-level decisions and low-level details, all optional, each field with rich examples in HTML comments.

```markdown
# 算子设计模板

> 在开发算子前填写此模板，可以跳过或留空任意字段，AI 会自动补充。
> 填写越完整，生成的 design.md 越符合预期，减少返工。
>
> **使用方式**：填好后在对话中说"按这个模板帮我生成 XXX 算子的 design"并附上内容。
> 也可以只填你关心的部分，其余留空。

---

## 1. 计算流程

计算步骤：
<!-- 示例（简单算子）：
  1. 输入 x 经 Exp 计算
  2. 输出 y = exp(x)
-->
<!-- 示例（融合算子）：
  1. RmsNorm 归一化：y_norm = x / sqrt(mean(x²) + eps) * gamma
  2. MX 量化：按 block_size=32 计算 amax → scale → fp8_e4m3 编码
-->

是否融合算子：
<!-- 示例：是 — 融合 RmsNorm + MX Quantize 两步 -->
<!-- 示例：否 — 单一 Mish 激活 -->

类型提升策略：
<!-- 示例：fp16 输入 → 提升到 fp32 计算 → 结果 cast 回 fp16 输出 -->
<!-- 示例：bf16 需要单独路径，先 cast 到 fp32 再计算（bf16 不支持直接 Exp） -->
<!-- 示例：不需要类型提升，fp32 全程计算 -->

BF16 单独路径：
<!-- 示例：是 — bf16 没有硬件 Exp 支持，需先 cast fp32，用独立 TilingKey -->
<!-- 示例：否 — 所有 dtype 共用同一计算路径 -->

具体 API 选择：
<!-- 示例（regbase MicroAPI）：
  - 除法用 Mul + Reciprocal 组合（无硬件 Div 指令）
  - rsqrt 用 Rsqrt 指令（api_whitelist 确认可用）
  - reduce sum 用 WholeReduceSum
-->
<!-- 示例（membase API）：
  - 用 DataCopy 搬运 + Muls/Adds 做 scale
  - 用 Cast(ROUND) 做四舍五入取整
  - 用 vnchwconv(TransDataTo5HD) 做小通道转置
-->

---

## 2. Tiling 策略

框架选择：
<!-- 示例：manual_elewise — 算子包含 Exp + Div 两步，DAG 只支持单步 Vec::，不适用 -->
<!-- 示例：ElewiseBaseTiling — 纯 Abs 单步操作，适合 DAG 框架自动处理 -->
<!-- 示例：custom — 归一化算子需要行内 reduce，标准 elewise 框架不覆盖 -->

Full-Load 是否可行：
<!-- 示例：是 — 单行数据 K=4096，bf16 占 8KB，UB 容量 192KB，一次可载入多行 -->
<!-- 示例：否 — 单行数据 K=65536，fp32 占 256KB，超出 UB 192KB，需要行内切分 -->
<!-- 示例：需要分析 — 取决于运行时 shape，设计两套路径（TilingKey 区分） -->

TilingKey 方案：
<!-- 示例：
  101 = fp16/fp32 共用路径，中间计算类型 fp32
  102 = bf16 单独路径，需要额外 cast 步骤
-->
<!-- 示例（归一化类）：
  101 = Full-Load 模式（单行可完整载入 UB）
  102 = Split 模式（单行超过 UB，需行内切分）
  bf16 用 201/202 对应上述两种模式
-->

BlockDim：
<!-- 示例：blockDim = GetCoreNum()，每核处理 ceil(totalLength / blockDim) 个元素 -->
<!-- 示例：blockDim = min(coreNum, M)，每核处理若干行（归一化类按行分配） -->

每核数据切分逻辑：
<!-- 示例（elementwise）：
  coreLength = ceil(totalLength / blockDim)
  tileLength = UB 可容纳元素数 / 3（输入+输出+临时各一份）
  loopCount = ceil(coreLength / tileLength)
-->
<!-- 示例（归一化）：
  每核分配 ceil(M / blockDim) 行
  每行长度 K，Full-Load 时整行一次处理
  Split 时按 tileK = UB / (3 * sizeof(fp32)) 切分
-->

尾块处理策略：
<!-- 示例：tailLength = coreLength % tileLength，最后一次循环用 tailLength 作为处理长度 -->
<!-- 示例：尾块不足 32B 对齐时，向上对齐到 32B，多余元素不写回 -->

---

## 3. 内存与 Buffer

Buffer 策略：
<!-- 示例：Double Buffer — 输入输出各两份，流水隐藏搬运延迟 -->
<!-- 示例：Single Buffer — UB 紧张，只分配单份 buffer，依次处理 -->

Workspace 是否需要：
<!-- 示例：不需要 — 所有计算在 UB 内完成 -->
<!-- 示例：需要 — 多核 reduce 的中间结果需要通过 workspace 汇总 -->

各 Buffer 大小估算：
<!-- 示例（elementwise regbase）：
  输入 buffer：tileLength * sizeof(dtype)，如 8192 * 2 = 16KB (fp16)
  输出 buffer：同输入
  临时 buffer：tileLength * sizeof(float32) = 8192 * 4 = 32KB（类型提升中间结果）
  总 UB 占用：16 + 16 + 32 = 64KB，UB 容量 192KB，富余
-->
<!-- 示例（归一化 membase）：
  inQue_ (VECIN)：tileN * C * sizeof(half) * 2（Double Buffer）
  outQue_ (VECOUT)：tileN * C * sizeof(uint8) * 2
  tmpBuf (VECCALC)：tileN * 16 * sizeof(half)（vnchwconv 输出）
-->

临时 Buffer 用途：
<!-- 示例：
  tmpBuf1：fp16→fp32 cast 中间结果
  tmpBuf2：reduce sum 的局部累加器
  tmpBuf3：rsqrt 输出
-->

对齐要求：
<!-- 示例：DataCopy 要求源/目的地址 32 字节对齐，tileLength 需向上对齐到 32/sizeof(dtype) -->

---

## 4. 性能策略

<!-- 本节适用于归约/归一化类算子。简单 elementwise 可跳过。 -->

归约策略：
<!-- 示例：向量化二分折叠 ReduceSum — 使用 WholeReduceSum 硬件指令 -->
<!-- 示例：禁止 for 循环 + GetValue() 标量逐元素归约（性能极差） -->

Full-Load vs Split 模式：
<!-- 示例：
  Full-Load：单行 K * sizeof(fp32) <= UB * 0.6 时，整行载入 UB 一次处理
  Split：超出时按 tileK 切分，多次循环处理一行
  通过 TilingKey 区分（host 端根据 shape 动态选择）
-->

UB 预算：
<!-- 示例：
  UB 总容量 192KB
  保留 10% 给系统 = 可用 ~172KB
  每行需要：input(K*4B) + output(K*4B) + tmp(K*4B) = 12K 字节
  Full-Load 上限：K <= 172KB / 12 ≈ 14336
-->

尾部对齐：
<!-- 示例：行长 K 不是 8 的倍数时，向上对齐到 8，多余位置填 0（不影响 reduce 结果需要减去填充值） -->

Workspace vs Recompute：
<!-- 示例：不需要 Workspace — 每行独立归一化，无跨行依赖 -->
<!-- 示例：需要 Workspace — 全局 reduce 需要多核汇总，Workspace 大小 = blockDim * sizeof(fp32) -->

---

## 5. 数值格式

<!-- 本节适用于精度敏感算子（FP8/MXFP8/量化等）。标准算子可跳过。 -->

数据格式描述：
<!-- 示例：输出为 mxfp8 E4M3 格式，per-block 动态量化，block_size=32 -->
<!-- 示例：输入 bf16，内部 fp32 计算，输出 fp16 -->

量化/反量化方向：
<!-- 示例：正向量化 — fp32 → mxfp8_e4m3 + scale -->
<!-- 示例：反向量化 — mxfp8 + scale → bf16 -->

位级格式说明：
<!-- 示例（E4M3）：
  1 bit sign + 4 bit exponent + 3 bit mantissa
  指数偏移 = 7，值域 [-448, 448]
  特殊值：±0（全零位）、NaN（0x7F/0xFF），无 Inf
-->

关键常量及推导：
<!-- 示例：
  MXFP8_E4M3_MAX = 448.0 = (1 + 7/8) * 2^(15-7) = 1.875 * 128
  E8M0_BIAS = 127（IEEE 754 fp32 指数偏移）
  BLOCK_SIZE = 32（每 32 个元素共享一个 scale）
-->

端到端数值示例：
<!-- 示例：
  输入 block: [1.5, -0.7, 3.2, ...]（32 个 fp32 值）
  amax = max(|values|) = 3.2
  scale = amax / 448.0 = 0.00714...
  量化: 1.5 / scale = 210.08 → round → 210 → E4M3 编码
-->

---

## 6. 其他偏好

<!-- 上面各节未覆盖的任意设计约束或偏好，自由填写 -->
<!-- 示例：
  - 希望 kernel 代码尽量简单，牺牲少量性能换取可读性
  - 不需要支持 int8 dtype，只做浮点
  - 参考 celu_v2 的实现风格
-->
```

- [ ] **Step 2: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/guidelines/design-template.md
git commit -m "feat: add user-fillable design template with rich examples"
```

---

### Task 2: Rewrite design-guidelines.md — section checklists

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`

- [ ] **Step 1: Read the current file**

Read `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md` (237 lines).

- [ ] **Step 2: Replace the section list (lines 5-21) with detailed checklists**

Replace the existing section list (lines 5-21, "## design.md 必须包含的章节列表" through item 14) with the following upgraded version. Keep the section header.

```markdown
## design.md 必须包含的章节列表

每个章节的"必含内容"是质量基线 — design.md 缺少这些内容项视为不合格。

1. **基本信息** — 必须包含：
   - 算子名（op_name）、类名（class_name）、类别（category）、目标 repo
   - 目标平台和 kernel_mode
   - invoke_mode（full / direct）
   - 参考模板卡片名

2. **编程范式** — 必须包含：
   - 选择的范式（regbase / membase / dag）
   - 选择理由（为什么选这个范式而不是其他的，至少一句话）

3. **计算流程** — 必须包含：
   - 完整的数据流图（从 GM 输入到 GM 输出，用 ASCII 图或步骤列表）
   - 每一步使用的具体 API 或指令名称（不能只写"计算"）
   - 中间数据的 dtype 和形状变化
   - 类型提升/cast 的位置和原因
   - 如果有多条 dtype 路径（如 bf16 单独路径），每条都要画出来

4. **数值格式说明**（精度敏感算子必填）— 必须包含：
   - 数据格式的位级布局（sign/exponent/mantissa 位数、偏移量）
   - 关键常量标注表（每个十六进制/魔数常量的名称、值、含义、推导过程）
   - 量化算法的逐步数学推导（从公式到位操作）
   - 至少一个端到端数值示例（用具体数字走完整个流程）
   - 类型转换管线表（每次 cast 的 from/to/mode/原因）

5. **性能策略**（归约/归一化类算子必填）— 必须包含：
   - Full-Load 可行性分析（UB 预算公式、单行内存占用计算、判定结论）
   - 归约策略（具体使用哪个 Reduce API，禁止 for 循环标量归约）
   - 如果支持 Split 模式：行内切分的 tileK 计算公式
   - 尾部对齐填充策略（不足对齐时如何处理，填充值是什么）
   - Workspace vs Recompute 决策及理由
   - Buffer 策略（Double Buffer / Single Buffer，选择理由）

6. **Tiling 策略** — 必须包含：
   - 框架选择及理由（为什么选 manual_elewise 而不是 ElewiseBaseTiling 等）
   - TilingKey 编码表（每个 key 值 → dtype 组合 + 处理模式）
   - BlockDim 计算公式（如何从设备核心数推导）
   - 每核数据切分逻辑（按行/按元素/按 block，含计算公式）
   - 尾块处理方案（不足一个 tile 时如何处理）
   - UB buffer 分配方案（每个 buffer 多大、为什么这样分）

7. **内存估算** — 必须包含：
   - 每个 buffer 的名称、用途、大小计算公式
   - 总 UB 占用量 vs UB 容量，明确是否富余
   - 如果需要 Workspace：大小计算公式

8. **Dtype 分发** — 必须包含：
   - dtype → 计算类型 → TilingKey 的映射表
   - 每种 dtype 的特殊处理（如 bf16 需要额外 cast）

9. **文件清单** — 必须包含：
   - 完整的文件目录树（包含完整路径）
   - 每个文件标注属于 Phase 1 还是 Phase 2
   - 文件名严格遵循命名规范（regbase: `{op_name}_regbase.h`、`{op_name}_tiling_arch35.cpp` 等）

10. **参考算子** — 必须包含：
    - 每个参考算子的名称
    - 具体复用了什么（tiling 策略 / 计算模式 / 文件结构）
    - 与当前算子的差异点

11. **Phase 1: Host + Skeleton** — 必须包含：
    - TilingData 结构体定义（列出所有字段及含义）
    - Tiling 函数的核心逻辑（多核分配、UB 切分、TilingKey 选择）
    - Kernel 骨架代码结构（Process/CopyIn/Compute/CopyOut 或 __VEC_SCOPE__ 结构）
    - Phase 1 编译验证要点

12. **Phase 2: Kernel Implementation** — 必须包含：
    - 计算逻辑的 API 调用序列（带函数签名）
    - 每个 API 调用的参数含义
    - 边界条件处理

13. **Smoke Test（M1 验证用）** — 必须包含：
    - 至少 3 个测试用例（覆盖不同 dtype、不同 shape）
    - 每个用例的输入 shape、dtype、预期行为
    - 精度容忍度

14. **组件算子知识来源**（融合算子必填）— 必须包含：
    - 每个组件对应的知识卡片名称
    - 卡片路径
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
git commit -m "feat: upgrade design guidelines with per-section content checklists"
```

---

### Task 3: Add pass/fail examples to design-guidelines.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`

- [ ] **Step 1: Read the file after Task 2's changes**

Read `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`.

- [ ] **Step 2: Insert pass/fail examples section**

After the section checklist (the new content from Task 2) and before "## 融合算子知识加载规则", insert:

```markdown
## 合格 vs 不合格示例

以下对比帮助判断 design.md 各章节是否达到质量基线。

### 计算流程 — 不合格 vs 合格

**不合格**：
> 对输入数据进行归一化计算，然后量化输出。

**合格**：
> ```
> GM bf16 [M, K]
>   │ DataCopy (LoadDist::DIST_UNPACK_B16 → fp32)
>   ▼
> REG fp32 [tileK]
>   │ Mul(x, x)           → x²
>   │ WholeReduceSum       → sum(x²)
>   │ Muls(1.0/K)          → mean(x²)
>   │ Adds(epsilon)         → mean + eps
>   │ Rsqrt                 → 1/sqrt(mean + eps)
>   │ Mul(x, rsqrt_val)    → x_norm
>   │ Mul(x_norm, gamma)   → y_norm
>   ▼
> REG fp32 [tileK]
>   │ StoreDist (fp32 → bf16 DIST_PACK_B16)
>   ▼
> GM bf16 [M, K]
> ```

### Tiling 策略 — 不合格 vs 合格

**不合格**：
> 采用手动 tiling 策略，按行切分数据，多核并行。

**合格**：
> **框架**：manual_elewise（算子包含 WholeReduceSum 行内归约，不适合 DAG 的 elementwise 框架）
>
> **TilingKey 编码**：
> | Key | dtype | 计算类型 | 模式 | 说明 |
> |-----|-------|---------|------|------|
> | 101 | fp16/fp32 | fp32 | Full-Load | fp16 通过 DIST_UNPACK 提升到 fp32 |
> | 102 | bf16 | fp32 | Full-Load | bf16 需要先 cast fp32 |
>
> **BlockDim**：blockDim = min(GetCoreNum(), M)，每核处理 ceil(M / blockDim) 行
>
> **每核切分**：Full-Load 模式下每行整行载入，tileLength = K（对齐到 32B）；loopCount = 分配到本核的行数
>
> **尾块**：最后一核的行数 = M - (blockDim - 1) * rowsPerCore
>
> **Buffer**：inputBuf = K * sizeof(fp32)，outputBuf = 同上，tmpBuf = K * sizeof(fp32)（reduce 中间结果）

### 内存估算 — 不合格 vs 合格

**不合格**：
> 预估 UB 使用量约 64KB，在 UB 容量范围内。

**合格**：
> | Buffer | 用途 | 大小公式 | 示例（K=4096, fp32） |
> |--------|------|---------|---------------------|
> | inputBuf | 一行输入数据 | K * sizeof(fp32) | 4096 * 4 = 16KB |
> | outputBuf | 一行输出数据 | K * sizeof(dtype_out) | 4096 * 2 = 8KB (fp16) |
> | tmpBuf | reduce 中间结果 | K * sizeof(fp32) | 4096 * 4 = 16KB |
> | gammaBuf | gamma 参数 | K * sizeof(fp32) | 4096 * 4 = 16KB |
> | **合计** | | | **56KB** |
>
> UB 容量 192KB，占用 56KB (29%)，Full-Load 可行。若 K=32768 则占用 448KB，超出 UB，需要 Split 模式。
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
git commit -m "feat: add pass/fail quality examples to design guidelines"
```

---

### Task 4: Add template integration rules to design-guidelines.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`

- [ ] **Step 1: Read the file after Task 3's changes**

Read `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`.

- [ ] **Step 2: Insert template integration rules**

After the "合格 vs 不合格示例" section and before "## 融合算子知识加载规则", insert:

```markdown
## 用户设计模板集成规则

当用户在 Step 2.0 提供了填好的 design-template.md 内容时，MasterAgent 必须遵循以下规则：

1. **用户填写的字段为硬约束** — AI 必须采纳用户的选择，不得覆盖或替换。即使 AI 认为有更优方案，也必须尊重用户决定。
2. **用户留空的字段由 AI 补充** — 根据 spec.json + 知识库 + 参考算子生成最佳推荐方案。
3. **AI 补充标注** — AI 补充的内容在 design.md 中用 `<!-- AI 推荐 -->` 注释标注，方便用户识别哪些决策是 AI 做的。
4. **矛盾检测与警告** — 如果用户的选择与知识库建议存在矛盾（如用户选 Full-Load 但根据 UB 计算明显不够），design.md 中须在对应位置标注警告：`<!-- ⚠️ 警告：用户选择 Full-Load，但 UB 预算分析显示 K=65536 时需要 256KB，超出 UB 容量 192KB。建议增加 Split 模式作为回退。 -->`
5. **模板章节映射** — 用户模板按决策维度组织（计算流程、tiling、内存、性能、数值），与 design.md 的 14 章不是一一对应。映射关系：
   - 模板§1（计算流程）→ design.md §3（计算流程）+ §2（编程范式）
   - 模板§2（Tiling 策略）→ design.md §6（Tiling 策略）+ §8（Dtype 分发）
   - 模板§3（内存与 Buffer）→ design.md §7（内存估算）
   - 模板§4（性能策略）→ design.md §5（性能策略）
   - 模板§5（数值格式）→ design.md §4（数值格式说明）
   - 模板§6（其他偏好）→ 按内容分散到对应章节
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
git commit -m "feat: add user template integration rules to design guidelines"
```

---

### Task 5: Add Step 2.0 to new_operator.md workflow

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

- [ ] **Step 1: Read the current file around Step 2.1**

Read `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` lines 95-105 (the transition from Step 1 to Step 2.1).

- [ ] **Step 2: Insert Step 2.0 before Step 2.1**

Before the line `### Step 2.1：算子设计 — MasterAgent 直接执行` (around line 98), insert:

```markdown
### Step 2.0：设计偏好收集 — MasterAgent

spec.json 确认后、开始设计之前，MasterAgent 询问用户：

```
是否要预填设计模板？您可以提前指定关键技术方案（tiling 策略、计算流程、buffer 分配等），减少 design 生成后的返工。
模板路径：references/guidelines/design-template.md

A) 我填好了（请附上模板内容）
B) 我现在填（稍后附上模板内容继续）
C) 跳过，AI 全量生成
```

- 用户选 A → 解析用户附上的模板内容，记录到 `output/{op_name}/user_design_prefs.md`，作为 Step 2.1 的设计约束
- 用户选 B → 等待用户填写，收到后同 A 处理
- 用户选 C → 直接进入 Step 2.1（现有流程不变）

用户模板中填写的内容为硬约束，AI 不得覆盖。详见 design-guidelines.md「用户设计模板集成规则」。

```

Also update Step 2.1b (around line 169, "Step A：主 agent 写 design 草稿"). After the line "汇总卡片内容 + 全部子 agent 摘要 → 写 design.md 草稿（计算流程确定，API 待确认）", add:

```markdown
如果 `output/{op_name}/user_design_prefs.md` 存在，将用户偏好作为设计硬约束注入。用户填写的字段直接采纳，AI 补充的内容标注 `<!-- AI 推荐 -->`。详见 design-guidelines.md「用户设计模板集成规则」。
```

- [ ] **Step 3: Verify step numbering**

Ensure Step 2.0 → Step 2.1 → Step 2.1.5 → Step 2.2 → Step 2.3 flow is coherent.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: add Step 2.0 design preference collection to workflow"
```

---

### Task 6: Add design template example to README

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/README.md`

- [ ] **Step 1: Read the current README to find the usage examples section**

Read `teams/ascendc-fusion-ops-team/README.md` and locate the "使用示例" / "场景示例" section.

- [ ] **Step 2: Add a new scenario example**

In the "场景示例" section, after the existing 4 examples (simple op, fusion op, debug, analysis), add a 5th example:

```markdown
**示例 5：提前定制设计方案**
```
先填写 references/guidelines/design-template.md 中的关键决策，然后说：
按这个模板帮我生成 mish 算子的 design
```
系统基于你的技术偏好生成 design.md，减少生成后的修改。
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/README.md
git commit -m "docs: add design template usage example to README"
```

---

### Task 7: Final verification

- [ ] **Step 1: Verify new file exists**

```bash
ls -la teams/ascendc-fusion-ops-team/references/guidelines/design-template.md
```

Expected: file exists.

- [ ] **Step 2: Verify design-guidelines.md has all new sections**

```bash
grep "^## " teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
```

Expected output should include: "design.md 必须包含的章节列表", "合格 vs 不合格示例", "用户设计模板集成规则", plus all existing sections.

- [ ] **Step 3: Verify Step 2.0 exists in workflow**

```bash
grep "Step 2.0" teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
```

Expected: at least one match.

- [ ] **Step 4: Verify clean git status**

```bash
git status
```

Expected: clean working tree (except untracked spec/plan files in docs/superpowers/).

- [ ] **Step 5: Show all commits from this task**

```bash
git log --oneline -10
```

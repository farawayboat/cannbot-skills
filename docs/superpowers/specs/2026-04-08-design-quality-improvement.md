# Design.md 质量改进设计

**范围**：仅 `teams/ascendc-fusion-ops-team/` 内的改动
**日期**：2026-04-08

---

## 问题

1. AI 生成的 design.md 质量不佳，用户反馈结构缺失、内容空泛、方案不符预期
2. 用户无法提前注入技术偏好，只能等 AI 生成后逐项纠正，反复返工
3. 现有 design-guidelines.md 只列章节名和方向性要求，AI 缺乏"写到什么程度才合格"的具体标准

## 方案总览

模板 + 指南双管齐下（方案 A）：模板给用户、指南给 AI，职责分离清晰。

| 改动项 | 涉及文件 |
|--------|---------|
| 新建用户 design 模板 | `references/guidelines/design-template.md`（新建） |
| 重写 AI 设计指南 | `references/guidelines/design-guidelines.md`（重写） |
| workflow 集成 | `references/workflows/new_operator.md`（修改） |
| 用户引导更新 | `README.md`（小改，新增示例） |

---

## 设计详情

### 1. design-template.md（用户填写的模板）

**文件位置**：`teams/ascendc-fusion-ops-team/references/guidelines/design-template.md`

**设计原则**：
- 按用户关心的**决策维度**组织（计算流程、tiling、内存、性能、数值格式），不照搬 design-guidelines.md 的 14 章结构
- 每个字段分"高层决策"和"底层细节"两级，全部选填，空的由 AI 补
- 每个字段配**具体示例值**（用 `<!-- 示例：... -->` 包裹），用户看到示例就知道该写什么粒度
- 文件清单、参考算子、Phase 划分等 AI 应自动处理的内容不放进模板
- 注释用 HTML comment 包裹，不污染用户填写内容

**模板章节结构**：

#### 1.1 计算流程

高层项：
- 计算步骤描述（示例：1. RmsNorm 归一化 2. MX 量化）
- 是否融合算子

底层项：
- 类型提升策略（示例：fp16→fp32 计算→fp16）
- BF16 是否需要单独路径
- 具体的 MicroAPI / membase API 选择（示例：用 Mul + Reciprocal 实现除法）

#### 1.2 Tiling 策略

高层项：
- 框架选择（示例：manual_elewise）
- Full-Load 是否可行（示例：是 — 单行 8KB, UB 192KB 足够）

底层项：
- TilingKey 编码方案（示例：101=fp16/fp32, 102=bf16）
- BlockDim 计算方式（示例：blockDim = coreNum）
- 每核数据切分逻辑
- 尾块处理策略

#### 1.3 内存与 Buffer

高层项：
- Buffer 策略选择（示例：Double Buffer / Single Buffer）
- Workspace 是否需要

底层项：
- 各 buffer 的具体大小估算
- 临时 buffer 用途说明
- 对齐要求（示例：32 字节对齐）

#### 1.4 性能策略（归约/归一化类）

高层项：
- 归约策略选择（示例：向量化二分折叠 ReduceSum）
- Full-Load vs Split 模式

底层项：
- UB 预算计算
- 尾部对齐填充策略
- Workspace vs Recompute 决策

#### 1.5 数值格式（精度敏感算子）

高层项：
- 数据格式描述（示例：输出为 mxfp8 E4M3）
- 量化/反量化方向

底层项：
- 位级格式说明
- 关键常量及推导
- 端到端数值示例

#### 1.6 其他偏好

自由文本，用户写任何不属于以上分类的约束或偏好。

---

### 2. 重写 design-guidelines.md

**保留的内容**：
- 平台知识文件选择规则（lines 35-63）
- TilingData 设计原则（lines 64-71）
- Kernel 计算流程设计原则（lines 72-110）
- TilingKey 编码规则（lines 115-121）
- 文件清单生成规则（lines 148-209）
- 参考算子阅读方法（lines 211-226）
- 输出质量红线（lines 228-237）
- 融合算子知识加载规则（lines 22-33）

**新增/强化的内容**：

#### 2.1 每个章节的必含内容清单

将现有的章节列表（lines 7-21）从"章节名 + 一行描述"升级为每个章节的**具体内容项清单**。

示例（Tiling 策略章节）：

```
当前：
  6. **Tiling 策略** — 框架选择、TilingKey 方案、Workspace、BlockDim

升级为：
  6. **Tiling 策略** — 必须包含：
     - 框架选择及理由（为什么选 manual_elewise 而不是 ElewiseBaseTiling）
     - TilingKey 编码表（每个 key 值对应什么 dtype 组合）
     - BlockDim 计算公式（如何从设备核心数推导）
     - 每核数据切分逻辑（按行/按元素/按 block，含公式）
     - 尾块处理方案（不足一个 tile 时如何处理）
     - UB buffer 分配与大小计算（每个 buffer 多大、为什么）
```

对所有 14 个章节做类似升级。

#### 2.2 合格/不合格示例对比

对计算流程、Tiling 策略、内存估算这三个最常被写空泛的章节，各给一个对比：

```markdown
#### Tiling 策略 — 不合格 vs 合格

**不合格**：
> 采用手动 tiling 策略，按行切分数据，多核并行。

**合格**：
> **框架**：manual_elewise（算子包含 Exp + Div 两步，不适合 DAG 的单步 Vec::）
> **TilingKey**：101 = fp16/fp32（计算提升到 fp32），102 = bf16（先 cast fp32 再计算）
> **BlockDim**：blockDim = GetCoreNum()，每核处理 ceil(totalLength / blockDim) 个元素
> **每核切分**：tileLength = UB 可容纳元素数 / 3（输入+输出+临时各一份），loopCount = ceil(coreLength / tileLength)
> **尾块**：tailLength = coreLength % tileLength，最后一次循环用 tailLength
> **Buffer**：inputBuf = tileLength * sizeof(dtype), outputBuf = 同上, tmpBuf = tileLength * sizeof(float32)
```

#### 2.3 用户模板集成规则

新增一节，明确当用户提供 design-template 时的处理规则：

1. 用户填写的字段为硬约束，AI 必须尊重，不得覆盖
2. 用户留空的字段由 AI 根据 spec.json + 知识库补充
3. AI 补充的内容在 design.md 中标注 `<!-- AI 推荐 -->` 注释，方便用户识别哪些是 AI 决定的
4. 如果用户选择与知识库建议矛盾（如用户选 Full-Load 但 UB 明显不够），design.md 中须标注警告

---

### 3. workflow 集成

**修改文件**：`teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

**改动**：在 Step 2.1 之前新增 Step 2.0：

```
Step 2.0（新增）：设计偏好收集

MasterAgent 询问用户：
  "是否要预填设计模板？模板路径：references/guidelines/design-template.md
   A) 我填好了 / 我现在填（附上模板内容后继续）
   B) 跳过，AI 全量生成"

- 用户选 A → 解析模板内容，作为 Step 2.1 的约束输入
- 用户选 B → 直接进入 Step 2.1（现有流程不变）
```

Step 2.1b 的 design 生成逻辑增加：
- 如果有用户模板，先将模板内容作为设计约束注入
- 生成时对照 design-guidelines.md 的必含内容清单逐项检查

**对 README 的更新**：在使用示例中新增一条：

```
提前定制设计方案：
填写 references/guidelines/design-template.md 中的关键决策，然后说
"按这个模板帮我生成 mish 算子的 design"
```

---

## 不做的事

- 不改 spec.json 的字段结构
- 不改已有的 design.md 产出文件格式（14 章结构不变）
- 不改子 Agent 的 prompt
- 不改 CLAUDE.md（MasterAgent 已有"直接生成 design.md"的规则）

## 涉及文件清单

| 操作 | 文件 |
|------|------|
| 新建 | `teams/ascendc-fusion-ops-team/references/guidelines/design-template.md` |
| 重写 | `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md` |
| 修改 | `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`（新增 Step 2.0） |
| 修改 | `teams/ascendc-fusion-ops-team/README.md`（新增使用示例） |

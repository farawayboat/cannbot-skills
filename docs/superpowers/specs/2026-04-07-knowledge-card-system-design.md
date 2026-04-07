# 知识卡片系统设计

## 背景

sample_permute 算子开发过程中，产生了大量跨算子可复用的技术经验（vnchwconv + Gather 转置模式、TQue 双缓冲、精度陷阱等）。现有知识库结构（pitfalls / api_whitelist / hardware / operator_cards）无法很好地承载这类"解题模式"级别的知识——pitfalls 只说"别这么干"，operator_cards 绑定在具体算子上不够泛化。

## 问题

1. **最有价值的经验没有归类**：如"小 C 转置用 vnchwconv + Gather"是所有 C≤16 转置场景的通用解法，不是某个算子的实现细节，也不是 pitfall
2. **算子卡片太具体**：绑定在算子名上（`sample_permute.md`），下一个开发者遇到 `channel_shuffle` 不会搜到它
3. **踩坑经验和技术方案混在一起**：硬件事实（"Gather 不支持 uint8"）和实现技巧（"用 ReinterpretCast 做 in-place round"）性质不同但放在同一份文档里

## 方案：两层卡片结构

引入**知识卡片**和**算子卡片**两层结构。算子卡片引用知识卡片，不重复写技术细节。

### 知识卡片（Knowledge Card）

**定位**：可复用的技术模式。回答"遇到这类问题怎么解"。

**索引方式**：按计算模式（transpose / reduction / elementwise / ...），不按算子名。

**内容结构**：

```markdown
# 知识卡片：{模式名}

<!-- @id: K-{唯一标识} -->
<!-- @keywords: 搜索关键词列表 -->
<!-- @platform: 910b-membase / 950-regbase / common -->

## 适用条件
什么时候用这个模式（输入特征、数据类型、shape 约束）

## 核心思路
一句话说清楚算法

## 方案对比
同一问题的不同解法及性能数据（帮 agent 快速判断用哪个）

## 代码模板
可直接复制的核心代码片段（不含 host/tiling 等样板代码）

## 参数说明
指令参数的含义和取值规则

## UB 预算
本模式占用 UB 的通用公式

## 已知陷阱
该模式特有的坑（编号，便于算子卡片引用）
```

**示例**：
- `K-TRANSPOSE-SMALL-C`：小通道 NCHW→NHWC 转置（vnchwconv + Gather）
- `K-DOUBLE-BUFFER-TQUE`：TQue 双缓冲流水
- `K-INPLACE-ROUND`：fp32 in-place 整数 round（ReinterpretCast 技巧）
- `K-ELEWISE-FUSE`：多步 elementwise 融合（clamp + scale + cast 合并）

### 算子卡片（Operator Card）

**定位**：具体算子的实现方案。回答"这个算子怎么实现的"。

**核心**：不重复写技术细节，通过 `@knowledge_refs` 引用知识卡片。只记录算子特有的部分。

**内容结构**：

```markdown
# 算子卡片：{算子名}

<!-- @id: OP-{唯一标识} -->
<!-- @keywords: 搜索关键词列表 -->
<!-- @platform: 910b-membase / 950-regbase -->
<!-- @knowledge_refs: K-xxx, K-yyy -->

## 功能
一句话 + 等价 PyTorch 代码

## 引用知识卡片
表格：哪张知识卡片、用在哪个环节

## 算子特有设计
不在知识卡片中的、算子特有的设计决策（如 elementwise 公式合并、特殊 tiling 策略）

## 数据流
完整 pipeline 图示，标注引用的知识卡片

## 性能
不同 shape 的性能数据 + 对比 baseline

## 精度
验证结果

## 代码位置
源文件路径
```

### 关系

```
算子卡片 (OP-SAMPLE-PERMUTE)
  ├── 引用 → 知识卡片 (K-TRANSPOSE-SMALL-C)
  ├── 引用 → 知识卡片 (K-DOUBLE-BUFFER-TQUE)
  └── 算子特有：elementwise 合并公式、in-place round、tiling 参数

知识卡片 (K-TRANSPOSE-SMALL-C)
  ├── 被引用 ← OP-SAMPLE-PERMUTE
  ├── 被引用 ← OP-CHANNEL-SHUFFLE（未来）
  └── 被引用 ← OP-RGB2BGR（未来）
```

## 目录结构

```
docs/knowledge/
├── compiled/                    # 已有：编译后的平台知识
│   ├── hardware_*.md
│   ├── pitfalls_*.md
│   └── api_whitelist_*.md
├── notes/                       # 已有：原始笔记
│   ├── pitfalls/
│   ├── api/
│   └── hardware/
└── cards/                       # 新增
    ├── knowledge/               # 知识卡片
    │   ├── small_c_nchw2nhwc.md
    │   ├── double_buffer_tque.md
    │   ├── inplace_round.md
    │   └── ...
    └── operator/                # 算子卡片
        ├── sample_permute.md
        └── ...
```

## Agent 使用流程

### 新算子开发时

1. **MasterAgent 分析需求**，拆解为计算子问题（如"需要小 C 转置 + elementwise 融合"）
2. **搜索知识卡片**：按 `@keywords` 匹配，找到 `K-TRANSPOSE-SMALL-C` 和 `K-ELEWISE-FUSE`
3. **读取知识卡片**：获取代码模板、参数说明、已知陷阱
4. **组装 design.md**：引用知识卡片组合方案，补充算子特有部分
5. **开发完成后**：如果产生了新的可复用模式，创建新知识卡片；创建算子卡片引用所有使用的知识卡片

### 调试优化时

1. 遇到问题 → 搜索知识卡片的"已知陷阱"部分
2. 性能不达标 → 查看知识卡片的"方案对比"，选择更优方案

## 与现有知识库的关系

| 现有模块 | 定位 | 与卡片系统的关系 |
|---------|------|----------------|
| `hardware_*.md` | 硬件事实 | 知识卡片引用（不重复） |
| `api_whitelist_*.md` | API 清单 | 知识卡片引用 |
| `pitfalls_*.md` | 通用踩坑 | 与知识卡片互补：通用坑留在 pitfalls，模式特有坑放知识卡片 |
| `operator_cards/templates/` | 旧算子卡片 | 逐步迁移到 `cards/operator/`，补充 `@knowledge_refs` |

## 质量标准

### 知识卡片

- 必须有**可运行的代码模板**（不是伪代码）
- 必须有**性能数据**（至少一个参考 shape）
- 必须有**已知陷阱**（哪怕只有"暂无"）
- `@keywords` 要覆盖开发者可能搜索的词

### 算子卡片

- 必须通过 `@knowledge_refs` 引用知识卡片（不内联写技术细节）
- 必须有**精度验证结果**
- 必须有**性能对比 baseline**

## sample_permute 产出

本次开发产出以下卡片（已写好，待迁移到 `docs/knowledge/cards/`）：

| 卡片 | ID | 内容 |
|------|-----|------|
| 知识卡片 | K-TRANSPOSE-SMALL-C | vnchwconv + Gather 小通道转置 |
| 知识卡片 | K-DOUBLE-BUFFER-TQUE | TQue 双缓冲流水 |
| 算子卡片 | OP-SAMPLE-PERMUTE | sample_permute 融合算子 |

当前暂存在 `teams/ascendc-ops-dev-team/ops/sample_permute_v2/cards/`。

---

## 与原子笔记系统的对齐（2026-04-07 补充）

本设计写于原子笔记重构之前。现在知识库已改为 notes/ + compiled/ 两层架构，以下需要对齐：

### 目录调整

`cards/` 应放在 `notes/` 内部（而非 `knowledge/` 根目录），保持和 api/pitfalls/hardware 一致的结构：

```
docs/knowledge/notes/
├── api/                # 已有
├── pitfalls/           # 已有
├── hardware/           # 已有
├── cards/              # 新增（替代原设计的 knowledge/ 根下 cards/）
│   ├── knowledge/      # 知识卡片
│   └── operator/       # 算子卡片
└── MOC.md
```

### Frontmatter 对齐

卡片使用和其他原子笔记相同的 frontmatter 格式：

```yaml
---
type: knowledge_card    # 或 operator_card
platform: 910b-membase  # 或 950-regbase / common
verified: true
tags: [card, transpose, verified]
---
```

`type` 字段新增 `knowledge_card` 和 `operator_card` 两个值。

### compile_knowledge.py 扩展

compile 脚本需要新增两个输出映射：
- `(knowledge_card, {platform})` → `compiled/knowledge_cards_{platform}.md`
- `(operator_card, {platform})` → `compiled/operator_cards_{platform}.md`

### 知识注入对接

按 Active Injection 模式：
- **设计阶段**：MasterAgent 按 `@keywords` 搜索 cards/knowledge/ 匹配的知识卡片，直接读取后用于 design
- **实现阶段**：MasterAgent 把匹配的知识卡片的代码模板注入 implementer prompt
- 搜索机制：可复用现有的 `@keywords` 元数据 + Grep，不需要新建搜索脚本

### 迁移计划

1. 现有 `docs/knowledge/draft/operator_cards/` 中的卡片（如 `dynamic_mx_quant.md`）按新格式加 frontmatter 后迁移到 `notes/cards/operator/`
2. `sample_permute_v2/cards/` 中的知识卡片迁移到 `notes/cards/knowledge/`
3. 更新 MOC.md 添加 cards 分类

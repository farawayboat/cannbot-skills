# 知识卡片体系整合设计

## 背景

现有知识库存在三个问题：

1. **draft/ 里 61 个大文件未纳入 compile 体系**：tiling_pattern_*、kernel_code_patterns、performance_patterns 等技术模式文档没有 frontmatter，不被 compile_knowledge.py 处理，Agent 无法通过 compiled/ 消费
2. **知识卡片和算子卡片没有落地位置**：2026-04-07 的设计方案定义了两层卡片结构，但目录尚未创建，卡片尚未迁移
3. **多对多关系缺乏表达**：一张知识卡片可被多个计算模式引用，一个计算模式也引用多张卡片，现有 `(type, platform)` 二元组映射无法表达

## 目标

- 将 draft/ 中可复用的技术模式文档拆分为原子知识卡片，纳入 notes/ 体系
- 算子卡片也放入 notes/ 统一管理
- compile 时按 `(pattern, platform)` 拼接知识卡片，产出可直接注入 Agent prompt 的文档
- 兼容 Obsidian（wikilink 互引、tags 搜索）

## 目录结构

```
docs/knowledge/notes/
├── api/                    # 已有，不变
├── pitfalls/               # 已有，不变
├── hardware/               # 已有，不变
├── knowledge_cards/        # 新增：知识卡片（compile 按 pattern×platform 拼接）
│   ├── _patterns.yaml      # 受控词表
│   ├── small_c_transpose.md
│   ├── double_buffer_tque.md
│   ├── reduce_tiling.md
│   └── ...
└── operator_cards/         # 新增：算子卡片（不拼接，按需单读）
    ├── sample_permute.md
    ├── dynamic_mx_quant.md
    └── ...
```

### 与现有目录的关系

| 目录 | 处理方式 |
|------|---------|
| `notes/api/` | 不变 |
| `notes/pitfalls/` | 不变 |
| `notes/hardware/` | 不变 |
| `notes/knowledge_cards/` | 新建，draft/ 拆分后的知识卡片迁移到此 |
| `notes/operator_cards/` | 新建，draft/operator_cards/ 迁移到此 |
| `draft/` | 拆分完成后的文件标记或归档；流程文档（process_cards.md 等）留在 draft/ |
| `operator_cards/`（根级旧目录） | 内容迁移后删除 |

## 知识卡片格式

### Frontmatter

```yaml
---
type: knowledge_card
platform: 950-regbase          # 950-regbase | 910b-membase | common
verified: true                 # false = 待验证，compile 时跳过
patterns: [reduction, double_buffer]   # 受控词表，驱动 compile 分组
tags: [tiling, TQue, 流水线]           # 自由标签，Obsidian 搜索用
---
```

关键区分：
- `patterns`：受控词表（来自 `_patterns.yaml`），compile 脚本用它分组
- `tags`：自由标签，compile 脚本不使用，给 Obsidian 和人类搜索

### 内容结构

```markdown
# {模式名}

## 适用条件
什么时候用这个模式

## 核心思路
一句话算法

## 代码模板
可复制的核心代码片段

## 参数说明
指令参数的含义和取值

## UB 预算
本模式占用 UB 的通用公式

## 已知陷阱
该模式特有的坑（可 wikilink 到 pitfalls）

## 参见
wikilink 到相关知识卡片和算子卡片
```

不要求所有 section 都填——刚从 draft 拆出来的卡片可能只有部分内容，标 `verified: false` 即可。

## 算子卡片格式

### Frontmatter

```yaml
---
type: operator_card
platform: 950-regbase
verified: true
knowledge_refs: [small_c_transpose, double_buffer_tque]  # 引用的知识卡片文件名（无后缀）
tags: [sample_permute, permute, 转置, 量化]
---
```

### 内容结构

```markdown
# {算子名}

## 功能
一句话 + 等价 PyTorch 代码

## 引用知识卡片
| 卡片 | 用在哪个环节 |
|------|------------|
| [[small_c_transpose]] | kernel 转置阶段 |
| [[double_buffer_tque]] | 流水线编排 |

## 算子特有设计
不在知识卡片中的、算子特有的决策

## 数据流
pipeline 图示

## 代码位置
源文件路径
```

### Compile 行为

算子卡片**不参与 compile 拼接**。MasterAgent 在需要时直接 Read 单张算子卡片。

## Patterns 受控词表

`notes/knowledge_cards/_patterns.yaml`：

```yaml
# 计算模式受控词表
# compile_knowledge.py 读取此文件，卡片 frontmatter 中的 patterns 值必须在此列表中
# 先粗后细，等卡片积累后再拆分子类
patterns:
  - elementwise         # 逐元素计算（单步/多步融合）
  - reduction           # 聚合操作（reduce_sum, reduce_max, ...）
  - transpose           # 数据重排（NCHW→NHWC, permute, ...）
  - normalization       # 归一化（LayerNorm, BatchNorm, Softmax, ...）
  - matmul              # 矩阵乘
  - quantization        # 量化/反量化
  - data_movement       # 纯搬运（pad, slice, concat, ...）
  - double_buffer       # 双缓冲流水（通用技巧）
  - memory_management   # UB 规划、内存对齐（通用技巧）
  - dtype_conversion    # 类型转换技巧（通用技巧）
  - tiling              # Tiling 策略（通用技巧）
```

compile 脚本在处理卡片时校验：pattern 不在词表中 → 打印 warning，跳过该 pattern（不阻断编译）。

## Compile 策略

### 新增映射

compile_knowledge.py 扩展 `GROUP_TO_FILE` 映射，为 `knowledge_card` 类型动态生成输出：

```python
# 对 knowledge_card 类型，按 (pattern, platform) 组合生成文件
# 文件名格式：knowledge_cards_{pattern}_{platform_suffix}.md
# 例：knowledge_cards_reduction_950_regbase.md
```

### 分组逻辑

```
对每个 verified knowledge_card 笔记：
  读取 patterns 列表（如 [reduction, double_buffer]）
  对每个 pattern：
    加入 group (knowledge_card, pattern, platform)

对每个 group：
  拼接所有卡片 body → 写入 compiled/knowledge_cards_{pattern}_{platform}.md
```

一张卡片标了 `patterns: [reduction, double_buffer]`，会同时出现在：
- `compiled/knowledge_cards_reduction_950_regbase.md`
- `compiled/knowledge_cards_double_buffer_950_regbase.md`

### 现有映射不变

api、pitfall、hardware 的 compile 逻辑完全不变。

### Platform 归一化

卡片 frontmatter 中 platform 值与 compiled 文件名后缀的映射：

| platform 值 | 文件名后缀 |
|------------|-----------|
| `950-regbase` | `950_regbase` |
| `910b-membase` | `910b_membase` |
| `common` | `common` |

`common` 平台的卡片编译到 `knowledge_cards_{pattern}_common.md`。

## Agent 消费流程

### 设计阶段（Step 2.1）

MasterAgent 分析出算子计算模式后：

```
# 例：这是一个 reduction 算子，需要 double_buffer
Read compiled/knowledge_cards_reduction_{PLATFORM_SUFFIX}.md
Read compiled/knowledge_cards_double_buffer_{PLATFORM_SUFFIX}.md
# 如果有 common 版本也读
Read compiled/knowledge_cards_reduction_common.md  (如果存在)
```

拼接后用于写 design.md。

### 实现阶段（Step 3）

MasterAgent 将匹配的 compiled 知识卡片内容注入 implementer 的 Task prompt。

### 调试阶段

与现有逻辑一致：pitfalls + hardware + 相关知识卡片内容注入 debugger prompt。

### 咨询模式

MasterAgent 按关键词搜索 `notes/knowledge_cards/`（Grep tags/patterns），直接 Read 匹配的卡片回答。

## Draft 拆分计划

### 拆分原则

- 一个独立的技术模式 → 一张知识卡片
- 大文件按 `## ` 级别标题拆分，每个标题段落如果能独立成"解题模式"就拆
- 纯事实性内容（如"ascend910b 不支持 regbase"）留给 pitfalls/hardware，不做成知识卡片
- 拆出来的卡片先标 `verified: false`，逐步验证后改 true

### 拆分映射

| draft 文件 | 拆分方式 | 目标位置 |
|-----------|---------|---------|
| `tiling_pattern_reduction.md` | 按 tiling 策略拆（1-3 张） | `notes/knowledge_cards/` |
| `tiling_pattern_norm.md` | 按 tiling 策略拆 | `notes/knowledge_cards/` |
| `tiling_pattern_loss.md` | 按 tiling 策略拆 | `notes/knowledge_cards/` |
| `tiling_pattern_interpolation.md` | 按 tiling 策略拆 | `notes/knowledge_cards/` |
| `tiling_pattern_index.md` | 整体 → 1 张卡片 | `notes/knowledge_cards/` |
| `tiling_strategies.md` | 按策略拆 | `notes/knowledge_cards/` |
| `tiling_checklist.md` | 整体 → 1 张卡片 | `notes/knowledge_cards/` |
| `kernel_code_patterns.md` | 按 Category 拆（范式混淆、TilingKey…） | `notes/knowledge_cards/` |
| `performance_patterns.md` | 按优化技巧拆 | `notes/knowledge_cards/` |
| `reduce_kernel_patterns.md` | 整体 → 1 张卡片 | `notes/knowledge_cards/` |
| `reduction_optimization.md` | 整体 → 1 张卡片 | `notes/knowledge_cards/` |
| `coding_conventions.md` | 不是知识卡片 | 留 draft/ |
| `op_structure_guide*.md` | 不是知识卡片（结构规范） | 留 draft/ |
| `ops_math_build_guide.md` | 不是知识卡片（构建指南） | 留 draft/ |
| `api_reference*.md` | 已有 notes/api/ 覆盖 | 留 draft/ 或删除 |
| `api_whitelist.md` | 已有 notes/api/ 覆盖 | 留 draft/ 或删除 |
| `hardware_spec.md` | 已有 notes/hardware/ 覆盖 | 留 draft/ 或删除 |
| `pitfalls_*.md` | 已有 notes/pitfalls/ 覆盖 | 留 draft/ 或删除 |
| `process_cards.md` | 流程文档，不是知识卡片 | 留 draft/ |
| `operator_cards/algorithms/dynamic_mx_quant.md` | 加 frontmatter → 算子卡片 | `notes/operator_cards/` |
| `operator_cards/templates/elewise_membase.md` | 加 frontmatter → 算子卡片模板 | `notes/operator_cards/` |

> 910b 和 950 各自的同名文件分别拆分，platform 不同。

### 拆分产出估算

- 910b draft 文件：~25 个，预计拆出 ~30-40 张知识卡片
- 950 draft 文件：~25 个，预计拆出 ~30-40 张知识卡片
- common draft 文件：~7 个，预计拆出 ~5-10 张知识卡片
- 算子卡片：~2-3 张

## compile_knowledge.py 修改要点

### 1. 读取 patterns 词表

```python
def load_patterns_vocab(notes_dir: Path) -> set[str]:
    """Load allowed patterns from _patterns.yaml."""
    vocab_path = notes_dir / "knowledge_cards" / "_patterns.yaml"
    # parse YAML (simple regex, no dependency)
    ...
    return patterns_set
```

### 2. 扩展 frontmatter 解析

`patterns` 字段是列表，需要支持 `[a, b, c]` 格式解析（当前只支持 scalar）。

### 3. 扩展分组逻辑

```python
# 现有逻辑：(type, platform) → 1 个文件
# 新增逻辑：type == "knowledge_card" 时，按 (pattern, platform) 展开为多个组
for pattern in note_patterns:
    key = ("knowledge_card", pattern, platform)
    groups[key].append(note)
```

### 4. 扩展 GROUP_TO_FILE

动态生成文件名，不再硬编码：

```python
def get_output_filename(group_key):
    if group_key[0] == "knowledge_card":
        _, pattern, platform = group_key
        suffix = platform.replace("-", "_")
        return f"knowledge_cards_{pattern}_{suffix}.md"
    else:
        return GROUP_TO_FILE.get((group_key[0], group_key[1]))
```

### 5. Pattern 校验

```python
vocab = load_patterns_vocab(notes_dir)
for pattern in note_patterns:
    if pattern not in vocab:
        print(f"[WARN] Unknown pattern '{pattern}' in {path} — skipping this pattern")
```

## 开发流程影响分析

### 影响总结

两个开发 workflow 都在设计阶段（Step 2.1 / D2）读取知识文件并注入子 Agent。本次变更：
1. **旧路径 → 新路径**：`operator_cards/algorithms/` 和 `operator_cards/templates/` 迁移到 `notes/operator_cards/` 和 `notes/knowledge_cards/`
2. **新增注入源**：compiled 知识卡片（按 pattern×platform）成为设计阶段的标准输入
3. **子 Agent P4（Tiling 策略）的 draft 引用**：当对应 draft 内容被拆分为知识卡片后，P4 改为读 compiled 知识卡片

### 完整算子模式（new_operator.md）

#### Step 2.1a 资料搜集 — 变更

**现有流程**（MasterAgent 直读）：
```
- 硬件约束: compiled/hardware_{PLATFORM_SUFFIX}.md + hardware_common.md
- 已知陷阱: compiled/pitfalls_{PLATFORM_SUFFIX}.md + pitfalls_common.md
- API 速查表: compiled/api_whitelist_index_{PLATFORM_SUFFIX}.md
- N 张算法卡片: docs/knowledge/operator_cards/algorithms/{name}.md
- 1 张模板卡片: docs/knowledge/operator_cards/templates/{reference_template_card}.md
```

**新流程**（MasterAgent 直读）：
```
- 硬件约束: compiled/hardware_{PLATFORM_SUFFIX}.md + hardware_common.md         ← 不变
- 已知陷阱: compiled/pitfalls_{PLATFORM_SUFFIX}.md + pitfalls_common.md         ← 不变
- API 速查表: compiled/api_whitelist_index_{PLATFORM_SUFFIX}.md                  ← 不变
- 知识卡片: compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md (按需多个)   ← 新增
- 知识卡片: compiled/knowledge_cards_{PATTERN}_common.md (如存在)                ← 新增
- 算子卡片: notes/operator_cards/{name}.md (reference 算子的卡片，如存在)         ← 路径变更
```

`{PATTERN}` 由 MasterAgent 在 spec 阶段分析出的算子计算模式决定（如 reduction, transpose 等）。

#### 子 Agent P4（Tiling 策略）— 变更

**现有**：读 `{PLATFORM_DRAFT_DIR}/tiling_strategies.md` + `tiling_pattern_{matched_pattern}.md` + `tiling_checklist.md`

**迁移后**：P4 改为读 `compiled/knowledge_cards_tiling_{PLATFORM_SUFFIX}.md` + `compiled/knowledge_cards_{matched_pattern}_{PLATFORM_SUFFIX}.md`，不再引用 draft 文件。

#### Step 3.1a 知识注入（Implementer）— 变更

**现有**：MasterAgent 从 compiled/pitfalls + hardware 中提取条目注入

**新增**：MasterAgent 同时将匹配的 compiled 知识卡片的**代码模板**和**已知陷阱**部分注入 implementer 的 Task prompt：

```
## 知识卡片参考
{从 compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md 提取的代码模板}
{从 compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md 提取的已知陷阱}
```

#### Step 4.6 调试循环 — 变更

**现有**：MasterAgent 将 pitfalls 全文 + hardware + API 信息注入 debugger

**新增**：同时注入匹配的知识卡片全文（编译后文件已按 pattern 组织，直接整段注入）

### Kernel 直调模式（kernel_direct_invoke.md）

#### D2 Step A 资料搜集 — 变更

与完整模式完全一致的变更（D2 Step A 的资料搜集内容和 new_operator.md Step 2.1a 相同）。

#### D2 子 Agent P4（Tiling 策略）— 变更

与完整模式相同的迁移策略。

#### D5（实现）— 变更

直调模式的 implementer 注入同样新增知识卡片内容。直调模式生成单 .asc 文件，知识卡片中的**代码模板**对 implementer 尤为有用（可直接复制核心计算逻辑）。

### 修改已有算子（modify_operator.md）

modify_operator.md 在分析阶段也读取知识文件。变更方式与 new_operator.md 一致——新增 compiled 知识卡片作为输入源。

### 需修改的文件清单

| 文件 | 修改内容 |
|------|---------|
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | 知识注入路径新增 knowledge_cards，删除 operator_cards 旧路径引用 |
| `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | Step 2.1a 资料搜集路径更新，P4 tiling 策略源更新，Step 3.1a 注入模板扩展 |
| `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | D2 资料搜集路径更新，D5 注入模板扩展 |
| `teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md` | 分析阶段知识读取路径更新 |
| `scripts/fusion_ops/compile_knowledge.py` | 新增 knowledge_card 类型处理、patterns 词表校验、列表 frontmatter 解析 |
| `scripts/fusion_ops/gen_agent_md.py` | CLAUDE.md 修改后必须重新生成 agent.md |

## 不在此次范围内

- 知识卡片按需裁剪（compiled 文件过大时只拼摘要）→ 未来优化
- 知识卡片自动发现（从算子代码反向提取模式）→ 未来
- Obsidian graph view 优化 → 不影响 Agent 流程

---
name: ascendc-docs-search
description: Ascend C 开发资源检索技能。通过 Wiki 知识库索引检索、交叉链接跟踪和在线文档兜底搜索定位开发资料，优先查 Wiki、缺失时再查在线。当需要查询 API 用法、示例代码、兼容性信息、官方资料入口或定位文档来源时使用。
---

# Ascend C 开发资源

## 概述

本技能提供"Wiki 优先，在线兜底"的文档搜索能力：
- **Wiki 知识库**：通过 JSONL 索引检索、交叉链接跟踪获取 API 文档、示例代码、实现参考等结构化知识
- **在线搜索**：华为昇腾社区文档搜索（仅在 Wiki 知识不足时使用）

## Wiki 根目录

`./references/`

## Wiki 知识资源路径

| 资源类型 | Wiki 路径 | 说明 |
|---------|------|------|
| API 文档 | `wiki/static/ascendc/guide/api/` | 矢量/标量/矩阵/数据搬运/同步控制等 API 参考页面 |
| 实操教程 | `wiki/static/ascendc/guide/practice/` | 向量/矩阵编程、分片、双缓冲、融合算子、性能优化、ATB/Atvoss/Catlass 开发等（如 Add 算子端到端实战，双缓冲+流水线标准实现） |
| 核心概念 | `wiki/static/ascendc/guide/concepts/` | 硬件架构、编程模型、数据结构、Tiling 策略等 |
| 算子百科 | `wiki/static/ascendc/operators/` | NN/Math/CV/Transformer 算子详解 |
| 计算模式 | `wiki/static/ascendc/patterns/` | 分片、双缓冲、广播、归约、矩阵乘法等模式 |
| 工程化 | `wiki/static/ascendc/guide/engineering/` | 项目结构、开发流程、测试规范、框架适配等 |
| 工具链 | `wiki/static/ascendc/guide/toolchain/` | 调试、性能分析工具等 |
| 全局索引 | `wiki/index.md` | 所有 Wiki 页面目录 |
| JSONL 索引 | `wiki/guide/static_index.jsonl` | 高效检索入口 |

## 资料查找优先级

```
1. Wiki 知识库检索
   a. JSONL 索引检索（wiki/guide/static_index.jsonl）
      → 利用 summary/tags 字段筛选候选页面
   b. Wiki 页面深度阅读
      → 读取候选页面全文内容
   c. 交叉链接跟踪（一层）
      → 跟踪页面中的 [[wiki/...]] 和 [[raw/...]] 链接
         ↓ 找不到
2. 在线搜索（华为昇腾社区）
   使用 scripts/ 中的 Python 脚本
```

## Wiki 查询协议

### 会话定向（每次查询必须先执行）

0. **检查 raw 源文件** — 检查 `references/raw/static/ascendc/asc-devkit` 目录是否存在，如不存在则执行：
   ```bash
   git clone -b 9.0.0 https://gitcode.com/cann/asc-devkit.git ./references/raw/static/ascendc/asc-devkit
   ```
0. **读取 `references/SCHEMA.md`** — 获取 wiki 根路径、知识类别体系、交叉引用约定和 frontmatter 规范
0. **读取 `references/wiki/index.md`** — 了解所有已有页面和分类结构

如 Wiki 不存在（无 `references/SCHEMA.md`），提示用户："请先运行 wiki-init 初始化 Wiki。"

### Phase A: 问题解析与范围定位

1. **解析问题** — 提取关键概念、术语和意图：
   - 涉及哪些知识领域（ascendc / model）
   - 属于哪个知识类别（operators / guide / patterns / engineering 等）
   - 问题类型：事实查询、比较分析、原理说明、现状综述、排障诊断

2. **范围定位** — 根据问题确定优先搜索的 Wiki 目录范围：
   - API 用法 → `wiki/static/ascendc/guide/api/`
   - 开发教程 → `wiki/static/ascendc/guide/practice/`
   - 核心概念 → `wiki/static/ascendc/guide/concepts/`
   - 算子实现 → `wiki/static/ascendc/operators/`
   - 计算模式 → `wiki/static/ascendc/patterns/`
   - 工程化 → `wiki/static/ascendc/guide/engineering/`
   - 工具链 → `wiki/static/ascendc/guide/toolchain/`
   - 不确定类别 → 从 index.md 和 JSONL 索引全范围搜索

### Phase B: JSONL 索引检索

3. **读取 JSONL 索引** — 读取 `references/wiki/guide/static_index.jsonl`：
   - 利用 `summary` 和 `tags` 字段快速筛选候选页面
   - 关键词匹配：在 summary、tags、content_path 中做大小写不敏感的子串匹配
   - 计算相关性评分：
     ```
     keyword_overlap = 命中 query 词项的次数 / max(query 词数, 1)
     score = 0.7 * keyword_overlap + 0.3 * entry.Q_value
     ```
   - 按 score 倒序取前 10 条候选

4. **Index.md 补充检索** — 在 `references/wiki/index.md` 中扫描与问题关键词匹配的条目，补充 JSONL 未覆盖的页面

### Phase C: 页面深度阅读

5. **阅读候选页面** — 对 Phase B 检出的每个候选页面，读取 `references/` 下对应的全文内容

6. **跟踪交叉链接** — 对页面中的 `[[wiki/static/ascendc/<knowledge_class>/[<sub_class>/]<slug>.md]]` 交叉引用，如果与问题相关，跟踪读取一层链接页面（不要无限递归）

7. **跟踪参考文档** — 对页面末尾"参考文档"章节中的 `[[raw/static/ascendc/<project_name>/源文件相对路径]]` 引用，如果需要溯源到原始资料，读取对应的 raw 文件关键段落

### Phase D: 知识补充与兜底

8. **知识充足性评估** — 如果 Wiki 知识不足以回答问题：
   - 扩展交叉链接跟踪范围（2-3 层）
   - 读取更多 raw 源文件内容提取补充信息
   - 仍不足 → 转入在线搜索（华为昇腾社区）

## 示例代码检索指南

以下为原 `asc-devkit/examples/` 中常见示例的 Wiki 检索方法。每个示例均通过 Wiki 查询协议获取，而非直接读取源码目录。

### 检索方法

对每种示例，按 Wiki 查询协议执行：

1. **会话定向** — 读取 `references/SCHEMA.md` 和 `references/wiki/index.md`
2. **JSONL 索引检索** — 在 `references/wiki/guide/static_index.jsonl` 中用示例关键词筛选候选页面
3. **阅读候选 Wiki 页面** — 读取检出的 Wiki 页面全文，获取示例说明和代码片段
4. **跟踪链接进一步检索** — 通过 Wiki 页面中的交叉链接 `[[wiki/...]]` 跳转关联页面，通过参考文档链接 `[[raw/...]]` 溯源到原始示例代码（如 `asc-devkit/examples/` 中的源文件）

### 示例索引

| 示例名称 | 检索关键词 | Wiki 候选页面 | 原始源码（通过 raw 链接溯源） |
|---------|------|------|------|
| 高性能模板（双缓冲+流水线） | `double buffer`、`add`、`流水线` | `wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md`、`wiki/static/ascendc/guide/practice/vector_add_end_to_end.md`、`wiki/static/ascendc/patterns/optimization_patterns.md` | `asc-devkit/examples/00_introduction/01_add/basic_api_memory_allocator_add/` |
| 多输入加法 | `addn`、`多输入` | `wiki/static/ascendc/guide/practice/vector_add_end_to_end.md` | `asc-devkit/examples/00_introduction/04_addn/addn.asc` |
| 减法算子 | `sub`、`减法` | `wiki/static/ascendc/guide/api/vector_arithmetic_binary.md` | `asc-devkit/examples/00_introduction/07_sub/sub_custom.asc` |
| 调试打印（printf） | `printf`、`调试` | `wiki/static/ascendc/guide/toolchain/debug_tools_practice.md`、`wiki/static/ascendc/guide/api/atomic_debug.md` | `asc-devkit/examples/01_utilities/00_printf/printf.asc` |
| 断言使用 | `assert`、`断言` | `wiki/static/ascendc/guide/api/atomic_debug.md` | `asc-devkit/examples/01_utilities/01_assert/assert.asc` |
| 库函数 | `addcdiv`、`库函数`、`math` | `wiki/static/ascendc/guide/api/high_math_trig_exp.md`、`wiki/static/ascendc/operators/math/math_operator_examples.md` | `asc-devkit/examples/03_libraries/00_math/addcdiv/addcdiv_custom.asc` |
| 矢量计算 | `vectoradd`、`矢量` | `wiki/static/ascendc/guide/practice/vector_add_end_to_end.md` | `asc-devkit/examples/00_introduction/11_vectoradd/vector_add_custom.asc` |
| Tiling 参数配置 | `tiling`、`分片` | `wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md`、`wiki/static/ascendc/guide/api/util_tiling.md` | `asc-devkit/impl/adv_api/tiling/` |

**注意**：Wiki 页面中的代码片段为摘要说明，完整源码需通过页面末尾"参考文档"章节的 `[[raw/...]]` 链接溯源到 `references/raw/static/ascendc/asc-devkit/` 下的原始文件获取。

## ⚠️ API 变体搜索指南（重要）

**问题**：Ascend C 存在 **240+ 个带数字后缀的 API 变体**（如 `Add-25.md`），同名 API 的不同变体功能可能完全不同。

**典型案例**：
- `Add.md` — 基础版本
- `Add-25.md` — 变体版本（支持更多功能）

### Wiki 中搜索 API 变体

1. **通过 JSONL 索引检索**：
   ```bash
   # 在 static_index.jsonl 中搜索某个 API 的所有相关页面
   grep -i "APIName" references/wiki/guide/static_index.jsonl

   # 示例：搜索 Add 相关的所有 Wiki 页面
   grep -i "add" references/wiki/guide/static_index.jsonl
   ```

2. **阅读相关 Wiki 页面**：读取 JSONL 检索出的候选 Wiki 页面全文内容，了解 API 的详细说明

3. **通过 Wiki 双向链接和参考链接进一步检索**：
   - **跟踪交叉链接** — 对 Wiki 页面中的 `[[wiki/static/ascendc/<knowledge_class>/[<sub_class>/]<slug>.md]]` 交叉引用，如果与 API 变体相关，跟踪读取一层链接页面
   - **跟踪参考文档** — 对页面末尾"参考文档"章节中的 `[[raw/static/ascendc/<project_name>/源文件相对路径]]` 引用，溯源到原始 API 文档（如 `asc-devkit/docs/api/context/` 中的对应文件），确认具体 API 变体差异

4. **逐一确认功能**：每个变体的函数签名、参数、功能可能完全不同

### 变体命名规律

| 后缀 | 含义 | 示例 |
|------|------|------|
| 无后缀 | 基础版本 | `Add.md` |
| `-数字` | 变体版本（数字无语义，功能可能完全不同） | `Add-25.md` |

## 环境兼容性

查阅资料时必须确认 API/方法适用于当前环境。

## Explore Agent 使用

**何时使用**：
1. 查找 API 文档或实现示例
2. 了解某个技术点的实现方式
3. 搜索类似算子的参考实现
4. 遇到错误时查找相关解决方案
5. 方案走通后探索更优实现

**使用方式**：
```
使用 Task 工具，subagent_type=Explore
提供明确的搜索目标和范围（限定在 references/wiki/ 目录下）
```

**示例提示词**：
- "在 references/wiki/static/ascendc/guide/api/ 中搜索 Exp API 的使用说明"
- "在 references/wiki/ 中查找双缓冲的实现参考"
- "在 references/wiki/static/ascendc/operators/ 中搜索三角函数算子实现"

## 在线搜索

**适用情况**：
- Wiki 知识库检索不到相关内容
- 需要更详细的官方说明或最新版本信息
- Wiki 页面内容不完整或未覆盖

**快速搜索**：
```bash
# 基础搜索（推荐使用中文关键词）
python skills/ascendc-docs-search/scripts/ascend_search_client.py "Ascend C 临时内存申请" --max_results 5

# 搜索 API 文档
python skills/ascendc-docs-search/scripts/ascend_search_client.py "AscendC::Add 接口原型" --max_results 8

# 带版本过滤
python skills/ascendc-docs-search/scripts/ascend_search_client.py "Ascend C API" --version "8.5.0"
```

**获取详细内容**：
```bash
python skills/ascendc-docs-search/scripts/ascend_content_fetcher.py <URL>
```

**参数说明**：
- `keyword`：搜索关键词（必需），建议使用中文
- `--max_results`：返回结果数量（1-10，默认 10）
- `--lang`：语言设置（zh/en，默认 zh）
- `--version`：版本过滤字符串（如 "8.5.0"）
- `--doc_type`：文档类型（DOC/API，默认 DOC）

**依赖安装**：
```bash
pip install -r skills/ascendc-docs-search/requirements.txt
```

## 参考资料

- [Wiki 全局索引](references/wiki/index.md)
- [Wiki JSONL 索引](references/wiki/guide/static_index.jsonl)
- [Wiki 综合概述](references/wiki/overview.md)
- [示例代码目录](references/example-catalog.md)
- [环境兼容性表](references/compatibility.md)
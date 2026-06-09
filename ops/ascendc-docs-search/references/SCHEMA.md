# Wiki Schema

## Identity
- **Path:** D:\WQR\work\agent\code\cannbot_wiki_0602\wiki_0602
- **Domain:** CANN 生态知识库
- **Source types:** Markdown 文档、开发指南、代码仓库源码、Skill 定义文件
- **Created:** 2026-06-02

## 数据类型（Data Type）
- `static` — 静态文档和源码（开发指南、算子源码、API 参考等）
- `dynamic` — 动态生成内容（覆盖率报告、差异分析等）

每个 data_type 对应一个 `guide/<data_type>_index.jsonl` 索引文件。

## 目录结构

### Raw 层（只读）
```
raw/<data_type>/<domain>/<project_name>/
```
- `<data_type>`：数据类型（static / dynamic）
- `<domain>`：领域，与 data_type 绑定。不同 data_type 下 domain 取值不同，与 `raw/<data_type>/` 下的子目录一一对应
  - static 下可取 ascendc / model
  - dynamic 下可取 ascendc / model
- `<project_name>`：项目名（如 ops-coding-sources、AscendC算子开发指南 等）

### Wiki 层（Agent 维护）
```
wiki/<data_type>/<domain>/<knowledge_class>/
    └── <sub_class>/  （可选）
```
- `<data_type>` 和 `<domain>` 与 raw 层对应
- `<knowledge_class>`：知识聚类类别，按领域预设如下

## 知识类别体系（Knowledge Class Taxonomy）

### ascendc 领域

```
ascendc/
├── index/              # 导航索引页，按分类聚合所有文档入口
├── guide/              # AscendC 开发者指南
│   ├── concepts/       核心概念：硬件架构、内存层级、编程模型、分片策略、双缓冲、术语表等
│   ├── api/            API 参考：数据结构、数据拷贝、向量/标量/矩阵计算、资源管理、同步控制等
│   ├── practice/       实操教程：向量/矩阵编程、分片、双缓冲、融合算子、性能优化、ATB/Atvoss/Catlass 开发等
│   ├── engineering/    工程化：自定义算子项目结构、Kernel/Tiling 实现、框架适配等
│   └── toolchain/      工具链：msopgen、msprof、BiSheng、PyAsc、PYPTO、SIP 等
├── operators/          # 算子百科全书
│   ├── nn/             激活/卷积/归一化/矩阵乘/池化/量化/损失/索引/ForEach/优化器/RNN 等
│   ├── math/           基础数学运算/类型转换/随机数等
│   ├── cv/             图像处理/目标检测等
│   └── transformer/    注意力/FFN/分组矩阵乘等
├── patterns/           # 计算模式：分片、双缓冲、广播、逐元素、归约、矩阵乘法、多核等
└── sources/            # 原始材料摄入摘要：开发指南、算子源码、SDK/加速库等
```

### model 领域

```
model/
├── models/         模型架构档案（DeepSeek-R1/V3, Qwen3, Kimi-K2, LongCat等）
├── modules/        可复用的模型组件（MLA, LightningIndexer, SparseFlashAttention, VAE等）
├── kernels/        融合算子定义（AscendC/PyPTO实现，含MLA-Prolog, Indexer, SFA等）
├── framework/      推理框架与DSL（AscendC, PyPTO, TileLang, SGLang, TorchAir, CANN Executor）
├── parallelism/    并行策略（TP/EP/DP/CP/SP/Ulysses/ZigZag/Ring Attention等）
├── platform/       硬件平台（Atlas A3 推理卡等）
├── quantization/   量化方法（W8A8C8, W4A8C8, MXFP8, FP8-Attention等）
├── technique/      优化技术（NPU Graph Mode, SuperKernel, MoE MultiStream, AFD, KVCache Offload等）
└── assets/         按主题子目录组织的图片/图表资源等
```

**类别扩充规则：** 摄入过程中如发现已有类别无法覆盖的新知识类型，可在对应领域下新增类别，并在本 SCHEMA.md 中同步更新。

**model 领域归纳规则：** model 领域下的文档按技术维度归类，不按模型二次细分。例如：
- `framework/` 下的文档按 PyPTO、SGLang、TileLang 等技术维度组织，不做 qwen3_moe_SGLang、qwen3_next_SGLang 等按模型细分的子目录
- `quantization/` 下的文档按 W8A8、W8A8C8、MXFP8 等量化方法维度组织，不做 qwen3_moe_W8A8、qwen3_next_W8A8C8 等按模型细分的子目录
- `parallelism/`、`technique/`、`modules/`、`kernels/` 等类别同理，均以技术点自身为归纳维度

## 路径映射规则

```
raw/<data_type>/<domain>/<project_name>/
  → wiki/<data_type>/<domain>/<knowledge_class>/
      └── <sub_class>/  （可选）
```

映射时根据源文件内容确定其所属的 knowledge_class，同级源文件可能映射到不同的 knowledge_class。

## 页面前置元数据（Frontmatter）

每个 wiki 页面必须以以下格式开头：

```yaml
---
title: <页面标题>
ID: wiki_<将 content_path 中的 / 替换为 _ 并去掉 .md>
tags: [tag1, tag2]
sources: ["raw/<data_type>/<domain>/<project_name>/源文件路径 lines 起始行-结束行"]
created: YYYY-MM-DD
updated: YYYY-MM-DD
---
```

- **CREATE** 操作：`created` 和 `updated` 均设为当天
- **UPDATE** 操作：仅更新 `updated`，保留原 `created`

## JSONL 索引格式（guide/{data_type}_index.jsonl）

每行一个 JSON 对象：

```json
{
  "summary": "<页面摘要>",
  "ID": "wiki_<将 content_path 中的 / 替换为 _ 并去掉 .md>",
  "domain": "<domain>",
  "tags": [<标签列表>],
  "Q_value": 0,
  "raw_links": ["raw/<data_type>/<domain>/<project_name>/源文件相对路径 lines 44-50, 366-1003"],
  "num_conflicts": 0,
  "contribution_table": [],
  "version": 1,
  "summary_access_count": 0,
  "content_access_count": 0,
  "content_path": "wiki/<data_type>/<domain>/<knowledge_class>/[<sub_class>/]<slug>.md"
}
```

字段说明：
- `raw_links`：必填，标注此条目源自哪些 raw/ 源文件的哪些行
- `Q_value`：新页面默认 0
- `summary_access_count` / `content_access_count`：默认 0
- `version`：从 1 递增

## 交叉引用

使用 `[[slug]]` 格式进行交叉引用，其中 slug 格式与 content_path 格式一致，即 `wiki/<data_type>/<domain>/<knowledge_class>/[<sub_class>/]<slug>.md`。

## 参考文档

每个 wiki 页面的末尾应包含**参考文档**章节，列出该页面引用的 raw 源文件：

- 参考 raw 文件：`[[<与raw_links格式一致，raw/<data_type>/<domain>/<project_name>/源文件相对路径>]]`

参考文档章节示例：

```markdown
## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/cube_compute/asc_mmad.md]]
```

## 日志格式

```
## [YYYY-MM-DD] <操作类型> | <标题>
```

操作类型：init, ingest, query, update, lint

每条日志需包含：
- 新建页面列表
- 更新页面列表
- JSONL 变更（+N 新增 / ~M 更新）

## 代码文件处理

- **process_code**：`false`
- 仅处理文本文件（.md / .txt / .html 等）
- 不处理 .cpp / .h / .py / .cu / .cc / .java 等代码文件

## 约定

- `raw/` 不可变 — Agent 永不修改原始资料
- `log.md` 仅追加 — 不重写，只在末尾追加
- `index.md` 在每次新增或变更页面时更新
- `overview.md` 反映跨所有源的综合理解，不受长度限制，不得压缩原有内容
- 每次生成 wiki 页面后，在对应的 `guide/<data_type>_index.jsonl` 追加一行索引条目
- 页面内容自包含，单页可独立理解
- 页面保持可扫描，30 秒内可读完；超过 200 行建议拆分

## 生成 wiki 页面的准则

- 生成 wiki 页面时分批次构建，首批次处理 1 个模块（模块维度可以是 API、算子、模型等维度），后续每批处理 5-10 个模块，**不得一次性生成所有文档**
- 首先对 raw 源文件进行分析，梳理所有独立模块（如算子、API、模型组件等）并确定各模块的知识类别归属
- 每批次只生成 1 个独立模块（首批）或 5-10 个独立模块（后续批次）的相关 wiki 页面
- 每个独立模块可生成多个 wiki 页面，多个页面尽可能覆盖该模块的相关内容
- **禁止将多个独立模块的内容简单概括到 1 个 wiki 页面中**
- wiki 页面内容忠于原文，禁止编造、虚构
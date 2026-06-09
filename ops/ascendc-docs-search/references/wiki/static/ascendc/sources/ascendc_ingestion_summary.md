---
title: AscendC 源资料摄入摘要
ID: wiki_static_ascendc_sources_ascendc_ingestion_summary
tags: [ascendc, sources, ingestion, summary, coverage]
sources: ["raw/static/ascendc/asc-devkit/docs/README.md lines 1-28", "raw/static/ascendc/asc-devkit/docs/api/README.md lines 1-4248"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 源资料摄入摘要

本文记录 asc-devkit 文档仓库的完整摄入情况，包括源资料全貌、Wiki覆盖统计和未覆盖内容说明。

## 源资料全貌

asc-devkit 文档仓库位于 `raw/static/ascendc/asc-devkit/docs/`，共 2097 个 Markdown 文件：

| 类别 | 文件数 | 行数(约) | 内容 |
|------|--------|----------|------|
| api/README.md | 1 | 4248 | 完整API列表（44表格） |
| api/context/ (基础+高阶+SIMT+Utils) | 1708 | ~170k | 各API详细参考文档 |
| api/context/c_api/ | 356 | ~35k | C API文档（reg/vector/cube/scalar/datamove/sync/atomic/struct/cache/sys_var/misc） |
| api/context/tensor_api/ | 21 | ~2k | Tensor API文档 |
| quick_start.md | 1 | 250 | 环境搭建与编译安装 |
| asc_basic_api_contributing.md | 1 | 458 | 基础API贡献指南 |
| asc_adv_api_contributing.md | 1 | 443 | 高阶API贡献指南 |
| asc_c_api_contributing.md | 1 | 413 | C API贡献指南 |
| README.md | 1 | 58 | 项目文档索引+外部参考 |
| api/context/高阶API.md | 1 | 28 | 高阶API分类索引 |

## Wiki覆盖统计

### B1-B90: API参考层（47页面）

| 知识类别 | 页面数 | 批次范围 |
|---------|--------|---------|
| guide/practice | 1 | B1 |
| guide/api/concepts | 1 | B2 |
| guide/api | 44 | B3-B90 |

### B91-B100: 补充知识类别（10页面）

| 知识类别 | 页面数 | 批次 | 内容 |
|---------|--------|------|------|
| guide/concepts | 2 | B91-B92 | 硬件架构与编程模型、Tiling策略与数据流模式 |
| guide/engineering | 3 | B93-B95 | 工程结构、开发流程与Axpy实战、测试与代码规范 |
| guide/toolchain | 1 | B96 | 调试与性能分析工具参考 |
| operators/nn | 2 | B97-B98 | 算子分类总览、神经网络核心算子详解 |
| patterns | 1 | B99 | 计算模式（6类） |
| sources | 1 | B100 | 本页 |

**总计**：57 页面，100 批次

## JSONL索引统计

`wiki/guide/static_index.jsonl` 共 57 条索引条目，覆盖全部 Wiki 页面。

## 未覆盖内容说明

### asc-devkit 仓库内未摄入

| 内容 | 原因 | 建议 |
|------|------|------|
| examples/ 目录（01-04系列示例） | process_code=false，仅处理.md文件；examples下README.md在外部目录 | 需从asc-devkit根目录读取examples/*.md |
| cmake/ scripts/ tools/ 目录 | process_code=false，跳过代码文件 | 同上 |
| impl/ include/ tests/ 源码 | process_code=false | 如需摄入需改配置 |
| CONTRIBUTING.md（仓库根级） | 不在docs/目录下 | 需从asc-devkit根目录读取 |

### 官方文档（需外部获取）

| 工具/文档 | 获取方式 |
|----------|---------|
| msopgen | CANN软件包内 |
| msprof详细文档 | hiascend.com官方文档站 |
| BiSheng编译器 | CANN软件包内 |
| PyAsc/PyPTO/SIP | 需从pyasc等子仓库获取 |
| Ascend C编程指南（完整版） | hiascend.com官方文档站 |
| Ascend C最佳实践指南 | hiascend.com官方文档站 |

## 源资料→Wiki路径映射

```
raw/static/ascendc/asc-devkit/docs/
  ├── api/README.md + api/context/*  → wiki/static/ascendc/guide/api/       (44页)
  ├── quick_start.md + README.md     → wiki/static/ascendc/guide/practice/  (1页)
  ├── asc_*_contributing.md           → wiki/static/ascendc/guide/concepts/  (2页)
  │                                    → wiki/static/ascendc/guide/engineering/ (3页)
  │                                    → wiki/static/ascendc/patterns/        (1页)
  ├── README.md(附录)                 → wiki/static/ascendc/guide/toolchain/ (1页)
  ├── 高阶API.md + api/README.md      → wiki/static/ascendc/operators/nn/   (2页)
  └── 全部                             → wiki/static/ascendc/sources/        (1页)
```

## 与其他页面的关系

- 全域概述详见 [[wiki/overview.md]]
- 内容索引详见 [[wiki/index.md]]
- 操作日志详见 [[wiki/log.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]
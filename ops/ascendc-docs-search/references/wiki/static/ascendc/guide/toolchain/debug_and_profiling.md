---
title: AscendC 调试与性能分析工具参考
ID: wiki_static_ascendc_guide_toolchain_debug_and_profiling
tags: [ascendc, toolchain, debug, profiling, msprof, mssanitizer, twin-debug]
sources: ["raw/static/ascendc/asc-devkit/docs/README.md lines 30-58"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 调试与性能分析工具参考

本文汇总 AscendC 开发中涉及的调试与性能分析工具及外部技术资源。asc-devkit 文档中未包含 msopgen/BiSheng/PyAsc/PYPTO/SIP 等工具链的独立文档，以下内容以外部参考链接为主。

## 调试工具

### 孪生调试（CPU+NPU Twin Debug）

AscendC 支持孪生调试模式，在 CPU 端和 NPU 端同时执行算子，对比中间结果定位精度问题。

外部参考：[Ascend C孪生调试](https://www.hiascend.com/zh/developer/techArticles/20231215-2)

### 内置调试接口

AscendC 提供以下内置调试API（详见 [[wiki/static/ascendc/guide/api/atomic_debug.md]]）：

| 接口 | 功能 |
|------|------|
| DumpTensor | 导出Tensor数据到文件 |
| printf | 在NPU端打印信息 |
| assert | 断言检查 |
| ascendc_assert | 增强断言（带自定义消息） |
| PrintTimeStamp | 打印时间戳 |
| Trap | 触发异常 |
| GmAlloc/GmFree | 临时Global内存分配 |

## 性能分析工具

### msProf

华为昇腾性能分析工具，用于算子级性能profiling，分析流水线瓶颈、计算耗时和内存搬运效率。

### msSanitizer

内存检测工具，用于检测算子执行中的内存访问异常（越界、未初始化读取等）。

## 外部技术文章索引

### 基础入门

- [Ascend C编程介绍](https://www.hiascend.com/zh/developer/techArticles/20230830-1)
- [Ascend C快速入门](https://www.hiascend.com/zh/developer/techArticles/20230830-2)
- [Ascend C算子的调用方式](https://www.hiascend.com/zh/developer/techArticles/20240523-1)

### 概念原理

- [非对齐数据的处理方案](https://www.hiascend.com/zh/developer/techArticles/20250627-1)
- [深度理解多核并行/流水计算/double buffer技术](https://www.hiascend.com/zh/developer/techArticles/20230807-1)

### 性能优化系列

- [流水优化](https://www.hiascend.com/zh/developer/techArticles/20240819-1)
- [内存优化](https://www.hiascend.com/zh/developer/techArticles/20240823-1)
- [搬运优化](https://www.hiascend.com/zh/developer/techArticles/20240906-1)
- [Tiling优化](https://www.hiascend.com/zh/developer/techArticles/20240920-1)
- [API使用优化](https://www.hiascend.com/zh/developer/techArticles/20241107-1)

### 优秀实践

- [Matmul算子性能优化最佳实践](https://www.hiascend.com/zh/developer/techArticles/20240816-1)
- [FlashAttention算子性能优化最佳实践](https://www.hiascend.com/zh/developer/techArticles/20240607-1)

### 问题案例

- [算子开发常见问题案例](https://www.hiascend.com/zh/developer/techArticles/20240106-1)
- [Matmul高阶API的算子精度问题定位](https://www.hiascend.com/zh/developer/techArticles/20250107-1)

## 官方系统性文档

- [Ascend C编程指南](https://hiascend.com/document/redirect/CannCommunityOpdevAscendC) — 完整编程参考
- [Ascend C最佳实践](https://hiascend.com/document/redirect/CannCommunityAscendCBestPractice) — 调试与优化策略

## 培训视频

- [入门课程](https://www.hiascend.com/developer/courses/detail/1691696509765107713)
- [进阶课程](https://www.hiascend.com/zh/developer/courses/detail/1696414606799486977)
- [高级课程](https://www.hiascend.com/zh/developer/courses/detail/1696690858236694530)

## 工具链现状说明

SCHEMA.md 定义的 toolchain 知识类别包含 msopgen、msprof、BiSheng、PyAsc、PYPTO、SIP 等。当前 asc-devkit/docs/ 中仅包含 msprof/msSanitizer 的间接引用和外部链接，**无独立工具链文档**。如需补充这些工具的详细文档，需从其他 CANN 子仓库或官方文档站点获取源资料。

## 与其他页面的关系

- 内置调试API详见 [[wiki/static/ascendc/guide/api/atomic_debug.md]]
- 环境搭建详见 [[wiki/static/ascendc/guide/practice/quick_start_overview.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/README.md]]
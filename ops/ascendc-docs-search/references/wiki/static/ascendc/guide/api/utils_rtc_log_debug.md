---
title: AscendC RTC、日志与调测API
ID: wiki_static_ascendc_guide_api_utils_rtc_log_debug
tags: [ascendc, api, utils, rtc, log, debug, printf, assert]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC RTC、日志与调测API

RTC API提供运行时编译能力，Log API在Host侧输出日志，调测接口在Kernel侧提供printf/assert/__trap功能。

## RTC API

运行时编译（Runtime Compilation）接口：

| 接口 | 功能 |
|------|------|
| aclrtcCompileProg | 编译指定程序 |
| aclrtcCreateProg | 通过给定参数创建编译程序实例 |
| aclrtcDestroyProg | 销毁编译程序实例 |
| aclrtcGetBinData | 获取编译后的二进制数据 |
| aclrtcGetBinDataSize | 获取二进制数据大小（用于分配内存） |
| aclrtcGetCompileLogSize | 获取编译日志大小 |
| aclrtcGetCompileLog | 获取编译日志内容（字符串形式） |

## Log API

| 接口 | 功能 |
|------|------|
| ASC_CPU_LOG | Host侧打印Log，可在TilingFunc中使用ASC_CPU_LOG_XXX输出内容 |

## SIMT VF调测接口

| 接口 | 功能 |
|------|------|
| printf（SIMT VF） | SIMT VF调试场景格式化输出 |
| assert（SIMT VF） | SIMT VF断言，条件不真时打印并终止 |
| __trap | 中断算子运行（异常调试） |

## AI CPU调测接口

| 接口 | 功能 |
|------|------|
| printf（AI CPU） | AI CPU Kernel调试格式化输出 |
| assert（AI CPU） | AI CPU Kernel调试断言功能 |

参考文档
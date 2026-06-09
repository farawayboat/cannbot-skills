---
title: AscendC Utils 通用函数与平台信息API
ID: wiki_static_ascendc_guide_api_utils_util
tags: [ascendc, api, utils, max, min, abs, sqrt, tuple]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC Utils 通用函数与平台信息API

通用函数提供基本数值运算与元组操作，平台信息类在Host侧获取硬件平台参数以支撑Tiling计算。

## 通用函数

| 接口 | 功能 |
|------|------|
| max | 比较同类型两个数中的最大值 |
| min | 比较同类型两个数中的最小值 |
| abs | 获取输入数据的绝对值 |
| sqrt | 计算输入数据的平方根 |
| integer_sequence | 生成整数序列 |
| tuple | 存储多个不同类型元素的容器 |
| get | 从tuple中提取指定位置元素 |
| make_tuple | 创建tuple对象 |

## 平台信息获取

| 接口 | 功能 |
|------|------|
| PlatformAscendC | 获取硬件平台信息（核数等），支撑Tiling函数 |
| PlatformAscendCManager | Kernel Launch场景下获取平台信息 |

参考文档
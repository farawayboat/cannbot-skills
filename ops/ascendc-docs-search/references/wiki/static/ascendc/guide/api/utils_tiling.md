---
title: AscendC Tiling调测与模板编程API
ID: wiki_static_ascendc_guide_api_utils_tiling
tags: [ascendc, api, utils, tiling, registry, template]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC Tiling调测与模板编程API

Tiling调测API支持在Host侧验证Tiling函数的正确性，模板编程API自动生成TilingKey实现模板参数的组合选择。

## Tiling调测

| 接口 | 功能 |
|------|------|
| OpTilingRegistry | 加载Tiling动态库，获取算子Tiling函数指针进行调试验证 |
| ContextBuilder | 手动构造KernelContext，验证Tiling函数及TilingParse |

## Tiling模板编程

| 接口 | 功能 |
|------|------|
| 模板参数定义（ASCENDC_TPL_ARGS_DECL / ASCENDC_TPL_ARGS_SEL） | 定义模板参数与参数组合 |
| GET_TPL_TILING_KEY | 自动生成TilingKey：将模板参数按位宽组合转成uint64 |
| ASCENDC_TPL_SEL_PARAM | 自动生成并配置TilingKey |

参考文档
---
title: AscendC C API Reg数据搬运
ID: wiki_static_ascendc_guide_api_c_api_reg_load_store
tags: [ascendc, api, c-api, reg, load, store]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md#Reg数据搬运", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_load/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_store/"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API Reg数据搬运

Reg数据搬运API在矢量数据寄存器与UB之间进行数据传输，是C API reg层操作的基础。分为加载（reg_load, 13个接口）和存储（reg_store, 10个接口）两大类。

## Reg加载接口（13个）

### 对齐加载 — asc_loadalign

从UB连续对齐搬入矢量数据寄存器，按搬入模式分为5个变体：

| 变体 | 说明 |
|------|------|
| asc_loadalign_v1 | 基础对齐搬入，一次性搬运VL长度数据 |
| asc_loadalign_v2 | 支持迭代搬入，配置repeat参数 |
| asc_loadalign_v3 | 支持非连续DataBlock搬入 |
| asc_loadalign_v4 | 支持多维切分搬入 |
| asc_loadalign_v5 | 支持迭代+多维切分组合搬入 |

```cpp
vector_int8_t src;
iter_reg addr_reg = asc_create_iter_reg_b8(one_repeat_size);
asc_loadalign(src, src_addr, addr_reg);
```

### 非对齐加载

| 接口 | 说明 |
|------|------|
| asc_loadunalign | 从UB非32B对齐地址连续搬入矢量数据寄存器 |
| asc_loadunalign_pre | 非对齐搬入前的初始化，需配合asc_loadunalign使用 |
| asc_loadunalign_postupdate | 非对齐搬入后更新地址偏移 |

```cpp
vector_load_unalign ureg;
asc_loadunalign_pre(ureg, src_addr);
asc_loadunalign(src, ureg, src_addr);
```

### 按元素加载

| 接口 | 说明 |
|------|------|
| asc_load | 从UB非32B对齐地址搬入，搬运量VL |
| asc_gather | 根据索引按元素收集到目的操作数 |
| asc_gather_datablock | 根据索引按DataBlock粒度收集 |
| asc_scatter | 按元素离散写入 |
| asc_get_mask_spr | 从SPR{MASK1,MASK0}读取mask值 |

## Reg存储接口（10个）

### 对齐存储 — asc_storealign

从矢量数据寄存器连续对齐搬出到UB，5个变体：

| 变体 | 说明 |
|------|------|
| asc_storealign_v1 | 基础对齐搬出 |
| asc_storealign_v2 | 支持迭代搬出 |
| asc_storealign_v3 | 支持非连续DataBlock搬出 |
| asc_storealign_v4 | 支持多维切分搬出 |
| asc_storealign_v5 | 支持迭代+多维切分组合搬出 |

```cpp
asc_storealign(dst_addr, dst, addr_reg, mask);
```

### 非对齐存储

| 接口 | 说明 |
|------|------|
| asc_store | 从矢量数据寄存器搬到UB，不区分对齐 |
| asc_storeunalign | 连续非32B对齐搬出到UB |
| asc_storeunalign_post | 处理非对齐搬出的尾块 |
| asc_storeunalign_postupdate | 非对齐搬出后更新地址偏移 |
| asc_storeunalign_post_postupdate | 处理尾块后再次更新 |

## 使用模式

典型reg计算流程：

```cpp
vector_int8_t src0, src1, dst;
iter_reg addr_reg;
vector_bool mask;
addr_reg = asc_create_iter_reg_b8(one_repeat_size);
mask = asc_update_mask_b8(count);
asc_loadalign(src0, src0_addr, addr_reg);
asc_loadalign(src1, src1_addr, addr_reg);
asc_add(dst, src0, src1, mask);
asc_storealign(dst_addr, dst, addr_reg, mask);
```

## 与其他API的关系

- 加载/存储是reg_vector计算的前后环节，详见 [[wiki/static/ascendc/guide/api/c_api_reg_vector_arith_cmp_logic.md]]
- 非对齐搬运依赖 [[wiki/static/ascendc/guide/api/c_api_overview.md]] 中的vector_load_unalign/vector_store_unalign数据类型
- 对齐搬运与 [[wiki/static/ascendc/guide/api/data_copy.md]] 的DataCopy功能对应但更底层

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_load/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_store/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg数据类型定义.md]]
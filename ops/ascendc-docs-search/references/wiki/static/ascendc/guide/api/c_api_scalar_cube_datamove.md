---
title: AscendC C API标量计算、矩阵计算与矩阵数据搬运
ID: wiki_static_ascendc_guide_api_c_api_scalar_cube_datamove
tags: [ascendc, api, c-api, scalar, cube, datamove]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/scalar_compute/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/cube_compute/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/cube_datamove/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API标量计算、矩阵计算与矩阵数据搬运

本文覆盖C API三个独立模块：scalar_compute(10个)、cube_compute(10个)和cube_datamove(26个)，分别负责标量位操作、矩阵乘加控制和矩阵数据搬运。

## 标量计算（scalar_compute, 10个）

| 接口 | 功能 |
|------|------|
| asc_clz | 计算前导零个数（二进制最高位到第一个1） |
| asc_popc | 计算uint64_t二进制中1的个数 |
| asc_zero_bits_cnt | 计算uint64_t二进制中0的个数 |
| asc_sflbits | 计算与符号位相同的连续比特位个数 |
| asc_ffs | 从最低位查找第一个1的位置 |
| asc_ffz | 从最低位查找第一个0的位置 |
| asc_set_nthbit | 将指定二进制位置设为1 |
| asc_clear_nthbit | 将指定二进制位置设为0 |
| asc_float2int32 | float标量转int32_t |
| asc_store_dev | 存储设备操作 |

> scalar_compute独立使用时引入 `scalar_compute.h`。

## 矩阵计算（cube_compute, 10个）

| 接口 | 功能 |
|------|------|
| asc_mmad | 矩阵乘加操作 |
| asc_mmad_sparse | 稀疏矩阵乘加（A稀疏、B稠密） |
| asc_mmad_mx | MX格式矩阵乘加 |
| asc_set_mmad_direction_m | 设置mmad优先M方向计算 |
| asc_set_mmad_direction_n | 设置mmad优先N方向计算 |
| asc_enable_hf32 | 开启HF32模式（FP32→HF32舍入） |
| asc_enable_hf32_trans | 设置HF32取整方式 |
| asc_set_fp32_mode | 开启FP32模式（不做舍入处理） |
| asc_set_l0c2gm_config | 设置矢量量化参数 |
| asc_set_l0c2gm_nz2nd | 设置NZ→ND格式转换参数 |

> cube_compute独立使用时引入 `cube_compute.h`。

## 矩阵数据搬运（cube_datamove, 26个）

### GM/L1间搬运

| 接口 | 功能 |
|------|------|
| copy_gm2l1 | GM → L1 Buffer |
| copy_gm2l1_nd2nz | GM → L1，支持ND→NZ格式转换 |
| asc_load_image_to_cbuf | 图像数据从GM搬入L1 |
| asc_set_gm2l1_lp_size | 设置GM→L1搬运的Loop参数 |
| asc_set_gm2l1_lp1_stride | 设置GM→L1 loop1 stride |
| asc_set_gm2l1_lp2_stride | 设置GM→L1 loop2 stride |
| asc_set_gm2l1_pad | 设置GM→L1 padding参数 |

### L1/L0间搬运

| 接口 | 功能 |
|------|------|
| asc_copy_l12l0a | L1 → L0A（512B矩阵） |
| asc_copy_l12l0a_mx | L1 → L0A（MX格式） |
| asc_copy_l12l0b | L1 → L0B（512B矩阵） |
| asc_copy_l12l0b_trans | L1 → L0B（带转置2D格式） |
| asc_copy_l12l0b_sparse | L1 → L0B（稠密→稀疏+索引） |
| asc_copy_l12bt | L1 → BiasTable Buffer |
| asc_copy_l12fb | L1 → Fixpipe Buffer |

### L0C/L1/GM间搬运

| 接口 | 功能 |
|------|------|
| asc_copy_l0c2gm | L0C → GM |
| asc_copy_l0c2l1 | L0C → L1（含量化处理） |
| asc_fill_l0a | 初始化L0A为指定值 |
| asc_fill_l0b | 初始化L0B为指定值 |
| asc_fill_l1 | 初始化L1为指定值 |

### 3D搬运配置

| 接口 | 功能 |
|------|------|
| asc_set_l13d_size | 设置3D搬运L1边界值 |
| asc_set_l13d_rpt | 设置Load3Dv2 repeat参数 |
| asc_set_l13d_padding | 设置3D搬运填充值 |
| asc_set_l13d_fmatrix | 设置3D搬运Fmatrix参数 |

### Fixpipe/量化配置

| 接口 | 功能 |
|------|------|
| asc_set_l0c_copy_params | 设置NZ→ND格式转换配置 |
| asc_set_l0c_copy_prequant | 设置标量量化参数 |

> cube_datamove独立使用时引入 `cube_datamove.h`。

## 与其他API的关系

- scalar_compute 对应 [[wiki/static/ascendc/guide/api/scalar_compute.md]] 的C风格底层版本
- cube_compute/cube_datamove 是 [[wiki/static/ascendc/guide/api/isasi_cube.md]] 中矩阵计算（ISASI）的C API版本
- 矩阵搬运配合 [[wiki/static/ascendc/guide/api/c_api_infra.md]] 的同步控制确保流水线顺序

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/scalar_compute/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/cube_compute/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/cube_datamove/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
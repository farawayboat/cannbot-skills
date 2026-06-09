---
title: AscendC C API基础设施接口
ID: wiki_static_ascendc_guide_api_c_api_infra
tags: [ascendc, api, c-api, vector-datamove, sys-var, sync, atomic, struct, cache, misc]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_datamove/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/sys_var/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/sync/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/simd_atomic/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/struct/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/cache_ctrl/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/misc/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API基础设施接口

本文覆盖C API的7个基础设施模块：vector_datamove(18)、sys_var(14)、sync(10)、simd_atomic(7)、struct(5)、cache_ctrl(4)、misc(1)，共同构成算子运行所需的搬运、同步、系统查询、原子操作等支撑能力。

## 矢量数据搬运（vector_datamove, 18个）

### GM/UB间搬运

| 接口 | 功能 |
|------|------|
| asc_copy_gm2ub | GM → UB |
| asc_copy_ub2gm | UB → GM |
| asc_copy_ub2ub | UB → UB（内部搬运） |
| asc_copy_gm2ub_align | GM → UB（非对齐搬运，8/16/32位） |
| asc_copy_ub2gm_align | UB → GM（8/16/32位分块拷贝） |
| asc_ndim_copy_gm2ub | GM → UB（多维搬运） |

### 搬运配置

| 接口 | 功能 |
|------|------|
| asc_set_gm2ub_loop_size | 设置GM→UB搬运Loop大小 |
| asc_set_gm2ub_loop1_stride | 设置GM→UB loop1 stride |
| asc_set_gm2ub_loop2_stride | 设置GM→UB loop2 stride |
| asc_set_gm2ub_pad | 设置GM→UB padding参数 |
| asc_set_ub2gm_loop_size | 设置UB→GM搬运Loop大小 |
| asc_set_ub2gm_loop1_stride | 设置UB→GM loop1 stride |
| asc_set_ub2gm_loop2_stride | 设置UB→GM loop2 stride |
| asc_set_ndim_loop_stride | 设置多维搬运stride |
| asc_set_ndim_pad_count | 设置多维padding数量 |
| asc_set_ndim_pad_value | 设置多维padding值 |

> vector_datamove独立使用时引入 `vector_datamove.h`。

## 系统变量（sys_var, 14个）

| 接口 | 功能 |
|------|------|
| asc_get_block_num | 获取AI核数 |
| asc_get_block_idx | 获取当前核索引 |
| asc_get_core_id | 获取当前核编号 |
| asc_get_sub_block_id | 获取Vector核ID |
| asc_get_sub_block_num | 获取Cube/Vector核数量 |
| asc_get_arch_ver | 获取架构版本号 |
| asc_get_program_counter | 获取程序计数器指针 |
| asc_get_system_cycle | 获取系统cycle数 |
| asc_get_phy_buf_addr | 基于偏移量获取物理地址 |
| asc_get_ctrl | 读取CTRL寄存器值 |
| asc_set_ctrl | 设置CTRL寄存器值 |
| asc_get_ffts_base_addr | 获取核间同步寄存器基地址 |
| asc_set_ffts_base_addr | 设置核间同步寄存器基地址 |
| asc_get_ar_spr | 获取AR特殊寄存器 |

> sys_var独立使用时引入 `sys_var.h`。

## 同步控制（sync, 10个）

| 接口 | 功能 |
|------|------|
| asc_sync | 等待所有流水线完成 |
| asc_sync_vec | 同步所有流水线 |
| asc_sync_pipe | 等待指定流水线完成 |
| asc_sync_mte2 | 等待PIPE_MTE2完成 |
| asc_sync_mte3 | 等待PIPE_MTE3完成 |
| asc_sync_notify | 设置同步标志 |
| asc_sync_wait | 等待同步标志 |
| asc_sync_data_barrier | 阻塞直到内存访问完成 |
| asc_sync_block_arrive | 核间同步：发送同步信息 |
| asc_sync_block_wait | 核间同步：等待同步对象到达 |

> sync独立使用时引入 `sync.h`。

## 原子操作（simd_atomic, 7个）

| 接口 | 功能 |
|------|------|
| asc_set_atomic_add | 开启原子累加（支持bfloat16/float/half/int32/int8/int16） |
| asc_set_atomic_max | 开启原子取最大值（支持bfloat16/float/half/int32/int8/int16） |
| asc_set_atomic_min | 开启原子取最小值（同上数据类型） |
| asc_set_atomic_none | 清空原子操作状态 |
| asc_set_store_atomic_config_v1 | 设置原子配置（A2/A3产品） |
| asc_set_store_atomic_config_v2 | 设置原子配置（950PR/DT） |
| asc_get_store_atomic_config | 获取原子操作配置 |

> simd_atomic独立使用时引入 `atomic.h`。

## 数据结构（struct, 5个）

| 结构体 | 功能 |
|--------|------|
| asc_load3d_v2_config | Load3Dv2接口repeat参数 |
| asc_store_atomic_config | 原子操作使能位与类型值 |
| asc_fill_value_config | fill_value初始化参数（含L0A/L0B/L1） |
| asc_l13d_fmatrix_config | 3D搬运Fmatrix配置 |
| asc_ndim_pad_count_config | 多维padding数量配置 |

## 缓存控制（cache_ctrl, 4个）

| 接口 | 功能 |
|------|------|
| asc_datacache_preload | 从GM预加载到Data Cache |
| asc_dcci | 刷新Cache保证一致性 |
| asc_icache_preload | 从DDR预加载到ICache |
| asc_get_icache_preload_status | 获取ICache preload状态 |

> cache_ctrl独立使用时引入 `cache_ctrl.h`。

## 其他操作（misc, 1个）

| 接口 | 功能 |
|------|------|
| asc_init | 初始化NPU状态 |

## 与其他API的关系

- vector_datamove 对应 [[wiki/static/ascendc/guide/api/data_copy.md]] 的C风格版本
- sync 对应 [[wiki/static/ascendc/guide/api/sync_control.md]] 的C风格版本
- sys_var 对应 [[wiki/static/ascendc/guide/api/cache_sysvar.md]] 中的系统变量部分
- simd_atomic 对应 [[wiki/static/ascendc/guide/api/atomic_debug.md]] 中的原子操作部分
- cache_ctrl 对应 [[wiki/static/ascendc/guide/api/cache_sysvar.md]] 中的缓存控制部分

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_datamove/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/sys_var/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/sync/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/simd_atomic/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/struct/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/cache_ctrl/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/misc/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
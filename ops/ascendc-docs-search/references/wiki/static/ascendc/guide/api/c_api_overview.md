---
title: AscendC C API概览与数据类型
ID: wiki_static_ascendc_guide_api_c_api_overview
tags: [ascendc, api, c-api, overview]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/README.md", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/general_instruction.md", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg数据类型定义.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API概览与数据类型

C API开放芯片完备编程能力，提供纯C风格的寄存器级操作接口，一般基于指针编程，支持以数组形式分配内存。通过引入 `c_api/asc_simd.h` 即可满足大部分接口调用需求。

## API分类与规模

C API共465个文件，按功能组织为12个子模块：

| 子模块 | 文件数 | 说明 |
|--------|--------|------|
| reg | 148 | 寄存器操作（load=13, store=10, vector=124, 数据类型=1） |
| scalar_compute | 10 | 标量位操作与前导零计算 |
| cube_compute | 10 | 矩阵乘加与HF32/FP32模式设置 |
| cube_datamove | 26 | 矩阵数据搬运（GM/L1/L0间） |
| vector_compute | 100 | 矢量算术/比较/逻辑/转换/归约/排序等 |
| vector_datamove | 18 | 矢量数据搬运（GM/UB间） |
| cache_ctrl | 4 | Data/ICache预加载与刷新 |
| sync | 10 | 核内/核间/流水线同步 |
| sys_var | 14 | AI核数/索引/架构版本等系统变量 |
| simd_atomic | 7 | 原子累加/比较/配置 |
| struct | 5 | 配置结构体 |
| misc | 1 | NPU状态初始化 |

## API类型介绍

- **前n个数据计算**：紧密排布，从起始位置连续获取N个数据
- **高维切分计算**：按设定规则跳过部分数据，适合间隔采样，需额外配置参数
- **同步计算**：内部自动插入同步操作，易用性更强

## 关键字

| 名称 | 描述 |
|------|------|
| `__gm__` | Global Memory地址空间修饰符 |
| `__ubuf__` | Unified Buffer地址空间修饰符 |
| `__aicore__` | AI Core执行空间限定符 |

## 流水类型

| 流水 | 说明 |
|------|------|
| PIPE_S | 标量流水线 |
| PIPE_V | 矢量计算流水线 |
| PIPE_M | 矩阵计算流水线 |
| PIPE_MTE1 | L1→L0A/L0B, L1→UB搬运 |
| PIPE_MTE2 | GM→L1, GM→L0A/L0B, GM→UB搬运 |
| PIPE_MTE3 | UB→GM, UB→L1搬运 |
| PIPE_FIX | Fixpipe流水线 |
| PIPE_ALL | 所有流水线 |

## 通用约束

### 地址对齐

| 存储单元 | 对齐要求 |
|----------|----------|
| Global Memory | 无对齐要求 |
| Unified Buffer | 32Byte对齐 |
| L1 Buffer | 32Byte对齐 |
| L0A/L0B Buffer | 512Byte对齐 |
| L0C Buffer | 64Byte对齐 |

### 地址重叠

- 单次迭代内：源与目的必须100%完全重叠
- 多次迭代间：不支持前序目的与后序源重叠（half/int32_t/float的asc_add/sub/mul除外）

## reg数据类型定义

### 矢量数据寄存器

位宽VL=256B（Ascend 950PR/DT），按位宽分类：

| 位宽 | 数据类型 |
|------|----------|
| b8 | vector_int8_t/uint8_t/int4x2_t/fp4x2_e2m1_t/fp4x2_e1m2_t/hifloat8_t/fp8_e4m3fn_t/fp8_e5m2_t/fp8_e8m0_t |
| b16 | vector_int16_t/uint16_t/half/bfloat16_t |
| b32 | vector_int32_t/uint32_t/float |
| b64 | vector_int64_t/uint64_t |

```cpp
vector_half dst;
half index = 0;
asc_arange(dst, index);
```

### 掩码寄存器

`vector_bool`，位宽VL/8，用于矢量计算选择参与计算的元素。

```cpp
vector_bool mask = asc_create_mask_b16(PAT_ALL);
vector_bool mask = asc_update_mask_b16(255);
```

### 非对齐寄存器

`vector_load_unalign` 和 `vector_store_unalign`，用于UB与矢量数据寄存器间非32Byte对齐的连续搬运。

### 地址寄存器

`iter_reg`，通过 `asc_create_iter_reg` 初始化，循环中存储地址偏移量。

## 与其他API的关系

- C API是最低层接口，[[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 中的LocalTensor/GlobalTensor为上层抽象
- C API reg_vector 与 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]] 功能对应但更底层
- [[wiki/static/ascendc/guide/api/c_api_infra.md]] 覆盖C API基础设施类接口

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/general_instruction.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg数据类型定义.md]]
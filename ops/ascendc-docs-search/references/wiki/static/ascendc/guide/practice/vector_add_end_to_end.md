---
title: Add算子端到端实战：多种实现方式对比
ID: wiki_static_ascendc_guide_practice_vector_add_end_to_end
tags: [practice, add, simd, simt, c-api, regbase, async, sync, kernel-call]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/01_add/vector_add/README.md lines 1-57", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/04_reg_base_add_compute/README.md lines 1-7", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/04_reg_base_add_compute/vector_add/README.md lines 1-55", "raw/static/ascendc/asc-devkit/examples/03_simt_api/00_introduction/01_add/README.md lines 1-83", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/README.md lines 1-7", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/c_api_sync_add/README.md lines 1-57", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/c_api_async_add/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/c_api_delicacy_async_add/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/04_reg_base_add_compute/c_api_simd_add/README.md lines 1-60"]
created: 2026-06-03
updated: 2026-06-03
---

# Add算子端到端实战：多种实现方式对比

本页面以 Add 算子（z = x + y）为例，对比 AscendC 的 6 种实现方式，覆盖 SIMD 基础 API、RegBase、SIMT、C API 同步/异步/精细异步三种数据流模式，以及 C API RegBase。这是理解 AscendC 编程范式多样性的最佳入门实战。

## 实现方式总览

| # | 实现方式 | 样例路径 | 核心特征 | 支持产品 |
|---|---|---|---|---|
| 1 | SIMD 基础 API | `01/00/01_add/vector_add/` | CopyIn→Compute→CopyOut 三段流水 | A2/A3/950 |
| 2 | SIMD RegBase | `01/00/04_reg_base_add_compute/vector_add/` | VEC_LOAD/VEC_TORE 同步，寄存器级计算 | 950 |
| 3 | SIMT | `03/00/01_add/` | 48核×256线程，每线程1元素 | 950 |
| 4 | C API 同步 | `02/00/01_add/c_api_sync_add/` | 同步搬运+同步计算 | A2/A3 |
| 5 | C API 异步 | `02/00/01_add/c_api_async_add/` | 异步搬运+异步计算+统一同步 | A2/A3 |
| 6 | C API 精细异步 | `02/00/01_add/c_api_delicacy_async_add/` | 异步+asc_sync_notify/wait 手动同步 | A2/A3 |
| 7 | C API RegBase | `02/00/04_reg_base_add_compute/c_api_simd_add/` | GM→UB→Reg→计算→UB→GM+mask控制 | 950 |

## 方式1：SIMD 基础 API（CopyIn-Compute-CopyOut）

最经典的 AscendC 矢量编程范式。算子规格：shape `[1, 2048]`，dtype `half`，单核运行。

**实现流程**：
- **CopyIn**：将 GM 上的 xGm/yGm 搬运到 Local Memory（xLocal/yLocal）
- **Compute**：对 xLocal/yLocal 执行 Add 操作，结果存 zLocal
- **CopyOut**：将 zLocal 搬出到 GM 的 zGm

使用 `<<<>>>` 调用核函数。验证方式：`gen_data.py` 生成输入数据 → `./demo` 执行 → `verify_result.py` 对比输出与 golden。

详见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]] 和 [[wiki/static/ascendc/guide/api/data_copy.md]]。

## 方式2：SIMD RegBase（寄存器级编程）

RegBase 编程范式展示片上存储和寄存器层级向量计算流程。算子规格：shape `64`，dtype `float`。

**实现流程**：
1. 初始化参数
2. GM → UB 数据搬运
3. 调用 AddVF 进行寄存器级计算，结果写回 UB
4. UB → GM 数据搬运

**关键特征**：
- 单核运行
- 不同流水线之间使用 **VEC_LOAD** 和 **VEC_TORE** 同步（写-读同步）
- 逐行累加操作，每行依赖上一行结果，需在代码中插入同步指令

与基础 API 的区别：RegBase 直接操作寄存器，而非通过 LocalTensor 抽象层。详见 [[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]。

## 方式3：SIMT 编程（单指令多线程）

SIMT 编程方式的 Add 算子。算子规格：shape `[48, 256]`，dtype `float`。

**数据切分**：
- 核数：48
- 每核线程数：256
- 单线程处理：1 个元素
- 总处理能力：48×256=12288

**实现流程**：
1. 计算线程应处理数据的索引（基于 threadIdx/blockIdx）
2. 从 Global Memory 指针中获取指定索引数据
3. 通过加法运算符计算输出值

SIMT 方式适合离散内存访问和灵活分支逻辑场景。详见 [[wiki/static/ascendc/guide/api/simt_core.md]] 和 [[wiki/static/ascendc/guide/practice/simt_programming_practice.md]]。

## 方式4-6：C API 三种数据流模式

C API 提供三种数据流模式，体现了 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]] 中描述的 C API 三种数据流：

### 方式4：C API 同步模式

同步搬运+同步计算，最简单直接。算子规格：shape `[2048, 8]`，dtype `float`。

每个操作完成后自动同步，无需手动添加同步指令。适合入门调试阶段。

### 方式5：C API 异步模式（统一同步）

异步搬运+异步计算+统一同步接口。算子规格：shape `[8, 2048]`，dtype `float`。

所有异步操作完成后通过统一同步接口等待完成。流水可重叠，性能优于同步模式。

### 方式6：C API 精细异步模式

异步搬运+异步计算+**手动精细化同步**。使用 `asc_sync_notify` 和 `asc_sync_wait` 控制流水间同步。

关键区别：可精确控制每个搬运/计算操作的同步时机，最大化流水重叠效率。这是 C API 高性能编程的核心模式。

**三种模式对比**：
| 模式 | 搬运 | 计算 | 同步方式 | 性能 | 编程复杂度 |
|---|---|---|---|---|---|
| 同步 | sync | sync | 自动 | 低 | 低 |
| 异步统一同步 | async | async | 统一接口 | 中 | 中 |
| 精细异步 | async | async | asc_sync_notify/wait | 高 | 高 |

详见 [[wiki/static/ascendc/guide/api/c_api_overview.md]] 和 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]。

## 方式7：C API RegBase（寄存器级+mask控制）

C API RegBase 场景下的 Add 算子。算子规格：shape `[2048, 8]`，dtype `float`。

**实现流程**：
1. GM → UB 数据搬运（xLocal/yLocal）
2. UB → Reg：从 UB 加载到寄存器 reg_src0/reg_src1
3. **计算**：使用 `asc_add` 对寄存器数据执行加法，结果存 reg_dst
4. Reg → UB：将 reg_dst 搬回 zLocal
5. UB → GM：zLocal 搬出到 zGm

**mask 控制**：通过 `asc_update_mask_b32` 函数设置 32 位向量掩码，控制 256 位向量寄存器中每个通道的有效性。

这是 C API 最底层的编程方式，直接操作寄存器和 mask。详见 [[wiki/static/ascendc/guide/api/c_api_scalar_cube_datamove.md]]。

## 交叉引用

- 数据搬运API：[[wiki/static/ascendc/guide/api/data_copy.md]]
- 矢量算术运算：[[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]
- 编程模型对比：[[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]
- Tiling与数据流模式：[[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- SIMT核函数：[[wiki/static/ascendc/guide/api/simt_core.md]]
- C API概览：[[wiki/static/ascendc/guide/api/c_api_overview.md]]
- HelloWorld入门：[[wiki/static/ascendc/guide/practice/hello_world_kernel_call.md]]
- 计算模式总览：[[wiki/static/ascendc/patterns/computing_patterns.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/01_add/vector_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/04_reg_base_add_compute/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/04_reg_base_add_compute/vector_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/03_simt_api/00_introduction/01_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/c_api_sync_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/c_api_async_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/01_add/c_api_delicacy_async_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/02_simd_c_api/00_introduction/04_reg_base_add_compute/c_api_simd_add/README.md]]
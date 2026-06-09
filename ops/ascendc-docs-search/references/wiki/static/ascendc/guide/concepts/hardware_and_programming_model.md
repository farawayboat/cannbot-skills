---
title: AscendC 硬件架构与编程模型
ID: wiki_static_ascendc_guide_concepts_hardware_and_programming_model
tags: [ascendc, concepts, hardware, programming-model, instruction, pipeline]
sources: ["raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md lines 1-135", "raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md lines 1-90"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 硬件架构与编程模型

AscendC 提供两种编程模型：**LocalTensor 编程模型**（C++ 风格，基础API/高阶API/SIMT API）和**指针式编程模型**（C 风格，C API）。两者均映射到昇腾AI处理器的硬件指令集，但抽象层级不同。

## 昇腾AI处理器指令体系

### 指令类型

昇腾AI处理器硬件指令按功能分为四类：

| 类型 | 代表指令 | 说明 |
|------|---------|------|
| **矢量指令** | VADD、VMUL、VCONV、VREDUCE | 向量化的批量数据计算 |
| **标量指令** | SADD、SMUL | 单元素运算 |
| **数据搬运指令** | VMOV、DCOPY | 内存间数据传输 |
| **控制指令** | SETMASK、PIPEBARRIER | 流水线同步与执行控制 |

### 指令属性

每条硬件指令具有以下属性：

- **流水线类型**：V（Vector）、M（Matrix/Cube）、S（Scalar）、MTE1/2/3（数据搬运各阶段）
- **数据类型**：half、float、int16、int32 等
- **操作数个数**：一元、二元、三元运算
- **同步特性**：异步执行（默认）vs 同步执行（`_sync` 后缀）

### 流水线与执行模型

昇腾AI处理器采用多级流水线执行模型：
- **MTE2**：外部存储到内部存储的数据搬运（CopyIn）
- **V**：矢量计算单元执行
- **MTE3**：内部存储到外部存储的数据搬运（CopyOut）
- **M**：矩阵计算单元（Cube）执行

不同流水线间通过事件（Event）和屏障（Barrier）进行同步，对应 AscendC 的 `IBSet/IBWait` 和 `PipeBarrier` 接口。

## 两种编程模型

### LocalTensor 编程模型（C++ 风格）

基础API 和高阶API采用此模型，核心特点：

- **LocalTensor 抽象**：使用 `LocalTensor<T>` 类型操作内部存储，自动管理内存地址
- **模板化设计**：通过模板参数支持多种数据类型
- **双层接口**：提供"高维切分计算"（精细控制）和"前n个数据计算"（简化调用）两种调用方式
- **架构适配**：通过 `__NPU_ARCH__` 宏支持不同NPU架构（2201/3510等）

高维切分计算示例：
```cpp
template <typename T, bool isSetMask = true>
__aicore__ inline void Add(const LocalTensor<T>& dst,
                           const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1,
                           uint64_t mask[], const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);
```

前n个数据计算示例：
```cpp
template <typename T>
__aicore__ inline void Add(const LocalTensor<T>& dst,
                           const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1,
                           const int32_t& count);
```

### 指针式编程模型（C 风格）

C API采用此模型，核心特点：

- **指针式编程**：直接操作 `__ubuf__ T*` 内存地址，无抽象层开销
- **指令级映射**：每个API直接映射硬件指令，零开销封装
- **精细控制**：支持 mask、stride、repeat 等底层参数

示例：
```cpp
__ubuf__ half dst[64], src0[64], src1[64];
asc_add(dst, src0, src1, count);  // 前n个数据计算
```

### 两种模型对比

| 维度 | LocalTensor 模型 | 指针式模型 |
|------|------------------|-----------|
| 语言风格 | C++（模板、类型安全） | C（指针、宏） |
| 内存抽象 | `LocalTensor<T>` 自动管理 | `__ubuf__ T*` 手动管理 |
| 接口层级 | 双层（高维切分 + 前n） | 三层（前n + 高维切分 + 同步） |
| 类型安全 | 模板约束 + `static_assert` | 宏检查 + `ASCENDC_ASSERT` |
| 适用场景 | 算法开发、快速迭代 | 性能极致、底层控制 |

## API 类库层次

AscendC API 按抽象层级自底向上分为：

1. **C API** — 指令级，纯C风格，零开销封装
2. **基础API** — 硬件指令C++封装，LocalTensor + 双层接口
3. **高阶API** — 算法级封装（Matmul、Softmax、归一化等），调用基础API实现
4. **SIMT API** — 单指令多线程，适合离散访问和复杂控制逻辑
5. **Tensor API** — 基于Layout的编程范式
6. **Utils API** — 通用工具类（traits、平台信息、Tiling、RTC等）

## 与其他页面的关系

- 数据结构详见 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]]
- C API编程细节详见 [[wiki/static/ascendc/guide/api/c_api_overview.md]]
- Tiling策略与数据流模式详见 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- 工程结构详见 [[wiki/static/ascendc/guide/engineering/project_structure.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md]]
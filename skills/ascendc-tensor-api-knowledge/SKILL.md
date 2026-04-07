---
name: ascendc-tensor-api-knowledge
description: Tensor API 使用知识库。提供完整的 Tensor API 分层架构设计（Algorithm/Tensor/Layout/Pointer）、分形布局详解（NZ/ZN/ZZ 层次化内存排布）、各层级接口用法、深入使用方法（Copy/Mad/LoadData 多种形式、布局转换、张量切片、自定义布局）、官方文档链接（12个关键文档）、测试文件参考（11个测试用例）。使用 Tensor API 开发昇腾算子、查询布局接口用法、理解分形布局机制或遇到用法错误时使用。
---

# Tensor API 知识技能

## 技能描述

Tensor API 是华为昇腾 NPU 上用于张量操作的高级封装库，提供类型安全的张量操作接口，支持多级内存层次（GM/L1/L0）和分形布局优化。本技能提供 Tensor API 的完整使用指南和最佳实践。

## 触发时机

- 使用 Tensor API 开发昇腾算子时
- 查询 Tensor API 的布局、张量、算法接口用法时
- 需要理解 Tensor API 的分层架构和设计理念时
- 在 matmul 等示例中学习 Tensor API 使用模式时

---

## 总体框架设计

### 设计理念

Tensor API 是一个类型安全的张量操作封装库，采用分层架构设计，通过模板元编程实现编译时类型推导和优化，支持昇腾 NPU 的多级内存层次（GM/L1/L0）和分形布局。

### 分层架构

```
┌─────────────────────────────────────────┐
│         Algorithm Layer (算法层)          │
│  Copy, Mad, MakeCopy, MakeMad           │
├─────────────────────────────────────────┤
│          Tensor Layer (张量层)            │
│  LocalTensor, MakeTensor, 切片操作       │
├─────────────────────────────────────────┤
│          Layout Layer (布局层)            │
│  Shape, Stride, Coord, Layout           │
│  MakeNDLayout, MakeNzLayout, etc.       │
├─────────────────────────────────────────┤
│        Pointer Layer (指针层)             │
│  MakeGMmemPtr, MakeL1memPtr, etc.       │
└─────────────────────────────────────────┘
```

### 核心特性

1. **类型安全**: 通过模板元编程实现编译时类型检查
2. **分层设计**: 清晰的内存层次抽象 (GM/L1/L0)
3. **分形布局**: 支持 NZ、ZN 等分形布局优化 Cube 计算
4. **切片操作**: 灵活的张量切片和视图
5. **流水线支持**: 配合 Flag 机制实现三级流水并行
6. **架构适配**: 通过 arch 层实现不同 NPU 架构的适配

---

## 各层级接口用法

### 1. 内存指针层 (Pointer Layer)

**头文件**: `tensor/pointer.h`

**接口列表**:

```cpp
// 全局内存指针
template <typename Iterator>
auto MakeGMmemPtr(Iterator iter);

// UB 内存指针
template <typename Iterator>
auto MakeUBmemPtr(Iterator iter);

// L1 内存指针
template <typename Iterator>
auto MakeL1memPtr(Iterator iter);

// L0A/L0B/L0C 内存指针
template <typename Iterator>
auto MakeL0AmemPtr(Iterator iter);

template <typename Iterator>
auto MakeL0BmemPtr(Iterator iter);

template <typename Iterator>
auto MakeL0CmemPtr(Iterator iter);

// Bias 内存指针
template <typename Iterator>
auto MakeBiasmemPtr(Iterator iter);

// Fixbuffer 内存指针
template <typename Iterator>
auto MakeFixbufmemPtr(Iterator iter);
```

**使用示例**:

```cpp
// 创建 GM 内存指针
auto gmPtr = AscendC::Te::MakeGMmemPtr(reinterpret_cast<__gm__ T*>(aGm));

// 创建 L1 内存指针
auto l1Ptr = AscendC::Te::MakeL1memPtr<T>(l1BufferOffset);

// 创建 L0 内存指针
auto l0APtr = AscendC::Te::MakeL0AmemPtr<T>(0);
auto l0BPtr = AscendC::Te::MakeL0BmemPtr<T>(0);
auto l0CPtr = AscendC::Te::MakeL0CmemPtr<float>(l0cOffset);
```

**注意事项**:
- GM 内存指针使用 `__gm__` 类型转换
- L0C 通常使用 float 类型（即使输入是 FP16）
- 内存偏移量以字节为单位

---

### 2. 布局层 (Layout Layer)

**头文件**: `tensor/layout.h`, `tensor/layout_struct.h`

#### 基础结构创建

```cpp
// 创建形状
template <typename... Ts>
Shape<Ts...> MakeShape(const Ts&... t);

// 创建步长
template <typename... Ts>
Stride<Ts...> MakeStride(const Ts&... t);

// 创建坐标
template <typename... Ts>
Coord<Ts...> MakeCoord(const Ts&... t);

// 创建通用布局
template <typename T, typename U>
auto MakeLayout(const T& shape, const U& stride);

template <typename T>
auto MakeLayout(const T&& shape);
```

#### 分形布局创建 (用于 NPU Cube 计算)

**分形布局概述**:
分形布局是层次化的内存排布方式，使用两级层次结构优化 NPU Cube 单元的矩阵操作：
- **内层矩阵（分形块）**：固定 512 字节的块
- **外层矩阵**：分形块的排列方式
- **Z 模式**：锯齿状访问模式，优化内存访问
- **N 模式**：线性访问模式

**分形块大小（固定 512 字节）**:

| 数据类型 | 分形块大小 |
|---------|-----------|
| half/bfloat16_t | 16 × 16 |
| float/int32_t | 16 × 8 |
| int8_t/fp8 | 16 × 32 |
| int4_t/fp4 | 16 × 64 |

**分形布局接口**:

```cpp
// NZ 布局 (外层 N 模式 + 内层 Z 模式)
// 用于矩阵 A 和 C
// 内层矩阵形状: (32/sizeof(T)) × 16
// Shape = ((16, row/16), (32/sizeof(T), column/(32/sizeof(T))))
template <typename T, typename U, typename S>
auto MakeNzLayout(U row, S column);

// ZN 布局 (外层 Z 模式 + 内层 N 模式)
// 用于矩阵 B
// 内层矩阵形状: 16 × (32/sizeof(T))
// Shape = ((32/sizeof(T), row/(32/sizeof(T))), (16, column/16))
template <typename T, typename U, typename S>
auto MakeZnLayout(U row, S column);

// ZZ 布局 (外层 Z 模式 + 内层 Z 模式)
// 用于转置场景
template <typename T, typename U, typename S>
auto MakeZzLayout(U row, S column);

// L0C 布局 (L0 Cache for C)
// 用于输出矩阵 C 的累加结果
template <typename U, typename S>
auto MakeL0CLayout(U row, S column);

// ND 布局 (Normal Dimension)
// 标准行主序布局，用于 GM 内存
template <typename T, typename U, typename S>
auto MakeNDLayout(U row, S column);

// DN 布局 (Dimension Normal)
// 列主序布局，用于转置场景
template <typename T, typename U, typename S>
auto MakeDNLayout(U row, S column);

// NN 布局 (外层 N 模式 + 内层 N 模式)
template <typename T, typename U, typename S>
auto MakeNnLayout(U row, S column);

// Scale 相关布局 (用于缩放场景)
template <typename T, typename U, typename S>
auto MakeScaleANDLayout(U row, S column);

template <typename T, typename U, typename S>
auto MakeScaleADNLayout(U row, S column);

template <typename T, typename U, typename S>
auto MakeScaleBNDLayout(U row, S column);

template <typename T, typename U, typename S>
auto MakeScaleBDNLayout(U row, S column);
```

**分形布局的命名规则**:
- **NZ**: 外层 N 模式（线性访问）+ 内层 Z 模式（锯齿访问）
- **ZN**: 外层 Z 模式（锯齿访问）+ 内层 N 模式（线性访问）
- **ZZ**: 外层 Z 模式 + 内层 Z 模式
- **NN**: 外层 N 模式 + 内层 N 模式

#### 布局查询操作

```cpp
// 获取秩
template <size_t... Is, typename Shape, typename Stride>
auto Rank(const Layout<Shape, Stride>& layout);

// 获取形状
template <size_t... Is, typename Shape, typename Stride>
auto GetShape(const Layout<Shape, Stride>& layout);

// 获取步长
template <size_t... Is, typename Shape, typename Stride>
auto GetStride(const Layout<Shape, Stride>& layout);

// 获取大小
template <size_t... Is, typename Shape, typename Stride>
auto Size(const Layout<Shape, Stride>& layout);

// 获取容量
template <size_t... Is, typename Shape, typename Stride>
auto Capacity(const Layout<Shape, Stride>& layout);

// 坐标转索引
template <typename T, typename U, typename S>
auto Crd2Idx(const T& coord, const Layout<U, S>& layout);
```

**使用示例**:

```cpp
// 创建 GM 布局
auto layoutA = AscendC::Te::MakeNDLayout<T>(m, k);
auto layoutB = AscendC::Te::MakeNDLayout<T>(k, n);
auto layoutC = AscendC::Te::MakeNDLayout<T>(m, n);

// 创建 L0C 布局
auto layoutL0C = AscendC::Te::MakeL0CLayout(curM, curN);

// 创建 L1 布局 (使用分形布局)
auto layoutAL1 = AscendC::Te::MakeNzLayout<T>(curM, curGmAKL1);
auto layoutBL1 = AscendC::Te::MakeZnLayout<T>(curGmBKL1, curN);

// 创建 L0 布局
auto layoutAL0 = AscendC::Te::MakeNzLayout<T>(curM, curKL0);
auto layoutBL0 = AscendC::Te::MakeZnLayout<T>(curKL0, curN);

// 创建形状和坐标
auto shape = AscendC::Te::MakeShape(curM, k);
auto coord = AscendC::Te::MakeCoord(mTileIdx * baseM, 0L);
```

**布局选择指南**:

| 内存层次 | 布局类型 | 使用场景 | 分形块大小 |
|---------|---------|---------|-----------|
| GM | NDLayout | 标准行主序布局 | N/A |
| L1 (矩阵 A) | NzLayout | 左矩阵，外层 N + 内层 Z | 16×16 (half) |
| L1 (矩阵 B) | ZnLayout | 右矩阵，外层 Z + 内层 N | 16×16 (half) |
| L0A | NzLayout | 左矩阵，外层 N + 内层 Z | 16×16 (half) |
| L0B | ZnLayout | 右矩阵，外层 Z + 内层 N | 16×16 (half) |
| L0C | L0CLayout | 输出矩阵，累加结果 | 16×16 (half) |

**分形布局使用场景**:
- **NZ**: 用于矩阵 A 和 C，匹配 Cube 单元的左矩阵访问模式
- **ZN**: 用于矩阵 B，匹配 Cube 单元的右矩阵访问模式
- **ZZ**: 用于需要转置的场景
- **ND**: GM 内存的标准行主序布局，数据输入输出

---

### 3. 张量层 (Tensor Layer)

**头文件**: `tensor/local_tensor.h`

#### 核心接口

```cpp
// 创建张量
template <typename Iterator, typename... Args>
auto MakeTensor(const Iterator& iter, const Args&... args);
```

#### 张量操作

```cpp
// 获取数据指针
Data()

// 获取布局
Layout()

// 获取形状
Shape()

// 获取步长
Stride()

// 获取大小
Size()

// 获取容量
Capacity()

// 元素访问 (通过坐标)
operator[](const Coord& coord)

// 张量切片 (通过坐标和形状)
operator()(const Coord& coord, const Shape& shape)

// 多维索引
operator()(c0, c1, cs...)
```

**使用示例**:

```cpp
// 创建 GM 张量
auto tensorAgm = AscendC::Te::MakeTensor(
    AscendC::Te::MakeGMmemPtr(reinterpret_cast<__gm__ T*>(aGm)),
    layoutA
);

// 创建 L1 张量
auto tensorAL1 = AscendC::Te::MakeTensor(
    AscendC::Te::MakeL1memPtr<T>(l1BufferAOffset),
    layoutAL1
);

// 创建 L0 张量
auto tensorL0C = AscendC::Te::MakeTensor(
    AscendC::Te::MakeL0CmemPtr<float>(l0cOffset),
    layoutL0C
);

// 张量切片 (从 GM 切片到 Block)
auto tensorAGmBlock = tensorAgm(
    AscendC::Te::MakeCoord(mTileIdx * baseM, 0L),
    AscendC::Te::MakeShape(curM, k)
);

// 张量切片 (从 Block 切片到 Tile)
auto tensorAGmTile = tensorAGmBlock(
    AscendC::Te::MakeCoord(0, iter0 * kL1),
    AscendC::Te::MakeShape(curM, curGmAKL1)
);
```

**张量切片模式**:

1. **GM -> Block**: 按多核切分
2. **Block -> Tile**: 按 K 维度切分
3. **Tile -> L0**: 按 K 维度进一步切分

---

### 4. 算法层 (Algorithm Layer)

**头文件**: `algorithm/copy.h`, `algorithm/mad.h`

#### Copy 操作

**接口**:

```cpp
// 创建 Copy 操作
template <typename... Args>
auto MakeCopy(const Args&... traits);

// 执行 Copy
template <typename T, typename... Params>
void Copy(const CopyAtom<T>& atomCopy, const Params&... params);

// 带 Traits 的 Copy
template <typename Tp, const Tp& traits, typename T, typename... Params>
void Copy(const CopyAtom<T>& atomCopy, const Params&... params);
```

**Copy 操作类型**:

```cpp
// GM 到 L1 拷贝
CopyGM2L1{}

// L1 到 L0 拷贝
CopyL12L0{}

// L0C 到 GM 拷贝
CopyL0C2GM{}
```

**使用示例**:

```cpp
// GM 到 L1 拷贝
auto copyGM2L1 = AscendC::Te::MakeCopy(AscendC::Te::CopyGM2L1{});
AscendC::Te::Copy(copyGM2L1, tensorAL1, tensorAGmTile);
AscendC::Te::Copy(copyGM2L1, tensorBL1, tensorBGmTile);

// L1 到 L0 拷贝
auto copyL12L0 = AscendC::Te::MakeCopy(AscendC::Te::CopyL12L0{});
AscendC::Te::Copy(copyL12L0, tensorAL0, tensorAL1Tile);
AscendC::Te::Copy(copyL12L0, tensorBL0, tensorBL1Tile);

// L0C 到 GM 拷贝
auto copyL0C2GM = AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2GM{});
AscendC::Te::Copy(copyL0C2GM, tensorCGmBlock, tensorL0C);
```

#### Mad 操作

**接口**:

```cpp
// 创建 Mad 操作
template <typename... Args>
auto MakeMad(const Args&... traits);

// 执行 Mad
template <typename T, typename... Params>
void Mad(const MmadAtom<T>& atomMad, const Params&... params);

// 带 Traits 的 Mad
template <typename Tp, const Tp& traits, typename T, typename... Params>
void Mad(const MmadAtom<T>& atomMad, const Params&... params);
```

**Mad 操作类型**:

```cpp
// 矩阵乘累加操作
MmadOperation{}

// 默认 Traits
MmadTraitDefault{}
```

**Mad 参数**:

```cpp
struct MmadParams {
    bool cmatrixInitVal;  // 是否初始化 C 矩阵
    uint32_t m;           // M 维度
    uint32_t n;           // N 维度
    uint32_t k;           // K 维度
};
```

**使用示例**:

```cpp
// 设置 Mad 参数
AscendC::MmadParams para;
para.cmatrixInitVal = (iter1 == 0 && iter0 == 0);  // 首次迭代初始化
para.m = curM;
para.n = curN;
para.k = curKL0;

// 执行 Mad
auto MadOp = AscendC::Te::MakeMad(
    AscendC::Te::arMmadOperation{},
    AscendC::Te::MmadTraitDefault{}
);
AscendC::Te::Mad(MadOp, tensorL0C, tensorAL0, tensorBL0, para);
```

---

## 完整使用流程 (基于 matmul 示例)

```cpp
// 1. 创建 GM 内存指针和布局
auto layoutA = AscendC::Te::MakeNDLayout<T>(m, k);
auto layoutB = AscendC::Te::MakeNDLayout<T>(k, n);
auto layoutC = AscendC::Te::MakeNDLayout<T>(m, n);

auto tensorAgm = AscendC::Te::MakeTensor(
    AscendC::Te::MakeGMmemPtr(reinterpret_cast<__gm__ T*>(aGm)),
    layoutA
);

// 2. 张量切片 (GM -> Block)
auto tensorAGmBlock = tensorAgm(
    AscendC::Te::MakeCoord(mTileIdx * baseM, 0L),
    AscendC::Te::MakeShape(curM, k)
);

// 3. 创建 L1 布局和张量
auto layoutAL1 = AscendC::Te::MakeNzLayout<T>(curM, curGmAKL1);
auto tensorAL1 = AscendC::Te::MakeTensor(
    AscendC::Te::MakeL1memPtr<T>(l1BufferAOffset),
    layoutAL1
);

// 4. GM -> L1 拷贝
auto copyGM2L1 = AscendC::Te::MakeCopy(AscendC::Te::CopyGM2L1{});
AscendC::Te::Copy(copyGM2L1, tensorAL1, tensorAGmTile);

// 5. 创建 L0 布局和张量
auto layoutAL0 = AscendC::Te::MakeNzLayout<T>(curM, curKL0);
auto tensorAL0 = AscendC::Te::MakeTensor(
    AscendC::Te::MakeL0AmemPtr<T>(0),
    layoutAL0
);

// 6. L1 -> L0 拷贝
auto copyL12L0 = AscendC::Te::MakeCopy(AscendC::Te::CopyL12L0{});
AscendC::Te::Copy(copyL12L0, tensorAL0, tensorAL1Tile);

// 7. 执行 Mad
auto MadOp = AscendC::Te::MakeMad(
    AscendC::Te::MmadOperation{},
    AscendC::Te::MmadTraitDefault{}
);
AscendC::Te::Mad(MadOp, tensorL0C, tensorAL0, tensorBL0, para);

// 8. L0C -> GM 拷贝
auto copyL0C2GM = AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2GM{});
AscendC::Te::Copy(copyL0C2GM, tensorCGmBlock, tensorL0C);
```

---

## 最佳实践

### 1. 内存层次规划

```
GM (HBM) -> L1 (Shared Memory) -> L0 (Register File)
   32GB         1MB                    256KB
```

- **GM**: 存储完整输入/输出数据
- **L1**: 存储当前 Block 的数据
- **L0**: 存储当前 Tile 的数据，用于 Cube 计算

### 2. Tiling 策略

```cpp
// L0 层 Tile 大小
uint64_t baseM = 256;  // M 维度
uint64_t baseN = 256;  // N 维度
uint64_t baseK = 256 / sizeof(T);  // K 维度

// L1 层 Tile 大小
uint64_t kL1 = 1024 / sizeof(T);  // K 维度
```

### 3. 流水线并行

```cpp
// 初始化同步标志
AscendC::SetFlag<AscendC::HardEvent::MTE1_MTE2>(0);
AscendC::SetFlag<AscendC::HardEvent::M_MTE1>(0);
AscendC::SetFlag<AscendC::HardEvent::FIX_M>(0);

// 等待前一个操作完成
AscendC::WaitFlag<AscendC::HardEvent::MTE1_MTE2>(0);

// 设置当前操作完成标志
AscendC::SetFlag<AscendC::HardEvent::MTE2_MTE1>(0);
```

### 4. 布局选择

- **GM**: 使用 NDLayout（标准行主序）
- **L1/L0A**: 使用 NzLayout（左矩阵，外层 N + 内层 Z）
- **L0B**: 使用 ZnLayout（右矩阵，外层 Z + 内层 N）
- **L0C**: 使用 L0CLayout（输出累加）

### 5. 分形布局深入理解

**分形布局的核心概念**:
1. **层次化结构**: 两级层次（外层矩阵 + 内层分形块）
2. **固定块大小**: 所有分形块都是 512 字节
3. **访问模式优化**: Z 模式（锯齿）和 N 模式（线性）优化硬件访问
4. **硬件匹配**: 专门为 NPU Cube 单元设计

**为什么使用分形布局**:
- **硬件优化**: 匹配 NPU Cube 单元的 512 字节处理单元
- **内存对齐**: 确保数据正确对齐
- **避免 bank 冲突**: 减少 Cube 单元的内存 bank 冲突
- **高效矩阵乘法**: 优化数据布局以匹配硬件期望的访问模式

**分形布局的内存排布**:
对于 M×N 的矩阵（以 half 数据类型为例）:
- 分形块大小: 16×16
- 分形块数量: (M/16) × (N/16)
- 每个分形块: 512 字节
- 外层排列: 根据布局类型（NZ/ZN/ZZ）决定分形块的排列顺序

### 6. 参数初始化

```cpp
// Mad 参数初始化
para.cmatrixInitVal = (iter1 == 0 && iter0 == 0);  // 首次迭代初始化
```

---

## 常见问题

### Q1: 为什么 L0C 使用 float 类型？

A: L0C 用于累加操作，使用 float 类型可以保证精度，即使输入是 FP16。

### Q2: NzLayout 和 ZnLayout 的区别？

A:
- **NzLayout**: 外层 N 模式（线性访问）+ 内层 Z 模式（锯齿访问），用于左矩阵 A
- **ZnLayout**: 外层 Z 模式（锯齿访问）+ 内层 N 模式（线性访问），用于右矩阵 B
- 分形布局是层次化的内存排布方式，不是 padding 格式
- 所有分形块大小固定为 512 字节

### Q3: 如何选择 Tile 大小？

A: Tile 大小应根据 L0 缓存大小和数据类型选择：
- baseM, base: 通常为 256
- baseK = 256 / sizeof(T)

### Q4: Copy 操作的参数顺序？

A: Copy 操作参数顺序为：`Copy(copyOp, dstTensor, srcTensor)`

### Q5: Mad 操作的参数顺序？

A: Mad 操作参数顺序为：`Mad(madOp, tensorC, tensorA, tensorB, params)`

---

## 深入使用方法

### 1. Copy 操作的多种形式

**基础 Copy 操作**:
```cpp
// 创建 Copy 操作
auto copyGM2L1 = AscendC::Te::MakeCopy(AscendC::Te::CopyGM2L1{});

// 执行 Copy
AscendC::Te::Copy(copyGM2L1, dstTensor, srcTensor);
```

**使用 Traits 的 Copy 操作**:
```cpp
// 定义自定义 Traits
constexpr LoadDataTrait LOAD_DATA_B_TRAIT{true};

// 使用 Traits 创建 Copy
auto copyWithTrait = AscendC::Te::MakeCopy(AscendC::Te::CopyL12L0{}, LOAD_DATA_B_TRAIT);
AscendC::Te::Copy(copyWithTrait, dstTensor, srcTensor);
```

**使用 .with() 方法设置参数**:
```cpp
// 创建 Copy 操作并设置参数
auto copyOp = AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2UB{});
copyOp.with(12).Call(dstTensor, srcTensor);

// 或者使用 Copy 接口
AscendC::Te::Copy(AscendC::Te::MakeCopy(AscendC::Te::CopyL0C2UB{}).with(34), dstTensor, srcTensor);
```

**使用 FixpipeParams**:
```cpp
FixpipeParams params;
// 设置 params 参数
AscendC::Te::Copy(copyOp, dstTensor, srcTensor, params);
```

### 2. Mad 操作的详细配置

**基础 Mad 操作**:
```cpp
// 创建 Mad 操作
auto MadOp = AscendC::Te::MakeMad(
    AscendC::Te::MmadOperation{},
    AscendC::Te::MmadTraitDefault{}
);

// 设置参数
AscendC::MmadParams para;
para.cmatrixInitVal = true;  // 是否初始化 C 矩阵
para.m = curM;
para.n = curN;
para.k = curKL0;

// 执行 Mad
AscendC::Te::Mad(MadOp, tensorL0C, tensorAL0, tensorBL0, para);
```

**Mad 参数详解**:
```cpp
struct MmadParams {
    bool cmatrixInitVal;  // 是否初始化 C 矩阵（首次迭代为 true）
    uint32_t m;           // M 维度（左矩阵行数）
    uint32_t n;           // N 维度（右矩阵列数）
    uint32_t k;           // K 维度（左矩阵列数/右矩阵行数）
};
```

### 3. LoadData 操作

**基础 LoadData**:
```cpp
// 定义 LoadData Trait
constexpr LoadDataTrait trait(false);  // false 表示不转置

// 执行 LoadData
LoadData<trait>(dstTensor, srcTensor);
```

**带坐标的 LoadData**:
```cpp
// 创建坐标
auto coord = AscendC::Te::MakeCoord(AscendC::Std::Int<0>{}, AscendC::Std::Int<0>{});

// 执行 LoadData
LoadData<trait>(dstTensor, srcTensor, coord);
```

**支持的数据类型**:
- bfloat16_t, half (16×16)
- float, int32_t, uint32_t (16×8)
- int8_t, uint8_t (16×32)
- int16_t, uint16_t (16×16)

### 4. 布局转换

**ND 到 NZ 转换**:
```cpp
// GM 使用 ND 布局
auto gmLayout = AscendC::Te::MakeNDLayout<T>(m, k);

// L1 使用 NZ 布局
auto l1Layout = AscendC::Te::MakeNzLayout<T>(m, k);

// Copy 操作会自动处理布局转换
auto copyGM2L1 = AscendC::Te::MakeCopy(AscendC::Te::CopyGM2L1{});
AscendC::Te::Copy(copyGM2L1, tensorL1, tensorGM);
```

**ZN 到 NZ 转置**:
```cpp
// ZN 布局（右矩阵）
auto znLayout = AscendC::Te::MakeZnLayout<T>(k, n);

// NZ 布局（左矩阵）
auto nzLayout = AscendC::Te::MakeNzLayout<T>(k, n);

// 使用转置的 LoadData
constexpr LoadDataTrait trait(true);  // true 表示转置
LoadData<trait>(dstTensor, srcTensor);
```

### 5. 张量切片的高级用法

**多级切片**:
```cpp
// 第一级切片：GM -> Block
auto blockTensor = gmTensor(
    AscendC::Te::MakeCoord(blockRow, blockCol),
    AscendC::Te::MakeShape(blockM, blockK)
);

// 第二级切片：Block -> Tile
auto tileTensor = blockTensor(
    AscendC::Te::MakeCoord(tileRow, tileCol),
    AscendC::Te::MakeShape(tileM, tileK)
);

// 第三级切片：Tile -> SubTile
auto subTileTensor = tileTensor(
    AscendC::Te::MakeCoord(subRow, subCol),
    AscendC::Te::MakeShape(subM, subK)
);
```

**使用 Int<> 编译时常量**:
```cpp
// 使用编译时常量坐标
auto coord = AscendC::Te::MakeCoord(
    AscendC::Std::Int<0>{},
    AscendC::Std::Int<0>{}
);

auto tileTensor = tensor(coord, shape);
```

### 6. 内存布局查询

**查询张量属性**:
```cpp
// 获取形状
auto shape = tensor.Shape();

// 获取步长
auto stride = tensor.Stride();

// 获取大小
auto size = tensor.Size();

// 获取容量
auto capacity = tensor.Capacity();

// 获取数据指针
auto data = tensor.Data();
```

**坐标转索引**:
```cpp
// 创建坐标
auto coord = AscendC::Te::MakeCoord(row, col);

// 转换为索引
auto index = AscendC::Te::Crd2Idx(coord, tensor.Layout());
```

### 7. 自定义布局

**创建自定义 Stride**:
```cpp
// 创建自定义步长
auto customStride = AscendC::Te::MakeStride(strideRow, strideCol);

// 创建自定义布局
auto customLayout = AscendC::Te::MakeLayout(shape, customStride);
```

**非连续布局**:
```cpp
// 创建非连续的 NZ 布局
auto nzLayout = AscendC::Te::MakeNzLayout<T>(m, k);

// 自定义外层步长
auto customStride = AscendC::Te::MakeStride(
    AscendC::Std::Int<32 / sizeof(T)>{},
    customStrideRow
);

auto customLayout = AscendC::Te::MakeLayout(nzLayout.Shape(), customStride);
```

---

## 相关资源

### 官方文档

- **Tensor API 概述**: `asc-devkit/docs/api/context/tensor_api/README.md`
- **API 列表**: `asc-devkit/docs/api/context/tensor_api/tensor_api_list.md`
- **层次化表述法**: `asc-devkit/docs/api/context/tensor_api/struct/defenition/Layout和层次化表述法.md`
- **数据搬运文档**: `asc-devkit/docs/api/context/tensor_api/arch/数据搬运.md`
- **数据搬运简介**: `asc-devkit/docs/api/context/tensor_api/arch/数据搬运简介.md`
- **DataCopy 接口**: `asc-devkit/docs/api/context/tensor_api/arch/DataCopy.md`
- **Fixpipe 接口**: `asc-devkit/docs/api/context/tensor_api/arch/Fixpipe.md`
- **LoadData 接口**: `asc-devkit/docs/api/context/tensor_api/arch/LoadData.md`
- **MakeNZLayout**: `asc-devkit/docs/api/context/tensor_api/struct/constructor/MakeNZLayout.md`
- **MakeZNLayout**: `asc-devkit/docs/api/context/tensor_api/struct/constructor/MakeZNLayout.md`
- **MakeLayout**: `asc-devkit/docs/api/context/tensor_api/struct/constructor/MakeLayout.md`

### 测试文件（深入用法参考）

- **矩阵乘测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_mmad.cpp`
- **矩阵乘加测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/air/test_mad.cpp`
- **数据拷贝测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_data_copy.cpp`
- **数据加载测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_load_data.cpp`
- **Atom 操作测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_tensor_api_atom.cpp`
- **Fixpipe 测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_tensor_api_fixpipe.cpp`
- **Tensor Tile Atom 测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_tensor_tile_atom.cpp`
- **Tensor Tile GM2L1 测试**: `asc-devkit/tests/api/tensor_api/npu_arch_3510/aic/test_tensor_tile_gm2l1.cpp`
- **Tensor 结构测试**: `asc-devkit/tests/api/tensor_api/struct/test_tensor_api_tensor.cpp`
- **Tensor Tile Coord 测试**: `asc-devkit/tests/api/tensor_api/struct/test_tensor_tile_coord.cpp`
- **Tensor Tile Layout 测试**: `asc-devkit/tests/api/tensor_api/struct/test_tensor_tile_layout.cpp`

### 示例代码

- **Matmul 示例**: `matmul/main.cpp`
- **API 头文件**: `third_party/tensor_api/include/`
- **实现文件**: `third_party/tensor_api/impl/`

### 在线文档

- **Ascend C API 文档**: https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900beta2/API/ascendcopapi/atlasascendc_api_07_0003.html
- **层次化表述法论文**: https://dl.acm.org/doi/abs/10.1145/3582016.3582018

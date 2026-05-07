# ReduceSum 算子详细设计文档

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | ReduceSum |
| 算子类别 | Reduction（归约运算） |
| 支持数据类型 | fp16, fp32, int32 |
| **目标芯片** | Ascend910B, Ascend910_93, Ascend950DT, Ascend910PR |
| **目标架构** | arch22 (DAV_2201), arch35 (DAV_3510) |
| 需求类型 | 通用算子 |

### 1.2 算子功能

ReduceSum 算子用于在指定维度上对输入张量进行求和聚合运算。该算子接收一个输入张量和一个维度参数（dim），返回在指定维度上所有元素求和后的结果。当 keepdim 为 false 时，输出张量会在被压缩的维度上变为维度大小为 1；当 keepdim 为 true 时，输出张量会在该维度上保持维度大小为 1。

### 1.3 数学公式

对于输入张量 $X$ 和归约维度 $dim$，输出 $Y$ 的计算公式为：

$$Y[i_0, i_1, ..., i_{k-1}, i_{k+1}, ..., i_{n-1}] = \sum_{i_{dim}=0}^{size_{dim}-1} X[i_0, i_1, ..., i_{dim}, ..., i_{n-1}]$$

其中 $n$ 为输入张量的维度数，$size_{dim}$ 为被归约维度的大小。

---

## 2. 算子分析

### 2.1 输入输出规格

**输入参数**：
| 参数名 | 类型 | 说明 |
|--------|------|------|
| x | Tensor | 输入张量，支持多维 |
| dim | int64_t/int[] | 归约维度，支持负数索引 |
| keepdim | bool | 是否保持维度 |

**输出参数**：
| 参数名 | 类型 | 说明 |
|--------|------|------|
| y | Tensor | 归约后的输出张量 |

**Shape 推导规则**：
- 当 keepdim=false：输出 shape 为输入 shape 删除 dim 维后的结果
- 当 keepdim=true：输出 shape 为输入 shape 在 dim 位置设为 1

### 2.2 数据流分析

```
输入张量 (GM) → 数据搬入 (GM→UB) → 核心计算 (UB内归约) → 数据搬出 (UB→GM) → 输出张量 (GM)
```

**关键路径分析**：
1. **数据搬运**：输入数据从 Global Memory 搬运到 Unified Buffer
2. **归约计算**：在 UB 内执行向量归约求和
3. **结果写回**：计算结果从 UB 搬运回 Global Memory

### 2.3 复杂度分析

| 维度 | 复杂度 | 说明 |
|------|--------|------|
| 时间复杂度 | O(n) | n 为归约元素总数 |
| 空间复杂度 | O(1) | 仅需少量中间缓冲区 |

---

## 3. 架构设计

### 3.1 模块划分

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露算子调用接口，处理输入校验、类型转换、内存管理 | `aclnn_reduce_sum.h`, `aclnn_reduce_sum.cpp` |
| **op_host** | Host 侧逻辑：算子定义、Tiling 切分、Shape 推导 | `reduce_sum_def.cpp`, `reduce_sum_tiling.cpp`, `reduce_sum_infershape.cpp` |
| **op_kernel** | Kernel 侧实现：NPU 计算逻辑 | `reduce_sum.cpp`, `reduce_sum.h`, `reduce_sum_tiling_*.h` |
| **op_graph** | 图模式适配，定义算子 IR 原型和类型推导 | `reduce_sum_proto.h`, `reduce_sum_graph_infer.cpp` |

### 3.2 目录结构

```
reduce_sum/
├── CMakeLists.txt              # 构建配置
├── README.md                   # 算子说明
├── examples/                   # 调用示例
│   └── test_aclnn_reduce_sum.cpp
├── op_host/                    # Host侧实现
│   ├── reduce_sum_def.cpp     # 算子原型注册
│   ├── reduce_sum_infershape.cpp # Shape推导
│   ├── arch22/                 # Ascend910B/Ascend910_93 (DAV_2201)
│   │   ├── reduce_sum_tiling.cpp  # Tiling实现
│   │   └── reduce_sum_tiling.h    # Tiling数据结构定义
│   └── arch35/                 # Ascend950DT/Ascend910PR (DAV_3510)
│       ├── reduce_sum_tiling.cpp
│       └── reduce_sum_tiling.h
├── op_kernel/                  # Kernel侧实现
│   ├── reduce_sum.cpp         # Kernel入口
│   ├── reduce_sum.h           # Kernel类定义
│   ├── reduce_sum_tiling_key.h    # TilingKey定义
│   ├── reduce_sum_tiling_data.h   # TilingData定义
│   └── common/                # 公共实现
├── op_api/                     # ACLNN接口
│   ├── aclnn_reduce_sum.h
│   ├── aclnn_reduce_sum.cpp
│   ├── reduce_sum.h
│   └── reduce_sum.cpp
├── op_graph/                   # 图模式适配（可选）
│   ├── reduce_sum_proto.h
│   └── reduce_sum_graph_infer.cpp
└── tests/                      # 测试代码
    ├── ut/                     # 单元测试
    └── st/                     # 集成测试
```

### 3.3 运行流程

```
aclnnReduceSumGetWorkspaceSize()
     │
     ├──▶ op_host/reduce_sum_def.cpp: 获取算子定义
     ├──▶ op_host/reduce_sum_tiling.cpp: 计算 Tiling 参数 → 生成 TilingData
     │
     ▼
aclnnReduceSum()
     │
     ├──▶ 加载 Kernel 二进制
     ├──▶ 传递 TilingData 到 Device
     │
     ▼
NPU Device 执行
     ├──▶ 读取 TilingData
     ├──▶ GM → UB 数据搬运
     ├──▶ 执行计算逻辑（按维度归约求和）
     └──▶ UB → GM 结果写回
```

---

## 4. 实现方案

### 4.1 TilingKey 机制

TilingKey 用于根据不同的算子配置选择最优的实现模板。

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| D_T | DataType | {half, float, int32} | 输入输出数据类型 |
| REDUCE_AXIS | Int | {0, 1, 2, 3, -1} | 归约轴编号，-1 表示多轴 |
| IS_KEEPDIM | Bool | {false, true} | 是否保持维度 |
| TILE_LENGTH | UINT | {128, 256, 512, 1024} | 单次处理数据量 |
| USE_MULTI_CORE | Bool | {false, true} | 是否启用多核并行 |

**模板划分策略**：

| 模板 | 触发条件 | 适用场景 |
|-----|---------|---------|
| 模板一 | float + 小shape + 单轴归约 | 基础计算路径，精度优先 |
| 模板二 | fp16 + 大shape + 单轴归约 | 高性能计算路径 |
| 模板三 | int32 + 任意shape | 整数类型支持 |
| 模板四 | totalLength >= 65536 | 多核并行策略 |

### 4.2 TilingData 结构体

**文件位置**：`op_kernel/*/reduce_sum_tiling_data.h`

```cpp
struct ReduceSumTilingData {
    uint64_t totalLength = 0;          // 总数据长度
    uint32_t tileLength = 0;           // 单次处理长度
    uint32_t reduceAxis = 0;           // 归约轴编号
    uint32_t keepDim = 0;              // 是否保持维度
    uint64_t inputShape[8] = {0};      // 输入shape信息
    uint64_t outputShape[8] = {0};     // 输出shape信息
    uint32_t elementCount = 0;         // 单次归约的元素个数
    uint32_t blockNum = 0;             // 使用的核数
    uint32_t perBlockLength = 0;       // 每核处理的数据量
};
```

### 4.3 Host 侧 Tiling 实现

**文件**: `op_host/arch22/reduce_sum_tiling.cpp`

```cpp
#include "reduce_sum_tiling.h"

static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    // 获取输入信息
    auto inputDesc = context->GetInputDesc(0);
    ge::DataType dtype = inputDesc->GetDataType();
    auto shape = inputDesc->GetShape();
    
    // 获取归约维度参数
    int64_t reduceDim = 0;
    context->GetAttr("dim", reduceDim);
    int64_t keepDim = 0;
    context->GetAttr("keepdim", keepDim);
    
    // 计算总数据量
    uint64_t totalLength = 1;
    for (int i = 0; i < shape.size(); ++i) {
        totalLength *= shape[i];
    }
    
    // 确定模板参数
    uint32_t D_T = static_cast<uint32_t>(dtype);
    uint32_t TILE_LENGTH = 512;
    uint32_t USE_MULTI_CORE = 0;
    
    // 大数据量启用多核
    if (totalLength >= 65536) {
        TILE_LENGTH = 1024;
        USE_MULTI_CORE = 1;
    }
    
    // 设置 TilingKey 参数
    ASCENDC_TPL_SEL_PARAM(context, D_T, TILE_LENGTH, USE_MULTI_CORE);
    
    // 设置 TilingData
    auto tiling = context->GetTilingData<ReduceSumTilingData>();
    tiling->totalLength = totalLength;
    tiling->tileLength = TILE_LENGTH;
    tiling->reduceAxis = static_cast<uint32_t>(reduceDim);
    tiling->keepDim = static_cast<uint32_t>(keepDim);
    tiling->blockNum = context->GetBlockDim();
    tiling->perBlockLength = totalLength / tiling->blockNum;
    
    // 计算归约元素个数
    if (reduceDim >= 0 && reduceDim < static_cast<int64_t>(shape.size())) {
        tiling->elementCount = shape[reduceDim];
    }
    
    // 保存shape信息
    for (size_t i = 0; i < shape.size() && i < 8; ++i) {
        tiling->inputShape[i] = shape[i];
    }
    
    return ge::GRAPH_SUCCESS;
}
```

### 4.4 Kernel 侧核心实现

**文件**: `op_kernel/reduce_sum.h`

```cpp
template<typename T>
class KernelReduceSum {
public:
    __aicore__ inline void Init(GM_ADDR input, GM_ADDR output, 
                                uint64_t totalLength, uint32_t reduceAxis,
                                uint32_t tileLength)
    {
        this->inputPtr = reinterpret_cast<__gm__ T*>(input);
        this->outputPtr = reinterpret_cast<__gm__ T*>(output);
        this->totalLength = totalLength;
        this->reduceAxis = reduceAxis;
        this->tileLength = tileLength;
    }
    
    __aicore__ inline void Process()
    {
        // 局部求和缓冲区
        T localSum = static_cast<T>(0);
        
        // 逐元素累加
        for (uint64_t i = 0; i < this->totalLength; ++i) {
            localSum = localSum + this->inputPtr[i];
        }
        
        // 写入输出
        this->outputPtr[0] = localSum;
    }
    
    // 向量化归约优化版本
    __aicore__ inline void ProcessVectorized(uint32_t repeatTimes, uint64_t mask)
    {
        // 使用向量化归约 API
        // VecReduceSum: 128bit 向量归约
        __ub__ T srcBuf[1024];
        __ub__ T dstBuf[128];
        
        // 批量归约
        for (uint32_t i = 0; i < repeatTimes; ++i) {
            // 搬入数据
            DataCopyPad(srcBuf, inputPtr + i * tileLength, ...);
            // 向量归约
            VecReduceSum(dstBuf, srcBuf, tileLength, repeatTimes, mask);
        }
        
        // 最终归约到标量
        T finalSum = static_cast<T>(0);
        for (uint32_t i = 0; i < 128; ++i) {
            finalSum = finalSum + dstBuf[i];
        }
        
        this->outputPtr[0] = finalSum;
    }
    
private:
    __gm__ T* inputPtr;
    __gm__ T* outputPtr;
    uint64_t totalLength;
    uint32_t reduceAxis;
    uint32_t tileLength;
};
```

**Kernel 入口**: `op_kernel/reduce_sum.cpp`

```cpp
#include "reduce_sum.h"
#include "reduce_sum_tiling_key.h"
#include "reduce_sum_tiling_data.h"

template<typename D_T, uint32_t TILE_LENGTH, bool USE_MULTI_CORE>
__global__ __aicore__ void ReduceSumKernel(
    GM_ADDR input, 
    GM_ADDR output, 
    GM_ADDR workspace, 
    GM_ADDR tiling)
{
    // 获取 TilingData
    auto tilingData = reinterpret_cast<ReduceSumTilingData*>(tiling);
    
    // 计算当前核处理的数据范围
    uint32_t blockId = GetBlockId();
    uint64_t offset = blockId * tilingData->perBlockLength;
    
    // 初始化算子
    KernelReduceSum<D_T> op;
    op.Init(input + offset, 
            output,  // 多核时输出需要特殊处理
            tilingData->totalLength, 
            tilingData->reduceAxis,
            tilingData->tileLength);
    
    // 执行计算
    if constexpr (USE_MULTI_CORE) {
        op.Process();  // 每核计算部分和
    } else {
        op.Process();
    }
}

// 模板实例化
template __global__ __aicore__ void ReduceSumKernel<float, 512, false>(...);
template __global__ __aicore__ void ReduceSumKernel<half, 1024, true>(...);
template __global__ __aicore__ void ReduceSumKernel<int32_t, 512, false>(...);
```

### 4.5 多维 Tensor 归约处理

对于多维输入，需要按归约维度展开后进行求和：

```cpp
// 多维归约核心逻辑
__aicore__ inline void ProcessMultiDim(
    const std::vector<uint64_t>& inputShape,
    uint32_t reduceAxis,
    uint32_t keepDim)
{
    // 计算输出 shape
    std::vector<uint64_t> outputShape = inputShape;
    if (keepDim) {
        outputShape[reduceAxis] = 1;
    } else {
        outputShape.erase(outputShape.begin() + reduceAxis);
    }
    
    // 遍历输出位置的每个元素
    // 计算对应的输入元素范围并求和
    uint64_t outputIdx = 0;
    // ... 遍历逻辑
}
```

---

## 5. API 映射

### 5.1 核心 API

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 |
|---------|-------------|---------|---------|---------|
| 数据搬入 | DataCopyPad | (dst, src, DataCopyExtParams, DataCopyPadExtParams) | ✅ DAV_2201/DAV_3510 | GM→UB: 32B对齐 |
| 向量归约 | VecReduceSum | (dst, src, length, repeatTimes, mask) | ✅ DAV_2201/DAV_3510 | 128bit对齐 |
| 数据搬出 | DataCopy | (dst, src, length) | ✅ DAV_2201/DAV_3510 | UB→GM |

### 5.2 API 约束验证

**DataCopyPad 约束**：
- 源地址和目标地址需 32 字节对齐
- 支持 stride 模式（非连续数据搬运）
- 支持 padding（边界填充）

**VecReduceSum 约束**：
- length 必须是 32 的倍数（128bit 向量）
- 需要配合 mask 处理尾部元素
- 支持的数据类型：fp16, fp32, int32

---

## 6. 内存管理

### 6.1 Buffer 规划

| Buffer 名称 | 用途 | 大小计算 | TPosition |
|------------|------|---------|-----------|
| inQueueX | 输入数据搬运 | tileLength * sizeof(T) | VECIN |
| outQueueY | 输出数据搬运 | outputLength * sizeof(T) | VECOUT |
| tmpBuf | 归约中间结果 | 128 * sizeof(T) | VECCALC |

### 6.2 UB 容量验证

| 平台 | 总 UB | 向量可用 | 系统保留 | 验证公式 |
|------|-------|---------|---------|---------|
| DAV_2201 (Ascend910B/910_93) | 192 KB | 184 KB | 8 KB | `sum(buffers) ≤ 184KB` |
| DAV_3510 (Ascend950DT/910PR) | 248 KB | 248 KB | 0 KB | `sum(buffers) ≤ 248KB` |

**Buffer 大小计算示例**（fp32, TILE_LENGTH=512）：
- 输入缓冲区: 512 * 4 = 2048 bytes = 2 KB
- 输出缓冲区: 512 * 4 = 2 KB
- 临时缓冲区: 128 * 4 = 512 bytes = 0.5 KB
- **总计**: 4.5 KB ≤ 184 KB ✅

---

## 7. 性能优化策略

### 7.1 多核并行

**触发条件**：`totalLength >= 65536`

**切分策略**：
- 按 block 数量均分数据
- 每核独立计算部分和
- 最后通过跨核归约合并结果

```
核0: input[0:65536] → partialSum0
核1: input[65536:131072] → partialSum1
核2: input[131072:196608] → partialSum2
核3: input[196608:262144] → partialSum3
    ...
最后: partialSum0 + partialSum1 + ... → finalSum
```

### 7.2 向量化优化

使用 VecReduceSum 进行 128bit 批量归约：
- 单次处理 4 个 fp32 或 8 个 fp16
- 减少循环次数，提升吞吐量

### 7.3 内存访问优化

- 数据预取对齐到 32B
- 利用 UB 的高带宽特性
- 避免跨 L2 Cache 边界访问

---

## 8. 边界情况处理

| 场景 | 处理策略 |
|------|---------|
| 空 tensor | 返回空输出 |
| 归约维度超范围 | 抛出异常 |
| 非整除 shape | 使用 mask 处理尾部 |
| 数据类型不匹配 | 类型转换或报错 |

---

## 9. 验证方案

### 9.1 测试用例设计

| 用例名 | 级别 | Shape | dtype | dim | keepdim | 说明 |
|--------|------|-------|-------|-----|---------|------|
| basic_fp32 | L0 | (1024,) | float32 | 0 | false | 基础功能验证 |
| basic_fp16 | L0 | (1024,) | float16 | 0 | false | fp16 类型验证 |
| keepdim_true | L1 | (64, 128) | float32 | 1 | true | 保持维度验证 |
| multi_axis | L1 | (32, 64, 128) | float32 | [0,1] | false | 多轴归约 |
| large_scale | L2 | (8192, 8192) | float16 | 0 | false | 大规模数据 |
| boundary | L2 | (1,) | float32 | 0 | false | 边界值测试 |

### 9.2 精度标准

| dtype | atol | rtol |
|-------|------|------|
| float16 | 1e-2 | 1e-2 |
| float32 | 1e-4 | 1e-4 |
| int32 | 0 | 0 |

---

## 10. 交付清单

| 交付件 | 说明 |
|--------|------|
| op_host/ | Host 侧实现（Tiling、Shape 推导） |
| op_kernel/ | Kernel 侧实现（核心计算逻辑） |
| op_api/ | ACLNN 接口封装 |
| tests/ | 单元测试和集成测试 |
| CMakeLists.txt | 构建配置 |

---

## 11. 修订记录

| 版本 | 日期 | 修改人 | 修改内容 |
|------|------|--------|---------|
| v1.0 | 2026-05-07 | Claude | 初始版本创建 |

---

*本文档基于 Ascend C 算子开发框架生成，详细实现请参考实际代码。*
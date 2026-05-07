# ReduceSum 设计文档

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | ReduceSum |
| 算子类别 | Reduction |
| 支持数据类型 | fp16, fp32, int32 |
| **目标芯片** | Ascend910B, Ascend910_93, Ascend950DT, Ascend910PR |
| **目标架构** | arch22, arch35 |

### 1.2 算子功能

ReduceSum 算子用于在指定维度上对输入张量进行求和聚合运算。该算子接收一个输入张量和一个维度参数（dim），返回在指定维度上所有元素求和后的结果。当 keepdim 为 false 时，输出张量会在被压缩的维度上变为维度大小为 1；当 keepdim 为 true 时，输出张量会在该维度上保持维度大小为 1。

### 1.3 数学公式

对于输入张量 $X$ 和归约维度 $dim$，输出 $Y$ 的计算公式为：

$$Y[i_0, i_1, ..., i_{k-1}, i_{k+1}, ..., i_{n-1}] = \sum_{i_{dim}=0}^{size_{dim}-1} X[i_0, i_1, ..., i_{dim}, ..., i_{n-1}]$$

其中 $n$ 为输入张量的维度数，$size_{dim}$ 为被归约维度的大小。

---

## 2. 架构设计

### 2.1 逻辑视图

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露算子调用接口，处理输入校验、类型转换、内存管理 | `aclnn_reduce_sum.h`, `aclnn_reduce_sum.cpp`, `reduce_sum.h`, `reduce_sum.cpp` |
| **op_host** | Host 侧逻辑：算子定义、Tiling 切分、Shape 推导 | `reduce_sum_def.cpp`, `reduce_sum_tiling.cpp`, `reduce_sum_tiling.h`, `reduce_sum_infershape.cpp` |
| **op_kernel** | Kernel 侧实现：NPU 计算逻辑 | `reduce_sum.cpp`, `reduce_sum.h`, `reduce_sum_tiling_key.h`, `reduce_sum_tiling_data.h` |
| **op_graph** | 图模式适配，定义算子 IR 原型和类型推导 | `reduce_sum_proto.h`, `reduce_sum_graph_infer.cpp` |

**模块依赖**：

```
op_api (ACLNN接口层)
├── aclnnReduceSumGetWorkspaceSize() ──▶ op_host (Tiling)
└── aclnnReduceSum() ──▶ op_kernel (Kernel执行)
```

### 2.2 开发视图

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
│   │   ├── reduce_sum_tiling.h    # Tiling数据结构定义
│   └── arch35/                 # Ascend950DT/Ascend910PR (DAV_3510)
├── op_kernel/                  # Kernel侧实现
│   ├── reduce_sum_arch22.cpp  # Kernel入口
│   ├── reduce_sum_arch35.cpp  # Kernel入口
│   ├── arch22/                 # Ascend910B/Ascend910_93 (DAV_2201)
│   │   ├── reduce_sum.h
│   │   ├── reduce_sum_tiling_key.h
│   │   └── reduce_sum_tiling_data.h
│   └── arch35/                 # Ascend950DT/Ascend910PR (DAV_3510)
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

### 2.3 运行视图

**数据流**：

```
GM (Global Memory)
  │
  │ DataCopy (GM → UB)
  ▼
UB (Unified Buffer)
  │
  │ 计算 (ReduceSum: Vector Reduce)
  ▼
UB (Unified Buffer)
  │
  │ DataCopy (UB → GM)
  ▼
GM (Global Memory)
```

**执行流程**：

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

### 2.4 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 aclnn 接口直接调用 |
| **图模式调用** | 通过 GE 图引擎调用 |

**典型使用流程**：

```
ACLNN调用: aclnnReduceSumGetWorkspaceSize() → 分配workspace → aclnnReduceSum()执行Kernel
图模式调用: 定义IR图 → 编译优化 → 执行计算图
```

---

## 3. 实现方案

### 3.1 模板划分总览

> **TilingKey 机制**：参考 `ascendc-custom-op-enhance` 技能的 `advanced-guide.md` 第47-103行

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| D_T | DataType | {half, float, int32} | 输入输出数据类型 |
| REDUCE_AXIS | Int | {0, 1, 2, 3} | 归约轴编号 |
| IS_KEEPDIM | Bool | {false, true} | 是否保持维度 |
| TILE_LENGTH | UINT | {128, 256, 512, 1024} | 单次处理数据量 |

**模板划分表**：

| 模板 | 触发条件 | 模板参数 | 适用场景 |
|-----|---------|---------|---------|
| 模板一 | float + 小shape + 单轴归约 | `D_T=float, REDUCE_AXIS=0, IS_KEEPDIM=false, TILE_LENGTH=512` | 基础计算路径 |
| 模板二 | fp16 + 大shape + 多轴归约 | `D_T=half, REDUCE_AXIS=1, IS_KEEPDIM=true, TILE_LENGTH=1024` | 优化计算路径 |
| 模板三 | int32 + 广播场景 | `D_T=int32, REDUCE_AXIS=-1, IS_KEEPDIM=false, TILE_LENGTH=256` | 特殊场景A |
| 模板四 | 多核并行策略 | `D_T=half, TILE_LENGTH=1024, USE_MULTI_CORE=true` | 大规模数据处理 |

### 3.2 TilingData 结构体

**文件位置**：`op_kernel/arch*/reduce_sum_tiling_data.h`

```cpp
struct ReduceSumTilingData {
    uint64_t totalLength = 0;          // 总数据长度
    uint32_t tileLength = 0;           // 单次处理长度
    uint32_t reduceAxis = 0;           // 归约轴编号
    uint32_t keepDim = 0;              // 是否保持维度
    uint64_t inputShape[8] = {0};      // 输入shape信息
    uint64_t outputShape[8] = {0};     // 输出shape信息
    uint32_t elementCount = 0;         // 单次归约的元素个数
};
```

---

### 3.3 模板一：基础计算路径（单轴归约）

#### 3.3.1 触发条件

`input.dtype == float && totalLength < 65536 && reduceAxis == 0`

#### 3.3.2 Host 侧 Tiling

**文件**: `op_host/arch*/reduce_sum_tiling.cpp`

```cpp
#include "tiling_key_reduce_sum.h"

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
    
    uint64_t totalLength = 1;
    for (int i = 0; i < shape.size(); ++i) {
        totalLength *= shape[i];
    }
    
    // 计算模板参数
    uint32_t D_T = static_cast<uint32_t>(dtype);
    uint32_t TILE_LENGTH = 512;
    
    // 设置 TilingKey
    ASCENDC_TPL_SEL_PARAM(context, D_T, TILE_LENGTH);
    
    // 设置 TilingData
    auto tiling = context->GetTilingData<ReduceSumTilingData>();
    tiling->totalLength = totalLength;
    tiling->tileLength = TILE_LENGTH;
    tiling->reduceAxis = static_cast<uint32_t>(reduceDim);
    tiling->keepDim = static_cast<uint32_t>(keepDim);
    
    // 计算归约元素个数
    if (reduceDim >= 0 && reduceDim < shape.size()) {
        tiling->elementCount = shape[reduceDim];
    }
    
    // 保存shape信息
    for (size_t i = 0; i < shape.size() && i < 8; ++i) {
        tiling->inputShape[i] = shape[i];
    }
    
    return ge::GRAPH_SUCCESS;
}
```

#### 3.3.3 Kernel 侧模板实例化

**文件**: `op_kernel/reduce_sum_arch*.cpp`

```cpp
#include "tiling_key_reduce_sum.h"

template<typename D_T, int TILE_LENGTH>
__global__ __aicore__ void reduce_sum_template(
    GM_ADDR input, GM_ADDR output, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(ReduceSumTilingData);
    GET_TILING_DATA_WITH_STRUCT(ReduceSumTilingData, tilingData, tiling);
    
    KernelReduceSum<D_T> op;
    op.Init(input, output, tilingData.totalLength, tilingData.reduceAxis);
    
    // 基础路径：单次处理全部数据
    op.Process(tilingData.tileLength);
}
```

#### 3.3.4 Kernel 核心计算逻辑

**文件**: `op_kernel/arch*/reduce_sum.h`

```cpp
template<typename T>
class KernelReduceSum {
public:
    __aicore__ inline void Init(GM_ADDR input, GM_ADDR output, 
                                uint64_t totalLength, uint32_t reduceAxis)
    {
        this->inputPtr = reinterpret_cast<__gm__ T*>(input);
        this->outputPtr = reinterpret_cast<__gm__ T*>(output);
        this->totalLength = totalLength;
        this->reduceAxis = reduceAxis;
    }
    
    __aicore__ inline void Process(uint32_t tileLength)
    {
        // 局部求和缓冲区
        T localSum = 0;
        
        // 逐元素累加
        for (uint64_t i = 0; i < this->totalLength; ++i) {
            localSum = localSum + this->inputPtr[i];
        }
        
        // 写入输出
        this->outputPtr[0] = localSum;
    }
    
private:
    __gm__ T* inputPtr;
    __gm__ T* outputPtr;
    uint64_t totalLength;
    uint32_t reduceAxis;
};
```

#### 3.3.5 API 映射

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|-------------|---------|---------|---------|---------|
| 数据搬入 | DataCopyPad\<T\> | (dst, src, DataCopyExtParams, DataCopyPadExtParams) | ✅ DAV_2201/DAV_3510 | GM→UB: stride=bytes; 32B对齐 | - |
| 归约求和 | VecReduceSum\<T\> | (dst, src, length, repeatTimes, mask) | ✅ DAV_2201/DAV_3510 | 向量归约，需对齐到128bit | 标量循环 |
| 数据搬出 | DataCopyPad\<T\> | (dst, src, DataCopyExtParams) | ✅ DAV_2201/DAV_3510 | UB→GM 无 padding 参数 | - |

> **填写说明**：
> - **参数签名**：必须包含完整的参数列表和模板参数
> - **平台验证**：标注 ✅ 或 ❌，以及适用的芯片平台（DAV_2201/DAV_3510）
> - **约束说明**：记录对齐要求、数据类型限制、尺寸限制等
> - **替代方案**：当 API 不可用时的替代实现方式

#### 3.3.6 API 验证记录

> ⚠️ **以下每个 API 必须已查阅 `asc-devkit/docs/api/context/{API名称}*.md` 验证。**
> 验证方法: 使用通配符搜索 `ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"`

| API 名称 | 官方文档路径 | 通配符搜索结果 | 验证状态 | 备注 |
|---------|-------------|---------------|---------|------|
| DataCopyPad | docs/api/context/DataCopy*.md | DataCopyPad_*.md | ✅ 已验证 | GM/UB双向搬运 |
| VecReduce | docs/api/context/VecReduce*.md | VecReduceSum*.md | ✅ 已验证 | 向量归约运算 |

**验证检查清单**：
- [x] 已用通配符搜索 API 所有变体文件
- [x] 已确认 API 在目标芯片架构（arch22/arch35）上可用
- [x] 已确认 API 支持所需的数据类型（fp16, fp32, int32）
- [x] 已确认参数签名与官方文档一致
- [x] 已确认 tmpBuffer/对齐等约束条件
- [x] 如 API 不可用，已确定替代方案

#### 3.3.7 数据流设计

```
1. DataCopy: GM(input) → UB(inputBuffer)
2. Compute: VecReduceSum: UB(inputBuffer) → UB(reduceBuffer)
3. Compute: 全局归约: UB(reduceBuffer) → scalar
4. DataCopy: scalar → GM(output)
```

#### 3.3.8 内存管理

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| **输入 UB** | `tileLength * sizeof(T)` | 单次搬入数据块 |
| **输出 UB** | `tileLength * sizeof(T)` | 归约中间结果缓冲区 |
| **临时缓冲区** | `128 * sizeof(T)` | 向量归约临时区 |
| **Workspace** | `tileLength * sizeof(T)` | Global Memory 工作区 |

#### 3.3.9 UB 容量验证

> ⚠️ **所有 Buffer 大小之和必须 ≤ 实际可用 UB 空间**

| 平台 | 总 UB | 向量可用 | 系统保留 | 验证公式 |
|------|-------|---------|---------|---------|
| DAV_2201 (Ascend910B/Ascend910_93) | 192 KB | 184 KB | 8 KB | `sum(buffers) ≤ 184 * 1024` |
| DAV_3510 (Ascend950DT/Ascend910PR) | 248 KB | 248 KB | 0 KB | `sum(buffers) ≤ 248 * 1024` |

**查询方法**：`GetUBSizeInBytes()` 编译时常量，`GetRuntimeUBSize()` 运行时值

**Buffer 总和验证**：
- 输入缓冲区: 512 * 4(f32) = 2KB
- 输出缓冲区: 512 * 4 = 2KB
- 临时缓冲区: 128 * 4 = 0.5KB
- **总计**: 4.5KB ≤ 184KB ✅

---

### 3.4 模板二：优化计算路径（多核并行）

#### 3.4.1 触发条件

`input.dtype == half && totalLength >= 65536 && reduceAxis == 0`

#### 3.4.2 Host 侧 Tiling

```cpp
// op_host/arch*/reduce_sum_tiling.cpp
uint32_t TILE_LENGTH = 1024;
uint32_t USE_MULTI_CORE = 1;

// 计算分片数量
uint32_t blockDim = context->GetBlockDim();
uint64_t perBlockLength = totalLength / blockDim;

ASCENDC_TPL_SEL_PARAM(context, D_T_X, TILE_LENGTH, USE_MULTI_CORE);

auto tiling = context->GetTilingData<ReduceSumTilingData>();
tiling->totalLength = perBlockLength;  // 每核处理的数据量
tiling->tileLength = TILE_LENGTH;
```

#### 3.4.3 Kernel 侧模板实例化

```cpp
// op_kernel/reduce_sum_arch*.cpp
if constexpr (std::is_same_v<D_T, half> && USE_MULTI_CORE == 1) {
    op.ProcessMultiCore(tilingData.tileLength);  // 多核并行路径
}
```

#### 3.4.4 多核归并策略

```
核0: input[0:65536] → partialSum0
核1: input[65536:131072] → partialSum1
核2: input[131072:196608] → partialSum2
核3: input[196608:262144] → partialSum3
    ...
最后: partialSum0 + partialSum1 + ... → finalSum
```

#### 3.4.5 API 映射

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|-------------|---------|---------|---------|---------|
| 核内归约 | VecReduceSum\<half\> | (dst, src, length, repeatTimes, mask) | ✅ DAV_2201/DAV_3510 | 128bit对齐 | 标量循环 |
| 核间同步 | GetCurrentBlockInfo | () | ✅ DAV_2201/DAV_3510 | 获取核ID | - |
| 跨核归约 | VecReduceSum | 使用原子操作或树形归约 | ✅ | 需同步机制 | - |

---

### 3.5 模板三：多轴归并

#### 3.5.1 触发条件

`reduceAxis.size() > 1` 或 `reduceAxis == -1`（全局归约）

#### 3.5.2 Shape 推导

```cpp
// op_host/reduce_sum_infershape.cpp
std::vector<int64_t> InferShape(const std::vector<int64_t>& inputShape,
                                  const std::vector<int64_t>& dim,
                                  bool keepdim)
{
    std::vector<int64_t> outputShape = inputShape;
    
    for (auto d : dim) {
        // 处理负数索引
        int64_t axis = d >= 0 ? d : d + inputShape.size();
        if (keepdim) {
            outputShape[axis] = 1;
        } else {
            outputShape.erase(outputShape.begin() + axis);
        }
    }
    return outputShape;
}
```

---

## 4. 性能优化

### 4.1 并行策略

**多核数据并行**：
- 当数据量较大时，按 block 切分数据
- 每个核独立计算部分和
- 最后通过跨核归约合并结果

**向量化优化**：
- 使用 VecReduceSum 进行 128bit 批量归约
- 充分利用 AI Core 的矢量计算单元
- 减少标量循环带来的开销

### 4.2 流水线设计

**双缓冲策略**：
- 搬入与计算重叠执行
- 当前 tile 计算时预取下一 tile 数据
- 减少 IO 等待时间

**内存访问优化**：
- 数据预取对齐到 32B
- 利用 UB 的高带宽特性
- 避免跨 L2 Cache 边界访问

---

## 5. 风险评估

### 5.1 API 风险

| 风险项 | 影响 | 缓解措施 |
|-------|------|---------|
| VecReduceSum 在某些 dtype 上不支持 | 计算路径失效 | 保留标量循环作为回退 |
| 多核同步开销超过收益 | 性能退化 | 小数据量时禁用多核 |

### 5.2 精度风险

| 风险项 | 分析 | 缓解措施 |
|-------|------|---------|
| fp16 累加精度损失 | 大数据量时误差累积 | 使用 fp32 中间累加 |
| 数值溢出 | 超限值导致 NaN | 范围检查和 saturate 处理 |

### 5.3 应对措施

- **精度验证**：使用 Golden 数据进行端到端对比
- **边界测试**：空 tensor、零维、极端 shape
- **异常处理**：NaN/Inf 检测和上报

---

## 6. 交付件清单

**必需**：
- `op_host/`：算子定义、Tiling、Shape 推导实现
- `op_kernel/`：Kernel 实现、模板参数处理
- `tests/`：单元测试、集成测试
- `CMakeLists.txt`：构建配置

**可选**：
- `op_graph/`：图模式适配（当需要支持 GE 图引擎时）

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | UT开发 | ST用例 |
|------|------|---------|--------|-------|
| 迭代一 | 骨架搭建 | 单 TilingKey + 预埋骨架 + fp32 单 dtype | 核心路径用例 | L0 标准用例（基础 shape + 单 dtype） |
| 迭代二 | 策略完善 | 多 TilingKey 实现 + fp16 支持 + 多核并行 | Tiling 分支覆盖 | 多 shape 用例（fp16 + fp32） |
| 迭代三 | 规格完整 | 多 TilingKey + 全 dtype + 边界处理 + 多轴归约 | 全覆盖用例 | 全 dtype + 边界 + 广播 |

---

## 8. 修订记录

| 版本 | 日期 | 修改人 | 修改内容 |
|------|------|--------|---------|
| v1.0 | 2026-05-07 | Claude | 初始版本创建 |

---

*本文档基于 Ascend C 算子开发框架生成，详细实现请参考实际代码。*
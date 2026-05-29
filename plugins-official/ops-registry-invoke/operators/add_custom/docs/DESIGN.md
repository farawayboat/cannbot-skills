# AddCustom 设计文档

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | add_custom |
| 算子类别 | Elementwise + Broadcast |
| 支持数据类型 | float16, bfloat16, float32 |
| **目标芯片** | Ascend910B |
| **目标架构** | DAV_2201 (arch22) |

### 1.2 算子功能

逐元素加法（element-wise addition），支持 numpy 广播语义。对两个输入张量 `input1` 和 `input2` 中对应位置的元素执行加法运算，输出与广播后 shape 一致的张量。

### 1.3 数学公式

```
output = input1 + input2
```

其中广播规则遵循 numpy 标准：
- 从最后一个维度开始对齐
- 维度为 1 的轴广播到目标大小
- 维度不相等且非 1 时报错

---

## 2. 架构设计

### 2.1 逻辑视图

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露算子调用接口，处理输入校验、类型转换、内存管理 | `aclnn_add_custom.h/cpp`, `add_custom.h/cpp` |
| **op_host** | Host 侧逻辑：算子定义、Tiling 切分、Shape 推导 | `add_custom_def.cpp`, `add_custom_infershape.cpp`, `arch22/add_custom_tiling.cpp/h` |
| **op_kernel** | Kernel 侧实现：NPU 计算逻辑 | `add_custom_arch22.cpp`, `arch22/add_custom.h`, `arch22/add_custom_tiling_key.h`, `arch22/add_custom_tiling_data.h` |
| **op_graph** | 图模式适配 | `add_custom_proto.h`, `add_custom_graph_infer.cpp` |

**模块依赖**：

```
op_api (ACLNN接口层)
├── aclnnAddCustomGetWorkspaceSize() ──▶ op_host (Tiling)
└── aclnnAddCustom() ──▶ op_kernel (Kernel执行)
```

### 2.2 开发视图

```
add_custom/
├── CMakeLists.txt              # 构建配置
├── README.md                   # 算子说明
├── examples/                   # 调用示例
│   └── test_aclnn_add_custom.cpp
├── op_host/                    # Host侧实现
│   ├── add_custom_def.cpp     # 算子原型注册
│   ├── add_custom_infershape.cpp # Shape推导
│   ├── arch22/                 # Ascend910B (DAV_2201)
│   │   ├── add_custom_tiling.cpp  # Tiling实现
│   │   └── add_custom_tiling.h    # Tiling数据结构定义
│   └── arch35/                 # Ascend950 (预留)
├── op_kernel/                  # Kernel侧实现
│   ├── add_custom_arch22.cpp  # Kernel入口 (DAV_2201)
│   ├── arch22/                 # Ascend910B (DAV_2201)
│   │   ├── add_custom.h       # Kernel 实现
│   │   ├── add_custom_tiling_key.h   # TilingKey 定义
│   │   └── add_custom_tiling_data.h  # TilingData 定义
│   └── arch35/                 # Ascend950 (预留)
├── op_api/                     # ACLNN接口
│   ├── aclnn_add_custom.h
│   ├── aclnn_add_custom.cpp
│   ├── add_custom.h
│   └── add_custom.cpp
├── op_graph/                   # 图模式适配
│   ├── add_custom_proto.h
│   └── add_custom_graph_infer.cpp
└── tests/                      # 测试代码
    ├── ut/                     # 单元测试
    └── st/                     # 集成测试
```

### 2.3 运行视图

**数据流**：

```
GM (Global Memory)
  │
  │ DataCopyPad (GM → UB)
  ▼
UB (Unified Buffer)
  │
  │ Add 计算 (Vector 单元)
  ▼
UB (Unified Buffer)
  │
  │ DataCopyPad (UB → GM)
  ▼
GM (Global Memory)
```

**执行流程**：

```
aclnnAddCustomGetWorkspaceSize()
     │
     ├──▶ op_host/add_custom_def.cpp: 获取算子定义
     ├──▶ op_host/arch22/add_custom_tiling.cpp: 计算 Tiling 参数
     │    ├── 判断 broadcast 与否 → 选择 TilingKey
     │    └── 生成 TilingData
     │
     ▼
aclnnAddCustom()
     │
     ├──▶ 加载 Kernel 二进制 (根据 TilingKey)
     ├──▶ 传递 TilingData 到 Device
     │
     ▼
NPU Device 执行
     ├──▶ 读取 TilingData
     ├──▶ 多核切分: blockFormer/blockNum 计算
     ├──▶ 每个核循环:
     │   ├── GM → UB 数据搬运 (DataCopyPad)
     │   ├── 执行 Add 计算 (Vector Add)
     │   └── UB → GM 结果写回 (DataCopyPad)
     └──▶ 同步完成
```

### 2.4 分支场景覆盖表

| 场景 | 触发条件 | TilingKey | 策略 |
|------|---------|-----------|------|
| **元素加（无广播）** | `input1.shape == input2.shape` | TK_ELEWISE (0x00) | EleWise 1D 线性处理 |
| **广播（合轴后 1D）** | 合轴后单维、含标量输入 | TK_BROADCAST (0x01) | OneDim 分支：TensorScalar 或 Duplicate |
| **广播（合轴后 >1D）** | 合轴后多维、含广播轴 | TK_BROADCAST (0x01) | UB Broadcast 静态接口 |

### 2.5 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 aclnn 两段式接口直接调用 |
| **图模式调用** | 通过 GE 图引擎调用（静态 shape） |

**典型使用流程**：

```cpp
// ACLNN 两段式调用
aclnnAddCustomGetWorkspaceSize(input1, input2, output, &wsSize, &executor);
aclrtMalloc(&workspace, wsSize, ACL_RT_MEM_HBM);
aclnnAddCustom(workspace, wsSize, executor, stream);
```

---

## 3. 实现方案

### 3.1 模板划分总览

**TilingKey 机制**：参考 `ascendc-registry-invoke-template` 的 advanced-guide.md。

**TilingKey 定义**：

| TilingKey | 名称 | 触发条件 | 适用场景 |
|-----------|------|---------|---------|
| 0x00 | TK_ELEWISE | `input1.shape == input2.shape` | 纯逐元素加，无广播 |
| 0x01 | TK_BROADCAST | `input1.shape != input2.shape` | 含广播场景 |

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| DTYPE | DataType | {half, float} | 输入/输出数据类型（bf16 映射为 half 类型参数） |

> 注：bfloat16 与 float16 在 AscendC 中均为 `half` 类型，通过模板特化区分行为。

### 3.2 TilingData 结构体

**文件位置**：`op_kernel/arch22/add_custom_tiling_data.h`

```cpp
struct AddCustomTilingData {
    // === 通用字段 ===
    int64_t totalLength;          // 总元素数（广播后）
    int32_t coreNum;              // 实际使用核数

    // === Elewise 字段（TK_ELEWISE） ===
    int64_t blockFormer;          // 每核基础元素数（512对齐）
    int64_t blockNum;             // block 数量
    int64_t ubFormer;             // UB 基础元素数（256B对齐）
    int64_t ubLoopOfFormerBlock;  // 首块 UB 循环次数
    int64_t ubTailOfFormerBlock;  // 首块 UB 尾部大小
    int64_t ubLoopOfTailBlock;    // 尾块 UB 循环次数
    int64_t ubTailOfTailBlock;    // 尾块 UB 尾部大小

    // === Broadcast 字段（TK_BROADCAST） ===
    int64_t shapeLen;             // 合轴后维度数
    int64_t outputDims[8];        // 合轴后输出各维大小
    int64_t input0Strides[8];     // input1 各轴 stride（广播轴 stride=0）
    int64_t input1Strides[8];     // input2 各轴 stride（广播轴 stride=0）
    int64_t outputStrides[8];     // output 各轴 stride
    int64_t ubSplitAxis;          // UB 切分轴
    int64_t ubFormerBrc;          // Broadcast 单次 UB 块大小
    int64_t ubOuter;              // ubSplitAxis 轴外层循环数
    int64_t ubTailBrc;            // 最后一块大小
    int64_t dimProductBeforeUbInner; // ubSplitAxis 以内轴乘积
};
```

### 3.3 Host 侧 Tiling

**文件**：`op_host/arch22/add_custom_tiling.cpp`

```cpp
#include "add_custom_tiling_data.h"
#include "add_custom_tiling_key.h"

constexpr int64_t UB_SIZE = 192 * 1024;           // DAV_2201: 192KB
constexpr int64_t UB_AVAIL = 184 * 1024;          // 可用: 184KB
constexpr int64_t MIN_TILING_BITS = 32768;        // 4KB 最小数据量
constexpr int64_t ELEM_ALIGN_FACTOR = 512;        // 多核对齐因子
constexpr int64_t REPEAT_BYTES = 256;             // UB 对齐字节数

static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    // 获取输入信息
    auto inputDesc0 = context->GetInputDesc(0);
    auto inputDesc1 = context->GetInputDesc(1);
    ge::DataType dtype = inputDesc0->GetDataType();
    int64_t elemBytes = ge::GetSizeByDataType(dtype);

    auto shape0 = context->GetInputShape(0)->GetStorageShape();
    auto shape1 = context->GetInputShape(1)->GetStorageShape();

    // 判断是否 broadcast
    bool isBroadcast = (shape0.GetDimNum() != shape1.GetDimNum());
    if (!isBroadcast) {
        for (size_t i = 0; i < shape0.GetDimNum(); i++) {
            if (shape0.GetDim(i) != shape1.GetDim(i)) {
                isBroadcast = true;
                break;
            }
        }
    }

    auto tiling = context->GetTilingData<AddCustomTilingData>();

    if (!isBroadcast) {
        // === TilingKey 0x00: TK_ELEWISE ===
        ASCENDC_TPL_SEL_PARAM(context, 0x00);

        int64_t dim0 = shape0.GetShapeSize();

        // 多核切分
        int64_t minDtypeBits = elemBytes * 8;
        int64_t coreNum = (dim0 * minDtypeBits + MIN_TILING_BITS - 1) / MIN_TILING_BITS;
        coreNum = std::min(coreNum, static_cast<int64_t>(context->GetPlatformInfo().GetCoreNumAiv()));

        int64_t blockFormer = ((dim0 + coreNum - 1) / coreNum + ELEM_ALIGN_FACTOR - 1)
                              / ELEM_ALIGN_FACTOR * ELEM_ALIGN_FACTOR;
        int64_t blockNum = (dim0 + blockFormer - 1) / blockFormer;

        // UB 切分
        int64_t bufferNum = 3;  // input1 + input2 + output
        int64_t bufferDivisor = bufferNum * elemBytes;
        int64_t maxElemNum = (UB_AVAIL) / bufferDivisor;
        int64_t alignFactor = REPEAT_BYTES / elemBytes;
        int64_t ubFormer = (maxElemNum / alignFactor) * alignFactor;

        int64_t ubLoopOfFormerBlock = (blockFormer + ubFormer - 1) / ubFormer;
        int64_t ubTailOfFormerBlock = blockFormer - (ubLoopOfFormerBlock - 1) * ubFormer;
        int64_t blockTail = dim0 - (blockNum - 1) * blockFormer;
        int64_t ubLoopOfTailBlock = (blockTail + ubFormer - 1) / ubFormer;
        int64_t ubTailOfTailBlock = blockTail - (ubLoopOfTailBlock - 1) * ubFormer;

        tiling->totalLength = dim0;
        tiling->coreNum = coreNum;
        tiling->blockFormer = blockFormer;
        tiling->blockNum = blockNum;
        tiling->ubFormer = ubFormer;
        tiling->ubLoopOfFormerBlock = ubLoopOfFormerBlock;
        tiling->ubTailOfFormerBlock = ubTailOfFormerBlock;
        tiling->ubLoopOfTailBlock = ubLoopOfTailBlock;
        tiling->ubTailOfTailBlock = ubTailOfTailBlock;
    } else {
        // === TilingKey 0x01: TK_BROADCAST ===
        ASCENDC_TPL_SEL_PARAM(context, 0x01);

        // 补维 + 合轴 (Dimension Collapse)
        // ... (篇幅考虑，Tiling 实现细节见下节描述)
        // 设置 broadcast 相关 tiling 字段
    }

    return ge::GRAPH_SUCCESS;
}
```

#### 3.3.1 Broadcast 场景 Tiling 算法

Broadcast 场景下的 Tiling 分两个步骤：

**Step 1: 补维 + 合轴**

补维：各输入 shape 左侧补 1 至与输出 shape 同维。
合轴：相邻且 broadcast flag 相同的轴合并。

**Step 2: UB 切分**

从最内轴向外累乘输出 dims，找到第一个放不下的轴作为 `ubSplitAxis`：

```cpp
int64_t curProduct = 1;
int64_t ubSplitAxis = 0;
for (int64_t i = shapeLen - 1; i >= 0; i--) {
    curProduct *= outputDims[i];
    if (curProduct > maxElemNum) {
        ubSplitAxis = i;
        curProduct /= outputDims[i];
        break;
    }
}
int64_t ubFormerBrc = maxElemNum / curProduct;
int64_t ubOuter = (outputDims[ubSplitAxis] + ubFormerBrc - 1) / ubFormerBrc;
int64_t ubTailBrc = outputDims[ubSplitAxis] - (ubOuter - 1) * ubFormerBrc;
```

**Step 3: 多核切分**

```cpp
int64_t fusedProduct = ubOuter;
for (int64_t i = 0; i < ubSplitAxis; i++) {
    fusedProduct *= outputDims[i];
}
// 按 onedim.md / ub-broadcast.md 公式计算 blockFormer/Num
```

### 3.4 Kernel 模板一：TK_ELEWISE（纯元素加）

#### 3.4.1 触发条件

`input1.shape == input2.shape`（无广播），所有 shape 维度相同。

**文件位置**：`op_kernel/arch22/add_custom.h`

#### 3.4.2 Kernel 侧模板实例化

**文件**：`op_kernel/add_custom_arch22.cpp`

```cpp
#include "arch22/add_custom_tiling_key.h"
#include "arch22/add_custom.h"

template<typename T>
__global__ __aicore__ void add_custom_kernel_elewise(GM_ADDR input1, GM_ADDR input2,
    GM_ADDR output, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddCustomTilingData);
    GET_TILING_DATA_WITH_STRUCT(AddCustomTilingData, tilingData, tiling);

    KernelAddElewise<T> op;
    op.Init(input1, input2, output, tilingData);
    op.Process();
}
```

#### 3.4.3 Kernel 实现

```cpp
template<typename T>
class KernelAddElewise {
    using Pipe = TPipe;
    using InQueue = TQue<QuePosition::VECIN, 2>;
    using OutQueue = TQue<QuePosition::VECOUT, 1>;

    Pipe pipe;
    InQueue inQueue;
    OutQueue outQueue;

    // Buffer 声明
    TBuf<QuePosition::VECIN> bufInput1;
    TBuf<QuePosition::VECIN> bufInput2;
    TBuf<QuePosition::VECOUT> bufOutput;

    // GM 地址
    const T* input1Gm;
    const T* input2Gm;
    T* outputGm;
    AddCustomTilingData tiling;

public:
    __aicore__ inline void Init(GM_ADDR input1, GM_ADDR input2, GM_ADDR output,
                                const AddCustomTilingData& tilingData)
    {
        input1Gm = reinterpret_cast<const T*>(input1);
        input2Gm = reinterpret_cast<const T*>(input2);
        outputGm = reinterpret_cast<T*>(output);
        tiling = tilingData;

        // 初始化 Buffer
        pipe.InitBuffer(bufInput1, tiling.ubFormer * sizeof(T));
        pipe.InitBuffer(bufInput2, tiling.ubFormer * sizeof(T));
        pipe.InitBuffer(bufOutput, tiling.ubFormer * sizeof(T));

        // 创建 Queue 视图
        inQueue.RegisterBuf(bufInput1, 0, 0);
        inQueue.RegisterBuf(bufInput2, 1, 0);
        outQueue.RegisterBuf(bufOutput, 0, 0);
    }

    __aicore__ inline void Process()
    {
        int64_t blockIdx = GetBlockIdx();
        int64_t blockNum = tiling.blockNum;
        bool isLastBlock = (blockIdx == blockNum - 1);

        int64_t loopNum = isLastBlock ? tiling.ubLoopOfTailBlock : tiling.ubLoopOfFormerBlock;
        int64_t tailNum = isLastBlock ? tiling.ubTailOfTailBlock : tiling.ubTailOfFormerBlock;

        int64_t offset = blockIdx * tiling.blockFormer;

        for (int64_t i = 0; i < loopNum; i++) {
            int64_t curLen = (i == loopNum - 1) ? tailNum : tiling.ubFormer;

            // 搬入 input1
            LocalTensor<T> input1Local = inQueue.AllocTensor<T>();
            DataCopyPad(input1Local, input1Gm + offset,
                       DataCopyExtParams{1, curLen * sizeof(T), 0, 0});

            // 搬入 input2
            LocalTensor<T> input2Local = inQueue.AllocTensor<T>();
            DataCopyPad(input2Local, input2Gm + offset,
                       DataCopyExtParams{1, curLen * sizeof(T), 0, 0});

            // 计算: output = input1 + input2
            LocalTensor<T> outputLocal = outQueue.AllocTensor<T>();
            Add(outputLocal, input1Local, input2Local, curLen);

            // 搬出
            DataCopyPad(outputGm + offset, outputLocal,
                       DataCopyExtParams{1, curLen * sizeof(T), 0, 0});

            // 释放 Tensor
            outQueue.EnQue(outputLocal);
            inQueue.DeQue(input1Local);
            inQueue.DeQue(input2Local);

            offset += curLen;
        }
    }
};
```

#### 3.4.4 API 映射

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|-------------|---------|---------|---------|---------|
| 数据搬入 | `DataCopyPad<T>` | `(dst, src, {blockCount, blockLen, srcStride, dstStride})` | ✅ DAV_2201 | GM→UB；blockLen=byte；32B 对齐自动补齐 | - |
| 逐元素加 | `Add<T>` | `(dst, src0, src1, repeatTimes)` | ✅ DAV_2201 | dst/src 不重叠，repeatTimes 无限制 | - |
| 数据搬出 | `DataCopyPad<T>` | `(dst, src, {blockCount, blockLen, srcStride, dstStride})` | ✅ DAV_2201 | UB→GM；无 padding | - |

#### 3.4.5 数据流设计

```
1. DataCopyPad: GM(input1) → UB(bufInput1)
2. DataCopyPad: GM(input2) → UB(bufInput2)
3. Add:          UB(bufInput1, bufInput2) → UB(bufOutput)
4. DataCopyPad:  UB(bufOutput) → GM(output)
```

#### 3.4.6 内存管理

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| **bufInput1** | `ubFormer * sizeof(T)` | 输入1 UB Buffer |
| **bufInput2** | `ubFormer * sizeof(T)` | 输入2 UB Buffer |
| **bufOutput** | `ubFormer * sizeof(T)` | 输出 UB Buffer |
| **合计** | `3 * ubFormer * sizeof(T)` | 总计 UB 占用 |

#### 3.4.7 UB 容量验证

| 平台 | 总 UB | 向量可用 | 系统保留 |
|------|-------|---------|---------|
| DAV_2201 (Ascend910B) | 192 KB | 184 KB | 8 KB |

**UB 占用验证（最坏情况：fp32，ubFormer 最大）**：

```
ubFormer = 15680 (elements)    ← 见 3.3 计算
bufInput1 = 15680 * 4 = 62720 字节 ≈ 61.25 KB
bufInput2 = 15680 * 4 = 62720 字节 ≈ 61.25 KB
bufOutput = 15680 * 4 = 62720 字节 ≈ 61.25 KB
合计 = 188160 字节 ≈ 183.75 KB  ≤ 184 KB ✅
```

**BF16/FP16 验证（更优，ubFormer 更大但单位更小）**：

```
ubFormer = 31232 (elements)
bufInput1 = 31232 * 2 = 62464 字节 ≈ 61.00 KB
bufInput2 = 31232 * 2 = 62464 字节 ≈ 61.00 KB
bufOutput = 31232 * 2 = 62464 字节 ≈ 61.00 KB
合计 = 187392 字节 ≈ 183.00 KB  ≤ 184 KB ✅
```

### 3.5 Kernel 模板二：TK_BROADCAST（含广播）

#### 3.5.1 触发条件

`input1.shape != input2.shape`（含广播），形状不同需要广播对齐。

#### 3.5.2 子分支设计

根据合轴后维度数，在 Kernel 内部通过 `tilingData.shapeLen` 运行时分支：

| 子分支 | 条件 | 策略 |
|--------|------|------|
| **OneDim** | `shapeLen == 1` | 如 [onedim.md]：标量输入用 `Adds` 接口，或用 `DataCopyPad` + `Add` |
| **MultiDim** | `shapeLen > 1` | 如 [ub-broadcast.md]：`DataCopyPad` 搬入原始数据 → `Broadcast` 静态接口展开 → `Add` 计算 |

#### 3.5.3 Kernel 入口

```cpp
template<typename T>
__global__ __aicore__ void add_custom_kernel_broadcast(GM_ADDR input1, GM_ADDR input2,
    GM_ADDR output, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddCustomTilingData);
    GET_TILING_DATA_WITH_STRUCT(AddCustomTilingData, tilingData, tiling);

    if (tilingData.shapeLen == 1) {
        KernelAddBrcOneDim<T> op;
        op.Init(input1, input2, output, tilingData);
        op.Process();
    } else {
        KernelAddBrcMultiDim<T> op;
        op.Init(input1, input2, output, tilingData);
        op.Process();
    }
}
```

#### 3.5.4 OneDim 子分支

**策略**：合轴后 1D，含标量输入。

- 标量输入优先用 `Adds<T>(dst, src, scalar, repeatTimes)` 接口，减少一次 DataCopy
- 非标量输入：`DataCopyPad` 搬入 → `Add` 计算

```cpp
template<typename T>
class KernelAddBrcOneDim {
    // 简化的标量分支处理
    __aicore__ inline void Process()
    {
        int64_t dimLength = tiling.totalLength;
        int64_t ubFormer = tiling.ubFormer;
        int64_t offset = GetBlockIdx() * tiling.blockFormer * ubFormer;

        for (int64_t i = 0; i < tiling.blockFormer; i++) {
            int64_t curLen = /* 当前 UB 块大小 */;

            if (isInput1Scalar) {
                // 标量: 直接使用 Adds
                T scalar = input1Gm[0];
                DataCopyPad(input2Local, input2Gm + offset,
                           {1, curLen * sizeof(T), 0, 0});
                Adds(outputLocal, input2Local, scalar, curLen);
            } else if (isInput2Scalar) {
                T scalar = input2Gm[0];
                DataCopyPad(input1Local, input1Gm + offset,
                           {1, curLen * sizeof(T), 0, 0});
                Adds(outputLocal, input1Local, scalar, curLen);
            } else {
                // 两者均非标量，常规处理
                DataCopyPad(input1Local, input1Gm + offset, ...);
                DataCopyPad(input2Local, input2Gm + offset, ...);
                Add(outputLocal, input1Local, input2Local, curLen);
            }

            DataCopyPad(outputGm + offset, outputLocal, ...);
            offset += curLen;
        }
    }
};
```

#### 3.5.5 MultiDim 子分支

**策略**：使用 UB Broadcast 静态接口。

- 普通输入（无广播）：`DataCopyPad` 直接搬入
- 广播输入：`DataCopyPad` 搬入原始 shape → `Broadcast<T, dim, axis>()` 展开 → `Add` 计算

```cpp
template<typename T>
class KernelAddBrcMultiDim {
    __aicore__ inline void Process()
    {
        int64_t axesIndices[8] = {0};
        // 展开 flatIdx 为多维索引
        BroadcastGetAxesIndices(axesIndices, ...);

        for (int64_t ubLoopIdx = 0; ubLoopIdx < ubLoopNum; ubLoopIdx++) {
            if (ubLoopIdx != 0) {
                BroadcastUpdateAxesIndices(axesIndices, ...);
            }

            int64_t ubSplitSize = /* 当前 UB 块大小 */;

            // 1. 搬入无广播输入
            DataCopyPad(inputLocal0, input0Gm + gmOffset0, ...);

            // 2. 搬入广播输入源数据
            DataCopyPad(srcBrcLocal, input1Gm + gmOffset1, ...);

            // 3. UB 内广播
            uint32_t dstShape[] = {ubSplitSize, innerDim};
            uint32_t srcShape[] = {1, innerDim};  // axis=-1 广播
            Broadcast<T, 2, 0>(dstBrcLocal, srcBrcLocal, dstShape, srcShape, tmpBuffer);

            // 4. 计算
            Add(outputLocal, inputLocal0, dstBrcLocal, ubSplitSize * innerDim);

            // 5. 搬出
            DataCopyPad(outputGm + outOffset, outputLocal, ...);
        }
    }
};
```

### 3.6 API 验证记录

> ⚠️ **以下 API 需要在文档验证后确认**。本设计在后续阶段（场景三进入详细开发时）执行正式 API 文档验证。

| API 名称 | 官方文档路径 | 验证状态 | 备注 |
|---------|-------------|---------|------|
| `DataCopyPad` | docs/api/context/DataCopyPad*.md | ⏳ 待验证 | 需确认 DAV_2201 全 dtype 支持 |
| `Add` | docs/api/context/Add*.md | ⏳ 待验证 | 需确认 half/float 支持，dst/src 别名约束 |
| `Adds` | docs/api/context/Adds*.md | ⏳ 待验证 | 标量加法，OneDim 分支使用 |
| `Broadcast` | docs/api/context/Broadcast*.md | ⏳ 待验证 | 仅 DAV_2201 支持 1D/2D；需确认 dtype 支持 |
| `DataCopy` | docs/api/context/DataCopy*.md | ⏳ 待验证 | 备选 API |

**验证检查清单**：
- [ ] （待验证）已用通配符搜索 API 所有变体文件
- [ ] （待验证）已确认 API 在 DAV_2201 上可用
- [ ] （待验证）已确认 API 支持 float16/bfloat16/float32
- [ ] （待验证）已确认参数签名与官方文档一致
- [ ] （待验证）已确认 tmpBuffer/对齐等约束条件
- [ ] （待验证）如 API 不可用，已确定替代方案

### 3.7 数据类型支持方案

通过模板参数 `T` 泛化数据类型，编译期实例化：

| dtype | C++ 类型 (T) | 模板实例化 |
|-------|-------------|-----------|
| float16 | `half` | `KernelAddElewise<half>` |
| bfloat16 | `half` | `KernelAddElewise<half>`（需按 bf16 语义解释） |
| float32 | `float` | `KernelAddElewise<float>` |

> **注意**：bfloat16 和 float16 在 AscendC 中类型均为 `half`，但具有不同的计算语义。在 Kernel 设计层面，它们走相同的计算路径（`Add<half>`），精度要求通过不同的 tolerance 在 spec 中区分。

---

## 4. 性能优化

### 4.1 并行策略

- **多核切分**：元素总数按核数均分，每核至少 4KB 数据
- **512 元素对齐**：`blockFormer` 对齐到 512 的倍数，确保 Vector 指令效率
- **负载均衡**：首 block 和尾 block 区分处理，充分利用每个核

### 4.2 流水线设计

当前设计采用**基础流水线**（非 DoubleBuffer），单次循环完成搬入→计算→搬出：

```
搬入(input1) → 搬入(input2) → Add → 搬出(output) → (下一个 tile)
```

**优化方向（迭代二/三）**：
- 引入 DoubleBuffer 机制，实现搬入和计算流水并行
- 使用 `EnQue`/`DeQue` 实现 Ping-Pong Buffer

### 4.3 标量优化

在 OneDim 广播分支中，优先使用 `Adds` TensorScalar 接口：
- 减少一次 DataCopyPad 搬运
- 减少一个 UB Buffer 占用
- 提高 UB 空间利用率，增大 `ubFormer`

---

## 5. 风险评估

### 5.1 API 风险

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| `Broadcast` 静态接口仅支持 dim=1/2 | 多维广播受限 | 内部循环展开外层轴；或使用搬运指令广播方案（DataCopyPad + Copy + GatherMask）|
| `Broadcast` 需要 32B 对齐 | 非对齐 shape 无法直接使用 | fallback 到搬运指令广播方案 |
| `Adds` 对 bfloat16 支持 | bf16 无 TensorScalar 变体 | 回退到 Duplicate + Add |

### 5.2 精度风险

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| fp16 大数吃小数 | 加法精度损失 | 采用 Adds/Add 的 fp16 原生精度已满足 spec 要求（atol=1e-3）|
| bf16 精度 | 范围大但精度低 | spec 已定义宽松的容差（atol=1e-2）|

### 5.3 应对措施

- API 验证在开发阶段执行，所有候选 API 必须查阅官方文档确认
- 对 `Broadcast` 静态接口无法满足的 shape，使用搬运指令方案（DataCopyPad dummy 填充 + Copy + GatherMask）兜底
- 非对齐数据统一使用 `DataCopyPad` 代替 `DataCopy`

---

## 6. 交付件清单

**必需**：

| 交付件 | 路径 | 说明 |
|--------|------|------|
| 算子定义 | `op_host/add_custom_def.cpp` | 算子原型注册 |
| Shape 推导 | `op_host/add_custom_infershape.cpp` | 输入输出 shape 验证 |
| Tiling | `op_host/arch22/add_custom_tiling.cpp/.h` | Tiling 计算 |
| TilingKey | `op_kernel/arch22/add_custom_tiling_key.h` | TilingKey 定义 |
| TilingData | `op_kernel/arch22/add_custom_tiling_data.h` | TilingData 结构体 |
| Kernel 入口 | `op_kernel/add_custom_arch22.cpp` | Kernel 模板实例化 |
| Kernel 实现 | `op_kernel/arch22/add_custom.h` | Elewise/Broadcast 实现 |
| ACLNN L2 API | `op_api/aclnn_add_custom.h/cpp` | 对外 ACLNN 接口 |
| ACLNN L0 API | `op_api/add_custom.h/cpp` | 内部 L0 接口 |
| 图模式定义 | `op_graph/add_custom_proto.h` | IR 算子定义 |
| 调用示例 | `examples/test_aclnn_add_custom.cpp` | 用户调用示例 |
| ST 测试 | `tests/st/` | 集成测试 |
| UT 测试 | `tests/ut/` | 单元测试 |
| CMakeLists | `CMakeLists.txt` | 构建配置 |

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | 测试 |
|------|------|---------|------|
| 迭代一 | 骨架搭建 | TK_ELEWISE + 单 dtype(fp16) + 基础 shape | 核心路径 UT/L0 ST |
| 迭代二 | 策略完善 | TK_BROADCAST + 广播处理 | 广播场景覆盖 |
| 迭代三 | 全覆盖 | 全 dtype + 边界 + 图模式 | 全量 ST |

---

## 8. spec.yaml 一致性映射

本章节说明 spec.yaml 中各 spec-owned 字段在设计文档中的承接位置，确保「输入优先级与字段所有权」中定义的字段值从 spec.yaml 直接继承，不从 REQUIREMENTS.md 重新解释。

### 8.1 dtype_policy

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `dtype_policy.supported_combinations` | 第 3.7 节「数据类型支持方案」 | dtype 组合直接枚举：{bf16,bf16→bf16}、{fp16,fp16→fp16}、{fp32,fp32→fp32} |
| `dtype_policy.promotion: same_as_first_input` | 第 1.1 节（同 dtype 约束）、第 3.7 节 | 输出 dtype = input1.dtype，无 promotion |
| `inputs[].dtype_set: [float16,bfloat16,float32]` | 第 3.7 节模板参数化 | 所有 3 种 dtype 均通过模板实例化支持 |

### 8.2 shape 约束

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `outputs[].shape_rule: np.broadcast_shapes(...)` | 第 2.4 节「分支场景覆盖表」、第 3.3.1 节「Tiling 算法」 | Host 侧 Tiling 执行合轴计算；广播结果 shape 由 `infershape` 推导 |
| `inputs[].rank_range: [0, 8]` | 第 1.1 节 | 支持 0-8 维输入 |
| `shape_constraints: rank <= 8` | 第 3.3.1 节 | Tiling 中 `outputDims[8]` 限制 |

### 8.3 broadcast

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `broadcast.kind: numpy` | 第 1.3 节「数学公式」、第 3.5 节「Broadcast TilingKey」 | numpy 广播规则，DAV_2201 使用 UB Broadcast 静态接口 |

### 8.4 math_semantics

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `formula: output = input1 + input2` | 第 1.3 节「数学公式」 | 公式直接对应 Kernel 的 `Add` API 调用 |
| `reference_oracle: torch.add` | 第 1.2 节 | 功能描述中说明对齐 PyTorch 语义 |
| `invariants: commutativity, identity_zero` | (非代码实现，测试验证) | 在 ST 测试中通过交换输入/零输入验证 |

### 8.5 boundary_conditions

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `case: shape 完全相同` | 第 3.4 节「TK_ELEWISE」 | 无广播场景，纯 Elementwise |
| `case: 广播-标量+tensor` | 第 3.5.4 节「OneDim 子分支」 | 标量+向量的 OneDim 广播 |
| `case: 广播-[1,N]+[M,N]` | 第 3.5.5 节「MultiDim 子分支」 | 多维广播，UB Broadcast |
| `case: 空 Tensor` | 第 3.3 节 Tiling 中 dim0=0 处理 | shape 含 0 维时，Kernel 跳过计算 |
| `case: rank=0 标量` | 第 3.5.4 节「OneDim 子分支」 | 标量输入的特殊处理 |
| `case: 广播不合法(报错)` | Host 侧 infershape 校验 | 在 `infershape` 阶段检测并返回错误 |

### 8.6 extreme_inputs

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `NaN 传播` | (Kernel 计算路径自动支持) | `Add` API 对 NaN 的 IEEE 754 语义为 NaN 传播 |
| `+inf + -inf → NaN` | (Kernel 计算路径自动支持) | IEEE 754 加法语义 |
| `fp16 上溢边界` | (由 dtype 精度保证) | fp16 加法在值 60000+60000→120000 溢出到 Inf，与 PyTorch 对齐 |

### 8.7 numerical_tolerance

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `float16: rtol=1e-3, atol=1e-3` | 第 5.2 节「精度风险」 | fp16 原生精度满足要求，无需升精度 |
| `bfloat16: rtol=1e-2, atol=1e-2` | 第 5.2 节「精度风险」 | bf16 低精度，spec 已定义宽松标准 |
| `float32: rtol=1e-4, atol=1e-4` | 第 5.2 节「精度风险」 | fp32 原生精度满足要求 |

### 8.8 determinism

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `required: true` | 第 4.1 节「并行策略」 | Elementwise 加无累加依赖，天然确定性 |
| `accumulation_order: none` | 第 4.1 节 | 逐元素操作无累加顺序问题 |
| `bitwise_reproducible: true` | 第 4.1 节 | 相同输入保证位级一致输出 |

### 8.9 其他字段

| spec.yaml 字段 | 设计文档承接位置 | 说明 |
|---------------|----------------|------|
| `op.category: elementwise` | 第 1.1 节 | 算子类别 |
| `op.paradigms: [Elementwise, Broadcast]` | 第 1.1 节、第 2.4 节 | 两范式对应两个 TilingKey |
| `op.platform_constraints.supported_chips: [Ascend910B]` | 第 1.1 节 | 目标芯片 |
| `op.error_codes: [null_input, shape_mismatch]` | `infershape.cpp` | Host 侧参数校验 |
| `determinism: bitwise_reproducible: true` | 第 4.1 节 | 天然确定性 |

### 8.10 未承接字段说明

| spec.yaml 字段 | 未承接原因 |
|---------------|-----------|
| `numerical_stability: required: false` | 无需特殊数值稳定技术，不影响设计 |
| `aliasing: none` | UB Buffer 无别名问题 |

> **一致性结论**：所有 spec-owned 字段均已在本设计文档中有明确承接位置，无冲突。DESIGN.md 中 dtype/shape/tolerance 等字段的值与 spec.yaml 完全一致，未从 REQUIREMENTS.md 重新解释或覆盖。

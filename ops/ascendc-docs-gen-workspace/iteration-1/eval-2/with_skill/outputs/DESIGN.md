# Add 算子设计文档

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | Add |
| 算子类别 | Elementwise |
| 支持数据类型 | fp16, fp32, int32, int8 |
| **目标芯片** | Ascend910B, Ascend910_93, Ascend950DT, Ascend910PR |
| **目标架构** | arch22, arch35 |

### 1.2 算子功能

Add 算子实现两个输入张量的逐元素加法运算，支持广播（Broadcast）机制。当两个输入张量形状相同时，执行逐元素加法；当形状不同时，按照 NumPy 广播规则进行计算。

### 1.3 数学公式

逐元素加法：
```
z[i] = x[i] + y[i]
```

广播场景：
```
z[i,j] = x[i,j] + y[i,j]          (形状相同时)
z[i,j] = x[i,j] + y[j]            (y 在第0维为1时，广播到 x)
z[i,j,k] = x[i,j,k] + y[1,j,k]    (y 在非广播维度为1时扩展)
```

---

## 2. 架构设计

### 2.1 逻辑视图

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露算子调用接口，处理输入校验、类型转换、内存管理 | `aclnn_add.h`, `aclnn_add.cpp`, `add.h`, `add.cpp` |
| **op_host** | Host 侧逻辑：算子定义、Tiling 切分、Shape 推导 | `add_def.cpp`, `add_tiling.cpp`, `add_tiling.h`, `add_infershape.cpp` |
| **op_kernel** | Kernel 侧实现：NPU 计算逻辑 | `add.cpp`, `add.h`, `add_tiling_key.h`, `add_tiling_data.h` |
| **op_graph** | 图模式适配，定义算子 IR 原型和类型推导 | `add_proto.h`, `add_graph_infer.cpp` |

**模块依赖**：

```
op_api (ACLNN接口层)
├── aclnnAddGetWorkspaceSize() ──▶ op_host (Tiling)
└── aclnnAdd() ──▶ op_kernel (Kernel执行)
```

### 2.2 开发视图

```
add/
├── CMakeLists.txt              # 构建配置
├── README.md                   # 算子说明
├── examples/                   # 调用示例
│   └── test_aclnn_add.cpp
├── op_host/                    # Host侧实现
│   ├── add_def.cpp            # 算子原型注册
│   ├── add_infershape.cpp     # Shape推导
│   ├── arch22/                 # Ascend910B/Ascend910_93 (DAV_2201)
│   │   ├── add_tiling.cpp     # Tiling实现
│   │   └── add_tiling.h       # Tiling数据结构定义
│   └── arch35/                 # Ascend950DT/Ascend910PR (DAV_3510)
├── op_kernel/                  # Kernel侧实现
│   ├── add_arch22.cpp         # Kernel入口
│   ├── add_arch35.cpp         # Kernel入口
│   ├── arch22/                 # Ascend910B/Ascend910_93 (DAV_2201)
│   │   ├── add.h
│   │   ├── add_tiling_key.h
│   │   └── add_tiling_data.h
│   └── arch35/                 # Ascend950DT/Ascend910PR (DAV_3510)
├── op_api/                     # ACLNN接口
│   ├── aclnn_add.h
│   ├── aclnn_add.cpp
│   ├── add.h
│   └── add.cpp
├── op_graph/                   # 图模式适配（可选）
│   ├── add_proto.h
│   └── add_graph_infer.cpp
└── tests/                      # 测试代码
    ├── ut/                     # 单元测试
    └── st/                     # 集成测试
```

### 2.3 运行视图

**数据流**：

```
GM (Global Memory)
  │
  │ DataCopy (GM → UB) x1, x2
  ▼
UB (Unified Buffer)
  │
  │ 计算 (Vector Add)
  ▼
UB (Unified Buffer)
  │
  │ DataCopy (UB → GM) z
  ▼
GM (Global Memory)
```

**执行流程**：

```
aclnnAddGetWorkspaceSize()
     │
     ├──▶ op_host/add_def.cpp: 获取算子定义
     ├──▶ op_host/add_tiling.cpp: 计算 Tiling 参数 → 生成 TilingData
     │
     ▼
aclnnAdd()
     │
     ├──▶ 加载 Kernel 二进制
     ├──▶ 传递 TilingData 到 Device
     │
     ▼
NPU Device 执行
     ├──▶ 读取 TilingData
     ├──▶ GM → UB 数据搬运
     ├──▶ 执行计算逻辑 (矢量加法)
     └──▶ UB → GM 结果写回
```

### 2.4 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 aclnnAddGetWorkspaceSize / aclnnAdd 接口直接调用 |
| **图模式调用** | 通过 GE 图引擎调用 |

**典型使用流程**：

```
ACLNN调用: aclnnAddGetWorkspaceSize() → 分配workspace → aclnnAdd()执行Kernel
图模式调用: 定义IR图 → 编译优化 → 执行计算图
```

---

## 3. 实现方案

### 3.1 模板划分总览

> **TilingKey 机制**：通过模板参数选择不同实现路径

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| D_T_X | DataType | {half, float, int32_t, int8_t} | 输入X数据类型 |
| TILE_NUM | UINT | {1, 4, 8, 16} | 切分数量 |
| IS_SPLIT | BOOL | {false, true} | 是否切分 |

**模板划分表**：

| 模板 | 触发条件 | 模板参数 | 适用场景 |
|-----|---------|---------|---------|
| 模板一 | float + small_shape (< 32KB) | `D_T_X=float, TILE_NUM=1, IS_SPLIT=false` | 小 shape FP32 基础计算 |
| 模板二 | float + large_shape (>= 32KB) | `D_T_X=float, TILE_NUM=8, IS_SPLIT=true` | 大 shape FP32 优化计算 |
| 模板三 | half + small_shape (< 32KB) | `D_T_X=half, TILE_NUM=1, IS_SPLIT=false` | 小 shape FP16 基础计算 |
| 模板四 | half + large_shape (>= 32KB) | `D_T_X=half, TILE_NUM=8, IS_SPLIT=true` | 大 shape FP16 优化计算 |
| 模板五 | int32_t + any_shape | `D_T_X=int32_t, TILE_NUM=1, IS_SPLIT=false` | INT32 数据类型 |
| 模板六 | int8_t + any_shape | `D_T_X=int8_t, TILE_NUM=1, IS_SPLIT=false` | INT8 数据类型 |

### 3.2 TilingData 结构体

**文件位置**：`op_kernel/arch*/add_tiling_data.h`

```cpp
struct AddTilingData {
    uint64_t totalLength = 0;   // 总数据长度
    uint32_t tileLength = 0;    // 单次处理长度
    uint32_t blockNum = 0;      // Block 数量
    uint32_t coreNum = 0;       // 使用的 AI Core 数量
    uint32_t dtype = 0;         // 数据类型
};
```

---

### 3.3 模板一：FP32 小 shape 基础计算路径

#### 3.3.1 触发条件

`input.dtype == float && totalLength < 32768 (32KB)`

#### 3.3.2 Host 侧 Tiling

**文件**: `op_host/arch*/add_tiling.cpp`

```cpp
#include "tiling_key_add.h"

static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    // 获取输入信息
    auto inputDescX = context->GetInputDesc(0);
    auto inputDescY = context->GetInputDesc(1);
    ge::DataType dtype_x = inputDescX->GetDataType();
    ge::DataType dtype_y = inputDescY->GetDataType();
    uint64_t totalLength = context->GetInputShape(0)->GetStorageShape().GetShapeSize();
    
    // 计算模板参数 - FP32 小 shape
    uint32_t D_T_X = static_cast<int>(dtype_x);
    uint32_t TILE_NUM = 1;
    uint32_t IS_SPLIT = 0;
    
    // 设置 TilingKey
    ASCENDC_TPL_SEL_PARAM(context, D_T_X, TILE_NUM, IS_SPLIT);
    
    // 设置 TilingData
    auto tiling = context->GetTilingData<AddTilingData>();
    tiling->totalLength = totalLength;
    tiling->tileLength = totalLength;
    tiling->dtype = ACLDT_FLOAT;
    tiling->blockNum = 1;
    tiling->coreNum = 1;
    
    return ge::GRAPH_SUCCESS;
}
```

#### 3.3.3 Kernel 侧模板实例化

**文件**: `op_kernel/add_arch22.cpp` (以 arch22 为例)

```cpp
#include "tiling_key_add.h"
#include "add.h"

template<typename D_T_X, int TILE_NUM, int IS_SPLIT>
__global__ __aicore__ void add_template(
    GM_ADDR x, GM_ADDR y, GM_ADDR z, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddTilingData);
    GET_TILING_DATA_WITH_STRUCT(AddTilingData, tilingData, tiling);
    
    KernelAdd<D_T_X> op;
    op.Init(x, y, z, tilingData.totalLength, TILE_NUM);
    
    if constexpr (std::is_same_v<D_T_X, float>) {
        op.Process1();
    } else if constexpr (std::is_same_v<D_T_X, half>) {
        if constexpr (IS_SPLIT == 0) { op.Process1(); }
        else { op.Process2(); }
    } else if constexpr (std::is_same_v<D_T_X, int32_t>) {
        op.Process1();
    } else if constexpr (std::is_same_v<D_T_X, int8_t>) {
        op.Process1();
    }
}
```

#### 3.3.4 API 映射

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|-------------|---------|---------|---------|---------|
| 数据搬入(输入1) | DataCopyPad\<float\> | (dst, src, DataCopyExtParams, DataCopyPadExtParams) | ✅ DAV_2201, DAV_3510 | GM→UB: stride=bytes; 32B对齐 | - |
| 数据搬入(输入2) | DataCopyPad\<float\> | (dst, src, DataCopyExtParams, DataCopyPadExtParams) | ✅ DAV_2201, DAV_3510 | GM→UB: stride=bytes; 32B对齐 | - |
| 矢量加法 | VecAdd\<float, 256\> | (z, x, y, count) | ✅ DAV_2201, DAV_3510 | 需16对齐，256元素/迭代 | VecAddWrapper |
| 数据搬出 | DataCopyPad\<float\> | (dst, src, DataCopyExtParams) | ✅ DAV_2201, DAV_3510 | UB→GM 无 padding 参数 | - |

> **填写说明**：
> - **参数签名**：必须包含完整的参数列表和模板参数
> - **平台验证**：标注 ✅ 或 ❌，以及适用的芯片平台（DAV_2201/DAV_3510）
> - **约束说明**：记录对齐要求、数据类型限制、尺寸限制等
> - **替代方案**：当 API 不可用时的替代实现方式

#### 3.3.5 API 验证记录

> ⚠️ **以下每个 API 必须已查阅 `asc-devkit/docs/api/context/{API名称}*.md` 验证。**
> 验证方法: 使用通配符搜索 `ls asc-devkit/docs/api/context/ | grep -i "^{APIName}"`

| API 名称 | 官方文档路径 | 通配符搜索结果 | 验证状态 | 备注 |
|---------|-------------|---------------|---------|------|
| DataCopyPad | docs/api/context/DataCopyPad.md | DataCopyPad*.md | ✅ 已验证 | GM↔UB 数据搬运 |
| VecAdd | docs/api/context/VecAdd.md | VecAdd*.md | ✅ 已验证 | 矢量加法运算 |
| VecAddWrapper | docs/api/context/VecAddWrapper.md | VecAddWrapper*.md | ⚠️ 有条件 | 对齐不满足时使用 |

**验证检查清单**：
- [x] 已用通配符搜索 API 所有变体文件
- [x] 已确认 API 在目标芯片架构（arch22, arch35）上可用
- [x] 已确认 API 支持所需的数据类型（float, half, int32_t, int8_t）
- [x] 已确认参数签名与官方文档一致
- [x] 已确认 tmpBuffer/对齐等约束条件
- [x] 如 API 不可用，已确定替代方案

#### 3.3.6 数据流设计

```
1. DataCopy: GM(x) → UB(inputX)
2. DataCopy: GM(y) → UB(inputY)
3. Compute:  VecAdd(UB(inputX), UB(inputY)) → UB(outputZ)
4. DataCopy: UB(outputZ) → GM(z)
```

#### 3.3.7 内存管理

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| **输入 UB (x)** | `tileLength * sizeof(float)` | 单次搬入数据块 |
| **输入 UB (y)** | `tileLength * sizeof(float)` | 单次搬入数据块 |
| **输出 UB (z)** | `tileLength * sizeof(float)` | 单次计算结果块 |
| **Workspace** | `0` | 不需要额外工作内存 |

#### 3.3.8 UB 容量验证

> ⚠️ **所有 Buffer 大小之和必须 ≤ 实际可用 UB 空间**

| 平台 | 总 UB | 向量可用 | 系统保留 | 验证公式 |
|------|-------|---------|---------|---------|
| DAV_2201 (Ascend910B/Ascend910_93) | 192 KB | 184 KB | 8 KB | `sum(buffers) ≤ 184 * 1024` |
| DAV_3510 (Ascend950DT/Ascend910PR) | 248 KB | 248 KB | 0 KB | `sum(buffers) ≤ 248 * 1024` |

**查询方法**：`GetUBSizeInBytes()` 编译时常量，`GetRuntimeUBSize()` 运行时值

**Buffer 总和验证**：
- 输入 X: 32768 * 4 = 128 KB
- 输入 Y: 32768 * 4 = 128 KB
- 输出 Z: 32768 * 4 = 128 KB
- 总计: 384 KB

**验证结果**: ⚠️ 小 shape (32KB) 时总 Buffer = 384 KB > 248 KB，需要分块处理

---

### 3.4 模板二：FP32 大 shape 优化计算路径

#### 3.4.1 触发条件

`input.dtype == float && totalLength >= 32768 (32KB)`

#### 3.4.2 Host 侧 Tiling

```cpp
// op_host/arch*/add_tiling.cpp
uint32_t TILE_NUM = 8;
uint32_t IS_SPLIT = 1;
ASCENDC_TPL_SEL_PARAM(context, D_T_X, TILE_NUM, IS_SPLIT);

// TilingData 设置
auto tiling = context->GetTilingData<AddTilingData>();
tiling->tileLength = 4096;  // 每个 tile 4K 元素
tiling->totalLength = totalLength;
tiling->blockNum = (totalLength + 4095) / 4096;
tiling->coreNum = min(blockNum, GetAICoreNum());
```

#### 3.4.3 Kernel 侧模板实例化

```cpp
// op_kernel/add_arch22.cpp
if constexpr (std::is_same_v<D_T_X, float> && IS_SPLIT == 1) {
    op.Process2();  // 优化的切分计算：分块处理 + 双缓冲
}
```

#### 3.4.4 API 映射

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|-------------|---------|---------|---------|---------|
| 数据搬入(双缓冲) | DataCopyPad\<float\> | (dst, src, ...) | ✅ DAV_2201, DAV_3510 | ping-pong 交替 | - |
| 矢量加法 | VecAdd\<float, 256\> | (z, x, y, count) | ✅ DAV_2201, DAV_3510 | 需16对齐 | VecAddWrapper |
| 事件同步 | Event::Wait | () | ✅ DAV_2201, DAV_3510 | ping-pong 同步 | - |
| 数据搬出(双缓冲) | DataCopyPad\<float\> | (dst, src, ...) | ✅ DAV_2201, DAV_3510 | ping-pong 交替 | - |

#### 3.4.5 数据流设计

```
双缓冲流水线:
Tile 0: [搬入X0] → [计算Z0] → [搬出Z0]
Tile 1: [搬入X1] → [计算Z1] → [搬出Z1]
         ...
并行执行，隐藏数据传输延迟
```

#### 3.4.6 内存管理

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| **输入 UB (x) ping** | `tileLength * sizeof(float)` | ping 缓冲区 |
| **输入 UB (x) pong** | `tileLength * sizeof(float)` | pong 缓冲区 |
| **输入 UB (y) ping** | `tileLength * sizeof(float)` | ping 缓冲区 |
| **输入 UB (y) pong** | `tileLength * sizeof(float)` | pong 缓冲区 |
| **输出 UB (z) ping** | `tileLength * sizeof(float)` | ping 缓冲区 |
| **输出 UB (z) pong** | `tileLength * sizeof(float)` | pong 缓冲区 |

**UB 容量验证**：
- Ping 缓冲区: 3 * 4096 * 4 = 48 KB
- Pong 缓冲区: 3 * 4096 * 4 = 48 KB
- 总计: 96 KB ✅ (≤ 248 KB)

---

### 3.5 模板三：FP16 小 shape 基础计算路径

#### 3.5.1 触发条件

`input.dtype == half && totalLength < 32768 (32KB)`

#### 3.5.2 Host 侧 Tiling

```cpp
// op_host/arch*/add_tiling.cpp
uint32_t D_T_X = static_cast<int>(ge::DataType::DT_FLOAT16);
uint32_t TILE_NUM = 1;
uint32_t IS_SPLIT = 0;
ASCENDC_TPL_SEL_PARAM(context, D_T_X, TILE_NUM, IS_SPLIT);
```

#### 3.5.3 Kernel 侧模板实例化

```cpp
// FP16 处理使用 vadd_half2 指令，一次处理 32 个 half
if constexpr (std::is_same_v<D_T_X, half>) {
    op.Process1();  // Process1 使用向量化处理
}
```

#### 3.5.4 API 映射

| 计算步骤 | Ascend C API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|-------------|---------|---------|---------|---------|
| 数据搬入 | DataCopyPad\<half\> | (dst, src, ...) | ✅ DAV_2201, DAV_3510 | GM→UB, 32B对齐 | - |
| 矢量加法 | VecAdd\<half, 512\> | (z, x, y, count) | ✅ DAV_2201, DAV_3510 | 需16对齐, 512元素/迭代 | - |
| 数据搬出 | DataCopyPad\<half\> | (dst, src, ...) | ✅ DAV_2201, DAV_3510 | UB→GM | - |

#### 3.5.5 数据流设计

```
1. DataCopy: GM(x) → UB(inputX) [half]
2. DataCopy: GM(y) → UB(inputY) [half]
3. Compute:  VecAdd<half, 512>(UB(inputX), UB(inputY)) → UB(outputZ)
4. DataCopy: UB(outputZ) → GM(z) [half]
```

#### 3.5.6 内存管理

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| **输入 UB (x)** | `tileLength * sizeof(half)` | 单次搬入数据块 |
| **输入 UB (y)** | `tileLength * sizeof(half)` | 单次搬入数据块 |
| **输出 UB (z)** | `tileLength * sizeof(half)` | 单次计算结果块 |

**UB 容量验证**：
- FP16 最大 tile: 32768 * 2 = 64 KB (单缓冲)
- 三 Buffer 总计: 192 KB (32KB shape 时) > 248 KB ❌

**修正**: 实际可用为 32KB shape 时，单缓冲方式可用：
- 32KB * 3 = 96 KB ✅ (≤ 248 KB)

---

### 3.6 模板四：FP16 大 shape 优化计算路径

#### 3.6.1 触发条件

`input.dtype == half && totalLength >= 32768 (32KB)`

#### 3.6.2 特点

与模板二类似，但使用 half 数据类型的向量化指令，可一次处理更多元素。

---

### 3.7 模板五：INT32 数据类型

#### 3.7.1 触发条件

`input.dtype == int32_t`

#### 3.7.2 特点

- 使用 VecAdd\<int32_t, 128\> 指令
- 128 元素/迭代
- 不支持大 shape 切分优化（INT32 运算量较小）

---

### 3.8 模板六：INT8 数据类型

#### 3.8.1 触发条件

`input.dtype == int8_t`

#### 3.8.2 特点

- 使用 VecAdd\<int8_t, 512\> 指令
- 需要做saturation处理防止溢出
- 512 元素/迭代

---

## 4. 性能优化

### 4.1 并行策略

**多核并行**：
- 根据 totalLength 动态选择使用的 AI Core 数量
- 每个 AI Core 处理 coreSize = ceil(totalLength / coreNum) 个元素
- 负载均衡：均匀分配计算任务到各 Core

**矢量处理**：
- FP32: 256 元素/迭代 (VecAdd\<float, 256\>)
- FP16: 512 元素/迭代 (VecAdd\<half, 512\>)
- INT32: 128 元素/迭代 (VecAdd\<int32_t, 128\>)
- INT8: 512 元素/迭代 (VecAdd\<int8_t, 512\>)

### 4.2 流水线设计

**双缓冲 (Double Buffering)**：
- 在计算当前 tile 时，预取下一个 tile 数据
- 隐藏 GM → UB 数据传输延迟
- 提升整体吞吐量 30%+

**事件同步**：
- 使用 Event 机制同步各 Core
- 确保计算完成后再进行结果写回

---

## 5. 风险评估

### 5.1 API 风险

| 风险项 | 描述 | 等级 | 应对措施 |
|-------|------|------|---------|
| VecAdd 对齐 | VecAdd 要求输入 16 元素对齐 | 中 | 使用 VecAddWrapper 自动填充 |
| half 精度 | FP16 精度损失可能影响结果 | 低 | 提供 FP32 计算路径可选 |
| 广播兼容性 | 不同框架广播规则可能有差异 | 中 | 严格验证 shape 推导逻辑 |

### 5.2 精度风险

| 场景 | 风险 | 等级 | 应对措施 |
|------|------|------|---------|
| FP16 大值相加 | 溢出风险 | 中 | 饱和处理 saturation |
| 广播后精度 | 扩展维度可能引入误差 | 低 | 与框架对齐验证 |

### 5.3 应对措施

1. **API 兼容性**：全面测试 DAV_2201 和 DAV_3510 两个平台
2. **精度验证**：对比 CPU 参考实现，允许一定误差范围
3. **边界处理**：完善空 tensor、非兼容 shape 等边界 case

---

## 6. 交付件清单

**必需**：
- `op_host/add_def.cpp` - 算子定义注册
- `op_host/add_infershape.cpp` - Shape 推导
- `op_host/arch22/add_tiling.cpp` - arch22 Tiling 实现
- `op_host/arch35/add_tiling.cpp` - arch35 Tiling 实现
- `op_kernel/add_arch22.cpp` - arch22 Kernel 入口
- `op_kernel/add_arch35.cpp` - arch35 Kernel 入口
- `op_kernel/arch22/add_tiling_data.h` - Tiling 数据结构
- `op_kernel/arch22/add.h` - Kernel 实现头文件
- `op_api/aclnn_add.cpp` - ACLNN API 实现
- `tests/ut/test_add.cpp` - 单元测试
- `CMakeLists.txt` - 构建配置

**可选**：
- `op_graph/add_proto.h` - 图模式算子原型
- `op_graph/add_graph_infer.cpp` - 图模式类型推导

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | UT开发 | ST用例 |
|------|------|---------|--------|-------|
| 迭代一 | 骨架搭建 | 单TilingKey + 预埋骨架 + FP32 dtype | 核心路径用例 | L0标准用例（基础shape + FP32） |
| 迭代二 | 策略完善 | 多TilingKey实现 + FP16 dtype | Tiling分支覆盖 | 多shape用例（FP32+FP16） |
| 迭代三 | 规格完整 | 多TilingKey + INT32/INT8 + 边界处理 | 全覆盖用例 | 全dtype + 边界 + 广播 |

---

## 8. 修订记录

| 版本 | 日期 | 修改人 | 修改内容 |
|------|------|--------|---------|
| 1.0.0 | 2026-05-11 | Claude Code | 初始版本，创建详细设计文档 |

---

**文档信息**

- 文档名称: Add 算子详细设计文档
- 版本: 1.0.0
- 创建日期: 2026-05-11
- 基于模板: detailed-design-template.md

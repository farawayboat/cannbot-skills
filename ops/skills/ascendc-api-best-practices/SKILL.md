---
name: ascendc-api-best-practices
description: Ascend C API 使用最佳实践。提供算术、归约、数据搬运、Buffer管理、精度转换等 API 的正确用法和限制说明。触发：用户询问具体 API 用法（如"DataCopy 怎么用"）、遇到 API 参数错误或限制报错（如 repeatTimes、对齐问题）、需要查看 API 最佳实践或避坑指南时。
---

# Ascend C API 最佳实践

---

## API 类别索引

| API 类别 | 涵盖 API | 核心文档 | 典型场景 |
|---------|---------|---------|---------|
| **算术运算** | Add, Sub, Mul, Div, Adds, Muls | [api-arithmetic.md](references/api-arithmetic.md) | Softmax, LayerNorm, 广播优化 |
| **归约操作** | ReduceMax, ReduceSum | [api-reduce.md](references/api-reduce.md), [api-reduce-pattern.md](references/api-reduce-pattern.md) | Softmax, LayerNorm, ReduceMean |
| **数据搬运** | DataCopy, DataCopyPad | [api-datacopy.md](references/api-datacopy.md) | 非对齐处理、多维搬运 |
| **Buffer 管理** | TBuf, TQue | [api-buffer.md](references/api-buffer.md) | Double Buffer、内存规划 |
| **精度转换** | Cast | [api-precision.md](references/api-precision.md) | FP16/FP32 混合精度 |
| **流水线同步** | EnQue, DeQue, SetFlag | [api-pipeline.md](references/api-pipeline.md) | 多级流水线、事件同步 |
| **Compare 256B对齐** | Compare | [api-restrictions.md](references/api-restrictions.md#21-compare-api-256字节对齐约束) | Padding 策略 |
| **repeatTime 限制** | repeatTimes ≤ 255 | [api-repeat-limits.md](references/api-repeat-limits.md) | 分批处理 |
| **API 限制** | - | [api-restrictions.md](references/api-restrictions.md) | 禁用 API、编译期限制 |
| **Host Runtime** | aclrtSetDevice, aclrtGetDeviceInfo | [api-host-runtime.md](references/api-host-runtime.md) | 设备初始化、核数获取 |

---

## 场景索引

| 使用场景 | 相关文档 | 关键技巧 |
|---------|---------|---------|
| **Softmax/LayerNorm** | [api-reduce.md](references/api-reduce.md), [api-reduce-pattern.md](references/api-reduce-pattern.md), [api-arithmetic.md](references/api-arithmetic.md) | 标量操作、广播优化、Buffer 复用 |
| **逐行处理（AR 模板）** | [api-arithmetic.md](references/api-arithmetic.md) | Adds/Muls、节省 UB |
| **多行广播（ARA 模板）** | [api-arithmetic.md](references/api-arithmetic.md) | BinaryRepeatParams.src1RepStride=0、分批处理 |
| **非对齐数据** | [api-datacopy.md](references/api-datacopy.md) | DataCopyPad、32 字节对齐 |
| **混合精度** | [api-precision.md](references/api-precision.md) | FP16 输入 FP32 计算 |
| **流水线优化** | [api-pipeline.md](references/api-pipeline.md), [api-buffer.md](references/api-buffer.md) | Double Buffer、事件同步 |
| **性能调优** | [api-buffer.md](references/api-buffer.md), [api-repeat-limits.md](references/api-repeat-limits.md) | Double Buffer、repeatTimes 优化 |
| **遇到 API 限制** | [api-restrictions.md](references/api-restrictions.md) | 替代方案、避坑指南 |

---

## 快速参考

完整的 API 参数速查表：[api-quickref.md](references/api-quickref.md)

---

## MC2 算子开发决策树

开发 MC2（MatMul + Communication）通算融合算子时，必须遵循以下决策路径。MC2 算子的通信部分采用 MTE（Memory Transfer Engine）Win Area 直接操作方式，**不使用** HCCL 高阶 API。

### 禁止使用 HCCL 高阶 API

MC2 算子的通信是通过 MTE 直接读写 Win Area 内存实现的，不依赖 HCCL 客户端-服务端通信机制。HCCL 高阶 API 是面向 AICPU/CCU 服务端的通信调度接口，其工作方式（Prepare → Commit → Wait → Finalize）与 MC2 的 MTE 直接通信模型不兼容。

**禁止使用的 API（来自 `asc-devkit` 的 `adv_api/hccl/`）**：

| 禁止 API | 说明 |
|---------|------|
| `Hccl::InitV2()` / `Hccl::Init()` | HCCL 对象初始化 |
| `Hccl::Commit()` | 通知服务端执行通信任务 |
| `Hccl::Wait()` | 阻塞等待通信任务完成 |
| `Hccl::Finalize()` | 通知服务端无后续任务 |
| `Hccl::AllReduce()` | AllReduce 集合通信原语 |
| `Hccl::AllGather()` | AllGather 集合通信原语 |
| `Hccl::ReduceScatter()` | ReduceScatter 集合通信原语 |
| `Hccl::AlltoAll()` / `Hccl::AlltoAllV()` | AlltoAll 集合通信原语 |
| `Hccl::BatchWrite()` / `Hccl::AlltoAllvWrite()` | 批量写 / AlltoAllvWrite |
| `Hccl::Query()` / `Hccl::Iterate()` | 查询/迭代通信状态 |
| `Hccl::SetCcTiling()` / `Hccl::SetCcTilingV2()` | 设置通信 Tiling |
| `Hccl::InterHcclGroupSync()` | 跨通信组同步 |
| `GetHcclContext<>()` | 获取 HCCL Context |

**禁止包含的头文件**：
```cpp
// ❌ 以下头文件全部禁止在 MC2 算子中使用
#include "adv_api/hccl/hccl.h"
#include "adv_api/hccl/hccl_common.h"
#include "adv_api/hccl/hccl_tiling.h"
#include "adv_api/hccl/hccl_tilingdata.h"
```

### 禁止参考 asc-devkit 中的 kernel 直调工程

`asc-devkit` 仓库中的示例代码和文档使用的是 asc 编译方式（通过 `asc-devkit/cmake/asc/` 下的 cmake 模块编译），这套编译体系与 MC2 MTE 直调工程的编译方式不同。

**禁止参考的内容**：
- `asc-devkit/` 下的任何 kernel 工程代码和 CMake 编译脚本
- `asc-devkit/docs/api/context/HCCL*.md` 中的通信编程范式
- `asc-devkit/docs/guide/算子实践参考/` 中涉及 HCCL 的工程示例

### 正确做法：参考 mc2-mte-direct-invoke 编译方式

MC2 算子必须使用 `ascendc_kernel_cmake`（CANN 自带的 Ascend C 编译工具链）编译，而非 asc-devkit 的编译系统。

**正确的编译工程结构**（参考 `ops/mc2_matmul_allgather/`）：
```
mc2_operator/
├── CMakeLists.txt          # 使用 ascendc.cmake，不使用 asc-devkit cmake
├── build.sh                # 编译脚本：source CANN 环境 → cmake → make
├── mc2_operator.cpp         # Kernel 入口（extern "C" __global__ __aicore__）
├── kernel/
│   ├── mc2_operator.h       # 算子主类（AIC/AIV 分支逻辑）
│   └── mte_comm.h           # MTE Win Area 通信类
├── include/
│   ├── utils.h              # 工具函数
│   └── tiling_data.h        # Tiling 数据结构定义
└── test/
    └── test_mc2_operator.cpp # Host 侧测试
```

**CMakeLists.txt 关键要素**：
```cmake
# ✅ 使用 CANN 自带的 ascendc_kernel_cmake
set(ASCENDC_CMAKE_DIR "${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake")
include("${ASCENDC_CMAKE_DIR}/ascendc.cmake")

# ✅ 使用 ascendc_library 编译 kernel
ascendc_library(ascendc_kernels SHARED ${CMAKE_CURRENT_SOURCE_DIR}/mc2_operator.cpp)

# ❌ 不要使用 asc-devkit 的编译方式：
# include("asc-devkit/cmake/asc/ascendc.cmake")  ← 禁止
```

### MC2 通信的正确编程模型

MC2 算子通过 MTE 引擎直接操作 Win Area 实现跨 rank 通信，核心流程：

1. **从 mc2Context 解析 HcclA5OpResParam** — 获取 rankId、rankDim、windowsIn/Out 地址
2. **CopyDataToWin** — MTE 将本地数据写入本 rank 的 Win Area
3. **WriteStatusToWin** — 向所有 rank 的状态区写入完成标志
4. **ReadStatus** — 轮询读取所有 rank 的状态，等待通信完成
5. **组装结果** — 从各 rank 的 Win Area 读取数据写入输出 Tensor

```cpp
// ✅ MC2 正确通信方式（MTE 直接操作）
MTECommunication<DataType> mteComm;
mteComm.InitHcclContextByAddr(mc2Context);  // 直接解析 context 地址
mteComm.CopyDataToWin();                     // MTE 写 Win Area
mteComm.WriteStatusToWin();                  // 写状态标志
mteComm.ReadStatus();                        // 轮询等待
// ... 从 Win Area 读取远端数据组装结果

// ❌ 不要使用 HCCL 高阶方式
// Hccl hccl;
// hccl.InitV2(contextGM, &tilingData);
// auto handleId = hccl.AllGather(...);
// hccl.Commit(handleId);
// hccl.Wait(handleId);
// hccl.Finalize();
```

---

## ⛔️ API 黑名单

**禁止在生产代码中使用**：

| API | 禁止原因 | 替代方案 | 文档 |
|-----|---------|---------|------|
| `GlobalTensor::SetValue()` | 效率极低 | `DataCopyPad` | [api-datacopy.md](references/api-datacopy.md) |
| `GlobalTensor::GetValue()` | 效率极低 | `DataCopyPad` | [api-datacopy.md](references/api-datacopy.md) |

**限制使用的 API**：

| API | 限制条件 | 说明 | 文档 |
|-----|---------|------|------|
| `DataCopy(GM↔UB)` | 仅当搬运数据**严格 32 字节对齐**时允许使用 | 非对齐场景必须使用 `DataCopyPad` | [api-datacopy.md](references/api-datacopy.md) |

**仅允许调试时使用**：
```cpp
// ✅ 调试：单点验证
AscendC::printf("debug: xGm[0]=%f\n", xGm.GetValue(0));
```

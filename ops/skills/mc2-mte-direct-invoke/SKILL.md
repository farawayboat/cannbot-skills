---
name: mc2-mte-direct-invoke
description: MC2（Matrix Computation & Communication）MTE 通信 Kernel 直调算子开发模板，仅支持 Ascend 950（arch35/DAV_3510）。当用户需要开发 MC2 通算融合算子、MTE Win Area 通信算子、多卡通信+计算融合算子、AllGather/ReduceScatter/AllReduce + 计算的 Kernel 直调算子，或提及"MC2"、"MTE通信"、"Win Area"、"通算融合"、"多卡通信直调"、"HcclA5OpResParam"、"Mc2CcTilingConfig"时使用。注意：本 skill 用于 MTE 引擎直接读写 Win Area 的通信方式（SetCommEngine(3)），不使用 HCCL 高阶 API（Hccl 对象的 InitV2/AllGather/Wait 等），因为 HCCL 高阶 API 不支持 <<<>>> Kernel 直调。
---

# MC2 MTE 通信 Kernel 直调算子

## 概述

MC2（Matrix Computation & Communication）是 Ascend 平台上通信与计算融合的算子范式。本 skill 专注于 **MTE 引擎直接通信 + <<<>>> Kernel 直调** 的开发方式，区别于 HCCL 高阶 API 的通信方式。

### 两种通信方式的本质区别

| 维度 | HCCL 高阶 API | MTE 直接通信（本 skill） |
|------|--------------|------------------------|
| 通信控制 | `Hccl` 对象封装，调用 `AllGather`/`Wait` | MTE 引擎直接读写 Win Area |
| Kernel 启动 | 不支持 `<<<>>>` 直调 | 支持 `<<<>>>` 直调 |
| 编译方式 | bisheng (.asc) | CMake ascendc (.cpp) |
| 同步机制 | `Commit`/`Wait` 事件驱动 | 状态区轮询（自定义同步） |
| 适用场景 | 标准通算融合（A2/A3/950） | 需要精细控制通信流程的场景 |
| 平台 | A2/A3/950 | **仅 Ascend 950（arch35）** |

选择 MTE 直接通信的理由：需要对通信过程进行更精细的控制（自定义分块、错序访问、与任意 AIV 计算融合），或者算子不适合走 HCCL 的标准通信原语流程。

### 平台约束

- **仅支持 Ascend 950**（NPUArch::DAV_3510 / arch35）
- 需要 **多卡环境**（`npu_device_count > 1`）
- 依赖 HCCL/HCOM 库（链接 `hccl`、`hcomm`）
- 不支持 bisheng 编译，必须使用 CMake + ascendc 编译

### 当前能力与扩展规划

| 版本 | 计算核 | 通信方式 | 状态 |
|------|--------|---------|------|
| v1（当前） | 纯 AIV | MTE Win Area | 已支持 |
| v2（规划） | AIC Matmul + AIV MTE | MTE Win Area | 待扩展 |

## 使用方法

### 1. 复制参考工程

```bash
cp -r references/mte_allgather_abs <your_project_name>
cd <your_project_name>
```

### 2. 按 [MODIFY] 标记修改

搜索 `[MODIFY]` 标记，修改以下内容：

| 修改项 | 文件 | 说明 |
|--------|------|------|
| Op 类名 | `kernel/*.h` | `AllGatherAbsOp` → `<YourOp>` |
| 计算逻辑 | `kernel/all_gather_abs.h` | `Abs(absOut, xTmp, ...)` → 你的 AIV 计算 |
| Tiling 结构体 | `include/tiling_data.h` | `AllGatherAbsTilingInfo` 字段 |
| 核函数入口 | `all_gather_abs.cpp` | 函数名和参数 |
| Host 测试 | `test/test_*.cpp` | 数据生成、精度验证 |
| 构建配置 | `CMakeLists.txt` | 目标名 |
| 全局前缀 | 全部文件 | `AllGatherAbs` → `<YourOp>` |

### 3. 编译运行

```bash
export ASCEND_HOME_PATH=/path/to/cann
export RANK_TABLE_FILE=/path/to/ranktable.json
bash build.sh
bash run_multi_data_test.sh
```

### 4. 环境要求

MC2 算子需要多卡环境，验证前确认：
```bash
# 检查可用 NPU 数量，必须 > 1
npu-smi info -l | grep "Total Count"
# 或通过 ACL
python3 -c "import acl; acl.init(); print('NPU count:', acl.rt.get_device_count())"
```

## 核心知识

MC2 MTE 通信算子由三个层次构成，理解它们的关系是开发的关键：

```
┌─────────────────────────────────────────────────┐
│  Host 侧（test_*.cpp）                          │
│  1. HCCL 通信域初始化                            │
│  2. Mc2CcTilingConfig 配置 + GetTiling           │
│  3. HcclAllocComResourceByTiling → mc2Context    │
│  4. <<<>>> Kernel 启动                           │
├─────────────────────────────────────────────────┤
│  Kernel 入口（all_gather_abs.cpp）               │
│  - KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)│
│  - Op.Init() + Op.Process()                     │
│  - host 端 launch 函数 <<<blockDim, nullptr, stream>>> │
├─────────────────────────────────────────────────┤
│  Device 核心逻辑                                 │
│  ┌─────────────────┐  ┌─────────────────────┐   │
│  │ MTE 通信层       │  │ AIV 计算层           │   │
│  │ (mte_comm.h)    │  │ (all_gather_abs.h)  │   │
│  │ CopyDataToWin   │  │ ExecuteAllGatherAbs │   │
│  │ WriteStatusToWin│  │ Abs / 你的计算       │   │
│  │ ReadStatus      │  │                     │   │
│  └─────────────────┘  └─────────────────────┘   │
└─────────────────────────────────────────────────┘
```

### MTE Win Area 通信详解

MTE（Memory Transfer Engine）通信是利用 NPU 上的数据搬运引擎，通过**共享内存窗口（Win Area）**直接在 rank 间传输数据。详细机制参见 `references/mte_comm_guide.md`。

### Host 侧 Context 构造详解

MC2 算子的 Host 侧需要构造通信上下文，这是与普通算子最大的不同。详细流程参见 `references/host_context_guide.md`。

### Kernel 模板指南

开发新的 MC2 MTE 算子时，需要修改的代码位置和模式。详见 `references/kernel_template.md`。

## 与普通 Kernel 直调的关键差异

| 差异 | 普通算子 (add_kernel) | MC2 MTE 算子 |
|------|----------------------|-------------|
| 文件格式 | `.asc`（bisheng 编译） | `.cpp`（CMake ascendc 编译） |
| Kernel 参数 | `x, y, z, tiling` | `x, y, workspace, mc2Context, tiling` |
| 核类型 | `__vector__` 或 `__aicore__` | `__aicore__` + `KERNEL_TYPE_AIV_ONLY` |
| 多核切分 | Host 侧静态计算 | Tiling 传 aivNum，Kernel 内动态分配 |
| 同步 | Queue EnQue/DeQue | MTE 状态区轮询 + Queue |
| Host 初始化 | ACL 单设备 | HCCL 多 rank 通信域 |
| Tiling 结构 | 自定义字段 | `Mc2InitTiling` + `Mc2CcTiling` + 自定义 |
| 编译链接 | `tiling_api, register, platform` | `tiling_api, platform, hccl, hcomm` |

## 参考资源

| 资源 | 路径 | 说明 |
|------|------|------|
| 完整参考工程 | `references/mte_allgather_abs/` | AllGather+Abs 完整实现 |
| MTE 通信指南 | `references/mte_comm_guide.md` | Win Area 机制、状态同步 |
| Host Context 指南 | `references/host_context_guide.md` | 通信域初始化、context 构造 |
| Kernel 模板指南 | `references/kernel_template.md` | [MODIFY] 标记修改指南 |
| HCCL Tiling API | `asc-devkit/docs/api/context/HCCL-Tiling使用说明.md` | Mc2CcTilingConfig 用法 |
| HCCL 高阶 API | `asc-devkit/docs/api/context/HCCL使用说明.md` | 对比参考（本 skill 不使用） |
| 通算融合案例 | `asc-devkit/docs/guide/算子实践参考/SIMD算子实现/融合算子编程/通算融合/算子实现.md` | AllGatherMatmul 完整案例 |
| MC2 性能调优 | `asc-devkit/docs/guide/算子实践参考/优秀实践/MC-算子性能调优案例.md` | 切分策略与性能分析 |

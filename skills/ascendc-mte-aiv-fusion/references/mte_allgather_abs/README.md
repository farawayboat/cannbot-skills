# AllGather + Abs 通信-计算融合算子参考模板

## 简介

本模板展示 **MTE+AIV 通信-计算融合算子** 的实现方法，包含：
- **AllGather**：多 rank 数据聚合（MTE 通信）
- **Abs**：逐元素绝对值（AIV 计算）

**HCCL 依赖**：此算子需要 HCCL 集合通信库，**不支持 `.asc` 单文件格式**。

## 目录结构

```
all_gather_abs_kernel/
├── kernel/
│   ├── all_gather_abs.h    # [MODIFY] Kernel 实现主体
│   └── mte_comm.h          # MTE 通信封装
├── include/
│   ├── tiling_data.h       # [MODIFY] Tiling 数据结构
│   └── utils.h             # 工具函数
├── test/
│   └── test_all_gather_abs.cpp  # [MODIFY] Host 测试代码
├── all_gather_abs.cpp      # Kernel 入口（注册 Tiling）
├── CMakeLists.txt          # 构建配置
├── build.sh                # 编译脚本
├── run_multi_data_test.sh  # 多 rank 并行测试脚本
├── scripts/verify_precision.py  # 精度验证脚本
└── scripts/
    ├── gen_data.py         # 生成测试数据
    └── verify_result.py    # 结果验证
```

## 快速开始

### 1. 环境准备

```bash
# [REQUIRED] 加载 CANN 环境
source /path/to/cann/env/set_env.sh

# [REQUIRED] HCCL 配置
export RANK_TABLE_FILE=/path/to/ranktable.json
export HCCL_TOPO_FILE_PATH=/path/to/topo.json
```

### 2. 编译

```bash
bash build.sh
```

### 3. 运行（多 rank 并行）

```bash
# 生成测试数据（2 rank，每 rank 8 元素）
python scripts/gen_data.py --rank_size 2 --element_count 8

# 并行运行 2 个 rank
bash run_multi_data_test.sh 2
```

## 核心要点

### 1. MTE Win Area 初始化

```cpp
// [MODIFY] 初始化 HCCL 上下文
HcclCommInitClusterInfoConfig(hcclRootInfo, rankId, rankSize, &hcclComm);

// [MODIFY] 分配通信资源
HcclAllocComResourceByTiling(mc2Context, tilingData);
```

### 2. AllGather 通信

```cpp
// [MODIFY] 调用 AllGather
HcclAllGather(sendBuf, recvBuf, sendCount, dataType, hcclComm, stream);
```

### 3. Abs 计算

```cpp
// [MODIFY] 使用 AIV 计算 Abs
Abs(outputBuf, inputBuf, elementCount);
```

## 与普通算子的差异

| 特性 | 普通算子（如 Add） | 通信-计算融合算子 |
|------|-------------------|------------------|
| 文件格式 | `.asc` 单文件 | 多文件分离 |
| 依赖库 | tiling_api, platform | + hccl_v2, hcomm |
| 运行方式 | 单进程 | 多 rank 并行 |
| 头文件路径 | 默认 | + `$ASCEND_HOME_PATH/pkg_inc` |
| 调试难度 | 低 | 高（需多 rank 协调） |

## 创建新通信算子

1. 复制本模板到新目录
2. 修改 `kernel/*.h` 中的算子实现
3. 修改 `include/tiling_data.h` 中的 Tiling 参数
4. 修改 `test/test_*.cpp` 中的测试逻辑
5. 更新 `CMakeLists.txt` 中的目标名
6. 更新 `scripts/gen_data.py` 生成对应测试数据

## 参考资料

- [HCCL API 文档](https://www.hiascend.com/document/detail/zh/canncommercial/80RC2/apis/hccldevg/hccldevg_0001.html)
- [MTE+AIV 融合开发指南](/ascendc-mte-aiv-fusion skill)
- [原样例路径](../../teams/ascendc-kernel-dev-team/ops/all_gather_abs/)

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

### 2. 编译（可选）

`run_multi_data_test.sh` 会自动调用编译，此步骤仅用于单独验证编译是否正常：

```bash
bash build.sh
```

### 3. 运行（多 rank 并行）

脚本自动完成：编译 → 按数据量遍历 → 多 rank 并行执行 → 精度验证 → 汇总报告。

```bash
bash run_multi_data_test.sh
```

**可调参数**（在脚本顶部修改）：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `RANK_SIZE` | 4 | 参与通信的 rank 数 |
| `BLOCK_NUM` | 64 | 每 rank 使用的 AI Core block 数 |
| `TEST_DATA_LENS` | `(64 512 4K 16K 64K 256K 1M)` | 测试数据量列表（总元素数） |

**对齐约束**：
- 总数据量必须能被 `RANK_SIZE` 整除
- 每 rank 数据量必须 16 对齐（FP16），不满足的数据量会被自动跳过

**输出**：
- 各数据量结果归档至 `test_data/len_{N}/`
- 精度标准：FP16 atol=1e-3, rtol=5e-4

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


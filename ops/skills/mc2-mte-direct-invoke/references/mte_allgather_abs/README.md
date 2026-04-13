# AllGather + Abs 通信-计算融合算子参考模板

## 简介

本模板展示 MTE+AIV 通信-计算融合算子的实现：AllGather（MTE 通信）+ Abs（AIV 计算）。

**依赖**：HCCL 集合通信库。不支持 `.asc` 单文件格式，需 CMake 工程。

## 目录结构

```
mte_allgather_abs/
├── kernel/
│   ├── all_gather_abs.h    # [MODIFY] Op 类：Init + ExecuteAllGatherAbs + Process
│   └── mte_comm.h          # MTECommunication 类：Win area 传输 + 状态同步
├── include/
│   ├── tiling_data.h       # [MODIFY] Tiling 结构体：HcclA5OpResParam + TilingInfo
│   └── utils.h             # 辅助函数：CeilDiv, FloorAlign, SyncFunc 等
├── test/
│   └── test_all_gather_abs.cpp  # [MODIFY] Host 端测试：ACL/HCCL 初始化 + Kernel 启动
├── scripts/
│   └── verify_precision.py      # 精度验证（NPU vs CPU 参考）
├── all_gather_abs.cpp      # Kernel 入口：三函数结构（helper + kernel + launch）
├── CMakeLists.txt          # [MODIFY] 构建配置
├── build.sh                # 编译脚本
└── run_multi_data_test.sh  # 多数据量测试脚本
```

## 快速开始

### 1. 环境准备

```bash
export ASCEND_HOME_PATH=/path/to/cann
source ${ASCEND_HOME_PATH}/set_env.sh
export RANK_TABLE_FILE=/path/to/ranktable.json
```

### 2. 编译（可选）

`run_multi_data_test.sh` 会自动调用编译，此步骤仅用于单独验证编译是否正常：

```bash
bash build.sh
```

### 3. 运行多数据量测试

```bash
bash run_multi_data_test.sh
```

脚本参数（在脚本顶部修改）：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| RANK_SIZE | 4 | rank 数 |
| BLOCK_NUM | 64 | 每 rank AIV block 数 |
| TEST_DATA_LENS | 8种 | 覆盖对齐+非对齐场景 |

精度标准：FP16 atol=1e-3, rtol=5e-4

## 创建新算子

1. 复制本目录到新算子名
2. 修改 `kernel/*.h` 中 Op 类名和计算逻辑（将 `Abs` 替换为目标 AIV API）
3. 修改 `include/tiling_data.h` 中 Tiling 结构体名
4. 修改 `all_gather_abs.cpp` 中函数名
5. 修改 `test/test_*.cpp` 中测试逻辑
6. 更新 `CMakeLists.txt` 中目标名
7. 全局替换 `AllGatherAbs` → `XxxOp` 前缀

## 参考资料

- [HCCL API 文档](https://www.hiascend.com/document/detail/zh/canncommercial/80RC2/apis/hccldevg/hccldevg_0001.html)
- MTE+AIV 融合开发完整指南：参见本 skill 的 SKILL.md
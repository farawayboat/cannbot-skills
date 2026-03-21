# ReduceNansum 自定义算子

## 功能简介

ReduceNansum 是基于 Ascend C 开发的归约算子，对输入张量中非 NaN 的元素求和，NaN 值被忽略（视为 0）。支持全量归约（所有维度）和指定轴归约，支持动态 shape。

等价语义：`output = nansum(input, dim=axes, keepdim=keepdim)`

## 支持平台与数据类型

| 平台 | 支持数据类型 | 输出数据类型 |
|------|-------------|-------------|
| Ascend910B | fp32, fp16, bf16 | 与输入一致 |

说明：fp16/bf16 输入在 kernel 内部提升为 fp32 计算后再转回原类型，以保证精度。

## Tiling 策略

算子根据输入 shape 和归约维度自动选择最优分支：

| TilingKey | 场景 | 说明 |
|-----------|------|------|
| AR-Fullload | 全量归约，数据可全载入 UB | 小数据量，单次搬入完成计算 |
| AR-ColSplit | 全量归约，数据需分片处理 | 大数据量，按列分片多次搬入 |
| ARA-Fullload | 轴归约，数据可全载入 UB | 小规格轴归约 |
| ARA-RowSplit | 轴归约，数据需按行分片 | 大规格轴归约，按行分片处理 |

## 目录结构

```
reduce_nansum/
├── CMakeLists.txt              # 顶层构建配置
├── build.sh                    # 编译和测试入口脚本
├── op_host/                    # Host 端代码
│   ├── reduce_nansum_def.cpp           # 算子定义和注册
│   ├── reduce_nansum_infershape.cpp    # 输出 shape 推导
│   ├── arch32/
│   │   └── reduce_nansum_tiling.cpp    # Tiling 计算逻辑
│   └── CMakeLists.txt
├── op_kernel/                  # Kernel 端代码
│   ├── reduce_nansum_arch32.cpp        # Kernel 入口
│   ├── arch32/
│   │   ├── reduce_nansum.h             # Kernel 主类定义
│   │   ├── reduce_nansum_tiling_data.h # Tiling 数据结构
│   │   ├── reduce_nansum_tiling_key.h  # TilingKey 枚举
│   │   ├── reduce_nansum_ar_fullload.h # AR-Fullload 实现
│   │   ├── reduce_nansum_ar_colsplit.h # AR-ColSplit 实现
│   │   ├── reduce_nansum_ara_fullload.h# ARA-Fullload 实现
│   │   └── reduce_nansum_ara_rowsplit.h# ARA-RowSplit 实现
│   └── CMakeLists.txt
├── tests/
│   ├── ut/                     # 单元测试（Tiling 逻辑验证）
│   │   ├── test_reduce_nansum_tiling.cpp
│   │   ├── run.sh
│   │   └── CMakeLists.txt
│   └── st/                     # 系统测试（端到端 NPU 验证）
│       ├── test_aclnn_reduce_nansum.cpp
│       ├── testcases/          # CSV 格式测试用例
│       ├── run.sh
│       └── CMakeLists.txt
└── docs/                       # 文档
    ├── DEVELOPMENT_LOG.md      # 开发日志
    ├── REQUIREMENT_ANALYSIS.md # 需求分析
    ├── DETAILED_DESIGN.md      # 详细设计
    ├── reduce_nansum_TEST_DESIGN.md # 测试设计
    └── PERFORMANCE_REPORT.md   # 性能报告
```

## 编译方法

### 前置条件

- CANN 9.0.0 已安装，`ASCEND_HOME_PATH` 环境变量已设置
- Ascend910B NPU 可用（编译 kernel 二进制和运行测试时需要）

### 编译算子包

```bash
# 编译并生成算子安装包（需要 NPU 环境）
bash build.sh --pkg --soc=ascend910b -j8

# 安装算子包
./build/custom_opp_ubuntu_aarch64.run

# 清理构建产物
bash build.sh --make_clean
```

### 仅编译（不生成安装包）

```bash
bash build.sh --soc=ascend910b -j8
```

## 测试方法

### 运行全部测试

```bash
bash build.sh --pkg --soc=ascend910b --all
```

### 单独运行 UT

```bash
# 方式一：通过 build.sh
bash build.sh --pkg --soc=ascend910b --ut

# 方式二：直接运行
cd tests/ut && ./run.sh
```

UT 测试覆盖 Tiling 计算逻辑，验证各 TilingKey 分支的参数计算正确性。共 61 个用例。

### 单独运行 ST

```bash
# 方式一：通过 build.sh（需先安装算子包）
bash build.sh --pkg --soc=ascend910b --st

# 方式二：直接运行（需先安装算子包）
cd tests/st && ./run.sh
```

ST 测试为端到端测试，在真实 NPU 上执行算子并与 CPU Golden 结果比对。共 186 个用例，覆盖：
- 3 种数据类型（fp32, fp16, bf16）
- 4 个 TilingKey 分支
- 边界条件（空 tensor、单元素、极大 shape）
- 多轴归约、非连续内存、keepdim 场景

## 性能数据

测试环境：Ascend910B (910B3), CANN 9.0.0, msprof 采集

| 场景 | 典型 Shape | Kernel 耗时 | 主要瓶颈 |
|------|-----------|-------------|---------|
| AR-Fullload | (2048,) | 2~3 us | Scalar（硬件最小调度开销） |
| AR-ColSplit | (100000,) | 20~24 us | MTE2（内存带宽受限） |
| ARA-Fullload | (32,64) dim=[0] | 3~9 us | Scalar + MTE2 均衡 |
| ARA-RowSplit | (1000,128) dim=[0] | 17~25 us | MTE2（内存带宽受限） |

- 整体加权流水利用率：Vec 19.6%, Scalar 47.3%, MTE2 34.7%, Total 104.9%
- Total > 100% 表示流水线并行重叠有效

详细性能分析见 `docs/PERFORMANCE_REPORT.md`。

## 开发信息

- 开发周期：2026-03-18 ~ 2026-03-20
- 详细开发过程见 `docs/DEVELOPMENT_LOG.md`

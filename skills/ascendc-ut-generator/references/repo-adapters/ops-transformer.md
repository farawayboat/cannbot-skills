# ops-transformer 仓库适配器

## 仓库基本信息

| 信息项 | 值 |
|--------|---|
| 仓库名称 | ops-transformer |
| 算子类别 | attention, mc2 |
| 主要算子 | flash_attention_score, incre_flash_attention, fused_infer_attention_score, matmul_all_reduce, moe_distribute_combine |
| UT框架路径 | `ops-transformer/tests/ut/` |
| 编译系统 | CMake + bash build.sh |

## 目录结构

```
ops-transformer/
├── attention/                 # 注意力机制类（42个算子）
│   ├── flash_attention_score/
│   ├── flash_attention_score_grad/
│   ├── incre_flash_attention/
│   ├── fused_infer_attention_score/
│   ├── lightning_indexer/
│   ├── lightning_indexer_grad/
│   ├── block_sparse_attention/
│   ├── nsa_compress_attention/
│   ├── mla_preprocess/
│   ├── mla_prolog/
│   ├── gather_pa_kv_cache/
│   └── ...
├── mc2/                      # 分布式通信类（35个算子）
│   ├── all_gather_matmul/
│   ├── all_gather_matmul_v2/
│   ├── allto_all_matmul/
│   ├── matmul_all_reduce/
│   ├── matmul_reduce_scatter/
│   ├── moe_distribute_combine/
│   ├── moe_distribute_dispatch/
│   ├── distribute_barrier/
│   ├── quant_all_reduce/
│   ├── quant_reduce_scatter/
│   └── ...
├── 3rd/                      # 第三方依赖
├── torch_extension/          # PyTorch 扩展
├── scripts/                  # 脚本工具
└── tests/                    # 公共测试框架
    └── ut/
        ├── framework_normal/    # 普通测试框架
        │   ├── common/
        │   ├── op_api/
        │   ├── op_host/
        │   └── op_kernel/
        └── framework_special/   # 特殊测试框架
            ├── stubs/
            └── utils/
```

## UT 目录结构模式

> **通用模式**（标准目录结构、CMake 模板、编译命令）见 [ut-directory-patterns.md](ut-directory-patterns.md)，以下为 ops-transformer 特有模式。

### 模式一：完整三层目录

```
ops-transformer/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_api/                    # API层
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                   # Host层（通常必须有）
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   ├── arch32/                # 芯片架构目录（部分算子）
│   │   └── test_<op>.cpp
│   └── arch35/                # 芯片架构目录（部分算子）
│       └── test_<op>.cpp
└── op_kernel/                 # Kernel层（部分算子支持）
    ├── CMakeLists.txt
    ├── test_<op>.cpp
    └── <op>_tiling_def.h      # Tiling 定义头文件
```

### 模式二：op_api 嵌套在 op_host 下

```
ops-transformer/<category>/<op>/tests/ut/
├── CMakeLists.txt
└── op_host/                   # Host层
    ├── CMakeLists.txt
    ├── test_<op>_tiling.cpp
    ├── test_<op>_infershape.cpp
    ├── arch32/                # 芯片架构目录
    ├── arch35/                # 芯片架构目录
    └── op_api/                # API层嵌套于此
        ├── CMakeLists.txt
        └── test_aclnn_<op>.cpp
```

### 模式三：仅 op_host（简单算子）

```
ops-transformer/<category>/<op>/tests/ut/
├── CMakeLists.txt
└── op_host/                   # 仅 Host层
    ├── CMakeLists.txt
    └── test_<op>_infershape.cpp
```

### 模式四：带 op_kernel 和数据目录

```
ops-transformer/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_api/
│   └── ...
├── op_host/
│   └── ...
└── op_kernel/                 # Kernel层
    ├── CMakeLists.txt
    ├── <op>_data/              # 测试数据目录
    │   └── *.bin
    ├── <op>_tiling_def.h      # Tiling 定义头文件
    └── test_<op>.cpp
```

## 编译命令

> 通用编译命令见 [common-build-commands.md](../build/common-build-commands.md)，以下为 ops-transformer 特有命令

```bash
# 编译单个算子
bash build.sh -u --soc=ascend910b --ops=<op_name>

# 禁用 ASAN（某些算子需要）
bash build.sh -u --soc=ascend910b --ops=<op_name> --disable_asan

# 运行示例
bash build.sh --run_example flash_attention_score eager --soc=ascend910b
```

## SoC 版本

| SoC 版本 | 芯片型号 | 架构目录 | 说明 |
|----------|----------|----------|------|
| ascend910b | Ascend910B | arch32 | Atlas A2 训练芯片 |
| ascend910_93 | Ascend910_93 | arch32 | Atlas A3 训练芯片 |
| ascend950 | Ascend950PR/Ascend950DT | arch35 | 推理芯片 |
| ascend310p | Ascend310P | - | Atlas Inference 推理芯片 |
| kirinx90 | Kirin X90 | - | 边缘推理芯片 |
| kirin9030 | Kirin 9030 | - | 边缘推理芯片 |
| mc62cm12a | MC62CM12A | - | 特殊芯片 |

## 层级支持统计

| 层级 | 数量 | 说明 |
|------|------|------|
| op_host | 96个算子 | 通常必须有 |
| op_api | 30个算子 | 嵌套在 op_host 下 |
| op_kernel | 77个算子 | AscendC Kernel |
| op_graph | 1个算子 | Graph 层 |

### 各类别算子分布

| 类别 | 算子数量 | 代表算子 |
|------|----------|----------|
| attention | 42 | flash_attention_score, incre_flash_attention, fused_infer_attention_score |
| mc2 | 35 | all_gather_matmul, matmul_all_reduce, moe_distribute_combine |

## 特殊情况

### 注意力算子（Attention 类）

注意力算子是 Transformer 模型的核心，具有以下特点：
- 复杂的 Tiling 逻辑
- 多种变体版本（v2, v3 等）
- 支持多种注意力模式（flash、incremental、sparse 等）

主要注意力算子：
- **flash_attention_score** - Flash Attention 得分计算
- **flash_attention_score_grad** - Flash Attention 梯度计算
- **incre_flash_attention** - 增量 Flash Attention
- **fused_infer_attention_score** - 融合推理注意力得分
- **block_sparse_attention** - 块稀疏注意力
- **nsa_compress_attention** - NSA 压缩注意力
- **mla_preprocess/mla_prolog** - MLA 预处理

### 分布式通信算子（MC2 类）

MC2 类算子用于分布式训练和推理，具有以下特点：
- 支持多节点通信
- 融合矩阵乘法和通信操作
- 量化和稀疏支持

主要 MC2 算子：
- **all_gather_matmul** - All-Gather + MatMul 融合
- **matmul_all_reduce** - MatMul + All-Reduce 融合
- **matmul_reduce_scatter** - MatMul + Reduce-Scatter 融合
- **moe_distribute_combine** - MoE 分布式组合
- **moe_distribute_dispatch** - MoE 分布式调度
- **quant_all_reduce** - 量化 All-Reduce
- **distribute_barrier** - 分布式屏障

### 架构目录（arch32/arch35）

部分算子根据芯片架构有不同的实现：
- **arch32** - 用于 ascend910b, ascend910_93 等训练芯片
- **arch35** - 用于 ascend950 等推理芯片

有 arch32 目录的算子示例：
- flash_attention_score
- matmul_all_reduce
- moe_distribute_combine_v2

### op_kernel 层特点

ops-transformer 的 op_kernel 层较为丰富（77个算子），特点：
- 包含 Tiling 定义头文件（`*_tiling_def.h`）
- 可能包含测试数据目录（`*_data/`）
- 支持 RAC（Remote Access Channel）服务器

### op_api 嵌套情况

ops-transformer 中 op_api 通常嵌套在 op_host 目录下，不独立存在。

## 参考实现

| 算子 | 复杂度 | UT 完整性 | 说明 |
|------|--------|----------|------|
| **incre_flash_attention** | ⭐⭐ 中等 | ✅ op_host | 增量注意力，仅有 op_host |
| **flash_attention_score** | ⭐⭐⭐ 复杂 | ✅ op_host + op_api | Flash Attention，有 arch32/arch35 |
| **fused_infer_attention_score** | ⭐⭐⭐ 复杂 | ✅ op_host + op_kernel | 融合推理注意力，有 op_kernel |
| **matmul_all_reduce** | ⭐⭐⭐ 复杂 | ✅ op_host + op_api + op_kernel | 分布式通信，完整三层 |
| **moe_distribute_combine** | ⭐⭐⭐ 复杂 | ✅ op_host + op_api + op_kernel | MoE 分布式，有 arch32 |

## 覆盖率路径

> 覆盖率提取通用方法见 [coverage-extraction-guide.md](../coverage-enhancement/coverage-extraction-guide.md)

```bash
cd ops-transformer/build/tests/ut/cov_report/cpp_utest
lcov --extract ops.info_filtered \
    "*/<category>/<op>/op_api/*" \
    "*/<category>/<op>/op_host/*" \
    "*/<category>/<op>/op_kernel/*" \
    -o /tmp/<op>_cov.info
lcov --summary /tmp/<op>_cov.info
```

**注意**：ops-transformer 有 `arch32/` 和 `arch35/` 架构目录，覆盖率提取时需根据实际目录结构添加路径。

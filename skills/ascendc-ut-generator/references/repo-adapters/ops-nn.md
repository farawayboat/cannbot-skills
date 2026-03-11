# ops-nn 仓库适配器

## 仓库基本信息

| 信息项 | 值 |
|--------|---|
| 仓库名称 | ops-nn |
| 算子类别 | activation, conv, matmul, norm, pooling, loss, quant, index, foreach, control, hash, rnn, optim, vfusion, experimental |
| 主要算子 | relu, sigmoid, gelu, conv2d_v2, matmul, batch_norm, max_pool, cross_entropy_loss, softmax |
| UT框架路径 | `ops-nn/tests/ut/` |
| 编译系统 | CMake + bash build.sh |

## 目录结构

```
ops-nn/
├── activation/              # 激活函数类（64个算子）
│   ├── relu/
│   ├── sigmoid/
│   ├── gelu/
│   ├── fast_gelu/
│   ├── softmax_v2/
│   └── ...
├── conv/                    # 卷积类（14个算子）
│   ├── conv2d_v2/
│   ├── conv3d_v2/
│   ├── deformable_conv2d/
│   └── ...
├── matmul/                  # 矩阵乘法类（33个算子）
│   ├── mat_mul_v3/
│   ├── gemm/
│   ├── batch_mat_mul_v3/
│   └── ...
├── norm/                    # 归一化类（56个算子）
│   ├── batch_norm_v3/
│   ├── layer_norm_v3/
│   ├── group_norm/
│   ├── rms_norm/
│   └── ...
├── pooling/                 # 池化类（21个算子）
│   ├── max_pool_v2/
│   ├── adaptive_avg_pool3d/
│   └── ...
├── loss/                    # 损失函数类（29个算子）
│   ├── cross_entropy_loss/
│   ├── mse_loss/
│   ├── nll_loss/
│   └── ...
├── quant/                   # 量化类（24个算子）
│   ├── ascend_quant/
│   ├── dynamic_quant/
│   └── ...
├── index/                   # 索引操作类（52个算子）
│   ├── scatter_nd/
│   ├── gather_v2/
│   ├── embedding_bag/
│   └── ...
├── foreach/                 # 批量操作类（60个算子）
│   ├── foreach_add/
│   ├── foreach_mul/
│   └── ...
├── control/                 # 控制流类（7个算子）
│   ├── identity/
│   ├── assert/
│   └── ...
├── hash/                    # 哈希表类（6个算子）
│   ├── embedding_hash_table_lookup_or_insert/
│   └── ...
├── rnn/                     # RNN类（8个算子）
│   ├── dynamic_rnn/
│   ├── bidirection_lstm/
│   └── ...
├── optim/                   # 优化器类（14个算子）
│   ├── apply_adam_w/
│   ├── apply_momentum/
│   └── ...
├── vfusion/                 # 融合算子类（7个算子）
│   ├── modulate/
│   ├── multi_scale_deformable_attn_function/
│   └── ...
├── experimental/            # 实验性算子（按类别组织）
│   ├── activation/
│   ├── norm/
│   ├── conv/
│   └── ...
└── tests/                   # 公共测试框架
    └── ut/
        ├── common/          # 公共测试工具
        ├── op_api/          # API 层公共框架
        ├── op_host/         # Host 层公共框架
        ├── op_kernel/       # Kernel 层公共框架
        ├── op_kernel_aicpu/ # AICPU Kernel 公共框架
        └── op_graph/        # Graph 层公共框架
```

## UT 目录结构模式

> **通用模式**（标准目录结构、CMake 模板、编译命令）见 [ut-directory-patterns.md](ut-directory-patterns.md)，以下为 ops-nn 特有模式。

### 模式一：独立三层目录（常见）

```
ops-nn/<category>/<op>/tests/ut/
├── op_api/                    # API层
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                   # Host层（通常必须有）
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   └── arch35/                # 芯片架构目录（如需要）
└── op_kernel/                 # Kernel层（部分算子支持）
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

### 模式二：仅 op_host + op_kernel

```
ops-nn/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_host/                   # Host层
│   ├── CMakeLists.txt
│   └── test_<op>_infershape.cpp
└── op_kernel/                 # Kernel层
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

### 模式三：复杂 Tiling 算子（如 conv2d_v2）

```
ops-nn/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_tiling/                 # Tiling层（复杂算子专用）
│   ├── CMakeLists.txt
│   ├── test_<op>_ascendc_tiling.cpp
│   ├── test_<op>_ascendc_cases_tiling.cpp
│   └── test_<op>_ascendc_utils_tiling.h
└── op_kernel/                 # Kernel层
    ├── CMakeLists.txt
    ├── test_<op>.cpp
    └── <op>_tiling_def.h
```

### 模式四：仅 op_host（简单算子）

```
ops-nn/<category>/<op>/tests/ut/
├── CMakeLists.txt
└── op_host/                   # 仅 Host层
    ├── CMakeLists.txt
    └── test_<op>_infershape.cpp
```

### 模式五：op_api 嵌套在算子源码的 op_host 下

> **注意**：此模式描述的是**算子源码目录结构**，非 UT 目录结构。UT 目录应独立创建于 `tests/ut/` 下，但了解源码结构有助于确定 op_api 层是否存在。

```
ops-nn/<category>/<op>/
├── op_host/
│   ├── <op>.cpp               # 算子实现
│   ├── <op>.h
│   └── op_api/                # API层嵌套于此
│       ├── aclnn_<op>.cpp
│       └── aclnn_<op>.h
└── tests/ut/                  # UT 目录独立
```

## 编译命令

> 通用编译命令见 [common-build-commands.md](../build/common-build-commands.md)，以下为 ops-nn 特有命令

```bash
# 编译单个算子的 UT
bash build.sh -u --soc=ascend910b --ops=<op_name>

# 按层测试
bash build.sh --ophost_test --soc=ascend910b --ops=<op_name>
bash build.sh --opapi_test --soc=ascend910b --ops=<op_name>
bash build.sh --opkernel_test --soc=ascend910b --ops=<op_name>
bash build.sh --opgraph_test --soc=ascend910b --ops=<op_name>

# 运行示例
bash build.sh --run_example mat_mul_v3 eager --soc=ascend910b
```

## SoC 版本

| SoC 版本 | 芯片型号 | 架构代码 |
|----------|----------|----------|
| ascend910b | Ascend910B | 2201 |
| ascend910_93 | Ascend910_93 | 2201 |
| ascend950 | Ascend950DT | 3510 |
| ascend310b | Ascend310B | 3002 |
| ascend310p | Ascend310P | 2002 |
| ascend910 | Ascend910 | 1001 |
| mc62cm12a | MC62CM12A | 5102 |

## 层级支持统计

| 层级 | 数量 | 说明 |
|------|------|------|
| op_host | 362个算子 | 通常必须有 |
| op_api | 72个算子 | API 层 UT |
| op_kernel | 204个算子 | AscendC Kernel |
| op_kernel_aicpu | 2个算子 | AICPU Kernel |
| op_tiling | 2个算子 | 复杂 Tiling（conv2d_v2, conv3d_v2） |
| op_graph | 4个算子 | Graph 层 |

### 各类别算子分布

| 类别 | 算子数量 | 代表算子 |
|------|----------|----------|
| activation | 64 | relu, sigmoid, gelu, softmax |
| norm | 56 | batch_norm, layer_norm, group_norm, rms_norm |
| index | 52 | scatter, gather, embedding |
| foreach | 60 | foreach_add, foreach_mul, foreach_zero |
| matmul | 33 | matmul, gemm, batch_matmul |
| loss | 29 | cross_entropy_loss, mse_loss, nll_loss |
| pooling | 21 | max_pool, avg_pool, adaptive_pool |
| quant | 24 | ascend_quant, dynamic_quant |
| optim | 14 | apply_adam_w, apply_momentum |
| conv | 14 | conv2d_v2, conv3d_v2, deformable_conv2d |
| rnn | 8 | dynamic_rnn, bidirection_lstm |
| vfusion | 7 | modulate, multi_scale_deformable_attn |
| control | 7 | identity, assert, shape |
| hash | 6 | embedding_hash_table_* |

## 特殊情况

### 具有 op_tiling 层的算子

以下2个复杂卷积算子有独立的 op_tiling 层：
- **conv2d_v2** - 2D 卷积，Tiling 逻辑复杂
- **conv3d_v2** - 3D 卷积，Tiling 逻辑复杂

### 无 op_host 的算子

部分 AICPU 类型算子可能没有 op_host UT，需要通过 op_kernel_aicpu 测试。

### op_api 嵌套情况

有 172 个算子的 op_api 目录嵌套在算子源码的 op_host 目录下（非 tests/ut 目录），UT 目录通常独立创建。

### Experimental 算子

experimental/ 目录下包含实验性算子，按类别组织：
- experimental/activation/
- experimental/norm/
- experimental/conv/
- experimental/foreach/
- 等等

编译时需要使用 `--experimental` 参数：
```bash
bash build.sh --pkg --experimental --soc=ascend910b --ops=${experimental_op}
```

## 参考实现

| 算子 | 复杂度 | UT 完整性 | 说明 |
|------|--------|----------|------|
| **relu** | ⭐ 简单 | ✅ op_api + op_host | 单输入激活函数，适合入门 |
| **sigmoid** | ⭐ 简单 | ✅ op_api + op_host | 单输入激活函数 |
| **gelu** | ⭐ 简单 | ✅ op_api + op_host | 单输入激活函数 |
| **max_pool_v2** | ⭐⭐ 中等 | ✅ op_host | 池化操作，有 infershape |
| **layer_norm_v3** | ⭐⭐ 中等 | ✅ op_host | 归一化操作 |
| **batch_norm_v3** | ⭐⭐ 中等 | ✅ op_host + op_kernel | 归一化，有 kernel 实现 |
| **mat_mul_v3** | ⭐⭐⭐ 复杂 | ✅ op_host + op_kernel | 矩阵乘法，有 kernel |
| **conv2d_v2** | ⭐⭐⭐⭐ 最复杂 | ✅ op_tiling + op_kernel | 2D卷积，独立 tiling 层 |
| **conv3d_v2** | ⭐⭐⭐⭐ 最复杂 | ✅ op_tiling + op_kernel | 3D卷积，独立 tiling 层 |

## 覆盖率路径

> 覆盖率提取通用方法见 [coverage-extraction-guide.md](../coverage-enhancement/coverage-extraction-guide.md)

```bash
cd ops-nn/build/tests/ut/cov_report/cpp_utest
lcov --extract ops.info_filtered \
    "*/<category>/<op>/op_api/*" \
    "*/<category>/<op>/op_host/*" \
    "*/<category>/<op>/op_kernel/*" \
    "*/<category>/<op>/op_tiling/*" \
    -o /tmp/<op>_cov.info
lcov --summary /tmp/<op>_cov.info
```

**注意**：conv2d_v2、conv3d_v2 有独立的 `op_tiling` 层，需额外添加路径。

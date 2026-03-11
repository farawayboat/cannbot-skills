# ops-math 仓库适配器

## 仓库基本信息

| 信息项 | 值 |
|--------|---|
| 仓库名称 | ops-math |
| 算子类别 | math, random, conversion, experimental |
| 主要算子 | abs, add, mul, softmax, matmul, sin, cos, exp, log, sqrt |
| UT框架路径 | `ops-math/tests/ut/` |
| 编译系统 | CMake + bash build.sh |

## 目录结构

```
ops-math/
├── math/                    # 主类别：数学算子
│   ├── abs/
│   ├── add/
│   ├── mul/
│   └── ...
├── random/                  # 随机数算子
├── conversion/              # 类型转换算子
├── experimental/            # 实验性算子
│   └── math/
└── tests/                   # 公共测试框架
    └── ut/
```

## UT 目录结构模式

> **通用模式**（标准目录结构、CMake 模板、编译命令）见 [ut-directory-patterns.md](ut-directory-patterns.md)，以下为 ops-math 特有模式。

### 模式一：独立三层目录（推荐）

```
ops-math/<category>/<op>/tests/ut/
├── op_api/                    # API层（仅当支持时创建）
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                   # Host层（通常必须有）
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   └── arch35/                # 芯片架构目录（如需要）
└── op_kernel/                 # Kernel层（仅当支持时创建）
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

### 模式二：op_api嵌套在op_host下

```
ops-math/<category>/<op>/tests/ut/
├── op_host/
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   └── op_api/                # API层嵌套于此
│       ├── CMakeLists.txt
│       └── test_aclnn_<op>.cpp
└── op_kernel/
```

## 编译命令

> 通用编译命令见 [common-build-commands.md](../build/common-build-commands.md)，以下为 ops-math 特有命令

```bash
# 编译单个算子的 UT
bash build.sh -u --soc=ascend910b --ops=<op_name>

# 启用覆盖率
bash build.sh -u --soc=ascend910b --ops=<op_name> --cov

# 按层测试
bash build.sh --ophost_test --soc=ascend910b --ops=<op_name>
bash build.sh --opapi_test --soc=ascend910b --ops=<op_name>
bash build.sh --opkernel_test --soc=ascend910b --ops=<op_name>
```

## SoC 版本

| SoC 版本 | 芯片型号 | 架构目录 |
|----------|----------|----------|
| ascend910b | Ascend910B | arch32 |
| ascend910_93 | Ascend910_93 | arch32 |
| ascend950 | Ascend950DT | arch35 |
| ascend910pr | Ascend910PR | arch35 |

---

## 层级支持统计

| 层级 | 数量 | 说明 |
|------|------|------|
| op_host | 153个 | 通常必须有 |
| op_api | 143个 | 85个独立 + 58个嵌套 |
| op_kernel | 27个 | AscendC Kernel |
| op_kernel_aicpu | 19个 | AICPU Kernel |

---

## 特殊情况

### 无 op_host 的算子（AICPU类型）

以下18个算子可能没有 op_host UT：
`accumulate_nv2, acosh, acos, atan, cdist_grad, cross, inv_grad, is_close, kl_div_v2, left_shift, logical_not, logspace, reduce_all, reduce_any, round, search_sorted, sinh, triangular_solve`

---

## 参考实现

| 算子 | 复杂度 | UT 完整性 | 说明 |
|------|--------|----------|------|
| **abs** | ⭐ 简单 | ✅ op_api + op_host | 单输入，适合入门 |
| **add** | ⭐ 简单 | ✅ op_api + op_host + op_kernel | 双输入，有 op_kernel |
| **mul** | ⭐ 简单 | ✅ op_api + op_host | 双输入，广播类 |
| **matmul** | ⭐⭐⭐ 复杂 | ✅ op_api + op_host + op_kernel | 复杂 Tiling |

---

## 覆盖率路径

> 覆盖率提取通用方法见 [coverage-extraction-guide.md](../coverage-enhancement/coverage-extraction-guide.md)

```bash
cd ops-math/build/tests/ut/cov_report/cpp_utest
lcov --extract ops.info_filtered \
    "*/math/<op>/op_api/*" \
    "*/math/<op>/op_host/*" \
    "*/math/<op>/op_kernel/*" \
    -o /tmp/<op>_cov.info
lcov --summary /tmp/<op>_cov.info
```

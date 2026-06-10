# quant_matmul_gelu_example 算子 UT 测试

## 概述

单元测试（UT）验证 Tiling、InferShape 和 op_api 逻辑，在 CPU 环境运行，无需 NPU。

## 快速开始

```bash
./run.sh                    # 一键运行所有测试
./run.sh --ophost           # 仅运行 op_host 测试
./run.sh --opapi            # 仅运行 op_api 测试
cd ../../ && bash build.sh --soc=ascend950 -u  # 从根目录运行
```

## 目录结构

```
tests/ut/
├── CMakeLists.txt
├── run.sh
├── cmake/BuildGoogleTest.cmake
├── common/
├── op_host/
│   ├── test_quant_matmul_gelu_example_tiling.cpp
│   └── test_quant_matmul_gelu_example_infershape.cpp
└── op_api/
    ├── test_quant_matmul_gelu_example.cpp
    ├── test_aclnn_quant_matmul_gelu_example.cpp
    └── test_utils.h (支持 BF16)
```

## 测试覆盖

### op_host 测试
- Tiling 逻辑：M/N/K 形状 / Blaze SWAT 引擎 / Ascend950 平台
- InferShape 逻辑：5 输入形状推导 / M/N >= 16 约束

### op_api 测试
- l0op::QuantMatmulGeluExample：nullptr 检查
- aclnnQuantMatmulGeluExample：nullptr / dtype mismatch（INT8/BF16/FLOAT 校验）

## 注意事项

本算子仅支持 Ascend950 (DAV_3510)，UT 默认 SOC_VERSION=Ascend950。
Blaze tiling 引擎需要从 op_kernel/arch35/include 和 arch35/common 引入头文件。
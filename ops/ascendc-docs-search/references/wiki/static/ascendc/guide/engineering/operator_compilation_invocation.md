---
title: 算子编译打包与调用实战
ID: wiki_static_ascendc_guide_engineering_operator_compilation_invocation
tags: [engineering, compilation, aclnn, aclop, static-library, deployment, kernel-call]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/00_compilation/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/00_compilation/custom_op/README.md lines 1-100", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/00_compilation/static_aclnn_invocation/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/01_invocation/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/01_invocation/aclnn_invocation/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/01_invocation/aclop_invocation/README.md lines 1-40"]
created: 2026-06-03
updated: 2026-06-03
---

# 算子编译打包与调用实战

本页面介绍自定义算子的编译打包部署、静态库链接、aclnn/aclop 两类调用方式。

## 自定义算子工程编译

**目录结构**：
```
op_host/     ← Host侧Tiling实现（add_custom_host.cpp、tiling.cpp）
op_kernel/   ← Kernel侧算子实现（add_custom_kernel.cpp）
framework/   ← 框架适配插件（onnx_plugin、tf_plugin）
CMakeLists.txt
```

**编译打包部署流程**：
```bash
mkdir -p build && cd build
cmake .. && make -j binary package
./custom_opp_*.run    # 部署到CANN环境
```

**三种 Add 算子实现**：
- **Add**：标准 CopyIn→Compute→CopyOut 流水，2个 Tiling 参数（totalLength、tileNum）
- **AddCustomTemplate**：Tiling 模板编程，5个模板参数替代 TilingKey（D_T_X/Y/Z、TILE_NUM、IS_SPLIT）
- **AddCustomTilingSink**：Tiling 下沉到 Device 侧，KERNEL_TASK_TYPE_DEFAULT + DEVICE_IMPL_OP_OPTILING 注册

**LeakyRelu 算子**：3个 Tiling 参数（totalLength、tileNum、negativeSlope）

## 静态库链接与 aclnn 执行

将自定义算子编译为静态库，通过 aclnn 方式执行。

**op 目录**：编译生成静态库 `./build/customize-install/lib/lib${package_name}.a`
**app 目录**：通过 `find_package(${package_name})` 引入静态库，编译 main.cpp 生成 `execute_add_op`，调用 aclnnAddCustom。

```bash
mkdir -p build; cd build
cmake .. && make -j
./execute_add_op
```

## aclnn 两阶段调用

aclnn 单算子 API 调用，无需离线模型转换，直接调用接口。

**核心流程**：
1. 创建输入/输出 `aclTensor`，准备 Device 侧数据
2. 调用 `aclnnAddCustomGetWorkspaceSize` 获取 workspace 大小
3. 申请 Device 内存
4. 调用 `aclnnAddCustom` 执行计算
5. `aclrtSynchronizeStream` 同步
6. 将结果拷回 Host 侧验证

## aclop 单算子模型调用

aclop 通过离线模型执行算子，需先用 `atc --singleop` 生成离线模型。

**核心流程**：
1. `atc --singleop=add_custom.json --output=. --soc_version=${soc_version}` 生成离线模型
2. `aclCreateTensorDesc` + `aclCreateDataBuffer` 创建输入/输出描述
3. `aclopSetModelDir` 指定模型目录
4. `aclopExecuteV2` 执行算子计算
5. `aclrtSynchronizeStream` 同步
6. 结果拷回 Host 侧验证

**soc_version 获取**：`npu-smi info` 查询 Name 信息（如 Name=xxxyy → Ascendxxxyy）。950PR/A3 产品需 `npu-smi info -t board -i <id> -c <chip_id>` 获取 ChipName_NPUName。

## 调用方式对比

| 方式 | 前置步骤 | 接口类型 | 适用场景 |
|---|---|---|---|
| <<<>>> 直调 | 编译即可 | 内核调用符 | 开发调试 |
| aclnn | 编译+部署 | 两阶段API | 生产部署（推荐） |
| aclop | 编译+atc转换+部署 | 离线模型 | 模式执行 |

## 交叉引用

- HelloWorld直调：[[wiki/static/ascendc/guide/practice/hello_world_kernel_call.md]]
- 工程结构：[[wiki/static/ascendc/guide/engineering/project_structure.md]]
- API开发流程：[[wiki/static/ascendc/guide/engineering/api_development_workflow.md]]
- 框架适配实操：[[wiki/static/ascendc/guide/engineering/framework_integration.md]]
- Tiling模板编程实战：[[wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/00_compilation/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/00_compilation/custom_op/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/00_compilation/static_aclnn_invocation/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/01_invocation/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/01_invocation/aclnn_invocation/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/01_invocation/aclop_invocation/README.md]]
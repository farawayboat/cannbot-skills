---
title: 框架适配实操：PyTorch/TensorFlow/ONNX
ID: wiki_static_ascendc_guide_engineering_framework_integration
tags: [engineering, framework, pytorch, tensorflow, onnx, pybind, torch-library]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/pybind/README.md lines 1-60", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/torch_library/README.md lines 1-60", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/01_tensorflow/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/02_onnx/README.md lines 1-10"]
created: 2026-06-03
updated: 2026-06-03
---

# 框架适配实操：PyTorch/TensorFlow/ONNX

本页面介绍 AscendC 自定义算子在三大框架中的集成部署方法。

## PyTorch 适配

两种注册机制：

### pybind11 注册

通过 pybind11 将 C++ 函数封装为 Python 模块：

```c++
PYBIND11_MODULE(ascendc_ops, m) {
    m.def("ascendc_add", &ascendc_ops::ascendc_add, "");
}
```

在 `ascendc_add` 中通过 `c10_npu::getCurrentNPUStream()` 获取 NPU 流，<<<>>> 调用 kernel。

Python 调用：`import ascendc_ops; ascendc_ops.ascendc_add(x, y)`。

**前置依赖**：安装 PyTorch + torch-npu + `pip3 install pybind11 expecttest`。

### torch.library 注册

PyTorch 官方算子注册机制，更规范的集成方式：

```c++
TORCH_LIBRARY(ascendc_ops, m) {
    m.def("ascendc_add(Tensor x, Tensor y) -> Tensor");
}
TORCH_LIBRARY_IMPL(ascendc_ops, PrivateUse1, m) {
    m.impl("ascendc_add", TORCH_FN(ascendc_ops::ascendc_add));
}
```

关键：NPU 设备需注册到 `PrivateUse1` DispatchKey。

Python 调用：`torch.ops.load_library(...); torch.ops.ascendc_ops.ascendc_add(x, y)`。

**前置依赖**：安装 PyTorch + torch-npu + `pip3 install expecttest`。

## TensorFlow 适配

两种映射方式：
- **builtin 映射**：将自定义算子映射到 TensorFlow 内置 Add 算子
- **custom 映射**：将自定义算子映射为 TensorFlow AddCustom 算子

通过 `tf_plugin/` 目录中的插件实现集成。

## ONNX 适配

通过 ONNX Plugin 将 LeakyReluCustom 算子注册到 ONNX 网络，在 ONNX Runtime 中调用自定义算子。

## 框架适配对比

| 框架 | 注册机制 | 核函数调用 | 适用场景 |
|---|---|---|---|
| PyTorch | pybind11/torch.library | <<<>>> + NPU Stream | 训练+推理 |
| TensorFlow | builtin/custom映射 | tf_plugin | 训练+推理 |
| ONNX | ONNX Plugin | ONNX Runtime | 推理部署 |

## 交叉引用

- 算子编译打包：[[wiki/static/ascendc/guide/engineering/operator_compilation_invocation.md]]
- 工程结构：[[wiki/static/ascendc/guide/engineering/project_structure.md]]
- Add算子实战：[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/pybind/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/00_pytorch/torch_library/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/01_tensorflow/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/02_framework/02_onnx/README.md]]
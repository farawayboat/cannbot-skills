---
title: "Qwen3-Next NPU融合算子扩展"
ID: wiki_static_model_kernels_qwen3_next_npu_ops_transformer_ext
tags: [rmsnormgated, gated-delta-net, recurrent-gated-delta-rule, mambav2, pytorch-extension]
sources: ["raw/static/model/cann-recipes-infer/models/qwen3-next/ops/npu_ops_transformer_ext/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Qwen3-Next NPU融合算子扩展

Qwen3-Next 推理使用的 NPU 自定义融合算子模块，包含 **rmsnormgated** 和 **Gated Delta Network (GDN)** 两个融合算子，以 PyTorch Extension 形式实现并注册到 `torch.ops` 命名空间。

## 核心组件

### 目录结构

```
gated_delta_net/<op_dir>/        # 算子实现目录
    <op_name>.cpp                 # 算子调用文件
    op_kernel/                    # Kernel 实现代码
    CMakeLists.txt                # 编译配置
npu_ops_transformer_ext/
    npu_ops_def.cpp                # 算子接口注册文件
```

### 算子列表

| 算子 | 说明 |
|------|------|
| `recurrent_gated_delta_rule` | GDN 融合算子，gated delta rule 的 recurrent 实现 |
| `mambav2_rmsnormgated` | MambaV2 架构的 rmsnormgated 融合算子 |

## 安装步骤

```bash
pip install -r requirements.txt
python -m build --wheel -n
pip install dist/*.whl --force-reinstall --no-deps
```

重新编译时先清理：`python setup.py clean`。

## 算子调用

安装后算子注册到 `torch.ops.npu_ops_transformer_ext` 命名空间：

```python
import torch
import npu_ops_transformer_ext

# 调用融合算子
torch.ops.npu_ops_transformer_ext.recurrent_gated_delta_rule(...)
torch.ops.npu_ops_transformer_ext.mambav2_rmsnormgated(...)
```

具体输入参数格式参见对应算子的 `op_kernel/` 实现代码。

## 环境要求

| 项目 | 要求 |
|------|------|
| Python | ≥ 3.8 |
| CANN Ascend Toolkit | 已安装 |
| PyTorch | ≥ 2.1.0 |
| torch_npu | 已安装 |

## 参考文档

- [Qwen3-Next README](https://gitcode.com/cann/cann-recipes-infer/blob/master/models/qwen3-next/README.md)
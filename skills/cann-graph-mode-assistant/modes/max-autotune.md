# max-autotune 模式（Ascend IR）

## 模式概述

max-autotune 模式将 PyTorch FX 计算图转换为昇腾中间表示（Ascend IR），通过 GE（Graph Engine）实现计算图的编译和执行。此模式为 TorchAir 默认模式，功能最丰富，支持 GE 级别的算子融合和优化。

## 代码骨架

```python
import torch
import torch_npu
import torchair

class Model(torch.nn.Module):
    def __init__(self):
        super().__init__()

    def forward(self, x, y):
        return torch.add(x, y)

model = Model().npu()

config = torchair.CompilerConfig()
# max-autotune 是默认值，无需显式设置
# config.mode = "max-autotune"
npu_backend = torchair.get_npu_backend(compiler_config=config)
opt_model = torch.compile(model, backend=npu_backend)

x = torch.randn(2, 2).npu()
y = torch.randn(2, 2).npu()
opt_model(x, y)
```

## 文档映射表

以下文档文件名对应 `docs/zh/context/` 目录。获取方式参见 Router SKILL.md 中的"文档获取方式"。

### 模式配置与总览

| 场景 | 文档文件名 |
|------|-----------|
| max-autotune 模式功能列表 | `max-autotune模式功能.md` |

### CompilerConfig 配置项功能

| 功能 | 文档文件名 | 配置项 |
|------|-----------|--------|
| Dynamo 导图（离线） | `Dynamo导图功能.md` | `config.export` |
| 模型编译缓存 | `模型编译缓存功能（Ascend-IR）.md` | `config.experimental_config` |
| 图内 Tensor 打印 | `图内Tensor打印功能.md` | `torchair.ops.npu_print` |
| 图内多流表达 | `图内多流表达功能（Ascend-IR）.md` | scope API |
| 算子 Converter 支持度导出 | `算子Converter支持度导出功能.md` | `config.debug` |
| 算子输入输出 dump（图模式） | `算子输入输出dump功能（图模式）.md` | `config.dump_config` |
| 动态 shape 图分档执行 | `动态shape图分档执行功能.md` | `set_dim_gears` API |
| 图编译统计信息导出 | `图编译统计信息导出功能.md` | `config.debug` |
| 图单流执行 | `图单流执行功能.md` | `config.ge_config` |
| 图编译多级优化选项 | `图编译多级优化选项.md` | `config.ge_config.oo_level` |
| 算子融合规则（fusion_switch_file） | `算子融合规则配置功能（fusion_switch_file）.md` | `config.fusion_config` |
| 算子融合规则（optimization_switch） | `算子融合规则配置功能（optimization_switch）.md` | `config.fusion_config` |
| 固定权重类输入地址 | `固定权重类输入地址功能（Ascend-IR）.md` | `config.experimental_config.frozen_parameter` |
| 图模式编译节点遍历选项 | `图模式编译节点遍历选项.md` | `config.ge_config` |
| 计算与通信并行 | `计算与通信并行功能.md` | `config.experimental_config` |
| 算子在线编译选项 | `算子在线编译选项.md` | `config.ge_config` |
| RefData 类型转换 | `RefData类型转换功能.md` | `config.experimental_config` |
| Tiling 调度优化 | `Tiling调度优化功能.md` | `config.experimental_config` |
| View 类算子优化 | `View类算子优化功能.md` | `config.experimental_config` |
| 动静子图拆分性能优化 | `动静子图拆分场景性能优化.md` | `config.experimental_config` |
| 图内标定 SuperKernel 范围 | `图内标定SuperKernel范围.md` | scope API |
| AI Core / Vector Core 限核 | `图内设置AI-Core和Vector-Core核数（Ascend-IR）.md` | scope API |
| 图内算子不超时配置 | `图内算子不超时配置功能.md` | scope API |

### API 参考

| API | 文档文件名 |
|-----|-----------|
| torchair.get_npu_backend | `get_npu_backend.md` |
| torchair.get_compiler | `get_compiler.md` |
| CompilerConfig 类 | `CompilerConfig类.md` |
| dynamo_export | `dynamo_export.md` |
| register_fx_node_ge_converter | `register_fx_node_ge_converter.md` |
| use_internal_format_weight | `use_internal_format_weight.md` |
| npu_print | `npu_print.md` |
| cache_compile | `cache_compile.md` |
| readable_cache | `readable_cache.md` |
| set_dim_gears | `set_dim_gears.md` |
| npu_stream_switch | `npu_stream_switch.md` |
| npu_wait_tensor | `npu_wait_tensor.md` |
| super_kernel | `super_kernel.md` |
| limit_core_num | `limit_core_num.md` |
| op_never_timeout | `op_never_timeout.md` |
| npu_fused_infer_attention_score | `npu_fused_infer_attention_score.md` |
| npu_fused_infer_attention_score_v2 | `npu_fused_infer_attention_score_v2.md` |

### torchair.ge 命名空间

| API | 文档文件名 |
|-----|-----------|
| DataType 类 | `DataType类.md` |
| Format 类 | `Format类.md` |
| Tensor 类 | `Tensor类.md` |
| TensorSpec 类 | `TensorSpec类.md` |
| Const / Cast / Clone | `Const.md` / `Cast.md` / `Clone.md` |
| custom_op | `custom_op.md` |

## 决策流程

### 场景 1：编写基础 max-autotune 推理脚本
→ 读 `快速上手.md`，使用代码骨架

### 场景 2：优化推理性能
1. 判断优化方向：
   - GE 图编译优化级别 → 读 `图编译多级优化选项.md`
   - 算子融合规则 → 读 `算子融合规则配置功能（fusion_switch_file）.md` 或 `算子融合规则配置功能（optimization_switch）.md`
   - 固定权重加速下发 → 读 `固定权重类输入地址功能（Ascend-IR）.md`
   - 计算与通信并行 → 读 `计算与通信并行功能.md`
   - 多流并行 → 读 `图内多流表达功能（Ascend-IR）.md`
   - 限核控制 → 读 `图内设置AI-Core和Vector-Core核数（Ascend-IR）.md`
   - SuperKernel 优化 → 读 `图内标定SuperKernel范围.md`
   - Tiling 调度优化 → 读 `Tiling调度优化功能.md`
   - View 算子优化 → 读 `View类算子优化功能.md`
   - 动静子图拆分优化 → 读 `动静子图拆分场景性能优化.md`
   - 图单流执行 → 读 `图单流执行功能.md`

### 场景 3：编译缓存加速启动
→ 读 `模型编译缓存功能（Ascend-IR）.md` + `cache_compile.md`

### 场景 4：动态 shape / 分档执行
→ 读 `动态shape图分档执行功能.md` + `set_dim_gears.md`

### 场景 5：离线导图（Dynamo Export）
→ 读 `Dynamo导图功能.md` + `dynamo_export.md`

### 场景 6：调试定位
1. 判断问题类型：
   - 算子 Converter 不支持 → 读 `算子Converter支持度导出功能.md`
   - 需要 dump 算子数据 → 读 `算子输入输出dump功能（图模式）.md`
   - 图内打印 Tensor → 读 `图内Tensor打印功能.md`
   - 图编译统计信息 → 读 `图编译统计信息导出功能.md`
   - 算子超时 → 读 `图内算子不超时配置功能.md`

### 场景 7：自定义算子入图（Converter 开发）
→ 读 `自定义算子入图.md` → 根据算子类型读对应子文档

### 场景 8：自定义 GE Converter 注册
→ 读 `register_fx_node_ge_converter.md` + `custom_op.md`

## 重要约束

- **beta 特性**，主要专注于推理场景
- 所有算子必须有对应的 Ascend IR Converter 才能入图
- 每个进程 **只支持 1 张 NPU 卡**
- 脚本中必须先 `import torch_npu`，再 `import torchair`

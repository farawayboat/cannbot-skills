# npugraph_ex 模式（aclgraph）

## 模式概述

npugraph_ex 模式采用 Capture & Replay 方式，将算子任务下沉到 Device 执行，减少 Host 调度开销。该模式为试验特性，仅面向推理场景。

## 使用方式

npugraph_ex 模式有两种使用方式：

### 方式 1：直接指定 backend（推荐，简洁）

```python
import torch
import torch_npu

class Model(torch.nn.Module):
    def __init__(self):
        super().__init__()

    def forward(self, x, y):
        return torch.add(x, y)

model = Model().npu()
opt_model = torch.compile(
    model,
    backend="npugraph_ex",
    fullgraph=True,
    dynamic=False,
)

x = torch.randn(2, 2).npu()
y = torch.randn(2, 2).npu()
opt_model(x, y)
```

### 方式 2：通过 torchair CompilerConfig（需要细粒度配置时使用）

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
config.mode = "npugraph_ex"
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
| npugraph_ex 模式配置与原理 | `reduce-overhead模式配置.md` |
| 模式功能列表 | `reduce-overhead模式功能.md` |

### 功能特性

| 功能 | 文档文件名 | 配置方式 |
|------|-----------|---------|
| FX Pass 配置 | `FX-Pass配置功能.md` | `config.aclgraph_config` |
| 模型编译缓存 | `模型编译缓存功能（aclgraph）.md` | `cache_compile` API |
| 图内多流表达 | `图内多流表达功能（aclgraph）.md` | scope API |
| aclgraph 间内存复用 | `aclgraph间内存复用功能.md` | `config.aclgraph_config` |
| 静态 Kernel 编译 | `静态Kernel编译配置.md` | `config.aclgraph_config` |
| 固定权重类输入地址 | `固定权重类输入地址功能（aclgraph）.md` | `config.aclgraph_config` |
| 重捕获次数限制 | `重捕获次数限制功能（aclgraph）.md` | `config.aclgraph_config` |
| AI Core / Vector Core 限核 | `图内设置AI-Core和Vector-Core核数（aclgraph）.md` | scope API |

### API 参考

| API | 文档文件名 |
|-----|-----------|
| cache_compile | `cache_compile.md` |
| readable_cache | `readable_cache.md` |
| npu_stream_switch | `npu_stream_switch.md` |
| npu_wait_tensor | `npu_wait_tensor.md` |
| limit_core_num | `limit_core_num.md` |
| register_replacement | `register_replacement.md` |

## 决策流程

### 场景 1：编写基础 npugraph_ex 推理脚本
→ 读 `reduce-overhead模式配置.md`，使用方式 1 代码骨架

### 场景 2：优化推理性能
1. 判断优化方向：
   - FX 图优化 Pass → 读 `FX-Pass配置功能.md`
   - 多图内存 OOM → 读 `aclgraph间内存复用功能.md`
   - 静态 shape 加速 → 读 `静态Kernel编译配置.md`
   - 固定权重地址加速下发 → 读 `固定权重类输入地址功能（aclgraph）.md`
   - 多流并行计算 → 读 `图内多流表达功能（aclgraph）.md`
   - 限核控制 → 读 `图内设置AI-Core和Vector-Core核数（aclgraph）.md`

### 场景 3：编译缓存加速启动
→ 读 `模型编译缓存功能（aclgraph）.md` + `cache_compile.md`

### 场景 4：自定义算子融合规则
→ 读 `register_replacement.md` + `FX-Pass配置功能.md`

### 场景 5：控制重捕获行为
→ 读 `重捕获次数限制功能（aclgraph）.md`

## 重要约束

- **试验特性**，暂不支持商用
- 仅面向 **推理场景**，不支持反向流程 Capture、随机数算子 Capture
- 每个进程 **只支持 1 张 NPU 卡**
- 仅支持 **Atlas A3/A2 训练和推理系列**
- 不支持动态 shape
- 使用前建议先用 `backend="aot_eager"` 验证脚本无问题

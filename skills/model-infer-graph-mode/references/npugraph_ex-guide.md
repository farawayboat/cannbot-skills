# npugraph_ex 后端使用指南

> npugraph_ex 是基于 torch.compile 的 aclgraph 图模式加速方案，通过捕获模式 (Capture & Replay) 构建模型运行实例。

---

## 适用场景

- **在线推理场景**：追求简单快速适配
- **熟悉 CUDAGraph 模式**：使用习惯类似
- **LLM Decode 阶段**：固定 shape 的单 token 输入

---

## 使用约束

| 约束项 | 说明 |
|-------|------|
| PyTorch版本 | 需要 2.6.0 及以上版本 |
| 支持场景 | 在线推理场景，不支持反向流程 capture |
| 随机数算子 | 不支持 capture（randn、dropout 等） |
| 动态控制流 | 不支持，需保证图静态 |
| Stream同步 | 不支持 stream sync 操作 |
| 成熟度 | 试验特性，暂不支持商用产品 |

---

## 快速上手

```python
import torch
import torch_npu

model = YourModel().npu()
opt_model = torch.compile(model, backend="npugraph_ex", fullgraph=True, dynamic=False)
output = opt_model(input_tensor)
```

> 详细说明见 `context/npugraph_ex快速上手.md`

---

## 问题定界流程

```
问题发生
    │
    ├─→ aot_eager 验证 ──失败──→ 修复用户脚本
    │       ↓ 正常
    │
    ├─→ force_eager=True ──失败──→ 修复用户脚本
    │       ↓ 正常
    │
    └─→ npugraph_ex/FX图问题
```

---

## options 配置速查

```python
opt_model = torch.compile(
    model, backend="npugraph_ex", fullgraph=True,
    options={
        # ========== 调试 ==========
        "force_eager": False,          # 强制 eager 模式调试

        # ========== FX图优化 ==========
        "inplace_pass": True,          # 原地操作优化
        "input_inplace_pass": True,    # 输入原地优化
        "pattern_fusion_pass": True,   # 算子融合

        # ========== 内存优化 ==========
        "reuse_graph_pool_in_same_fx": True,  # 图池复用
        "clone_input": True,           # 克隆输入
        "clone_output": False,         # 克隆输出
        "use_graph_pool": None,        # 图池配置

        # ========== 性能优化 ==========
        "static_kernel_compile": False,  # 静态Kernel编译
        "remove_noop_ops": True,         # 移除空操作
        "frozen_parameter": False,       # 冻结参数

        # ========== 捕获控制 ==========
        "capture_limit": 64,             # 重捕获次数限制
    }
)
```

---

## 核心 API

| API | 用途 | 文档路径 |
|-----|------|---------|
| `compile_fx()` | 自定义 backend | `context/compile_fx.md` |
| `register_replacement()` | 自定义算子融合 | `context/register_replacement.md` |
| `cache_compile()` | 编译缓存 | `context/cache_compile.md` |
| `limit_core_num()` | 限核功能 | `context/limit_core_num.md` |

---

## 功能文档索引

> 路径相对于 `resources/PyTorch图模式使用指南（TorchAir）/`

### 基础功能

| 功能 | 文档路径 |
|-----|---------|
| npugraph_ex 后端概述 | `context/npugraph_ex后端.md` |
| npugraph_ex 基础功能 | `context/npugraph_ex基础功能.md` |
| force_eager 功能 | `context/force_eager功能.md` |
| FX图优化Pass配置 | `context/FX图优化Pass配置功能.md` |
| FX图算子融合Pass（aclgraph） | `context/FX图算子融合Pass配置功能（aclgraph）.md` |
| aclgraph间内存复用 | `context/aclgraph间内存复用功能.md` |
| 静态Kernel编译 | `context/静态Kernel编译功能.md` |
| 冗余算子消除（aclgraph） | `context/冗余算子消除功能（aclgraph）.md` |
| 固定权重类输入地址（aclgraph） | `context/固定权重类输入地址功能（aclgraph）.md` |
| 重捕获次数限制 | `context/重捕获次数限制功能.md` |
| 集合通信入图（aclgraph） | `context/集合通信入图（aclgraph）.md` |

### 进阶功能

| 功能 | 文档路径 |
|-----|---------|
| npugraph_ex 进阶功能 | `context/npugraph_ex进阶功能.md` |
| 模型编译缓存（aclgraph） | `context/模型编译缓存功能（aclgraph）.md` |
| 多流表达功能（aclgraph） | `context/多流表达功能（aclgraph）.md` |
| AI Core/Vector Core限核（aclgraph） | `context/AI-Core和Vector-Core限核功能（aclgraph）.md` |
| 自定义FX图优化Pass（aclgraph） | `context/自定义FX图优化Pass功能（aclgraph）.md` |
| Host-Tilling参数刷新 | `context/npugraph_ex场景下Host-Tilling参数刷新功能介绍.md` |

### DFX 功能

| 功能 | 文档路径 |
|-----|---------|
| npugraph_ex DFX功能 | `context/npugraph_ex-DFX功能.md` |
| 图编译Debug信息保存（aclgraph） | `context/图编译Debug信息保存功能（aclgraph）.md` |
| 算子Data Dump（aclgraph） | `context/算子Data-Dump功能（aclgraph）.md` |

### API 参考

| API | 文档路径 |
|-----|---------|
| torch.npu.npugraph_ex | `context/torch-npu-npugraph_ex.md` |
| npugraph_ex API列表 | `context/npugraph_ex-API列表.md` |
| npugraph_ex API参考 | `context/npugraph_ex-API参考.md` |
| torch-npu npugraph_ex inference | `context/torch-npu-npugraph_ex-inference.md` |
| torch-npu npugraph_ex scope | `context/torch-npu-npugraph_ex-scope.md` |
| compile_fx | `context/compile_fx.md` |
| register_replacement | `context/register_replacement.md` |
| cache_compile | `context/cache_compile.md` |
| readable_cache | `context/readable_cache.md` |
| limit_core_num | `context/limit_core_num.md` |

---

## 常见问题

### 1. 如何判断是否应该使用 npugraph_ex？

- **适合**：LLM decode 阶段、固定 shape 推理、简单快速适配
- **不适合**：需要动态 shape、生产环境稳定性优先、训练场景

### 2. 报错 "不支持 capture" 怎么办？

检查代码中是否包含：
- 随机数算子（randn、dropout）
- 动态控制流（if/while 基于 tensor 值）
- `.item()` 调用

### 3. 性能劣化怎么办？

1. 开启重编译日志：`torch._logging.set_logs(recompiles=True)`
2. 检查是否发生重编译
3. 参考 `llm-model-guide.md` 中的改造指南

---

## 相关文档

- **LLM 模型改造指南**：`llm-model-guide.md`（LLM 适配优先阅读）
- **GE 图模式指南**：`ge-graph-guide.md`
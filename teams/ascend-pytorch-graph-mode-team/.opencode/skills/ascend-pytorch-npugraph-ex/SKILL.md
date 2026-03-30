---
name: ascend-pytorch-npugraph-ex
description: "npugraph_ex（aclgraph）模式使用指南。采用 Capture & Replay 方式将算子任务下沉至 Device 执行，减少 Host 调度开销，适用于固定 shape 在线推理低延迟场景。涵盖模式配置、FX Pass、编译缓存、多流并行、内存复用、静态 Kernel 编译、限核、性能优化、调试定位、自定义算子入图等。关键词：npugraph_ex、aclgraph、backend=\"npugraph_ex\"、capture、replay、reduce-overhead、config.aclgraph_config。"
---

# npugraph_ex 模式（aclgraph）

## 模式概述

npugraph_ex 模式采用 Capture & Replay 方式，将算子任务下沉到 Device 执行，减少 Host 调度开销。该模式为试验特性，仅面向推理场景。

## 核心规则

1. **先读文档再生成代码**：根据用户需求从映射表找到对应文档，获取文档内容后再生成代码。不要凭记忆编造参数或 API。
2. **最小化配置**：只设置用户需要的选项，其余保持默认。
3. **标注来源**：生成代码后告知用户参考了哪个文档。
4. **术语统一**：对外统一使用"npugraph_ex 模式"。代码中使用 `config.mode = "npugraph_ex"`（`"reduce-overhead"` 已废弃）。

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

## 文档获取方式

按优先级获取文档内容（优先保证最新）：

1. **git sparse clone 拉取最新文档**（首选，确保最新）：
   ```
   git clone --depth 1 --filter=blob:none --sparse https://gitcode.com/Ascend/torchair.git ~/.cache/torchair-docs
   cd ~/.cache/torchair-docs && git sparse-checkout set docs/zh
   read_file("~/.cache/torchair-docs/<文档路径>")
   ```

2. **本地缓存读取**（网络失败或需要快速响应时）：
   ```
   read_file("~/.cache/torchair-docs/<文档路径>")
   ```

3. **当前 workspace 读取**（仅当 workspace 是 torchair 仓库时）：
   ```
   read_file("<文档路径>")
   ```

文档目录：`https://gitcode.com/Ascend/torchair/tree/master/docs/zh`

## 文档映射表

### 模式配置与总览

| 场景 | 文档路径 |
|------|---------|
| npugraph_ex 后端概述 | `docs/zh/npugraph_ex/npugraph_ex.md` |
| 快速上手 | `docs/zh/npugraph_ex/quick_start.md` |
| 基础功能列表 | `docs/zh/npugraph_ex/basic/basic.md` |

### 基础功能

| 功能 | 文档路径 | 配置方式 |
|------|---------|---------|
| FX 图算子融合 Pass | `docs/zh/npugraph_ex/basic/pattern_fusion_pass.md` | `config.aclgraph_config` |
| FX 图优化 Pass（In-place 等） | `docs/zh/npugraph_ex/basic/inplace_pass.md` | `config.aclgraph_config` |
| aclgraph 间内存复用 | `docs/zh/npugraph_ex/basic/memory_reuse.md` | `config.aclgraph_config` |
| 静态 Kernel 编译 | `docs/zh/npugraph_ex/basic/static_kernel_compile.md` | `config.aclgraph_config` |
| 固定权重类输入地址 | `docs/zh/npugraph_ex/basic/frozen_parameter.md` | `config.aclgraph_config` |
| 重捕获次数限制 | `docs/zh/npugraph_ex/basic/capture_limit.md` | `config.aclgraph_config` |
| 集合通信入图 | `docs/zh/npugraph_ex/basic/communication_graph.md` | — |
| 强制 Eager 回退 | `docs/zh/npugraph_ex/basic/force_eager.md` | — |
| 冗余 Cat 算子消除 | `docs/zh/npugraph_ex/basic/remove_cat_ops.md` | — |
| 冗余 NoOp 算子消除 | `docs/zh/npugraph_ex/basic/remove_noop_ops.md` | — |

### 高级功能

| 功能 | 文档路径 | 配置方式 |
|------|---------|---------|
| 模型编译缓存 | `docs/zh/npugraph_ex/advanced/compile_cache.md` | `cache_compile` API |
| 图内多流表达 | `docs/zh/npugraph_ex/advanced/multi_stream.md` | scope API |
| AI Core / Vector Core 限核 | `docs/zh/npugraph_ex/advanced/limit_cores.md` | scope API |
| 自定义 FX 图 Pass | `docs/zh/npugraph_ex/advanced/post_grad_custom_pass.md` | — |

### DFX（调试诊断）

| 功能 | 文档路径 |
|------|---------|
| 算子 Data Dump | `docs/zh/npugraph_ex/dfx/data_dump.md` |
| Debug 信息保存 | `docs/zh/npugraph_ex/dfx/debug_save.md` |
| DFX 功能概览 | `docs/zh/npugraph_ex/dfx/dfx.md` |

### API 参考

| API | 文档路径 |
|-----|---------|
| cache_compile | `docs/zh/npugraph_ex/api/inference/cache_compile.md` |
| readable_cache | `docs/zh/npugraph_ex/api/inference/readable_cache.md` |
| 推理 API 概览 | `docs/zh/npugraph_ex/api/inference/torch-npu-npugraph_ex-inference.md` |
| compile_fx | `docs/zh/npugraph_ex/api/npugraph_ex/compile_fx.md` |
| register_replacement | `docs/zh/npugraph_ex/api/npugraph_ex/register_replacement.md` |
| npugraph_ex API 概览 | `docs/zh/npugraph_ex/api/npugraph_ex/torch-npu-npugraph_ex.md` |
| limit_core_num | `docs/zh/npugraph_ex/api/scope/limit_core_num.md` |
| scope API 概览 | `docs/zh/npugraph_ex/api/scope/torch-npu-npugraph_ex-scope.md` |
| API 总览 | `docs/zh/npugraph_ex/api/api.md` |
| API 列表 | `docs/zh/npugraph_ex/api/api_list.md` |

## 性能优化

### 编译缓存（首次编译时间过长）

→ 读取 `docs/zh/npugraph_ex/advanced/compile_cache.md`，引导使用 `cache_compile` API。

### 执行优化（推理延迟高 / Device 利用率低）

以下优化项按推荐优先级排列：

1. **静态 Kernel 编译** — 适合固定 shape 场景（读取 `docs/zh/npugraph_ex/basic/static_kernel_compile.md`）
2. **FX 图算子融合 Pass** — 融合算子减少下发开销（读取 `docs/zh/npugraph_ex/basic/pattern_fusion_pass.md`）
3. **FX 图优化 Pass** — In-place 算子替换等图变换（读取 `docs/zh/npugraph_ex/basic/inplace_pass.md`）
4. **固定权重地址** — 加速图下发（读取 `docs/zh/npugraph_ex/basic/frozen_parameter.md`）
5. **多流并行** — 计算与通信重叠（读取 `docs/zh/npugraph_ex/advanced/multi_stream.md`）
6. **限核设置** — 控制 AI Core/Vector Core 核数（读取 `docs/zh/npugraph_ex/advanced/limit_cores.md`）

### 内存优化（OOM）

→ 读取 `docs/zh/npugraph_ex/basic/memory_reuse.md`，引导内存复用配置。

## 调试定位

### 入图失败 / 断图

按以下步骤逐一排查：

1. 模型在单算子模式（Eager）下能否正常运行？
   - 不能 → 先解决 Eager 模式问题，参考 torch_npu 文档
   - 能 → 继续下一步

2. 使用 `backend="aot_eager"` 编译是否成功？
   ```python
   opt_model = torch.compile(model, backend="aot_eager")
   ```
   - 失败 → FX 图本身有问题，需检查脚本
   - 成功 → 继续下一步

3. 使用 `backend="npugraph_ex"` 编译是否成功？
   - 失败 → 可能存在断图问题，需读取 `docs/zh/appendix/cases/graph_failed_cases.md` 分析原因
   - 成功 → 继续下一步

4. 开启日志分析问题
   - 读取 `docs/zh/npugraph_ex/dfx/dfx.md` 了解调试功能
   - 读取 `docs/zh/npugraph_ex/dfx/debug_save.md` 保存 Debug 信息
   - 读取 `docs/zh/appendix/cases/cases.md` 获取定位案例

### 精度问题（图模式和 Eager 模式结果不一致）

1. 首先确认 Eager 模式下精度是否正常
   - 不正常 → Eager 模式本身有精度问题，与图模式无关
   - 正常 → 继续

2. 使用 `backend="aot_eager"` 对比结果
   - 有差异 → Dynamo 导致的精度问题
   - 无差异 → 继续

3. 使用 NPU backend，开启算子 dump 对比
   - 读取 `docs/zh/npugraph_ex/dfx/data_dump.md`
   - 参考精度案例（读取 `docs/zh/appendix/cases/accuracy_cases.md`）

### 运行时报错

→ 读取 `docs/zh/appendix/faq.md` + `docs/zh/appendix/cases/cases.md`

## 自定义算子入图

npugraph_ex 模式不需要实现 Ascend IR Converter，只需完成 Meta 推导函数（步骤 4-5）。

### 算子类型确认

- **In-place 算子**（会修改输入数据，如 `add_`、`kv_cache` 原地修改）→ 需要额外实现函数化转换
  - 读取 `docs/zh/custom_op_graph/in_place_op_cases.md`

- **Out-of-place 算子**（结果写入新 tensor，如 `add`）→ 不需要函数化
  - 读取 `docs/zh/custom_op_graph/non_in_place_op_cases.md`

- 已有 Eager 实现，插件化适配入图 → 读取 `docs/zh/custom_op_graph/op_plugin_adapt_torchair.md`
- 通用参考文档：`docs/zh/custom_op_graph/overview.md`、`docs/zh/custom_op_graph/op_adapt_torchair.md`

## 决策流程

### 场景 1：编写基础 npugraph_ex 推理脚本
→ 读 `docs/zh/npugraph_ex/quick_start.md`，使用方式 1 代码骨架

### 场景 2：优化推理性能
1. 判断优化方向：
   - FX 图算子融合 Pass → 读 `docs/zh/npugraph_ex/basic/pattern_fusion_pass.md`
   - FX 图优化 Pass → 读 `docs/zh/npugraph_ex/basic/inplace_pass.md`
   - 多图内存 OOM → 读 `docs/zh/npugraph_ex/basic/memory_reuse.md`
   - 静态 shape 加速 → 读 `docs/zh/npugraph_ex/basic/static_kernel_compile.md`
   - 固定权重地址加速下发 → 读 `docs/zh/npugraph_ex/basic/frozen_parameter.md`
   - 多流并行计算 → 读 `docs/zh/npugraph_ex/advanced/multi_stream.md`
   - 限核控制 → 读 `docs/zh/npugraph_ex/advanced/limit_cores.md`

### 场景 3：编译缓存加速启动
→ 读 `docs/zh/npugraph_ex/advanced/compile_cache.md` + `docs/zh/npugraph_ex/api/inference/cache_compile.md`

### 场景 4：自定义算子融合规则
→ 读 `docs/zh/npugraph_ex/api/npugraph_ex/register_replacement.md` + `docs/zh/npugraph_ex/basic/pattern_fusion_pass.md`

### 场景 5：控制重捕获行为
→ 读 `docs/zh/npugraph_ex/basic/capture_limit.md`

## 重要约束

- **试验特性**，暂不支持商用
- 仅面向 **推理场景**，不支持反向流程 Capture、随机数算子 Capture
- 每个进程 **只支持 1 张 NPU 卡**
- 仅支持 **Atlas A3/A2 训练和推理系列**
- 不支持动态 shape
- 脚本中必须先 `import torch_npu`，再 `import torchair`
- 使用前建议先用 `backend="aot_eager"` 验证脚本无问题

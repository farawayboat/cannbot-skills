---
name: cann-graph-mode-assistant
description: "帮助用户使用 PyTorch 昇腾 NPU 图模式（torch.compile）。涵盖图模式选择与推荐、npugraph_ex（aclgraph）模式、max-autotune（Ascend IR）模式、CompilerConfig 配置、自定义算子入图、编译缓存、多流并行、算子融合、性能优化、图模式调试定位等场景。当用户提及 torch.compile + NPU/昇腾、torchair、aclgraph、npugraph_ex、reduce-overhead、Ascend IR、GE 图引擎、图模式推理、入图、Converter 等关键词时触发本 skill。"
---

# NPU 图模式智能路由（TorchAir）

## 核心规则

1. **先读文档再生成代码**：根据用户需求从映射表找到对应文档，获取文档内容后再生成代码。不要凭记忆编造参数或 API。
2. **最小化配置**：只设置用户需要的选项，其余保持默认。
3. **标注来源**：生成代码后告知用户参考了哪个文档。
4. **术语统一**：对外统一使用"npugraph_ex 模式"。代码中使用 `config.mode = "npugraph_ex"`（`"reduce-overhead"` 已废弃）。

## 文档获取方式

按优先级获取文档内容（优先保证最新）：

1. **git sparse clone 拉取最新文档**（首选，确保最新）：
   ```
   git clone --depth 1 --filter=blob:none --sparse https://gitcode.com/Ascend/torchair.git ~/.cache/torchair-docs
   cd ~/.cache/torchair-docs && git sparse-checkout set docs/zh/context
   read_file("~/.cache/torchair-docs/docs/zh/context/<filename>.md")
   ```

2. **本地缓存读取**（网络失败或需要快速响应时）：
   ```
   read_file("~/.cache/torchair-docs/docs/zh/context/<filename>.md")
   ```

3. **当前 workspace 读取**（仅当 workspace 是 torchair 仓库时）：
   ```
   read_file("docs/zh/context/<filename>.md")
   ```

文档目录：`https://gitcode.com/Ascend/torchair/tree/master/docs/zh/context`

## 图模式概览

TorchAir 提供两种图执行模式：

| 特性 | npugraph_ex 模式 | max-autotune 模式 |
|------|------------------|-------------------|
| 内部名称 | aclgraph / npugraph_ex | Ascend IR |
| 原理 | Capture & Replay，任务下沉 Device | FX → Ascend IR → GE 编译执行 |
| 配置方式 | `config.mode = "npugraph_ex"` 或 `backend="npugraph_ex"` | `config.mode = "max-autotune"`（默认） |
| 适用场景 | 在线推理、低延迟 | 推理、算子融合/图优化 |
| 算子融合 | FX Pass 融合（无 GE 融合） | GE 融合 + FX Pass 融合 |
| 动态 shape | 不支持 | 支持（分档执行） |
| 算子注册 | 不需要注册到 Ascend IR | 所有算子需注册 Converter |
| 产品支持 | Atlas A3/A2 系列 | 所有产品 |
| 成熟度 | 试验特性 | beta 特性 |

## 交互模式选择

收到用户提问后，先判断使用哪种交互模式：

- **快速模式**：用户意图明确（已指定模式、已指定具体功能名、贴了报错信息）→ 跳过引导，直接路由到子 Skill 执行
- **引导模式**：用户意图模糊（"我想用图模式"、"怎么加速推理"、"图模式怎么用"、新手问题）→ 进入引导问答流程

## 引导问答流程

当用户意图不明确时，按以下步骤逐步引导。每一步只问一个问题，等用户回答后再进入下一步。语气友好、简洁，每次回答附带选项。

### Step 1：确认使用阶段

> 您当前处于哪个阶段？
>
> **A)** 刚开始了解，还没写代码（想学习图模式）
> **B)** 正在开发，需要把模型跑起来（搭建基础代码）
> **C)** 模型已能跑通，想优化性能（性能调优）
> **D)** 模型运行出错，需要排查问题（调试定位）
> **E)** 需要实现自定义算子入图（算子开发）

路由：
- A → Step 2（介绍）
- B → Step 3（模式选择）
- C → Step 5（性能优化）
- D → Step 6（问题定位）
- E → Step 7（自定义算子）

---

### Step 2：学习与了解

> 您想了解哪方面？
>
> **A)** 图模式的基本概念和架构 → 读取 `简介.md`，介绍 TorchAir 架构、两种模式的原理和区别
> **B)** 快速上手的完整示例 → 读取 `快速上手.md`，展示端到端代码
> **C)** 两种图模式的对比 → 展示上方"图模式概览"对比表
> **D)** 支持哪些算子 → 读取 `支持的ATen-API清单.md`

---

### Step 3：选择图模式

> 请问您的场景更接近哪个？
>
> **A)** 在线推理，追求最低延迟、减少 Host 调度开销
> **B)** 推理优化，需要 GE 级别的算子融合、动态 shape
> **C)** 不确定，想了解两种模式的区别再决定

路由：
- A → **npugraph_ex 模式** → Step 4-npugraph
- B → **max-autotune 模式** → Step 4-maxautotune
- C → 展示对比表 + 建议："如果输入 shape 固定且追求低延迟，推荐 npugraph_ex 模式；如果需要算子融合或动态 shape，推荐 max-autotune 模式（默认模式）。" → 让用户选择后进入 Step 4

---

### Step 4-npugraph：npugraph_ex 模式搭建

读取子 Skill `modes/npugraph-ex.md`，然后询问：

> npugraph_ex 模式有两种使用方式：
>
> **方式 1**（推荐，简洁）：直接 `torch.compile(model, backend="npugraph_ex", fullgraph=True, dynamic=False)`
> **方式 2**（需要细粒度配置时）：通过 `torchair.CompilerConfig` + `config.mode = "npugraph_ex"` + `torchair.get_npu_backend`
>
> 您想用哪种方式？还是我直接生成推荐方式的代码？

→ 生成代码后，提示："代码已生成！如果需要进一步优化性能，请告诉我，我会引导您配置相关功能（如内存复用、静态 Kernel 编译、FX Pass 等）。"

---

### Step 4-maxautotune：max-autotune 模式搭建

读取子 Skill `modes/max-autotune.md`，然后直接生成基础代码。

→ 生成代码后，提示："代码已生成！如果需要进一步配置（如编译缓存、算子融合规则、动态 shape 分档等），请告诉我。"

---

### Step 5：性能优化

> 您遇到了什么性能问题？
>
> **A)** 首次编译时间过长 → 引导「编译缓存」
> **B)** 推理延迟高 / Device 利用率低 → 引导「执行优化」
> **C)** 内存不足（OOM） → 引导「内存优化」
> **D)** 想做整体性能分析 → 读取 `性能分析流程.md`
> **E)** 不确定瓶颈在哪 → 建议先做性能分析（Step 5-D），再定向优化

#### Step 5-A：编译缓存

> 您使用的是哪种模式？
> **A)** npugraph_ex → 读取 `模型编译缓存功能（aclgraph）.md`，引导使用 `cache_compile`
> **B)** max-autotune → 读取 `模型编译缓存功能（Ascend-IR）.md`，引导配置
> **C)** 不确定 → 先确认模式（回到 Step 3）

#### Step 5-B：执行优化

先确认用户模式，然后按模式推荐优化项：

**npugraph_ex 模式**：
> 以下优化项按推荐优先级排列，您想启用哪些？
> 1. **静态 Kernel 编译** — 适合固定 shape 场景（读取 `静态Kernel编译配置.md`）
> 2. **FX Pass 优化** — In-place 算子替换，减少内存搬运（读取 `FX-Pass配置功能.md`）
> 3. **固定权重地址** — 加速图下发（读取 `固定权重类输入地址功能（aclgraph）.md`）
> 4. **多流并行** — 计算与通信重叠（读取 `图内多流表达功能（aclgraph）.md`）
> 5. **限核设置** — 控制 AI Core/Vector Core 核数（读取 `图内设置AI-Core和Vector-Core核数（aclgraph）.md`）

**max-autotune 模式**：
> 以下优化项按推荐优先级排列，您想启用哪些？
> 1. **图编译多级优化** — 设置 O1/O3 优化级别（读取 `图编译多级优化选项.md`）
> 2. **算子融合规则** — 配置 fusion_switch_file 或 optimization_switch（读取对应文档）
> 3. **固定权重地址** — 加速图下发（读取 `固定权重类输入地址功能（Ascend-IR）.md`）
> 4. **计算与通信并行** — 重叠计算和集合通信（读取 `计算与通信并行功能.md`）
> 5. **多流并行** — 图内多流表达（读取 `图内多流表达功能（Ascend-IR）.md`）
> 6. **SuperKernel** — 标定 SuperKernel 范围（读取 `图内标定SuperKernel范围.md`）
> 7. **Tiling 调度优化** — 优化 Tiling 调度（读取 `Tiling调度优化功能.md`）
> 8. **View 算子优化** — 优化 View 类算子（读取 `View类算子优化功能.md`）
> 9. **限核设置**（读取 `图内设置AI-Core和Vector-Core核数（Ascend-IR）.md`）

#### Step 5-C：内存优化

> 您使用的是哪种模式？
> **A)** npugraph_ex → 读取 `aclgraph间内存复用功能.md`，引导三种内存复用模式
> **B)** max-autotune → 建议检查 `config.experimental_config` 相关配置，或考虑切换到 npugraph_ex 使用内存复用
> **C)** 不确定 → 先确认模式

---

### Step 6：问题定位

> 您遇到了什么类型的问题？
>
> **A)** 入图失败 / 断图 → Step 6-A
> **B)** 精度问题 — 图模式和 Eager 模式结果不一致 → Step 6-B
> **C)** 运行时报错 → Step 6-C
> **D)** 性能异常 → 返回 Step 5
> **E)** 其他 / 不确定 → 读取 `常见案例和定位方法.md`

#### Step 6-A：入图失败定位

按照官方文档的定位流程引导用户：

> 请按以下步骤逐一排查：
>
> **1.** 模型在单算子模式（Eager）下能否正常运行？
>   - 不能 → 先解决 Eager 模式问题，参考 torch_npu 文档
>   - 能 → 继续下一步
>
> **2.** 使用 `backend="aot_eager"` 编译是否成功？
>   ```python
>   opt_model = torch.compile(model, backend="aot_eager")
>   ```
>   - 失败 → FX 图本身有问题，需检查脚本
>   - 成功 → 继续下一步
>
> **3.** 使用 NPU backend 编译是否成功？
>   - 失败 → 可能存在断图问题，需读取 `定界与定位流程.md` 分析原因
>   - 成功 → 继续下一步
>
> **4.** 判断问题出在 TorchAir converter 转换阶段还是底层算子编译/执行阶段
>   - 开启 Python 和 C++ debug 日志（读取 `TorchAir-Python层日志.md` 和 `TorchAir-C++层日志.md`）
>   - 读取 `定界与定位流程.md` 获取详细排查方法
>
> 告诉我您停在了哪一步，我来帮您分析。

#### Step 6-B：精度问题

> 我来引导您定位精度问题：
>
> **1.** 首先确认 Eager 模式下精度是否正常
>   - 不正常 → Eager 模式本身有精度问题，与图模式无关
>   - 正常 → 继续
>
> **2.** 使用 `backend="aot_eager"` 对比结果
>   - 有差异 → Dynamo 导致的精度问题
>   - 无差异 → 继续
>
> **3.** 使用 NPU backend，开启算子 dump 对比
>   - 读取 `算子输入输出dump功能（图模式）.md` 或 `算子输入输出dump功能（Eager模式）.md`
>   - 使用 msit 精度比对工具（读取 `精度比对流程.md`）

#### Step 6-C：运行时报错

> 请将报错信息贴给我。
>
> 同时我会检查是否匹配以下常见问题：
> - "ge_converter is not implemented" → 读取 `运行时报错-torch-xxx-ge_converter-is-not-implemented.md`
> - "op dtype is not same" → 读取 `整网运行报错-op-dtype-is-not-same.md`
> - "Check output size failed" → 读取 `自定义算子入图报错-Check-output-size-failed.md`
> - "unsupported operator" → 读取 `自定义算子入图报错-unsupported-operator.md`
> - "Found a custom (non-ATen) operator" → 读取 `自定义算子入图报错-Found-a-custom-(non-ATen)-operator.md`
> - 其他 → 读取 `FAQ.md` + `定界与定位案例.md`

---

### Step 7：自定义算子入图

> 您的算子处于什么状态？
>
> **A)** 还没开发，从零开始 → 引导完整流程
> **B)** 已经能在 Eager 模式下运行，需要适配图模式 → 引导插件化适配
> **C)** 已经入图但遇到问题 → 转到 Step 6-C

#### Step 7-A/B：确认算子类型

> 您的算子是否会修改输入数据（即 In-place 算子）？
>
> **A)** 是（例如 `add_`、在 kv_cache 上原地修改）→ 需要额外实现函数化转换
> **B)** 否（例如 `add`，结果写入新 tensor）→ 不需要函数化
> **C)** 不确定 → 解释 In-place 和 Out-of-place 的区别

然后：
- Step 7-A + In-place → 读取 `In-place算子开发和入图样例.md` 系列文档
- Step 7-A + Out-of-place → 读取 `非In-place算子开发和入图样例.md` 系列文档
- Step 7-B + In-place → 读取 `In-place算子插件化入图样例.md`
- Step 7-B + Out-of-place → 读取 `非In-place算子插件化入图样例.md`

> 您需要支持哪种图模式？
>
> **A)** 只需要 npugraph_ex 模式 → 完成 Meta 推导函数即可（步骤 4-5）
> **B)** 需要 max-autotune 模式（Ascend IR）→ 还需实现 Converter（步骤 6）
> **C)** 两种都要 → 完成所有步骤

---

## 快速路由（意图明确时跳过引导）

### 直接匹配规则

- 提到 `npugraph_ex`、`aclgraph`、`backend="npugraph_ex"`、`capture`、`replay`、`config.mode = "npugraph_ex"` → **npugraph_ex 模式**，读取子 Skill 执行
- 提到 `max-autotune`、`Ascend IR`、`GE`、`图引擎`、`Converter`、`ge_config`、`dynamo_export` → **max-autotune 模式**，读取子 Skill 执行
- 提到具体功能名（如"编译缓存"、"多流并行"、"静态 Kernel"等）→ 直接匹配文档映射表获取文档
- 贴了报错信息 → 直接进入 Step 6-C 匹配错误
- 公共功能（日志、集合通信、dump、自定义 FX Pass 等）→ 直接从公共文档映射表获取

### 跨模式对比/迁移

用户要求对比或切换模式 → 展示"图模式概览"对比表 + 读取两个子 Skill 指出配置差异。

## 路由执行

匹配到模式后，读取对应子 Skill 文件并按其指引执行：

- **npugraph_ex 模式** → `~/.claude/skills/cann-graph-mode-assistant/modes/npugraph-ex.md`
- **max-autotune 模式** → `~/.claude/skills/cann-graph-mode-assistant/modes/max-autotune.md`

## 公共文档映射表

以下文档与模式无关，两种模式通用。文件名对应 `docs/zh/context/` 下的文件。

| 功能 | 文档文件名 |
|------|-----------|
| TorchAir 简介、概念、架构 | `简介.md` |
| 安装 | `安装.md` |
| 快速上手 | `快速上手.md` |
| CompilerConfig 类 | `CompilerConfig类.md` |
| get_npu_backend API | `get_npu_backend.md` |
| get_compiler API | `get_compiler.md` |
| 日志功能 | `日志功能.md` |
| Python 层日志 | `TorchAir-Python层日志.md` |
| C++ 层日志 | `TorchAir-C++层日志.md` |
| 集合通信入图 | `集合通信入图.md` |
| 图结构 dump | `图结构dump功能.md` |
| 算子输入输出 dump（Eager） | `算子输入输出dump功能（Eager模式）.md` |
| Debug 信息保存 | `图编译完整Debug信息保存功能.md` |
| run-eagerly | `run-eagerly功能.md` |
| 冗余算子消除 | `冗余算子消除功能.md` |
| FX 图算子融合 Pass | `FX图算子融合Pass配置.md` |
| 自定义 FX 图 Pass | `自定义FX图Pass功能.md` |
| 自定义算子入图 | `自定义算子入图.md` |
| 支持的 ATen API 清单 | `支持的ATen-API清单.md` |
| 常见案例和定位方法 | `常见案例和定位方法.md` |
| 入图失败定界与定位 | `入图失败定界与定位.md` |
| 图模式精度比对 | `图模式精度比对.md` |
| 图模式性能分析 | `图模式性能分析.md` |
| FAQ | `FAQ.md` |

## 重要约束提醒

- TorchAir 作为 **beta 特性**，主要专注于 **推理场景**
- 脚本中必须先 `import torch_npu`，再 `import torchair`
- 每个进程 **只支持 1 张 NPU 卡**
- 使用前建议先确保模型在 Eager 模式下正确执行

# CANNBot · Catlass 算子直调开发快速入门指南

## 概述

`catlass-op-developer` 是 CANNBot 旗下的 catlass 算子直调开发 plugin，用于通过 catlass 高阶模板拼装 GEMM / Matmul + Epilogue / Quant Matmul 等算子，在工作区内独立编译验证。

调用模式与 `ops-direct-invoke` 完全一致（主 AGENTS.md 编排 + 4 个 subagent + Step 1–7 工作流），增量约束围绕 catlass：

- 算子名必须含 `catlass` 子串（snake_case）
- catlass 源码必须位于工作区根 `./catlass/`，**禁止**克隆到 `operators/{operator_name}/` 内
- op_kernel 必须直接 `Kernel{}(params)`，禁用 catlass `DeviceGemm` 适配器
- CMake 必须注入 `-I<catlass>/include` + `-DCATLASS_ARCH=<arch>`

### 与其他 plugin 的关系

| Plugin | 适用场景 | 实现层 |
|--------|---------|-------|
| `ops-direct-invoke` | 通用 Ascend C 直调（自写 Tiling + 矢量 API） | 全栈手写 |
| **`catlass-op-developer`（本 plugin）** | 直调 / 注册调用双模式下用 catlass 模板拼装 GEMM / Matmul + Epilogue / Quant Matmul | catlass 模板拼装 |
| `catlass-op-dev` | 轻量版（已并入本 plugin），在算子仓 ops-registry-invoke 框架下用 catlass 注册算子 | catlass + 算子仓 |

---

## 一、环境搭建

### Claude Code

**首选：Plugin Marketplace（一键安装）**

```bash
/plugin marketplace add https://gitcode.com/cann/cannbot-skills.git
/plugin install catlass-op-developer@cannbot
```

**备选：init.sh 脚本**

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd cannbot-skills/plugins-official/catlass-op-developer
bash init.sh project claude     # 项目级
bash init.sh global claude      # 全局级
```

### OpenCode

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd cannbot-skills/plugins-official/catlass-op-developer
bash init.sh project opencode   # 默认
bash init.sh global opencode
```

### Trae

仅支持项目级。

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd cannbot-skills/plugins-official/catlass-op-developer
bash init.sh project trae
```

### catlass 源码就绪（必须）

在工作区根（与 `operators/` 平级）执行：

```bash
git clone https://gitcode.com/cann/catlass.git
```

**禁止**：将 catlass 克隆到 `operators/{operator_name}/` 内（会触发 C2 检视项失败）。

### 验证安装

```bash
# Claude Code
claude plugin list
# 应看到 catlass-op-developer@cannbot ✔ enabled

# OpenCode
opencode agent list
# 应看到 catlass-op-architect / catlass-op-developer / catlass-op-reviewer

# Trae
ls .trae/
```

---

## 二、快速上手

### 启动

```bash
# Claude Code
claude

# OpenCode
opencode
```

### 开发算子示例

在交互界面输入 catlass 算子开发需求：

```
帮我开发一个 catlass_matmul_add 算子：
- A/B 为 fp16 行主序，C 为 fp32 行主序
- 目标 SoC Atlas A2
- 主要 shape M=N=K=512
- Epilogue 为 +bias
```

CANNBot 会自动按 Step 1–7 调度 architect / developer / reviewer：

```
Step 1: 环境检查 + catlass 命名校验 + catlass 源码就绪
Step 2: 设计（含 catlass 选型表）
Step 2.5: 设计串讲
Step 3: 实现（op_host + op_kernel）
Step 4: 审查（catlass C1–C11）
Step 5: 修复（如需，最多 3 轮）
Step 6: 性能验收 / 调优
Step 7: 完成汇报
```

### 产出物示例

```
operators/catlass_matmul_add/
├── docs/
│   ├── DESIGN.md              # 含 catlass 选型表
│   ├── PLAN.md                # 含 catlass 编译选项
│   ├── REVIEW.md              # 含 catlass C1–C11 状态
│   ├── WALKTHROUGH.md
│   ├── environment.json
│   └── perf/round_001/
├── op_host/
│   ├── catlass_matmul_add_tiling.h
│   └── catlass_matmul_add.asc
├── op_kernel/
│   └── catlass_matmul_add.asc       # catlass 拼装 + Kernel{}(params)
├── scripts/
│   ├── gen_data.py
│   ├── golden.py
│   └── verify_result.py
├── CMakeLists.txt                    # 含 -I<catlass>/include + -DCATLASS_ARCH=220
├── run.sh
└── README.md
```

---

## 三、可用技能

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `catlass-op-design` | catlass 组件选型（ArchTag/BlockMmad/BlockEpilogue/...） | **强制：Architect 设计阶段** |
| `catlass-op-develop` | op_kernel 内 catlass 模板拼装 + Device 调用 | **强制：Developer 开发阶段** |
| `catlass-op-perf-tune` | catlass 拼装类调优（DispatchPolicy / TileShape / Swizzle / Kernel） | 性能调优阶段 |
| `catlass-op-dev-workflow` | catlass 多模式开发约束层（直调 + 注册调用） | 注册调用模式下加载 |
| `ascendc-tiling-design` | host 侧 Tiling 计算 | Architect 设计阶段 |
| `ascendc-npu-arch` | NPU 架构知识 | 查询芯片特性 |
| `ascendc-api-best-practices` | 自定义 Tile 内 API 使用最佳实践 | 编写自定义 Tile 时 |
| `ascendc-docs-search` | 非 catlass API 文档检索 | 自定义 Tile 内查 API |
| `ascendc-precision-debug` | 精度调试 | 算子精度问题 |
| `ascendc-runtime-debug` | 运行时调试 | aclnn 错误、超时 |
| `ascendc-env-check` | 环境检查 | NPU 设备查询 |
| `ops-profiling` | 性能采集 | 性能验收 |
| `ops-precision-standard` | 精度阈值 | 验收阶段 |

---

## 四、开发资源

| 资源类型 | 路径 | 说明 |
|---------|------|------|
| catlass 头文件 | `./catlass/include/` | ArchTag / BlockMmad / BlockEpilogue / BlockScheduler / Kernel 等模板 |
| catlass 示例 | `./catlass/examples/` | 选型对照基准（00_basic_matmul、03_matmul_add、12_quant_matmul 等） |
| catlass 文档 | `./catlass/docs/` | 调优指南（如 `1_Practice/10_matmul_optimization.md`） |
| Ascend C API 文档 | `asc-devkit/docs/api/context/` | 自定义 Tile 内非 catlass API 检索 |

---

## 五、常见问题

### Q: 算子名为什么必须含 `catlass`？

C1 检视项要求。这样审查时可以快速定位 catlass 算子，且 namespace / 类名能保持一致映射，避免与通用 Ascend C 算子混淆。

### Q: catlass 源码为什么不能放在 operators/ 内？

C2 检视项要求。多个 catlass 算子应共用一份 catlass 源码（位于工作区根），避免重复克隆与版本漂移。

### Q: 为什么 op_kernel 不能用 `DeviceGemm` 适配器？

C4 检视项。`DeviceGemm` 是 catlass example 用的便捷入口，会带来不必要的运行时开销和 host 端逻辑耦合。算子直调场景下应直接 `Kernel{}(params)`。

### Q: 项目级 vs 全局级如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同 catlass 版本与配置
- **全局级**：适合单一项目长期开发，CANNBot 全局生效

### Q: 如何更新？

```bash
# Claude Code
/plugin update catlass-op-developer@cannbot

# OpenCode（init.sh 方式）
cd cannbot-skills/plugins-official/catlass-op-developer && bash init.sh

# Trae
cd cannbot-skills/plugins-official/catlass-op-developer && bash init.sh project trae
```

### Q: catlass-op-developer vs catlass-op-dev 如何选择？

| 场景 | 推荐 |
|------|------|
| 快速验证 catlass 算子，独立工程编译运行 | `catlass-op-developer`（本 plugin，直调模式） |
| 学习 catlass 模板用法 | `catlass-op-developer`（直调模式） |
| 在算子仓 ops-registry-invoke 框架下注册 catlass 算子 | `catlass-op-developer`（注册调用模式，加载 `catlass-op-dev-workflow`） |
| 需要完整 aclnn 接口与算子仓测试用例 | `catlass-op-developer`（注册调用模式） |

> **catlass-op-dev 已并入 catlass-op-developer**，后者现统一支持直调 + 注册调用双模式。

---

## 总结

1. catlass-op-developer 适合 catlass 模板拼装的独立工程开发
2. 调用模式与 `ops-direct-invoke` 一致（主 AGENTS.md + 4 subagent + Step 1–7）
3. 必须先在工作区根克隆 catlass 源码
4. 算子命名、源码位置、CMake 选项、Device 调用方式均有 catlass 专属约束（C1–C11）
